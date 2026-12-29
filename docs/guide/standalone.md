---
title: Run Standalone
---

# Run Standalone (Without Containerizing the App)

If you prefer running the backend and frontend directly on your machine (for development, easier
debugging, or custom setups), both halves run as standard Python and Bun apps.

The easiest way to supply PostgreSQL + VectorChord is still a single Docker container
(`ghcr.io/delfianto/postgres:19`), while keeping FastAPI and Vue running natively.

::: warning Platform & OS disclaimer
These instructions are developed and verified on **Linux**.

Windows and macOS commands are included as best-effort guidance. **The maintainer does not use
Windows or macOS**, so those steps cannot be verified 100%. On Windows, **WSL 2 (Ubuntu)** lets
you follow the Linux commands verbatim and is usually the smoothest option.
:::

## 1. Prerequisites

| Tool | Needed for | Notes |
|------|-----------|-------|
| **[uv](https://docs.astral.sh/uv/)** | Backend | Installs Python 3.14+ and locked backend dependencies automatically |
| **PostgreSQL 19 + VectorChord** | Backend | Requires the `vchord` extension (built on `pgvector`), not plain Postgres. Easiest via `ghcr.io/delfianto/postgres:19` |
| **[Bun](https://bun.sh)** | Frontend (and docs) | Package manager and script runner (`bun@1.4.5`+) |
| **[just](https://github.com/casey/just)** *(optional)* | Convenience | Wraps common commands (`just be-dev`, `just fe-dev`, `just db-migrate`, …) |
| **Git** | Cloning | None |

### Installing prerequisites by OS

::: code-group

```bash [Linux (primary, verified)]
# uv (Python package & runtime manager)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Bun
curl -fsSL https://bun.sh/install | bash

# Optional: just task runner (or use your distro package manager)
# Arch: sudo pacman -S just | Debian/Ubuntu: sudo apt install just
```

```powershell [Windows (unverified, PowerShell)]
# Recommended alternative: use WSL 2 (Ubuntu) and run the Linux tab instead.

# uv
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# Bun
powershell -c "irm bun.sh/install.ps1 | iex"

# Optional: just
winget install Casey.Just
```

```bash [macOS (unverified, Homebrew)]
brew install uv oven-sh/bun/bun just
```

:::

## 2. Clone the repository

```bash
git clone https://github.com/delfianto/the-bannered-mare.git
cd the-bannered-mare
```

## 3. Start PostgreSQL with VectorChord

The backend requires the **`vchord` extension** (VectorChord, which pulls in `pgvector`). Running
one database container avoids compiling C/Rust extensions by hand:

```bash
docker run -d --name tbm-postgres \
  -e POSTGRES_USER=bannered_mare \
  -e POSTGRES_PASSWORD=change-me-local \
  -e POSTGRES_DB=bannered_mare \
  -v tbm_postgres_data:/var/lib/postgresql \
  -p 127.0.0.1:5432:5432 \
  ghcr.io/delfianto/postgres:19
```

> **Apple Silicon macOS *(unverified)*:** add `--platform linux/amd64` before the image name because
> `ghcr.io/delfianto/postgres:19` is built for `linux/amd64`.

If you already run your own PostgreSQL 19 instance with `vchord` installed on Linux, you can run
the interactive bootstrap script from the repo root instead:

```bash
./scripts/init-backend-db.sh
```

*(Shell scripts in `scripts/` target Bash on Linux/macOS/WSL 2; on native Windows PowerShell, use
the direct `uv run alembic upgrade head` and `uvicorn` commands below.)*

## 4. Set up and start the backend

::: code-group

```bash [Linux / macOS / WSL 2]
cd backend
uv sync --locked --extra dev
cp .env.example .env
# Edit .env: set DATABASE_URL and any provider API keys you want to use.
# Example:
# DATABASE_URL=postgresql://bannered_mare:change-me-local@127.0.0.1:5432/bannered_mare

uv run alembic upgrade head
uv run uvicorn src.main:app --reload
```

```powershell [Windows (unverified, PowerShell)]
cd backend
uv sync --locked --extra dev
Copy-Item .env.example .env
# Edit .env: set DATABASE_URL and any provider API keys you want to use.

uv run alembic upgrade head
uv run uvicorn src.main:app --reload
```

:::

The backend does **not** migrate the schema automatically at boot. Always run
`uv run alembic upgrade head` after pulling updates that add migrations. On startup, the server
creates minimal bootstrap data if missing (built-in provider rows and default prompt templates).

Useful backend URLs (development mode):

- `http://localhost:8000/docs`: interactive Swagger UI
- `http://localhost:8000/health`: health check
- `http://localhost:8000/demo`: minimal built-in streaming test page (`ENVIRONMENT=development` only)

## 5. Set up and start the frontend

In a **second terminal**:

```bash
cd frontend
bun install
bun run dev
```

Open **`http://localhost:5173`**. The Vite dev server automatically proxies `/api` and `/admin`
requests to `http://localhost:8000` (override the backend URL with `VITE_API_TARGET`).

### Running the built frontend (production bundle)

```bash
cd frontend
bun run build
bun run preview --port 4173
```

*(Note: `bun run preview` is a local preview server. For real production hosting, put the built
`frontend/dist/` behind Nginx, Caddy, or another static web server that proxies `/api/`, `/admin/`,
and `/health` with SSE buffering disabled, as shown in [Deploy with Docker](/guide/docker).)*

### Previewing without a backend (Mock Mode)

```bash
cd frontend
bun run dev:mock
```

Mock mode intercepts requests inside the browser with MSW sample data, which is handy for testing
the UI without PostgreSQL or API keys. It requires `localhost` or HTTPS (for remote access, forward
port `5173` over SSH: `ssh -L 5173:localhost:5173 user@host`).

## 6. Day-to-day commands with `just` *(Linux / macOS / WSL 2)*

Once everything is installed, the repo-root `justfile` wraps daily tasks:

```bash
# Servers (run each in its own terminal)
just be-dev             # FastAPI backend with --reload (:8000)
just be-prod            # FastAPI backend, 4 workers    (:8000)
just fe-dev             # Vue frontend dev server       (:5173)
just fe-mock            # Vue frontend with mock data   (:5173)
just fe-prod            # Build + preview bundle        (:4173)
just docs-dev           # Documentation site            (:5174)

# Database (reads DATABASE_URL from backend/.env)
just db-migrate         # alembic upgrade head
just db-status          # current revision + heads + history
just db-backup          # pg_dump → storage/backups/
just db-restore <file>  # pg_restore from dump (destructive)

# Status & cleanup
just status
just stop-all
```

::: warning Destructive database commands
`just db-reset` and `just db-restore` wipe existing data and use `DATABASE_URL` from
`backend/.env`. Double-check which database you're pointed at before running them.
:::

## 7. Keeping the API contract in sync *(contributors)*

Whenever a backend router or Pydantic schema changes, regenerate both the root `openapi.json` and
the frontend's generated TypeScript types:

```bash
./scripts/openapi.sh
cd frontend && bun run api:gen
```

Next: [Connect Providers & Models](/guide/connecting-providers) to add your API keys and pull in
live models.
