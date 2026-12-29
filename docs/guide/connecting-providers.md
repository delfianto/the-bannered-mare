---
title: Connect Providers & Models
---

# Connect Providers & Models

The Bannered Mare does **not** ship a hardcoded list of model SKUs or model families that goes
stale every time a lab releases a new model. Instead, it connects to your providers' **live model
catalogs**, resolves each model's capabilities automatically, and stores your personal overrides on
top.

## How capabilities work (no manual seeding)

When you sync or add a model, The Bannered Mare resolves its context window, max output tokens,
vision support, reasoning controls, and supported parameters in order:

1. **Contract archetype**: 11 stable wire-contract profiles (for example Anthropic adaptive
   thinking, OpenAI reasoning, Gemini budget vs level thinking, open-weight reasoning, local chat,
   or generic OpenAI-compatible chat).
2. **`models.dev` catalog** *(optional, TTL-cached locally)*: fills in missing metadata like
   context window, output cap, vision, tools, and reasoning when the provider's own API omits it.
3. **Live provider API**: provider-supplied metadata (such as OpenRouter's live context length
   and `supported_parameters`) takes priority.
4. **Your overrides**: any custom tweaks you save on a model are preserved across future live
   syncs.

If a model disappears from an upstream provider during a live sync, its route is marked
**Unavailable upstream** instead of being deleted. Existing chats keep opening, and if the model
comes back later it restores automatically.

## Built-in providers

On first boot, the backend creates these provider entries automatically. **API keys are never
stored in the database.** The backend reads them from environment variables in `.env`:

| Provider | Type | API Key Env Var | Default Base URL |
|----------|------|-----------------|------------------|
| **OpenAI** | `openai` | `OPENAI_API_KEY` | `https://api.openai.com/v1` |
| **Anthropic** | `anthropic` | `ANTHROPIC_API_KEY` | `https://api.anthropic.com/v1` |
| **Google AI (Gemini)** | `google` | `GOOGLE_API_KEY` | `https://generativelanguage.googleapis.com` |
| **OpenRouter** | `openrouter` | `OPENROUTER_API_KEY` | `https://openrouter.ai/api/v1` |
| **xAI (Grok)** | `xai` | `XAI_API_KEY` | `https://api.x.ai/v1` |
| **OpenCode Zen** | `opencode` | `OPENCODE_ZEN_API_KEY` | `https://opencode.ai/zen/v1` |
| **OpenCode Go** | `opencode_go` | `OPENCODE_GO_API_KEY` | `https://opencode.ai/zen/go/v1` |
| **Arli AI** | `arliai` | `ARLI_TXT_API_KEY` | `https://api.arliai.com/v1` |
| **Ollama** | `ollama` | *(none)* | `http://localhost:11434` |
| **LM Studio** | `lmstudio` | *(none)* | `http://localhost:1234` |
| **Custom** | `custom` | *(configurable)* | *(you set it)* |

## Step 1: Add your API key (cloud providers)

Put the key(s) you want to use in your `.env` file (`deploy/.env` for Docker, `backend/.env` for
standalone), then restart the backend:

```ini
OPENROUTER_API_KEY=sk-or-...
GOOGLE_API_KEY=AIza...
```

Only set the keys you actually use. Unconfigured providers are skipped.

::: tip OpenRouter privacy settings & free models
If you use OpenRouter `:free` models and hit a `404` mentioning *"Free model training violation"*,
your OpenRouter account privacy settings are blocking endpoints that train on prompts. Either
enable that option in OpenRouter settings or pick a low-cost paid model instead.
:::

::: tip OpenCode Go session header
OpenCode Go requires an `x-opencode-session` header on every request. The Bannered Mare sends this
automatically using your chat ID (or a generated UUID when none is passed).
:::

::: tip Arli AI catalog metadata
Syncing Arli AI pulls your key-scoped models from `/v1/models` and fills in context window,
vision, reasoning, and quantization metadata from Arli AI's public `/model/all` endpoint.
`top_a` is stripped automatically before requests are sent because Arli AI's API does not accept
it.
:::

::: tip Image generation providers & default models
Arli AI (`ARLI_IMG_API_KEY`), Google AI (`GOOGLE_API_KEY`), and OpenAI (`OPENAI_API_KEY`) all
expose the `image` capability on the same provider entry. Set
`IMAGE_GEN__GOOGLE_DEFAULT_MODEL` (default `gemini-nano-banana-3`),
`IMAGE_GEN__OPENAI_DEFAULT_MODEL` (default `gpt-image-2.6-sunburst`), or
`IMAGE_GEN__ARLIAI_DEFAULT_MODEL` in `.env` to pick the latest model without changing code.
:::

## Step 2: Sync and add models in the UI

1. Open **Connections** (`/connections`) in the sidebar.
2. On the **Providers** tab, verify your provider shows as configured/enabled, then click it.
3. Click **Sync** to pull the live catalog from that provider.
4. Click **Add as model** next to any discovered model you want to chat with (or use the allow-list
   filter to keep long aggregator catalogs tidy).
5. You can also add models manually from **Connections → Models → New Model** by picking a
   provider and entering the provider's model identifier directly (for example
   `openai/gpt-4o` on OpenRouter or `gemini-2.5-flash` on Google AI).

<Figure tag="Screenshot" title="Connections: Providers tab" id="fig-connections-providers">

![Connections view showing the Providers tab with configured API keys and local provider cards](/screenshots/connections-providers.webp)

<template #caption>

Each provider card shows its endpoint and whether its API key environment variable is set. Click a card to sync live models or adjust the allow-list.

</template>
</Figure>

<Figure tag="Screenshot" title="Connections: Models tab" id="fig-connections-models">

![Connections view showing the Models tab with resolved capability profiles, route counts, and status toggles](/screenshots/connections-models.webp)

<template #caption>

Saved models display their resolved capability profile, active provider route (plus a `+1` count when extra routes exist), and an enable/disable switch.

</template>
</Figure>

### One model, multiple routes

Every saved model can carry multiple **routes** (for instance, the same DeepSeek model reachable
via both OpenRouter (`deepseek/deepseek-v4-pro`) and OpenCode Go (`deepseek-v4-pro`)). Switching
the **Active route** on a model's edit page redirects every chat using that model to the new
provider on its next message.

<Figure tag="Screenshot" title="Edit Model: capability readout and routes" id="fig-model-detail">

![Model editor displaying original identifier, contract profile, metadata readout, and multiple routes](/screenshots/model-detail.webp)

<template #caption>

One canonical model (`DeepSeek V4 Flash`) with routes on both OpenRouter and OpenCode Go, showing its resolved context window, max output, reasoning mode, and vision support.

</template>
</Figure>

## Connecting local backends (Ollama, LM Studio, llama.cpp, vLLM)

- **Ollama & LM Studio** have dedicated built-in entries. On **Provider details**, you can sync
  installed models, see what's loaded, and load/unload models directly from the UI.
- **llama.cpp, vLLM, KoboldCpp, TabbyAPI, Oobabooga:** Create a **Custom** provider pointing at
  its OpenAI-compatible `/v1` endpoint (for example `http://localhost:8080/v1`).
- **Docker networking reminder:** When The Bannered Mare runs inside Docker and Ollama/LM Studio
  runs on your host machine, set the provider base URL to `http://host.docker.internal:11434` (or
  `:1234`), not `localhost`.

## Optional: Semantic memory (RAG)

Long-term semantic memory over past messages and Data Bank entries is **off by default**. To turn
it on, run an embedding server (for example `llama.cpp` serving `embeddinggemma` at 768
dimensions, Ollama, OpenAI-compatible embeddings, or Hugging Face TEI) and configure:

```ini
RAG__ENABLED=true
RAG__EMBEDDING__PROVIDER=llamacpp
RAG__EMBEDDING__MODEL=embeddinggemma
RAG__EMBEDDING__DIMENSIONS=768
RAG__EMBEDDING__LLAMACPP_URL=http://localhost:8080
```

Dimensions must match the database's pinned `vector(768)` column. You can optionally layer a
cross-encoder reranker (`RAG__RERANK__ENABLED=true`) on top for higher retrieval precision.

Next: [Using the App](/guide/using-the-app).
