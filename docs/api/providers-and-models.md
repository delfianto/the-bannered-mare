---
title: Providers & Models
---

# Providers & Models

This area manages model configuration and connections. A **provider** is a connection to an
LLM API. A **model** (`ModelRegistry`) is a saved canonical model configuration. A **route**
(`ModelRoute`) links that model to a provider-specific identifier. Model capabilities
(context window, max output, vision, reasoning mode, and supported parameters) are resolved
from 11 built-in **wire-contract archetypes**, optional TTL-cached `models.dev` enrichment,
live provider metadata (such as OpenRouter's `supported_parameters`), and per-model overrides
stored under `capabilities["overrides"]`.

For how these connect to the completion loop, see
[LLM Integration](/architecture/backend/llm-integration) and the per-provider guides under
[LLM Providers](/providers/). For database relationships, see
[the data model](/architecture/backend/data-model#providers-models).

::: tip Two senses of "model"
A **`Model`** is a database row representing a saved configuration you can use in chats. A
**`DiscoveredModel`** is returned by querying a provider's live API and is only saved when
you call **persist**. The provider `…/models/*` endpoints work with discovered models;
`/api/models` works with saved models.
:::

## Providers

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/providers` | List configured providers (paginated). |
| `POST` | `/api/providers` | Register a new provider. |
| `GET` | `/api/providers/{id}` | Get one provider. |
| `PUT` | `/api/providers/{id}` | Update a provider's configuration. |
| `PATCH` | `/api/providers/{id}/flags` | Enable or disable a provider. |
| `GET` | `/api/providers/{id}/models/available` | List models detected on a provider (cache-aware). |
| `POST` | `/api/providers/{id}/models/sync` | Force a live refresh, bypassing the cache (reconciles `upstream_available` on routes without deleting them). |
| `GET` | `/api/providers/{id}/models/search` | Search the live model list by name. |
| `PUT` | `/api/providers/{id}/models/filter` | Set the allow-list of models. |
| `POST` | `/api/providers/{id}/models/load` | Load a model into memory (local). |
| `POST` | `/api/providers/{id}/models/unload` | Unload a model from memory (local). |
| `POST` | `/api/providers/{id}/models/persist` | Save a discovered model (and its live capability metadata) as a `Model`. |
| `DELETE` | `/api/providers/{id}/models` | Remove a model from a local provider's registry. |

### The provider resource

`ProviderResponse`:

| Field | Type | Notes |
|-------|------|-------|
| `id` | string | 12-char nanoid. |
| `name` | string | Unique display name. |
| `provider_type` | enum | `openai` · `anthropic` · `google` · `openrouter` · `xai` · `ollama` · `lmstudio` · `opencode` · `opencode_go` · `custom`. |
| `base_url` | string \| null | Override endpoint; falls back to the type's default when null. |
| `enabled` | boolean | Whether it's usable. |
| `allowed_models` | string[] | Allow-list of model identifiers. When empty, all discovered models are shown. |
| `api_key_configured` | boolean | Whether the expected API key is present **in the environment**. |
| `env_var_name` | string \| null | Which env var the key is read from. |
| `last_synced_at` | string \| null | When the model list was last refreshed. |
| `identifier_style` | string | Short label for this provider's model-identifier scheme (e.g. `vendor/model`). |
| `identifier_hint` | string | Explanation of the identifier scheme, with an example. |
| `created_at`, `updated_at` | string | ISO 8601 UTC. |

The list is **paginated** with a `{ items, meta }` envelope. API keys are never sent to or
stored by this API. Each provider only stores the name of the environment variable holding
its key, and `api_key_configured` indicates whether that variable is set on the server.

Register a provider with `ProviderCreate` (`name` and `provider_type` required; `base_url`
optional for built-in types; `api_key_env_var` only for `custom`). `ProviderUpdate` edits
`name`, `base_url`, `api_key_env_var`, and `enabled`. `PATCH …/flags` (`{ "enabled": false }`)
toggles only `enabled`.

```bash
curl -X POST http://localhost:8000/api/providers \
  -H "Content-Type: application/json" \
  -d '{ "name": "My Ollama", "provider_type": "ollama", "base_url": "http://localhost:11434" }'
# → 201 ProviderResponse
```

### Managing discovered models

- **`GET …/models/available`** returns `AvailableModelsResponse` (`{ provider_id, models[],
  last_synced_at, from_cache }`). Each `DiscoveredModel` has `identifier`, `display_name`,
  `state`, and optional `size_bytes`, `quantization`, `max_context_length`, `max_output_tokens`,
  `supported_parameters`, `supports_vision`, `supports_reasoning`, `supports_tools`, and
  `metadata_source`.
- **`POST …/models/sync`** forces a live refresh, updates `last_synced_at`, fills in missing
  fields from `models.dev` (when enabled), and marks vanished routes `upstream_available: false`
  (restoring them to `true` if they reappear later).
- **`GET …/models/search?q=`** matches substrings against the live list and ignores the
  allow-list.
- **`PUT …/models/filter`** with `{ "allowed_models": ["llama3.1:8b", …] }` sets the
  allow-list (an empty list shows all models).
- **`POST …/models/load`** and **`…/models/unload`** with `{ "model_identifier": "…" }` load
  or unload weights on local backends.
- **`POST …/models/persist`** with `{ "model_identifier": "…" }` creates or updates a saved
  `Model` and merges live capability metadata without overwriting `capabilities["overrides"]`.
- **`DELETE …/models?model_identifier=…`** removes a model from a local provider.

```bash
curl -X POST http://localhost:8000/api/providers/V1StGXR8Z5jd/models/sync
curl -X POST http://localhost:8000/api/providers/V1StGXR8Z5jd/models/persist \
  -H "Content-Type: application/json" -d '{ "model_identifier": "llama3.1:8b" }'
```

## Models

A **model** (`ModelRegistry`) is a provider-independent record with one or more provider
**routes** and a single active route. Chats and profiles reference the registry entry, so
changing the active route updates every chat using that model.

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/models/parameter-docs` | Static user-facing docs for all known sampling parameters. |
| `GET` | `/api/models/archetypes` | List the 11 built-in wire-contract archetypes available as optional overrides. |
| `GET` | `/api/models` | List canonical models (paginated, filterable). |
| `POST` | `/api/models` | Create a canonical model + its initial route(s). |
| `GET` | `/api/models/{id}` | Get a model with full `resolved_capabilities`. |
| `PUT` | `/api/models/{id}` | Update model fields and capability overrides (not routes). |
| `DELETE` | `/api/models/{id}` | Delete a model (cascades to its routes). |
| `PATCH` | `/api/models/{id}/flags` | Toggle `enabled`. |
| `POST` | `/api/models/{id}/routes` | Add a provider route. |
| `DELETE` | `/api/models/{id}/routes/{route_id}` | Remove a route. |
| `PUT` | `/api/models/{id}/active-route` | Set which route the model resolves to. |

### The model resource

`ModelResponse` (and `ModelListResponse` / `ModelDetailResponse`, which include
`resolved_capabilities`):

| Field | Type | Notes |
|-------|------|-------|
| `id` | string | 12-char nanoid. |
| `slug` | string | Provider-independent identity (e.g. `deepseek-v4-pro`); unique. |
| `display_name` | string | Display name. |
| `original_identifier` | string | Native/canonical identifier as the originating lab names it. |
| `template_id` | string \| null | Default prompt template. |
| `parameters` | object | Per-model sampling/generation overrides. |
| `capabilities` | object | Stored metadata (live, `models.dev`, or migrated) plus user overrides under `overrides`. |
| `resolved_capabilities` | `CapabilityProfileResponse` | Effective merged profile (`archetype`, `name`, `vendor`, `reasoning_mode`, `context_window`, `max_output_tokens`, `unsupported_parameters`, `supports_vision`, `supports_function_calling`, `supports_prompt_caching`, `metadata_source`, `parameters`). |
| `enabled` | boolean | Whether the model can be used. |
| `active_route_id` | string \| null | The route the model currently resolves to. |
| `routes` | `ModelRouteResponse[]` | `{ id, model_registry_id, provider_id, model_identifier, enabled, upstream_available, created_at, updated_at }`. |
| `provider_enabled` | boolean | *(derived)* True when an active route exists, is enabled and `upstream_available`, and its provider is enabled. |
| `created_at`, `updated_at` | string | ISO 8601 UTC. |

Listing is offset-paginated (`page`, `limit`) and filterable by `name__ilike` (display name),
`provider_id` (has a route on that provider), and `enabled`. A model can hold at most one route
per provider (`UNIQUE(model_registry_id, provider_id)`).

```bash
# Create a canonical model with one route (slug/original_identifier derived from the route).
curl -X POST http://localhost:8000/api/models \
  -H "Content-Type: application/json" \
  -d '{
        "display_name": "DeepSeek V4 Pro",
        "routes": [{ "provider_id": "V1StGXR8Z5jd", "model_identifier": "deepseek/deepseek-v4-pro" }],
        "parameters": { "temperature": 1.0, "max_tokens": 4096 }
      }'                                                                 # → 201 ModelResponse

# Add a second route (same model via OpenCode Go) and make it active.
curl -X POST http://localhost:8000/api/models/xY9zAb2cDe4f/routes \
  -H "Content-Type: application/json" \
  -d '{ "provider_id": "Op3nC0deG0id", "model_identifier": "deepseek-v4-pro" }'   # → ModelResponse

curl -X PUT http://localhost:8000/api/models/xY9zAb2cDe4f/active-route \
  -H "Content-Type: application/json" -d '{ "route_id": "rt_Ab12Cd34Ef56" }'      # → ModelResponse
```

`GET /api/models/parameter-docs` returns human-readable labels and descriptions for every known
sampling parameter, cached by the frontend's settings store. `GET /api/models/archetypes` returns
the 11 built-in wire-contract archetypes (`anthropic/adaptive-no-sampling`,
`anthropic/adaptive-sampling`, `anthropic/sampling`, `openai/reasoning`, `openai/chat`,
`google/gemini-level`, `google/gemini-budget`, `xai/grok`, `openweight/reasoning`, `local/chat`,
`generic/chat`).
