---
title: Deploy with Docker
---

# Deploy with Docker (Recommended)

Running The Bannered Mare with Docker Compose keeps the three services separate and makes them
easy to start, stop, back up, and update:

- **`db`**: PostgreSQL 19 with `pgvector` and PGSTY VectorChord (`ghcr.io/delfianto/postgres:19`)
- **`backend`**: FastAPI server (runs database migrations on start and stores uploads in `/data`)
- **`frontend`**: Built Vue 3 web app served by Nginx (also proxies `/api`, `/admin`, and `/health`
  with SSE streaming buffering disabled)

> **Note:** The repository does not yet commit prebuilt backend/frontend images or a
> `compose.yaml`. The snippets below build the app directly from your clone while pulling the
> published `ghcr.io/delfianto/postgres:19` database image.

::: warning Platform & OS disclaimer
These steps are designed and verified on **Linux** (amd64).

Windows and macOS instructions are provided as best-effort guidance. **The maintainer does not
use Windows or macOS**, so those steps cannot be verified 100%.
:::

## 1. Prerequisites

### Linux *(primary, verified)*

Install Docker Engine and the Docker Compose plugin using your distro's packages or the official
Docker repository, and make sure `docker compose version` works.

### Windows *(unverified, best effort)*

1. Install **Docker Desktop for Windows** with the **WSL 2 backend** enabled.
2. Keep the cloned repository **inside your WSL 2 Linux filesystem** (for example
   `~/the-bannered-mare`), not under `/mnt/c/...`, for much faster builds and reliable file
   permissions.
3. Run the commands in this guide from your WSL 2 terminal.

### macOS *(unverified, best effort)*

1. Install **Docker Desktop for Mac** or **OrbStack**.
2. **Apple Silicon (M1–M4) note:** `ghcr.io/delfianto/postgres:19` is published for
   `linux/amd64` only. In the `compose.yaml` below, uncomment `platform: linux/amd64` under `db`
   (Rosetta emulation handles this automatically in Docker Desktop / OrbStack when enabled), or
   use a native arm64 PostgreSQL build with `pgvector` + `vchord`.

## 2. Clone the repository

```bash
git clone https://github.com/delfianto/the-bannered-mare.git
cd the-bannered-mare
```

## 3. Add the Docker files

Create these four files in a `deploy/` folder (or at the repo root, adjusting the `context:`
paths if you place them elsewhere).

### `deploy/Dockerfile.backend`

```dockerfile
FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev

COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/src ./src

ENV PATH="/app/backend/.venv/bin:$PATH" \
    STORAGE_PATH=/data

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 2"]
```

### `deploy/Dockerfile.frontend`

```dockerfile
FROM oven/bun:1.4.5 AS build
WORKDIR /app/frontend
COPY frontend/package.json frontend/bun.lock ./
COPY frontend/tools/legacy/package.json ./tools/legacy/
RUN bun install --frozen-lockfile
COPY frontend/ ./
RUN bun run build

FROM nginx:alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist /usr/share/nginx/html
EXPOSE 80
```

### `deploy/nginx.conf`

```nginx
server {
    listen 80;
    server_name _;

    root /usr/share/nginx/html;
    index index.html;

    # Allow large TavernCard PNGs and character avatars.
    client_max_body_size 20m;

    # Proxy API calls and keep SSE streaming unbuffered.
    location /api/ {
        proxy_pass http://backend:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 300s;
    }

    location /admin/ {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location = /health {
        proxy_pass http://backend:8000;
    }

    # Vue Router history-mode fallback.
    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

### `deploy/compose.yaml`

```yaml
services:
  db:
    image: ghcr.io/delfianto/postgres:19
    # Uncomment on Apple Silicon macOS (image is linux/amd64):
    # platform: linux/amd64
    restart: unless-stopped
    environment:
      POSTGRES_USER: bannered_mare
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in deploy/.env}
      POSTGRES_DB: bannered_mare
    volumes:
      # PostgreSQL 19 stores its cluster under /var/lib/postgresql/19/docker.
      - postgres_data:/var/lib/postgresql
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U bannered_mare -d bannered_mare"]
      interval: 5s
      timeout: 5s
      retries: 12

  backend:
    build:
      context: ..
      dockerfile: deploy/Dockerfile.backend
    restart: unless-stopped
    depends_on:
      db:
        condition: service_healthy
    env_file:
      - .env
    environment:
      ENVIRONMENT: production
      DATABASE_URL: postgresql://bannered_mare:${POSTGRES_PASSWORD}@db:5432/bannered_mare
      STORAGE_PATH: /data
      CORS_ORIGINS: '["http://localhost:8080"]'
    volumes:
      - app_storage:/data
    # Needed on Linux when calling Ollama / LM Studio running on the host machine.
    extra_hosts:
      - "host.docker.internal:host-gateway"

  frontend:
    build:
      context: ..
      dockerfile: deploy/Dockerfile.frontend
    restart: unless-stopped
    depends_on:
      - backend
    ports:
      - "127.0.0.1:8080:80"

volumes:
  postgres_data:
  app_storage:
```

::: tip Reaching the UI from another device on your LAN
Change `127.0.0.1:8080:80` to `8080:80` and add that URL to `CORS_ORIGINS` (for example
`'["http://localhost:8080","http://192.168.1.50:8080"]'`). Remember there is **no built-in login**,
so only bind to a trusted local network or put a VPN / authenticating reverse proxy in front of it.
:::

## 4. Configure secrets and API keys

Create `deploy/.env` (never commit this file to Git):

```ini
# Pick a strong random password for PostgreSQL.
POSTGRES_PASSWORD=change-me-to-something-long-and-random

# Add whichever cloud provider keys you use (leave out the rest).
OPENROUTER_API_KEY=
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
GOOGLE_API_KEY=
OPENCODE_ZEN_API_KEY=
OPENCODE_GO_API_KEY=
ARLI_TXT_API_KEY=
ARLI_IMG_API_KEY=

# Optional: host-local LLM servers (reached from inside Docker via host.docker.internal).
# OLLAMA_HOST=http://host.docker.internal:11434
# LMSTUDIO_HOST=http://host.docker.internal:1234

# Optional: semantic memory (RAG). Requires a running embedding server.
# RAG__ENABLED=false
# RAG__EMBEDDING__PROVIDER=llamacpp
# RAG__EMBEDDING__LLAMACPP_URL=http://host.docker.internal:8080
```

> **Production safety check:** With `ENVIRONMENT=production`, the backend refuses to
> boot if `CORS_ORIGINS` contains `"*"` or `DATABASE_URL` is still the example placeholder. Setting
> explicit `CORS_ORIGINS` and a real `POSTGRES_PASSWORD` (as shown above) satisfies both checks.

## 5. Start the stack

```bash
docker compose -f deploy/compose.yaml up -d --build
```

Check that all three services are healthy:

```bash
docker compose -f deploy/compose.yaml ps
docker compose -f deploy/compose.yaml logs -f backend
```

Open **`http://localhost:8080`** in your browser! On first start, the backend automatically runs
migrations, installs the `vchord` extension, and creates the minimal bootstrap data (the built-in
provider entries and default prompt templates). Continue with
[Connect Providers & Models](/guide/connecting-providers) to discover and add models.

## 6. Updating

```bash
git pull
docker compose -f deploy/compose.yaml up -d --build
```

Migrations run automatically when the `backend` container starts. Back up first before major
updates.

## 7. Backups and restore

Back up the database (SQL/custom dump) and the `app_storage` volume (avatars and uploads):

```bash
# Database dump
docker compose -f deploy/compose.yaml exec -T db \
  pg_dump -U bannered_mare --format=custom bannered_mare > backup-$(date +%Y%m%d).dump

# Restore into an existing empty/running database
docker compose -f deploy/compose.yaml exec -T db \
  pg_restore --clean --if-exists --no-owner -U bannered_mare -d bannered_mare < backup-YYYYMMDD.dump

# Avatars and uploaded files volume
docker run --rm -v deploy_app_storage:/data -v "$PWD":/out alpine \
  tar czf /out/storage-$(date +%Y%m%d).tar.gz -C /data .
```

## 8. Common Docker tips

- **Using Ollama or LM Studio on the host:** `localhost` inside a container points to the container
  itself, not your computer. Use `http://host.docker.internal:11434` (Ollama) or
  `http://host.docker.internal:1234` (LM Studio), and make sure the local server is listening on a
  reachable interface (for example `OLLAMA_HOST=0.0.0.0` on Linux, restricted by your firewall).
- **Replies appear all at once instead of streaming:** Confirm your reverse proxy has
  `proxy_buffering off;` on `/api/` (already set in `deploy/nginx.conf`).
- **Changing API keys:** Edit `deploy/.env`, then run
  `docker compose -f deploy/compose.yaml up -d backend` to recreate the container with the new env.
- **PostgreSQL 19 data directory:** Do not mount an old PostgreSQL 18 volume directly onto PG 19;
  dump from the old database and restore into a fresh volume instead.
