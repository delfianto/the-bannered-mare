---
title: Configuration & Troubleshooting
---

# Configuration & Troubleshooting

All backend configuration is driven by environment variables (or `backend/.env` in standalone mode,
`deploy/.env` in Docker). Nested settings use `__` as a separator.

## Core environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `ENVIRONMENT` | `development` | Set to `production` for hardened startup checks (blocks placeholder `DATABASE_URL` and wildcard `CORS_ORIGINS`) |
| `DATABASE_URL` | placeholder | PostgreSQL DSN (e.g. `postgresql://user:pass@localhost:5432/bannered_mare`) |
| `STORAGE_PATH` | `./storage` | Root directory for avatars, temp uploads, and DB backups (use an absolute path like `/data` in Docker) |
| `API_HOST` / `API_PORT` | `0.0.0.0` / `8000` | Backend bind address and port |
| `CORS_ORIGINS` | `["*"]` | JSON list of allowed frontend origins (required explicit list in `production`) |
| `OLLAMA_HOST` | unset | Initial base URL for the built-in Ollama provider (e.g. `http://localhost:11434`) |
| `LMSTUDIO_HOST` | unset | Initial base URL for the built-in LM Studio provider (e.g. `http://localhost:1234`) |

## Provider API keys

API keys are read strictly from server environment variables and never saved to PostgreSQL:

- `OPENROUTER_API_KEY`
- `OPENAI_API_KEY`
- `ANTHROPIC_API_KEY`
- `GOOGLE_API_KEY`
- `OPENCODE_ZEN_API_KEY`
- `OPENCODE_GO_API_KEY`
- `ARLI_TXT_API_KEY` *(text generation)*
- `ARLI_IMG_API_KEY` *(image generation via `/api/image-gen/*`)*

Custom OpenAI-compatible providers can point at any environment variable name you configure.

## Live model catalog (`models.dev`)

| Variable | Default | Purpose |
|----------|---------|---------|
| `MODELS_DEV__ENABLED` | `true` | Fill missing context/vision/reasoning/tool metadata from `models.dev` (offline-safe fallback) |
| `MODELS_DEV__URL` | `https://models.dev/api.json` | Catalog endpoint |
| `MODELS_DEV__TTL_SECONDS` | `86400` | Local disk + memory cache lifetime (seconds) |
| `MODELS_DEV__TIMEOUT_SECONDS` | `5.0` | Fetch timeout when refreshing the cache |

The cache file is saved at `$STORAGE_PATH/models_dev_cache.json`. If you run completely offline, set
`MODELS_DEV__ENABLED=false` (the app falls back to built-in wire-contract archetypes and live
provider metadata).

## Semantic memory / RAG

| Variable | Default | Purpose |
|----------|---------|---------|
| `RAG__ENABLED` | `false` | Master switch for semantic search and auto-indexing |
| `RAG__EMBEDDING__PROVIDER` | `llamacpp` | `llamacpp` · `openai` · `ollama` · `huggingface` (TEI native) |
| `RAG__EMBEDDING__MODEL` | `embeddinggemma` | Embedding model name |
| `RAG__EMBEDDING__DIMENSIONS` | `768` | Must match the database's `vector(768)` column |
| `RAG__EMBEDDING__LLAMACPP_URL` | `http://localhost:8080` | Base URL for `llama.cpp` embeddings |
| `RAG__RERANK__ENABLED` | `false` | Enable optional cross-encoder reranking (HF TEI `/rerank`) |
| `RAG__VCHORDRQ_EPSILON` | unset | Optional VectorChord RaBitQ search tuning (`0.0`–`4.0`, PG default `1.9`) |
| `RAG__VCHORDRQ_MAX_SCAN_TUPLES` | unset | Optional cap on tuples scanned before filtering |
| `RAG__VCHORDRQ_PREFILTER` | unset | VectorChord 1.5+ GUC (`true`/`false`); improves recall under selective chat filters when `vchordrq` is chosen |

## Logging & auditing

| Variable | Default | Purpose |
|----------|---------|---------|
| `LOGGING__LEVEL` | `INFO` | Log verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `LOGGING__FORMAT` | `console` | `console` or `json` |
| `LOGGING__AUDIT_ENABLED` | `true` | Persist HTTP, LLM, and error logs in PostgreSQL (shown in Settings → Logs) |
| `LOGGING__LOG_REQUEST_BODY` | `false` | Store HTTP request bodies in audit logs (leave off for privacy/size) |
| `LOGGING__LOG_RESPONSE_BODY` | `false` | Store HTTP response bodies in audit logs |
| `LOGGING__REDACT_API_KEYS` | `true` | Scrub bearer/API key patterns from logged errors and headers |

## Troubleshooting

### Backend refuses to start with `Insecure configuration for ENVIRONMENT=production`
You set `ENVIRONMENT=production` while leaving `CORS_ORIGINS` as `["*"]` or `DATABASE_URL` as the
shipped placeholder. Set explicit allowed frontend URLs (e.g.
`CORS_ORIGINS='["http://localhost:8080"]'`) and a real database password/DSN.

### `extension "vchord" is not available`
The backend requires PostgreSQL with the **VectorChord (`vchord`)** extension (not stock
`postgres` or plain `pgvector`). Use `ghcr.io/delfianto/postgres:19` (see
[Deploy with Docker](/guide/docker)), or install PGSTY VectorChord + `pgvector` matching your
PostgreSQL major version.

### `Cannot connect to database` / connection timeout
- Check that your PostgreSQL container or service is running and reachable from the backend's host
  and port.
- In Docker Compose, use the service name `db` (not `localhost`) in `DATABASE_URL`.
- On standalone Linux/macOS/WSL 2, test quickly with `cd backend && uv run alembic current`.

### Docker can't reach Ollama or LM Studio on my computer
Inside a container, `localhost` refers to the container itself. Use
`http://host.docker.internal:11434` (Ollama) or `http://host.docker.internal:1234` (LM Studio), and
ensure the server listens beyond `127.0.0.1` (while keeping it firewalled from untrusted networks).
On Linux, keep `extra_hosts: ["host.docker.internal:host-gateway"]` in `compose.yaml`.

### A model shows **Unavailable upstream**
A live provider sync succeeded and no longer listed that provider's model ID. The Bannered Mare
keeps the model and route so old chats remain readable; either add another route on that model and
flip **Active route**, or switch your loadout to another model.

### OpenRouter returns `404` on `:free` models mentioning training policy
Your OpenRouter account privacy setting forbids free endpoints that train on prompts. Either update
that setting in OpenRouter or pick a low-cost paid model.

### Replies appear all at once instead of streaming
A reverse proxy in front of the backend is buffering Server-Sent Events (SSE). Disable response
buffering on `/api/` (for Nginx: `proxy_buffering off; proxy_cache off;`).

### Mock mode doesn't intercept requests
MSW service workers only register on `localhost` or HTTPS. Open the app at
`http://localhost:5173` (or tunnel the port over SSH: `ssh -L 5173:localhost:5173 user@host`).

### Apple Silicon Mac fails to pull or run `ghcr.io/delfianto/postgres:19`
That image is built for `linux/amd64` only. Add `platform: linux/amd64` to the `db` service in
`compose.yaml` (or `--platform linux/amd64` in `docker run`) with Rosetta emulation enabled in
Docker Desktop or OrbStack.
