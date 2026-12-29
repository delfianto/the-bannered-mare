# Extension & Plugin Systems — SillyTavern v1.17.0 vs The Bannered Mare

This page assumes the [Extensions Analysis](/sillytavern/analysis/extensions) for how SillyTavern's
plugin runtimes, event system, and built-in extensions work internally, and focuses on where The
Bannered Mare diverges and why.

## Table of Contents

1. [Fundamental Architectural Difference](#_1-fundamental-architectural-difference)
2. [SillyTavern's Extension Ecosystem](#_2-sillytaverns-extension-ecosystem)
3. [The Bannered Mare's Extensibility Model](#_3-the-bannered-mares-extensibility-model)
4. [Feature-by-Feature Comparison](#_4-feature-by-feature-comparison)
5. [How ST Extension Capabilities Map to The Bannered Mare](#_5-how-st-extension-capabilities-map-to-the-bannered-mare)
6. [Provider Extensibility](#_6-provider-extensibility)
7. [Prompt Pipeline Extensibility](#_7-prompt-pipeline-extensibility)
8. [Message Processing Extensibility](#_8-message-processing-extensibility)
9. [Event Systems](#_9-event-systems)
10. [Third-Party Integration Surface](#_10-third-party-integration-surface)
11. [Trade-off Analysis](#_11-trade-off-analysis)


The two systems differ on where customization logic runs.

<Figure tag="Figure 1" title="Customization in the app vs in the client" id="fig-cmp-extensions">
<svg viewBox="0 0 760 262" role="img" aria-label="SillyTavern plugins vs The Bannered Mare API extensibility" style="font-family:var(--vp-font-family-base)">
  <rect x="24" y="16" width="344" height="230" rx="12" fill="var(--tbm-dgm-surface-2)" stroke="var(--tbm-dgm-border)"/>
  <rect x="392" y="16" width="344" height="230" rx="12" fill="var(--tbm-dgm-surface-2)" stroke="var(--tbm-dgm-border)"/>
  <rect x="24" y="16" width="344" height="44" rx="12" fill="var(--tbm-dgm-provider-soft)"/><rect x="24" y="36" width="344" height="24" fill="var(--tbm-dgm-provider-soft)"/>
  <rect x="392" y="16" width="344" height="44" rx="12" fill="var(--tbm-dgm-backend-soft)"/><rect x="392" y="36" width="344" height="24" fill="var(--tbm-dgm-backend-soft)"/>
  <text x="196" y="44" text-anchor="middle" font-size="13" font-weight="800" fill="var(--tbm-dgm-ink)">SillyTavern v1.17.0</text>
  <text x="564" y="44" text-anchor="middle" font-size="13" font-weight="800" fill="var(--tbm-dgm-ink)">The Bannered Mare</text>
  <g font-size="10.5" fill="var(--tbm-dgm-ink)">
    <text x="40" y="90">Runs: inside the application</text>
    <text x="40" y="122">Mechanism: 2 plugin runtimes (server + frontend)</text>
    <text x="40" y="154">Hooks: 103 event types, interceptors</text>
    <text x="40" y="186">Distribution: git install / update / branch</text>
    <text x="40" y="222" fill="var(--tbm-dgm-ink-2)">14 built-in + unlimited third-party</text>
    <text x="408" y="90">Runs: in the client</text>
    <text x="408" y="122">Mechanism: compose CRUD API primitives</text>
    <text x="408" y="154">Hooks: none (no plugin runtime)</text>
    <text x="408" y="186">Distribution: n/a; the API is the surface</text>
    <text x="408" y="222" fill="var(--tbm-dgm-ink-2)">0 plugins by design</text>
  </g>
</svg>
<template #caption>

SillyTavern runs extension code inside the application using hooks, events, and interceptors.
The Bannered Mare exposes its resources as CRUD endpoints and lets a client or automation script
compose them outside the server.

</template>
</Figure>

## 1. Fundamental Architectural Difference

This is the most structurally different area between the two systems. SillyTavern is a self-contained application with a full plugin runtime. The Bannered Mare is a headless API server with no plugin system at all.

| Aspect | SillyTavern v1.17.0 | The Bannered Mare |
|---|---|---|
| **Application type** | Monolithic app (Node.js server + browser client) | Headless REST/SSE API (FastAPI) |
| **Extension mechanism** | Two plugin runtimes (server + frontend) | None. Extensibility through the API surface. |
| **Plugin count** | 14 built-in + unlimited third-party | 0 |
| **Extension loader code** | ~2,627 lines (1,877 frontend + 293 server + 457 backend endpoints) | N/A |
| **Event system** | 103 named event types, custom EventEmitter | N/A |
| **Extension settings** | Dedicated persistence layer per extension | N/A |
| **Extension distribution** | Git-based install/update/branch management | N/A |

The difference comes down to where customization logic runs:

- **SillyTavern:** Customization runs inside the application. Extensions modify behavior at runtime through hooks, interceptors, and event handlers.
- **The Bannered Mare:** Customization runs in the client. The API exposes each resource (characters, presets, templates, lore, providers, models) as CRUD endpoints, and a frontend or automation script combines them as needed.


## 2. SillyTavern's Extension Ecosystem

SillyTavern runs two independent plugin runtimes: server plugins (`./plugins/`, scoped Express routers) and frontend extensions (`public/scripts/extensions/`, manifest-driven ES modules with full app access via `getContext()`). It includes 14 built-in extensions plus git-installed third-party extensions, with no sandboxing ([Analysis §1 ›](/sillytavern/analysis/extensions#_1-extension-architecture-overview), [§2 ›](/sillytavern/analysis/extensions#_2-server-plugins), [§3 ›](/sillytavern/analysis/extensions#_3-frontend-extensions), [§4 ›](/sillytavern/analysis/extensions#_4-built-in-extensions-catalog)).


## 3. The Bannered Mare's Extensibility Model

The Bannered Mare has no plugin loader, extension directory, event bus, or hook system by design.

### 3.1 API-First Extensibility

The system mounts roughly 18 routers, most providing full CRUD:

| Router | Prefix | Capabilities |
|---|---|---|
| Providers | `/api/providers` | Register/configure AI providers (API keys, base URLs, provider types); local model discovery/load/unload |
| Model Families | `/api/model-families` | Define model families with parameter schemas and defaults |
| Models | `/api/models` | Register models with parameter overrides, OpenRouter routing |
| Characters | `/api/characters` | Character CRUD, TavernCard V1/V2 import/export (PNG + JSON) |
| Chat Sessions | `/api/chats` | Chat lifecycle, model/preset/persona assignment |
| Chat Messages | `/api/chats/{id}/messages` | Send, stream (SSE), edit, regenerate, manage alternatives |
| Personas | `/api/personas` | User persona CRUD |
| Presets | `/api/presets` | Parameter preset CRUD; ST preset import (`POST /api/presets/import`) |
| Profiles | `/api/profiles` | Bundle a template + preset into one selectable unit (used by ST import) |
| Prompt Templates | `/api/prompt-templates` | Jinja2 templates with preview rendering and default selection |
| Prompt Fragments | `/api/prompt-fragments` | Reusable instruction blocks + template-fragment attachment |
| Lorebooks | `/api/lorebooks` | Lorebook and lore entry CRUD with keyword activation config |
| Data Bank / RAG | `/api/data-bank`, `/api/rag` | Knowledge entries + semantic search/status |
| Bookmarks | `/api/bookmarks` | List bookmarked chat sessions |
| Health | `/health` | Readiness checks |
| Admin Logs | `/admin/logs` | HTTP, LLM audit, and error log querying with aggregation |

Any workflow that ST builds as an extension has to be built in a Bannered Mare client by calling these endpoints in sequence.

### 3.2 Composable Primitives

Several of ST's built-in extensions map directly to standard Bannered Mare API resources:

- **Connection Manager** (ST extension) maps to the Providers, Models, and Presets APIs. A client can switch a chat's model, preset, or persona with a single PUT to `/api/chats/{id}`.
- **Summarize / Memory** (ST extension) has no built-in equivalent, but a client can implement summarization by reading chat history via the messages API, calling an LLM through any provider, and storing the result (e.g., as a lore entry or system prompt update).
- **Regex** (ST extension) has no server-side equivalent. Regex-based message transformation would be a client responsibility.

### 3.3 Where Extensibility Points Do Exist

While The Bannered Mare has no plugin system, it does have internal extensibility patterns:

**Provider Adapter Registry** (`src/provider/adapters/__init__.py`):
A typed registry mapping `ProviderType` enums to adapter classes. Adding a new provider requires adding an adapter class implementing `ProviderAdapter` (5 abstract methods) and registering it in `_REGISTRY`. This is compile-time extensibility, not runtime.

**Jinja2 Template Engine** (`src/core/utils/template.py`):
Prompt templates are user-editable Jinja2 strings stored in the database. Users control prompt structure (system messages, variable injection, conditional blocks) through template authoring, not code.

**Lore Activation Engine** (`src/lore/activation_engine.py`):
A stateless keyword/regex matching engine that activates lore entries based on recent message content. Supports primary keys, secondary keys with AND/NOT logic, regex patterns, case sensitivity, whole-word matching, priority ordering, and token budgets. Matching behavior changes when you edit lore entries rather than server code.

**Preset Parameter System** (`src/provider/gateway.py`):
Three-layer parameter merging: ModelFamily defaults, Model overrides, Preset overrides. Users control generation parameters through API-managed presets without touching server code.

**FastAPI Middleware** (`src/main.py`):
CORS and request logging middleware are registered at startup. Adding new middleware requires a code change.


## 4. Feature-by-Feature Comparison

| Capability | SillyTavern | The Bannered Mare |
|---|---|---|
| **Plugin runtime** | Two (server + frontend) | None |
| **Plugin lifecycle hooks** | 8 (2 server + 6 frontend) | N/A |
| **Event bus** | 103 event types, custom EventEmitter | N/A |
| **Generate interceptors** | Yes (pre-generation hooks) | N/A |
| **Extension settings storage** | Per-extension namespaced persistence | N/A |
| **Third-party distribution** | Git clone/update/branch management | N/A |
| **Regex message processing** | Built-in extension (3 scopes, 6 targets) | Client responsibility |
| **Auto-summarization** | Built-in extension (3 backends) | Client responsibility |
| **Connection profiles** | Built-in extension (14 fields per profile) | API-composed (Provider + Model + Preset) |
| **Image generation** | Built-in extension (SD/DALL-E/ComfyUI) | Out of scope |
| **TTS** | Built-in extension (22+ providers) | Out of scope |
| **RAG/Vector storage** | Built-in extension | Out of scope |
| **Translation** | Built-in extension | Client responsibility |
| **Slash commands** | Extensible command parser | N/A (API endpoints serve this role) |
| **Macro system** | `{{variable}}` substitution in prompts | Jinja2 template variables (`{{char}}`, `{{user}}`, etc.) |
| **Prompt injection** | `setExtensionPrompt()` API per extension | Lore entries with insertion positions + template editing |
| **Provider addition** | Server-side adapter code | Adapter class + registry entry (code change) |
| **Custom parameters** | Per-preset extension fields | Preset parameters (JSON) + model family parameter schemas |


## 5. How ST Extension Capabilities Map to The Bannered Mare

### 5.1 Capabilities That Map to API Primitives

These ST extension features have direct The Bannered Mare API equivalents:

**Connection Manager** --> Provider/Model/Preset/Chat APIs

ST's Connection Manager extension saves and restores "profiles" of 14 settings (API, model, preset, proxy, tokenizer, etc.) via slash command execution. In The Bannered Mare, this same workflow is:

```
PUT /api/chats/{id}  { "model_id": "...", "preset_id": "...", "persona_id": "..." }
```

One API call replaces the entire profile-switching mechanism. The client decides when and how to compose these switches.

**Memory/Summarize** --> Client-side orchestration

ST's Memory extension monitors message count/word count thresholds, calls an LLM to generate a summary, and injects it into the prompt via `setExtensionPrompt()`. A The Bannered Mare client can replicate this:

1. `GET /api/chats/{id}/messages` to read history
2. Call any LLM (through The Bannered Mare or directly) with a summarization prompt
3. Store the summary as a lore entry (`POST /api/lorebooks/{id}/entries`) with `constant: true` and appropriate insertion position

The trigger logic (message count thresholds, word count gates) stays in the client.

**Quick Replies** --> Client UI

ST's Quick Replies are macro buttons that run slash commands on events. With a headless API, that belongs in the frontend: the client renders buttons and maps them to API calls.

### 5.2 Capabilities That Require Client-Side Implementation

These ST extension features have no server-side equivalent and must be implemented by the client:

| ST Extension | Client Implementation Needed |
|---|---|
| Regex scripts | Client applies regex transforms before display or before sending user input |
| Translation | Client calls a translation API and substitutes message content |
| Token Counter | Client uses tokenization estimates from message responses or a local tokenizer |
| Character Expressions | Client-side sprite rendering based on message sentiment |

### 5.3 Capabilities Outside The Bannered Mare's Scope

These ST extensions cover domains that a headless chat API does not address:

- **Image Generation** (Stable Diffusion, DALL-E, ComfyUI)
- **TTS** (22+ voice synthesis providers)
- **Image Captioning** (multimodal description)
- **Gallery** (character image management beyond avatars)
- **Assets** (character asset library)
- **Data Bank** (file attachments, web scraping)
- **Vector Storage** (RAG embeddings)

These domains fall outside the scope of a headless text-chat API. Multimedia, voice synthesis, and vector search belong in a client or sidecar service that integrates with the API.


## 6. Provider Extensibility

SillyTavern supports 40+ providers through a mix of server-side endpoint modules and client-side format conversion; adding one means editing multiple files across server and client, with the provider list hardcoded in `src/constants.js` ([Analysis §8 ›](/sillytavern/analysis/extensions#_8-deep-dive-connection-manager)).

**The Bannered Mare** treats providers as database-managed entities with a typed adapter system:

```
_REGISTRY: dict[ProviderType, type[ProviderAdapter]] = {
    ProviderType.OPENAI: OpenAIAdapter,
    ProviderType.ANTHROPIC: AnthropicAdapter,
    ProviderType.GOOGLE: GeminiAdapter,
    ProviderType.XAI: OpenAIAdapter,        # Reuses OpenAI-compatible adapter
    ProviderType.OPENROUTER: OpenAIAdapter,  # Reuses OpenAI-compatible adapter
    ProviderType.OLLAMA: OllamaAdapter,
    ProviderType.LMSTUDIO: LMStudioAdapter,
    ProviderType.CUSTOM: OpenAIAdapter,      # Fallback for OpenAI-compatible APIs
}
```

The adapter abstraction (`ProviderAdapter`) defines 5 abstract methods: `build_url`, `build_headers`, `build_payload`, `parse_response`, `parse_stream_line` (plus a default `get_timeout`). Adding a new provider means writing one Python class and adding one registry entry.

The `ProviderType.CUSTOM` entry with `OpenAIAdapter` as the fallback lets you configure any OpenAI-compatible API (text-generation-webui, vLLM, etc.) through the API without code changes by registering a provider with the custom type and its base URL. Ollama and LM Studio also have dedicated provider types and adapters to handle local model discovery and load/unload.

**Trade-off:** ST supports more providers out of the box. The Bannered Mare's adapter pattern is more uniform but requires a code change for genuinely new API formats.


## 7. Prompt Pipeline Extensibility

SillyTavern lets extensions inject content into the prompt via `setExtensionPrompt(...)`, abort or modify generation through `generate_interceptor` hooks, and apply regex find/replace at 6 pipeline stages in extension order ([Analysis §6 ›](/sillytavern/analysis/extensions#_6-deep-dive-regex-scripts)).

**The Bannered Mare** assembles the prompt in `PromptBuilder` using four inputs:
1. **System template:** Jinja2 template from the active prompt template
2. **Lore entries:** Activated by the keyword engine and inserted at configured positions (`before_character`, `after_character`, `at_depth`, `before_examples`)
3. **Chat history:** Messages from the database
4. **Preset parameters:** Merged from family defaults, model overrides, and preset overrides

There are no runtime interceptors or hooks. The pipeline is deterministic: given the same inputs (template, lore, messages, preset), the same prompt is always produced.

A client that needs regex-style transformations or pre-generation interception must implement that logic before calling the send/stream endpoints.

**Trade-off:** ST's pipeline is more flexible at runtime because extensions can change prompts in ways core code did not anticipate. The Bannered Mare's pipeline is more predictable: the prompt is a pure function of its configured inputs, which makes it easier to debug and reproduce.


## 8. Message Processing Extensibility

SillyTavern passes messages through multiple transform stages: regex scripts (6 placement targets), event handlers, generate interceptors, and macro substitution, ordered by loading order and event priority ([Analysis §6 ›](/sillytavern/analysis/extensions#_6-deep-dive-regex-scripts)).

**The Bannered Mare** stores and retrieves messages without transformation. The API returns message content exactly as received from the LLM (after optional `<think>` tag parsing for reasoning content). The template engine applies Jinja2 variable substitution at prompt assembly time, but message content itself is not modified.

If a client needs to display transformed messages (e.g., with regex replacements, markdown rendering, or custom formatting), it applies those transforms after fetching from the API.

**Trade-off:** ST handles more transformations on the server, including automatic regex replacement and expression detection without client code. The Bannered Mare keeps stored messages unmodified so that what sits in the database matches what the LLM returned, making conversations easier to audit and replay.


## 9. Event Systems

SillyTavern runs a custom `EventEmitter` with 103 named event types (lifecycle, messages, generation, chats, characters, settings, and more) that extensions subscribe to and order via `makeLast()`; built-in extensions register 42 handlers across 25 event types ([Analysis §10 ›](/sillytavern/analysis/extensions#_10-event-system-integration)).

**The Bannered Mare** has no event system. The application is request-response with SSE streaming for chat completions. Server-Sent Events during streaming emit 6 typed event types: `start`, `text`, `reasoning`, `usage`, `done`, `error`. These are stream protocol events, not an application event bus.

There is no mechanism for one part of the server to react to events from another part. Each request is handled by a single router -> service -> repository call chain.

**Trade-off:** ST's event system enables reactive, loosely-coupled extension behavior (e.g., the Memory extension reacting to `CHARACTER_MESSAGE_RENDERED` to trigger summarization). The Bannered Mare's lack of an event system means less implicit behavior and no ordering-dependent side effects, but also means features like auto-summarization cannot be triggered server-side.


## 10. Third-Party Integration Surface

SillyTavern lets third-party developers write frontend extensions and server plugins with full internal access, distribute them via git with manifest metadata, declare inter-extension dependencies, and hook install/update/delete lifecycles ([Analysis §11 ›](/sillytavern/analysis/extensions#_11-third-party-extension-ecosystem)).

**The Bannered Mare** third-party developers can:
- Build any frontend against the REST/SSE API (OpenAPI spec available)
- Build automation scripts that compose API calls for custom workflows
- Build sidecar services that consume The Bannered Mare's API for features like TTS, image gen, or RAG
- Register custom OpenAI-compatible providers through the API without code changes

The integration boundary is HTTP. There is no way to inject code into the server at runtime.

**Trade-off:** ST allows deeper integration because extensions can modify internal behavior that an HTTP API cannot expose. The Bannered Mare keeps a cleaner boundary: server behavior depends only on its own code and database state, with no third-party code running in-process. That makes the server easier to predict and secure, while pushing custom behavior to the client.


## 11. Trade-off Analysis

### What SillyTavern Gains from Extensions

1. **Feature density without core bloat:** TTS, image generation, translation, and vector storage are extensions instead of core code, keeping the core smaller.
2. **Community contribution model:** Third-party developers can add features without forking or submitting changes to core.
3. **Runtime customization:** Users can enable, disable, or install features without restarting or redeploying.
4. **Integrated UX:** Extensions render UI directly inside the application without requiring external tools.

### What SillyTavern Pays for Extensions

1. **Complexity:** 2,600+ lines just for extension loading and management. The 103-event system creates implicit coupling between independently developed extensions.
2. **Ordering dependencies:** `loading_order`, `makeLast()`, and multiple extension injection points create a priority system that can produce surprising results when extensions interact.
3. **Security surface:** Extensions run with full access to browser context and application state, with no sandboxing, capability model, or code review gate.
4. **Debugging difficulty:** When something goes wrong in the prompt or message pipeline, the cause could be any of N active extensions processed in priority order with regex transforms at 6 stages.

### What The Bannered Mare Gains from No Extensions

1. **Predictability:** Given a set of inputs (template, lore, messages, preset, model), the system always produces the same prompt with no hidden side effects from extensions.
2. **Security:** No third-party code runs inside the server. The attack surface is the API boundary, which is validated by Pydantic schemas.
3. **Debuggability:** Every prompt is a deterministic function of database state. If a prompt is wrong, the cause is in the template, lore entries, or message history, all of which are inspectable via the API.
4. **Client freedom:** Any frontend technology (web, mobile, CLI, automation) can build on the API. The server does not assume a browser environment.

### What The Bannered Mare Pays for No Extensions

1. **Client burden:** Features that ST handles with built-in extensions (regex, summarization, translation, connection profiles) must be implemented by every client independently.
2. **No shared ecosystem:** There is no mechanism for community-contributed server-side features. Contributions must be PRs to the core codebase.
3. **No runtime customization:** Changing server behavior requires code changes and redeployment. Users cannot install, enable, or disable features through a UI.
4. **Feature parity gap:** ST's 14 built-in extensions represent years of community-driven feature development. A headless API starts from zero on those capabilities.

### The Core Trade-off

SillyTavern optimizes for **feature completeness in a single application**. Features such as chat, TTS, image generation, regex processing, summarization, and vector search are available as extensions in one running instance.

The Bannered Mare optimizes for **a clean API contract with client autonomy**. The server handles persistence, LLM routing, prompt assembly, and streaming, and leaves other features to clients over HTTP.

The right choice depends on whether you want a self-contained local app (ST's model) or a backend service supporting multiple frontends (The Bannered Mare's model).


## Summary Statistics

| Metric | SillyTavern | The Bannered Mare |
|---|---|---|
| Extension loader code | ~2,627 lines | 0 lines |
| Plugin runtimes | 2 (server + frontend) | 0 |
| Built-in extensions | 14 | 0 |
| Event types | 103 | 6 (SSE stream events only) |
| Extension lifecycle hooks | 8 | 0 |
| Third-party extension management endpoints | 8 | 0 |
| API resource routers | N/A (endpoints are endpoint-grouped) | ~18 |
| Provider adapter pattern | Per-provider endpoint modules | Abstract base class + typed registry |
| Prompt injection points (extension-controlled) | Unlimited (via `setExtensionPrompt`) | 4 (lore insertion positions) |
| Message transform stages | 6+ (regex placements + events) | 0 (messages stored as-received) |
| Extensibility model | Runtime plugin loading | Compile-time code changes + API composition |
