---
title: API Reference
---

# API Reference

The backend exposes one REST API. The frontend uses this API, and the repo-root
[`openapi.json`](https://github.com/delfianto/the-bannered-mare/blob/main/openapi.json)
describes it. This section documents **every endpoint**, grouped by the
[domain](/architecture/backend/data-model) it belongs to. This overview covers the shared
conventions (base URL, response format, pagination, filtering, and errors). The per-domain
pages only cover details specific to each area.

::: tip The spec is the source of truth
This reference is written for humans to read. For the complete, up-to-date, machine-readable
schema, a running backend serves interactive **Swagger UI** at
`http://localhost:8000/docs` and the raw spec at `http://localhost:8000/openapi.json`.
If this guide and the spec disagree, follow the spec.
:::

## Base URL and structure

Requests go directly to the backend with no version prefix or gateway. In local
development, the base URL is `http://localhost:8000`.

| Prefix | Holds |
|--------|-------|
| `/api/…` | Application endpoints: characters, chats, providers, prompts, RAG, and related resources. |
| `/health` | Liveness/readiness probe. |
| `/admin/…` | Read-only operational log queries. |
| `/`, `/demo` | The API root banner and a simple built-in HTML chat page for manual testing. |

## Authentication

There is no authentication. The Bannered Mare is meant to be **self-hosted and run locally**,
so every endpoint is open to anyone who can reach the port. LLM provider API keys are read
from server-side **environment variables** (see [LLM Providers](/providers/)); they are
never sent through this API or stored in the database. Do not expose this service directly
to an untrusted network. If you need remote access, put it behind an authenticating proxy or
an SSH tunnel.

## Content types

Requests and responses use **`application/json`** unless noted. Three types of endpoints
use other formats:

- **File uploads** use `multipart/form-data`: creating or updating a character or persona
  (the avatar is an uploaded file alongside the fields), and the character / preset
  **import** endpoints.
- **Binary downloads** return raw bytes: avatar images (`image/*`) and the character PNG
  export.
- **Streaming** responses use Server-Sent Events (`text/event-stream`), only when sending
  a message with `?stream=true` (see [Streaming](#streaming-completions)).

## Identifiers and timestamps

Every resource uses a **12-character nanoid** string as its ID (for example,
`"V1StGXR8Z5jd"`), rather than a sequential integer or UUID. IDs are URL-safe and appear
both in paths (`/api/characters/{character_id}`) and as `*_id` fields in bodies. All
timestamps (such as `created_at` and `updated_at`) are **ISO 8601 in UTC**, for example
`"2026-07-07T14:32:10.512Z"`.

## The response envelope

Single-resource endpoints return the object directly as the response body:

```json
{
  "id": "V1StGXR8Z5jd",
  "name": "Lydia",
  "created_at": "2026-07-07T14:32:10.512Z",
  "updated_at": "2026-07-07T14:32:10.512Z"
}
```

**Paginated** list endpoints wrap results in an object with an `items` array and a `meta`
object, so clients can paginate the same way across endpoints:

```json
{
  "items": [ { "id": "…", "name": "…" }, … ],
  "meta": { "limit": 10, "has_more": true, "total": 42, "page": 1 }
}
```

Small, bounded lists (such as a message's alternatives or RAG search hits) return a plain
JSON array without pagination. Each domain page notes which format each endpoint returns.

## Pagination

Paginated endpoints use the same `meta` object for two pagination styles. The fields present
in `meta` show which style is active.

**Offset (page-based):** the default for most catalog-style lists (characters, models,
personas, presets, profiles, templates, fragments). Pass a `page` (1-based) and a `limit`.
The `meta` object includes `total` and `page` so you can render numbered pages.

```bash
curl "http://localhost:8000/api/characters?page=2&limit=10"
```

**Cursor (infinite scroll):** used for **chats** and a chat's **messages**, where new rows
appear at the top and stable paging matters. Pass `limit` and, for the next page, the
`cursor` from the previous `meta`. Stop when `has_more` is `false`.

```bash
# first page
curl "http://localhost:8000/api/chats?limit=20"
# next page, using meta.cursor from the previous response
curl "http://localhost:8000/api/chats?limit=20&cursor=eyJpZCI6…"
```

## Filtering

List endpoints accept filters as query parameters using a **`field__operator`** convention.
The operator suffix maps to a SQL comparison:

| Suffix | Meaning | Example |
|--------|---------|---------|
| *(none)* / `__eq` | equals | `?provider_id=V1StGXR8Z5jd` |
| `__ilike` | case-insensitive substring | `?name__ilike=lydia` |
| `__ge` / `__le` | ≥ / ≤ (useful for dates) | `?created_at__ge=2026-01-01` |
| `__in` | in a set | `?gender__in=female,non-binary` |

The available filters differ per endpoint and are listed on each domain page.

## Status codes

The API uses standard HTTP semantics:

| Code | When |
|------|------|
| `200 OK` | Successful read or update. |
| `201 Created` | A resource was created (most `POST`s). |
| `204 No Content` | A successful `DELETE`, with an empty body. |
| `404 Not Found` | The requested resource does not exist. |
| `409 Conflict` | A uniqueness or state conflict, such as a duplicate name/slug or a delete blocked by a dependent resource. |
| `422 Unprocessable Entity` | Request validation failed (bad/missing fields, wrong types). |

## Errors

A plain error returns a `detail` string:

```json
{ "detail": "Character not found" }
```

Validation errors (`422`) come from FastAPI/Pydantic and list each failure with a `loc`
path into the request, a readable `msg`, and a machine-readable `type`:

```json
{
  "detail": [
    { "loc": ["body", "name"], "msg": "Field required", "type": "missing" }
  ]
}
```

## Streaming completions

Sending a message is the one endpoint with two response modes. `POST
/api/chats/{chat_id}/messages` returns a normal JSON `MessageResponse` by default. Add
**`?stream=true`** to receive a Server-Sent Event stream instead, with typed events emitted
as the model generates tokens. See [Backend Connection](/architecture/frontend/backend-connection)
for the frontend stream parser and [LLM Integration](/architecture/backend/llm-integration)
for the backend completion loop.

## The domains

The API has about 110 operations across seven domains, matching the
[data model](/architecture/backend/data-model):

| Domain | Covers |
|--------|--------|
| [Characters & Personas](/api/characters-personas) | Character cards (CRUD, import/export, avatars) and user personas. |
| [Conversations](/api/conversations) | Chats, messages, streaming, swipes, and bookmarks. |
| [World & Lore](/api/world-and-lore) | Lorebooks and their keyword-triggered entries. |
| [Knowledge & RAG](/api/knowledge-and-rag) | The data bank and semantic search. |
| [Providers & Models](/api/providers-and-models) | Provider connections, canonical models, routes, capability profiles, and live model discovery. |
| [Prompt Building](/api/prompt-building) | Profiles (loadouts), presets, templates, and fragments. |
| [System & Admin](/api/system) | Health, operational log queries, and built-in endpoints. |
