---
title: System & Admin
---

# System & Admin

This section covers the health probe, read-only audit log queries, and two built-in
endpoints. The log endpoints read from the
[observability sink](/architecture/backend/data-model#observability), which stores the
LLM-call, HTTP-request, and error records written by middleware and the audit writer. Like
the rest of the API, these endpoints are **unauthenticated**, so do not expose the service
to untrusted networks (see [Authentication](/api/#authentication)).

## Health & built-ins

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Application health/readiness. |
| `GET` | `/` | API root banner. |
| `GET` | `/demo` | A simple built-in HTML chat page for manual testing. |

`GET /health` returns a small JSON status object for liveness and readiness probes. `GET /`
returns the root banner. `GET /demo` serves a self-contained HTML chat page (not JSON) that
runs the streaming completion loop directly without the frontend. It is useful for checking
a fresh backend setup.

## Admin log queries

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/admin/logs/llm` | Query LLM completion-call logs. |
| `GET` | `/admin/logs/llm/stats` | Aggregated LLM usage statistics. |
| `GET` | `/admin/logs/http` | Query HTTP request logs. |
| `GET` | `/admin/logs/errors` | Query unhandled-error logs. |

::: tip Offset pagination
The admin log endpoints use the shared `{ items, meta }` envelope, but paginate with
**`skip` and `limit` offsets** instead of a cursor. Defaults are `limit=100` and `skip=0`.
:::

### LLM logs and stats

`GET /admin/logs/llm` returns a `PaginatedResponse[LlmAuditLogResponse]` with one row per
completion call, filterable by `chat_id`, `provider`, `model`, and `status`. Each
`LlmAuditLogResponse` includes `provider`, `model`, token counts (`prompt_tokens`,
`completion_tokens`, `total_tokens`, `cache_read_tokens`, `cache_creation_tokens`),
`latency_ms`, `status`, optional `estimated_cost_usd` and `error_message`, and the raw
`request_payload` and `response_payload`. Because `chat_id` uses `ON DELETE SET NULL`, log
rows remain after their chat is deleted.

```bash
curl "http://localhost:8000/admin/logs/llm?provider=anthropic&status=success&limit=50"
```

`GET /admin/logs/llm/stats` aggregates those rows over an optional date range (`start_date`,
`end_date`) into an `LlmStatsResponse`. It includes the resolved `period` and a `stats`
array of per-`provider`/`model` `LlmUsageStat` entries (total calls, token totals, cost,
`avg_latency_ms`, success and error counts, and `success_rate`).

```bash
curl "http://localhost:8000/admin/logs/llm/stats?start_date=2026-07-01&end_date=2026-07-31"
```

### HTTP and error logs

`GET /admin/logs/http` returns a `PaginatedResponse[HttpLogResponse]` with `method`,
`path`, `status_code`, `latency_ms`, `client_ip`, `user_agent`, and captured `request_body`
and `response_body`. It is filterable by `method`, `path`, `status_code`, and `request_id`.
`GET /admin/logs/errors` returns a `PaginatedResponse[ErrorLogResponse]` with `error_type`,
`message`, `stack_trace`, and `context`, filterable by `error_type`. Both endpoints back the
**Logs** tab in the app settings.

```bash
curl "http://localhost:8000/admin/logs/http?status_code=500&limit=20"
curl "http://localhost:8000/admin/logs/errors?error_type=ProviderTimeoutError"
```
