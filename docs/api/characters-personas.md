---
title: Characters & Personas
---

# Characters & Personas

Two resources define who is in a scene: a **character** is the NPC the model roleplays, and
a **persona** represents the user. Both include an avatar (uploaded as a file and returned
as an image), so their create and update endpoints use `multipart/form-data` instead of JSON.
Characters also support TavernCard V1/V2 **import and export**, the format used by
SillyTavern and compatible tools. See the
[data model](/architecture/backend/data-model#characters-personas) for how they relate to
chats and lorebooks.

## Characters

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/characters` | List characters (paginated, filterable). |
| `POST` | `/api/characters` | Create a character, with optional avatar upload. |
| `POST` | `/api/characters/import` | Import from a TavernCard V1/V2 PNG or JSON file. |
| `GET` | `/api/characters/{id}` | Get one character. |
| `PUT` | `/api/characters/{id}` | Update a character (avatar optional). |
| `DELETE` | `/api/characters/{id}` | Delete a character (cascades to its chats & lorebooks). |
| `GET` | `/api/characters/{id}/avatar` | Serve the avatar image. |
| `GET` | `/api/characters/{id}/avatar_large` | Serve the large (≤512px) full portrait. |
| `GET` | `/api/characters/{id}/avatar_thumbnail` | Serve the generated thumbnail. |
| `GET` | `/api/characters/{id}/export/json` | Export as TavernCard V2 JSON. |
| `GET` | `/api/characters/{id}/export/png` | Export as a PNG with the card embedded in `tEXt`. |

### The character resource

`CharacterResponse` is returned by get, list (inside `items`), create, and update:

| Field | Type | Notes |
|-------|------|-------|
| `id` | string | 12-char nanoid. |
| `name` | string | **Required.** Display name. |
| `description` | string \| null | Short tagline. |
| `personality` | string \| null | Traits and behavior. |
| `first_message` | string \| null | Opening greeting for a new chat. |
| `alternate_greetings` | string[] \| null | Additional opening messages. |
| `example_dialogues` | string[] \| null | Example exchanges that guide the style. |
| `scenario` | string \| null | The situational framing. |
| `post_history_instructions` | string \| null | Instructions inserted *after* chat history (jailbreak slot). |
| `system_prompt` | string \| null | Per-character system-prompt override (V2 spec). |
| `tags` | string[] \| null | For categorizing and filtering. |
| `gender` | enum \| null | `male` · `female` · `non-binary` · `others`. |
| `custom_gender` | string \| null | Free text when `gender` is `others`. |
| `species`, `age`, `creator` | string \| null | Card metadata. |
| `creator_notes` | string \| null | Notes for humans. Not sent to the LLM. |
| `character_version` | string \| null | Version string from the card spec. |
| `version` | integer | Internal card version (default `1`). |
| `avatar`, `avatar_large`, `avatar_thumbnail` | string \| null | Server paths; fetch the images through the avatar endpoints. |
| `created_at`, `updated_at` | string | ISO 8601 UTC. |

**Listing** is offset-paginated (`page`, `limit`) and filterable by `name__ilike`,
`gender`, `tags__ilike`, and `created_at__ge`:

```bash
curl "http://localhost:8000/api/characters?page=1&limit=10&name__ilike=lydia"
```

**Creating** uses form fields instead of JSON. The avatar is an uploaded file, and list
fields use the card's string encoding. Only `name` is required:

```bash
curl -X POST http://localhost:8000/api/characters \
  -F "name=Lydia" \
  -F "description=Housecarl of Whiterun, sworn to carry your burdens." \
  -F "personality=Loyal, stoic, dry-humored." \
  -F "first_message=I am sworn to carry your burdens." \
  -F "avatar=@lydia.png"
# → 201 Created, CharacterResponse
```

### Import & export

`POST /api/characters/import` accepts a single `file` (`multipart/form-data`). It can be
either a TavernCard **PNG** (JSON stored in a `tEXt` chunk) or a raw **JSON** card in V1 or
V2 format. The endpoint creates a character from the file and returns the new
`CharacterResponse`. The export endpoints do the reverse: `/export/json` returns a
TavernCard V2 JSON document, and `/export/png` returns the avatar PNG with that same JSON
embedded so the card can be imported into other TavernCard-compatible tools.

```bash
curl -X POST http://localhost:8000/api/characters/import -F "file=@aela.png"    # → 201
curl -OJ "http://localhost:8000/api/characters/V1StGXR8Z5jd/export/png"          # download
```

## Personas

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/personas/` | List personas (paginated, filterable). |
| `POST` | `/api/personas/` | Create a persona, with optional avatar upload. |
| `GET` | `/api/personas/{id}` | Get one persona. |
| `PUT` | `/api/personas/{id}` | Update a persona. |
| `DELETE` | `/api/personas/{id}` | Delete a persona. |
| `GET` | `/api/personas/{id}/avatar` | Serve the avatar image. |
| `GET` | `/api/personas/{id}/avatar_large` | Serve the large (≤512px) full portrait. |
| `GET` | `/api/personas/{id}/avatar_thumbnail` | Serve the thumbnail. |
| `POST` | `/api/personas/{id}/set-default` | Mark this persona the default for new chats. |

### The persona resource

`PersonaResponse`:

| Field | Type | Notes |
|-------|------|-------|
| `id` | string | 12-char nanoid. |
| `name` | string | **Required.** Unique. |
| `description` | string \| null | The user's role and background for RP context. |
| `is_default` | boolean | Whether new chats adopt this persona automatically. |
| `avatar`, `avatar_large`, `avatar_thumbnail` | string \| null | Server paths; fetch through the avatar endpoints. |
| `created_at`, `updated_at` | string | ISO 8601 UTC. |

Listing is offset-paginated and filterable by `name__ilike` and `is_default`. Create and
update use `multipart/form-data` with `name`, `description`, `is_default`, and an optional
`avatar` file. Default selection has its own endpoint so only one persona is marked
default at a time:

```bash
curl -X POST http://localhost:8000/api/personas/ \
  -F "name=Dovahkiin" -F "description=The Dragonborn." -F "is_default=true"

curl -X POST http://localhost:8000/api/personas/V1StGXR8Z5jd/set-default   # → PersonaResponse
```

> **Trailing slash:** The persona collection is `/api/personas/` (with a trailing slash),
> while characters use `/api/characters` (without). The frontend's generated client
> handles this automatically. Manual callers should match the schema exactly.
