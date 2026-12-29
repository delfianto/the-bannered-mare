---
title: Prompt Building
---

# Prompt Building

These resources control how a prompt is built and which sampling settings are used. A
**template** defines the prompt layout. **Fragments** are reusable text blocks attached to
templates. A **preset** is a named set of sampling parameters. A **profile** groups a
template, preset, persona, model, and optional cheaper **task model** (for auxiliary calls)
into a single selectable loadout. See [Prompt System](/architecture/backend/prompt-system)
for how these affect the final prompt and
[the data model](/architecture/backend/data-model#prompt-building) for their relationships.

All four collections use a trailing slash (`/api/profiles/`, `/api/presets/`, and so on) and
offset pagination.

## Profiles

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/profiles/` | List profiles (paginated). |
| `POST` | `/api/profiles/` | Create a profile. |
| `GET` | `/api/profiles/{id}` | Get one profile. |
| `PUT` | `/api/profiles/{id}` | Update a profile. |
| `DELETE` | `/api/profiles/{id}` | Delete a profile. |
| `POST` | `/api/profiles/{id}/default` | Mark this profile the default. |

A profile groups optional references to a prompt template, preset, persona, model, and task
model. Every reference can be `null`. `ProfileResponse`:

| Field | Type | Notes |
|-------|------|-------|
| `id` | string | 12-char nanoid. |
| `name` | string | **Required.** Unique. |
| `description` | string \| null | Optional description. |
| `is_default` | boolean | Default loadout for new chats. |
| `prompt_template_id`, `preset_id`, `persona_id`, `model_id` | string \| null | Referenced IDs (all nullable). |
| `task_model_id` | string \| null | Cheaper model for auxiliary calls (titles, suggestions). If `null`, the chat model is used. |
| `source` | string | Origin of the profile, such as `manual` or `sillytavern`. |
| `source_filename` | string \| null | Original filename if imported. |
| `created_at`, `updated_at` | string | ISO 8601 UTC. |

::: tip Task model: saving tokens on paid APIs
Titles and reply suggestions usually do not need your primary roleplay model. Set
`task_model_id` to a smaller or free model to route those auxiliary calls there. If it is
`null`, they fall back to the chat's main model. `PUT /api/profiles/{id}` uses partial
updates: send `task_model_id: null` to clear it, or omit the field to leave it unchanged.
:::

Applying a profile to a chat uses the [Conversations](/api/conversations#applying-a-profile)
endpoint (`POST /api/chats/{id}/profile`). It copies the profile's values onto the chat, so
you can edit or delete the profile later without affecting existing chats. `POST …/default`
moves the default flag so only one profile is marked default.

```bash
curl -X POST http://localhost:8000/api/profiles/ \
  -H "Content-Type: application/json" \
  -d '{ "name": "Grimdark RP", "prompt_template_id": "tPl…", "preset_id": "prS…", "model_id": "mdl…" }'
# → 201 ProfileResponse
```

## Presets

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/presets/` | List presets (paginated). |
| `POST` | `/api/presets/` | Create a preset. |
| `POST` | `/api/presets/import` | Import a SillyTavern chat-completion preset. |
| `GET` | `/api/presets/{id}` | Get one preset. |
| `PUT` | `/api/presets/{id}` | Update a preset. |
| `DELETE` | `/api/presets/{id}` | Delete a preset. |
| `POST` | `/api/presets/{id}/default` | Mark this preset the default. |

A preset is a named `parameters` object. `PresetResponse` includes `id`, `name`,
`description`, `parameters` (sampling overrides such as `temperature`, `top_p`, and
penalties), `is_default`, and timestamps. Create presets with `PresetCreate` (`name`
required), update any field with `PresetUpdate`, and set the default with `POST …/default`.

```bash
curl -X POST http://localhost:8000/api/presets/ \
  -H "Content-Type: application/json" \
  -d '{ "name": "Creative", "parameters": { "temperature": 1.1, "top_p": 0.95 } }'   # → 201 PresetResponse
```

### Importing a SillyTavern preset

`POST /api/presets/import` accepts a SillyTavern chat-completion preset as a `file`
(`multipart/form-data`). It converts the preset's prompt structure into a
**`PromptTemplate` and fragments**, and creates a **`Preset`** if sampler settings are
present. It returns an `STImportResult` listing the created records and any `warnings` for
parts that could not be mapped directly:

| Field | Type | Notes |
|-------|------|-------|
| `template_id`, `template_name` | string | The prompt template it created. |
| `fragment_ids` | string[] | Fragments created from the preset's prompts. |
| `preset_id`, `preset_name` | string \| null | The sampler preset, if any settings were present. |
| `profile_id`, `profile_name` | string \| null | A profile bundling them, if created. |
| `warnings` | string[] | Parts that could not be mapped directly. |

```bash
curl -X POST http://localhost:8000/api/presets/import -F "file=@my-st-preset.json"   # → 201 STImportResult
```

## Prompt templates

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/prompt-templates/` | List templates (paginated). |
| `POST` | `/api/prompt-templates/` | Create a template. |
| `GET` | `/api/prompt-templates/{id}` | Get one template. |
| `PUT` | `/api/prompt-templates/{id}` | Update a template. |
| `DELETE` | `/api/prompt-templates/{id}` | Delete a template (returns `200 OK`). |
| `POST` | `/api/prompt-templates/{id}/preview` | Render the template with sample data. |
| `POST` | `/api/prompt-templates/{id}/set-default` | Mark this template the default. |

A template controls the order of prompt components, which ones are enabled, and the
system-prompt text. `PromptTemplateResponse`:

| Field | Type | Notes |
|-------|------|-------|
| `id` | string | 12-char nanoid. |
| `name` | string | **Required.** Unique. |
| `description` | string \| null | Optional description. |
| `is_default` | boolean | Applied to new chats when set. |
| `system_template` | string | **Required.** Jinja2 template for the system prompt. |
| `component_order` | string[] | Ordered component names (system prompt, world lore, character context, scenario, persona, examples, RAG context, chat history, post-history instructions). |
| `components_enabled` | object | Map of component name to boolean. |
| `max_history_tokens` | integer \| null | Maximum number of history tokens to include. |
| `created_at`, `updated_at` | string | ISO 8601 UTC. |

### Previewing a template

`POST …/preview` renders the template with sample data so you can inspect the output without
a real chat. All fields on `TemplatePreviewRequest` (`character_name`,
`character_description`, `character_personality`, `character_scenario`, `persona_name`,
`persona_description`) have defaults, so an empty body renders with placeholder values. The
response contains `{ rendered, variables_used }`.

```bash
curl -X POST http://localhost:8000/api/prompt-templates/tPl123456789/preview \
  -H "Content-Type: application/json" \
  -d '{ "character_name": "Lydia", "persona_name": "Dovahkiin" }'       # → TemplatePreviewResponse
```

### Attaching fragments

Fragments are attached to a template through a nested join collection:

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/prompt-templates/{template_id}/fragments/` | List a template's attached fragments. |
| `POST` | `/api/prompt-templates/{template_id}/fragments/` | Attach a fragment to the template. |
| `DELETE` | `/api/prompt-templates/{template_id}/fragments/{fragment_id}` | Detach a fragment. |

`GET` returns a paginated `{ items, meta }` envelope of `TemplateFragmentResponse` objects.
Each item contains the link fields (`position`, `ordinal`) and the embedded `fragment`
object. Attach a fragment with `AttachFragmentRequest`: `fragment_id` (**required**),
`position` (default `after_system`; one of `after_system`, `pre_history`, `post_history`,
`at_depth`), and `ordinal` (default `0`).

```bash
curl -X POST http://localhost:8000/api/prompt-templates/tPl123456789/fragments/ \
  -H "Content-Type: application/json" \
  -d '{ "fragment_id": "frg987654321", "position": "post_history", "ordinal": 0 }'  # → 201 TemplateFragmentResponse
```

## Prompt fragments

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/prompt-fragments/` | List fragments (paginated, filterable, with usage info). |
| `POST` | `/api/prompt-fragments/` | Create a fragment. |
| `GET` | `/api/prompt-fragments/{id}` | Get one fragment. |
| `PUT` | `/api/prompt-fragments/{id}` | Update a fragment. |
| `DELETE` | `/api/prompt-fragments/{id}` | Delete a fragment. |

A fragment is a reusable, typed block of prompt text. `FragmentResponse`:

| Field | Type | Notes |
|-------|------|-------|
| `id` | string | 12-char nanoid. |
| `name` | string | **Required.** Unique. |
| `description` | string \| null | Optional description. |
| `fragment_type` | string | `system`, `nsfw`, `jailbreak`, `instruction` (default), or `context`. |
| `content` | string | **Required.** Jinja2 template text. |
| `is_global` | boolean | Available to every template when `true`. |
| `used_by` | object[] | `{ id, name }` summaries of templates that currently reference the fragment. |
| `created_at`, `updated_at` | string | ISO 8601 UTC. |

Listing is offset-paginated and filterable by `fragment_type`, `is_global`, and
`unused_only` (a boolean returning only fragments not attached to any template). The
`used_by` list lets the UI show which templates reference a fragment before deleting it.

```bash
curl -X POST http://localhost:8000/api/prompt-fragments/ \
  -H "Content-Type: application/json" \
  -d '{ "name": "Grimdark tone", "fragment_type": "instruction", "content": "Write in a bleak, unsparing register." }'
# → 201 FragmentResponse
```
