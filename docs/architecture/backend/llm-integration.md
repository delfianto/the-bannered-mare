# LLM Integration

The Bannered Mare connects to cloud APIs (such as OpenAI and Anthropic), aggregators
(such as OpenRouter and OpenCode), and local servers (such as Ollama and LM Studio)
through a single internal interface. Wire-format translation is handled by stateless
adapters, while HTTP execution is handled by a single stateful gateway. Connection settings
are stored in the database.

## 1. Provider, ModelRegistry, ModelRoute, and CapabilityProfile

Three database models and an in-memory capability profile describe LLM connectivity:

1. **Provider**: an API service instance (for example, "Ollama Local" or "OpenAI
   Production"). Stores the base URL, an `enabled` toggle, `last_synced_at`, and an
   `allowed_models` allow-list. Credentials are read from environment variables: static
   `PROVIDER_CONFIGS` defines the variable name for built-in provider types (for example
   `OPENAI_API_KEY`), while `custom` providers specify `api_key_env_var`.
2. **ModelRegistry**: the canonical model selected by users (for example, "DeepSeek V4
   Pro"). Holds a provider-independent identity (`slug` and `original_identifier`),
   per-model `parameters` overrides, a `capabilities` JSONB column (live/`models.dev`
   metadata plus user overrides under `overrides`), an optional default `template`, and an
   `active_route_id` pointing at the active route. Chats and profiles reference this table.
3. **ModelRoute**: a binding to one provider. Stores `provider_id`, the provider's
   `model_identifier`, `enabled`, and `upstream_available` (set to `false` on a successful
   live sync when a model disappears, and set back to `true` if it returns). A canonical
   model available from multiple providers has one `ModelRegistry` row and multiple routes
   (`UNIQUE(model_registry_id, provider_id)`). See [Route resolution](#route-resolution).
4. **CapabilityProfile** (`src/model/capabilities.py`): computed at runtime without a
   separate database table, layering `archetype < models.dev / stored live metadata < overrides`
   across 11 wire-contract archetypes.

## 2. The Stateless Adapter Pattern

Each provider wire format is implemented as a stateless adapter so transport logic is not
duplicated across providers. The abstract `ProviderAdapter`
([base.py](https://github.com/delfianto/the-bannered-mare/blob/main/backend/src/provider/adapters/base.py))
defines five methods that every adapter implements:

- `build_url`: builds the full API endpoint URL.
- `build_headers`: builds authentication headers (API keys, custom agents, org headers).
- `build_payload`: converts OpenAI-formatted system and user messages plus merged generation
  parameters into the provider's native JSON request body.
- `parse_response`: converts the native JSON response into a normalized `CompletionResponse`.
- `parse_stream_line`: parses one Server-Sent Events (SSE) line from a stream into a
  normalized `StreamChunk`.

### Supported Adapters

- **OpenAI**: standard format for OpenAI, xAI, OpenCode Zen, and other OpenAI-compatible
  servers (`OpenRouterAdapter` adds unified `reasoning` translation and Anthropic cache
  breakpoints; `OpenCodeGoAdapter` adds the required `x-opencode-session` header via
  `extra_headers(session_id)`).
- **Anthropic**: formats requests for Anthropic's messages API.
- **Google AI (Gemini)**: formats requests for Gemini's native API structure.
- **Ollama**: calls local Ollama `/api/chat` endpoints.
- **LM Studio**: calls LM Studio endpoints directly.

## 3. The Centralized Gateway (`ProviderGateway`)

Adapters translate message formats; `ProviderGateway`
([gateway.py](https://github.com/delfianto/the-bannered-mare/blob/main/backend/src/provider/gateway.py))
executes the requests. It manages the asynchronous HTTP client (`httpx.AsyncClient`),
applies timeouts, and translates connection failures into internal exceptions. Callers pass
requests to the gateway, which picks the adapter and runs the HTTP call:

<Figure tag="Figure 1" title="Caller → gateway → adapter / provider" id="fig-gateway">
<svg viewBox="0 0 760 300" role="img" aria-label="ProviderGateway coordinating adapter and provider API" style="font-family:var(--vp-font-family-base)">
  <defs>
    <marker id="tbm-ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-arrow)"/>
    </marker>
  </defs>
  <!-- Caller -->
  <rect x="24" y="110" width="160" height="70" rx="10" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/>
  <text x="104" y="140" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">Service /</text>
  <text x="104" y="158" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">chat job</text>
  <!-- Gateway -->
  <rect x="256" y="70" width="216" height="150" rx="12" fill="var(--tbm-dgm-backend-soft)" stroke="var(--tbm-dgm-backend)"/>
  <text x="364" y="98" text-anchor="middle" font-size="14" font-weight="800" fill="var(--tbm-dgm-ink)">ProviderGateway</text>
  <text x="364" y="120" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">stateful coordinator</text>
  <line x1="278" y1="132" x2="450" y2="132" stroke="var(--tbm-dgm-border)"/>
  <text x="364" y="150" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">manages httpx.AsyncClient</text>
  <text x="364" y="168" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">per-model timeouts</text>
  <text x="364" y="186" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">exception normalization</text>
  <text x="364" y="204" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">parameter resolution</text>
  <!-- Adapter -->
  <rect x="544" y="28" width="196" height="110" rx="10" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/>
  <text x="642" y="50" text-anchor="middle" font-size="12.5" font-weight="700" fill="var(--tbm-dgm-ink)">ProviderAdapter</text>
  <text x="642" y="67" text-anchor="middle" font-size="10.5" fill="var(--tbm-dgm-faint)">stateless · per-format</text>
  <text x="642" y="87" text-anchor="middle" font-size="10.5" fill="var(--tbm-dgm-ink-2)">build_url · build_headers</text>
  <text x="642" y="103" text-anchor="middle" font-size="10.5" fill="var(--tbm-dgm-ink-2)">build_payload</text>
  <text x="642" y="119" text-anchor="middle" font-size="10.5" fill="var(--tbm-dgm-ink-2)">parse_response · parse_stream_line</text>
  <!-- Provider API -->
  <rect x="544" y="196" width="196" height="72" rx="10" fill="var(--tbm-dgm-provider-soft)" stroke="var(--tbm-dgm-provider)"/>
  <text x="642" y="226" text-anchor="middle" font-size="12.5" font-weight="700" fill="var(--tbm-dgm-ink)">Provider API endpoint</text>
  <text x="642" y="245" text-anchor="middle" font-size="10.5" fill="var(--tbm-dgm-ink-2)">OpenAI · Anthropic · Gemini · Ollama · …</text>
  <!-- Arrows -->
  <g stroke="var(--tbm-dgm-arrow)" stroke-width="1.6" fill="none" marker-end="url(#tbm-ah)">
    <path d="M184 145 H254"/>
    <path d="M472 145 H508 V83 H542"/>
    <path d="M472 145 H508 V232 H542"/>
  </g>
  <text x="219" y="138" text-anchor="middle" font-size="10" fill="var(--tbm-dgm-ink-2)">hand off</text>
  <text x="526" y="78" text-anchor="middle" font-size="10" fill="var(--tbm-dgm-ink-2)">select</text>
  <text x="506" y="248" text-anchor="middle" font-size="10" fill="var(--tbm-dgm-ink-2)">HTTPS · SSE</text>
</svg>
<template #caption>

Callers send a request to the gateway, which looks up the adapter for the target format,
calls its formatting and parsing functions, and manages the HTTP connection to the
provider, including timeouts and error mapping.

</template>
</Figure>

### Parameter Resolution Pipeline

When a request is initiated, the gateway merges generation parameters in a fixed priority
order, each layer overriding the one before it:

1. **Resolved capability defaults**: archetype defaults layered with live or `models.dev`
   metadata and `capabilities["overrides"]`.
2. **ModelRegistry parameters**: per-model override values.
3. **Preset parameters**: user-configured overrides for the chat session.

### Route resolution

Chats and profiles reference a **ModelRegistry** row. When sending a message, the gateway
looks up `registry.active_route` and uses that route's provider (base URL, API key, and
adapter chosen from `provider.provider_type`) along with its `model_identifier`. Parameters
come from the resolved capabilities, registry overrides, and preset listed above.
OpenRouter, OpenCode Zen/Go, and other aggregators are handled the same way as any other
OpenAI-compatible provider.

A model can have at most one route per provider (`UNIQUE(model_registry_id, provider_id)`).
Because providers spell the same model name differently (for example,
`deepseek/deepseek-v4-pro` on OpenRouter versus `deepseek-v4-pro` on OpenCode Go), each
spelling is stored as its own route under one registry instead of relying on fuzzy string
matching. Changing `active_route_id` switches every chat referencing that model on its next
message.

Adding a new aggregator only requires configuration changes: add a `ProviderType` entry, a
`PROVIDER_CONFIGS` entry (default base URL and environment variable name), and a
discovery-client registration. No new adapter is needed if it uses the OpenAI wire format.

### Exception Normalization

The gateway catches HTTP status errors and maps them to internal exceptions:

- `401` → `ProviderAuthError`
- `429` → `ProviderRateLimitError`
- `400` → `ProviderInvalidRequestError`
- any other status → `ProviderException`

Timeouts are caught separately and raised as `ProviderTimeoutError`; any other unexpected
error is wrapped in `ProviderException`.

## 4. Model Discovery and Syncing

The Bannered Mare discovers available models from configured providers using:

- **ModelDiscoveryClient**
  ([discovery.py](https://github.com/delfianto/the-bannered-mare/blob/main/backend/src/provider/discovery.py)):
  a `Protocol` with per-provider implementations selected by provider type. Each queries
  the provider's native listing endpoint (Ollama's `/api/tags` and `/api/ps` for load state,
  LM Studio's `/api/v1/models`, OpenAI-compatible `/models`, Anthropic's `/models`, and
  Gemini's `/v1beta/models`) and normalizes results into `DiscoveredModel` items. Local
  clients (Ollama and LM Studio) also support `load_model` and `unload_model`; cloud
  clients raise `NotImplementedError`.
- **ModelListCache**
  ([model_cache.py](https://github.com/delfianto/the-bannered-mare/blob/main/backend/src/provider/model_cache.py)):
  a process-local, in-memory TTL cache keyed by provider ID that reduces repeated network
  calls while browsing models. It clears on restart.
- **Sync** (`ProviderService.sync_models`): despite the name, this does *not* write models
  to the database. It refreshes the provider's discovery list live, bypassing and
  repopulating `ModelListCache`.
- **Per-model persistence** (`ModelService.persist_discovered_model`): the only path that
  writes discovered models to the database. For a given identifier, it either returns the
  `ModelRegistry` linked to an existing `(provider, identifier)` `ModelRoute` (updating
  `upstream_available` and merging any discovered capabilities), attaches a new route to an
  existing `ModelRegistry` matching the provider-independent `slug`, or creates a new
  `ModelRegistry` with that first route and any discovered capability metadata. Existing
  user edits are preserved.
