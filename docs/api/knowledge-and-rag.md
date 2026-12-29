---
title: Knowledge & RAG
---

# Knowledge & RAG

The **data bank** stores user-managed knowledge (notes, facts, and background) that can be
retrieved into a prompt by semantic similarity rather than keyword matching. Saving an entry
indexes it in the vector store, and **RAG search** queries that index. Retrieval searches
both data-bank entries and past chat messages from the same
[VectorChord](/architecture/backend/persistence) index. For keyword-triggered entries, see
[World & Lore](/api/world-and-lore); for the retrieval design, see the
[RAG analysis](/sillytavern/analysis/rag).

## Data bank

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/data-bank/` | List entries (filterable, paginated). |
| `POST` | `/api/data-bank/` | Create an entry (indexed for RAG when enabled). |
| `GET` | `/api/data-bank/{id}` | Get one entry. |
| `PUT` | `/api/data-bank/{id}` | Update an entry (re-indexed when enabled). |
| `DELETE` | `/api/data-bank/{id}` | Delete an entry and purge its embeddings. |

### The data-bank resource

`DataBankResponse`:

| Field | Type | Notes |
|-------|------|-------|
| `id` | string | 12-char nanoid. |
| `name` | string | **Required.** Display name. |
| `content` | string | **Required.** The knowledge text (chunked and embedded). |
| `scope` | string | `global` (default), `character`, or `chat`. |
| `character_id` | string \| null | Set for `character`-scoped entries. |
| `chat_id` | string \| null | Set for `chat`-scoped entries. |
| `created_at`, `updated_at` | string | ISO 8601 UTC. |

`scope` controls what an entry is attached to. `global` entries are always in scope.
`character` and `chat` entries require the matching `*_id` and are deleted when that
character or chat is deleted. Listing is **paginated** (a `{ items, meta }` envelope) and
supports filtering by `scope`, `character_id`, and `chat_id`.

When RAG is enabled, creating or updating an entry indexes (or re-indexes) it in the vector
store. Deleting an entry also removes its embeddings so stale chunks are not returned.

```bash
curl -X POST http://localhost:8000/api/data-bank/ \
  -H "Content-Type: application/json" \
  -d '{
        "name": "Whiterun politics",
        "content": "Jarl Balgruuf the Greater rules Whiterun and stays neutral in the civil war.",
        "scope": "character",
        "character_id": "V1StGXR8Z5jd"
      }'                                                                 # → 201 DataBankResponse
```

`DataBankUpdate` accepts `name`, `content`, and `scope` (all optional).

## RAG search

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/rag/search` | Run a manual semantic search across embeddings. |
| `GET` | `/api/rag/status` | Report RAG status and the active embedding provider. |

`POST /api/rag/search` takes a `RAGSearchRequest` and returns a plain JSON array of
`RetrievedChunk` objects ordered by similarity. Only `query` is required; the other fields
scope and limit the search:

| Field | Type | Default | Notes |
|-------|------|---------|-------|
| `query` | string | — | **Required.** The search text. |
| `chat_id` | string \| null | — | Restrict to a chat's context. |
| `character_id` | string \| null | — | Restrict to a character's context. |
| `max_results` | integer | `5` | Maximum number of chunks returned. |
| `threshold` | number | `0.3` | Minimum similarity score required. |

Each `RetrievedChunk` includes the matched `content`, `source_type` (`message` or
`data_bank`), `source_id`, similarity `score`, and `chunk_index` within the source.

```bash
curl -X POST http://localhost:8000/api/rag/search \
  -H "Content-Type: application/json" \
  -d '{ "query": "who rules Whiterun?", "max_results": 3, "threshold": 0.25 }'
# → [ { "content": "Jarl Balgruuf…", "source_type": "data_bank", "source_id": "…", "score": 0.82, "chunk_index": 0 }, … ]
```

`GET /api/rag/status` reports whether RAG is working and which embedding provider and model
are configured. Use it to verify that the vector extension and embedding backend are ready
before relying on retrieval.
