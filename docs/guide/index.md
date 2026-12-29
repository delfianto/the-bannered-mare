---
title: User Guide
---

# Welcome to The Bannered Mare

The Bannered Mare is a self-hosted AI roleplay platform inspired by
[SillyTavern](https://github.com/SillyTavern/SillyTavern). You run it on your own machine or
homelab, plug in your own API keys (OpenRouter, OpenAI, Anthropic, Google Gemini, xAI, OpenCode)
or local models (Ollama, LM Studio, llama.cpp), and keep all of your characters, lorebooks,
memory, and chat histories in your own database.

::: warning Platform & OS disclaimer
This project is developed and tested on **Linux**.

Windows and macOS instructions are included throughout the guide to help you get started, but
**the maintainer does not use Windows or macOS**, so those steps cannot be verified 100%. If
something needs adjusting on your platform, pull requests and issues are welcome.
:::

## Choose how to run it

| Method | Best for | What you install |
|--------|----------|------------------|
| **[Docker Compose](/guide/docker)** *(recommended)* | Most users & homelabs — cleanly isolates PostgreSQL + VectorChord, the backend, and the web UI in one `docker compose up` | Docker Engine + Compose (or Docker Desktop / OrbStack) |
| **[Standalone](/guide/standalone)** | Developers, custom setups, or running directly on your OS without containerizing the app | Python 3.14+ (`uv`), Bun, and PostgreSQL 19 + VectorChord (still easiest via Docker) |

> **Current packaging note:** Only the database image (`ghcr.io/delfianto/postgres:19`) is
> published on GHCR today. Prebuilt backend/frontend container images and a committed
> `compose.yaml` are not yet shipped in the repo, so the [Docker guide](/guide/docker) gives you
> copy-paste `Dockerfile` and `compose.yaml` files that build directly from your clone.

## Recommended path from zero to chatting

1. **Install and start the app** using [Deploy with Docker](/guide/docker) *(preferred)* or
   [Run Standalone](/guide/standalone).
2. **Connect a model provider** — follow [Connect Providers & Models](/guide/connecting-providers)
   to add an API key or local server and discover live models (no manual model seeding required).
3. **Run the Setup Wizard** — open the app in your browser, visit **Setup** (`/setup`) if you're
   starting fresh, and create your first **Loadout** (Profile).
4. **Start playing** — read [Using the App](/guide/using-the-app) for importing TavernCard
   PNG/JSON characters, organizing lorebooks, using long-term memory (RAG), and customizing themes.
5. **Tune or troubleshoot** — check [Configuration & Troubleshooting](/guide/configuration) for
   environment variables, backups, RAG embeddings, and common fixes.

## Just want to click around the UI first?

You can run the web interface in **mock mode** with zero database, backend, or API keys:

```bash
git clone https://github.com/delfianto/the-bannered-mare.git
cd the-bannered-mare/frontend
bun install
bun run dev:mock
```

Open `http://localhost:5173` on the same machine (mock mode uses a browser service worker, so it
requires `localhost` or HTTPS). Everything inside mock mode is sample data in your browser.

## Security reminder

The Bannered Mare has **no built-in user login or authentication**. It is built to run on
`localhost` or a trusted private network. If you want to reach it away from home, keep it behind
a VPN (such as Tailscale or WireGuard), an SSH tunnel, or an authenticating reverse proxy — never
expose port `8000` or the database directly to the public internet.

## Looking for developer docs?

If you are contributing code or studying the internals, the technical reference lives separately:

- [Architecture](/architecture/) — modular monolith layout, data model, prompt pipeline, and Vue SPA
- [API Reference](/api/) — REST endpoints, pagination, filtering, and SSE streaming
- [LLM Providers](/providers/) — per-provider wire-format notes for adapter authors
- [SillyTavern Study](/sillytavern/) — point-in-time design comparison against SillyTavern
