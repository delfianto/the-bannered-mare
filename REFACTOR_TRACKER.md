# Backend refactor tracker

Use `[ ]` for open work and change it to `[x]` once the fix and its verification are complete. The first two items share the chat transaction redesign. Apply the same design to the streaming and JSON entry points before closing either item.

## Chat correctness and provider reliability

- [x] **BE-01 — Tie generation to a specific turn and serialize mutations within a chat**

  **Issue.** A send saves the user message, reads the current history, and appends its reply whenever the provider returns. In a controlled PostgreSQL run, request A saw `[A]`, request B saw `[A, B]`, and the transcript became `A, B, reply to B, reply to A`. The late reply became the latest passage and list preview. Two concurrent regenerations also allocated alternative ordinals `[0, 0, 1, 1]` because both writes counted the same existing rows. Alternatives omit reasoning, so the text selected by a swipe can be paired with another reply's reasoning. Streaming regeneration can recover a saved user turn without a reply, while blocking regeneration rejects it. [Send and regeneration flow](backend/src/chat_message/service.py#L611) · [Reply persistence](backend/src/chat_message/service.py#L362) · [Alternative writes](backend/src/chat_message/alternatives.py#L31) · [Alternative model](backend/src/core/persistence/models/chat.py#L79)

  - [x] Claim one active generation per chat with a database-enforced rule that works across workers. Record the source message and expected transcript revision in the claim. Keep it in a short transaction and return an actionable conflict for overlapping sends and regenerations. Expire or recover abandoned claims after cancellation or worker exit.
  - [x] Finalize against the claim in a fresh transaction. If an edit, swipe, or other relevant transcript mutation made the prompt stale, give the caller a retryable result. Update the active passage and preview consistently. Use the same dangling-turn recovery for streaming and JSON, preserving a saved user message when the provider fails.
  - [x] Allocate alternative ordinals under a short write lock and enforce uniqueness on `(message_id, ordinal)`. Repair existing duplicates during migration while preserving the visible alternative where it can be identified. Persist and activate reasoning together with content and token counts. For old alternatives without recorded reasoning, clear the reasoning when they are activated.
  - [x] Verify overlapping sends and regenerations with independent PostgreSQL sessions and assert the exact persisted transcript, active alternative, and preview. Cover an edit or swipe during an active generation, a cancelled or expired claim, and retrying an unanswered user turn over both transports.

- [x] **BE-02 — End database transactions before waiting on providers**

  **Issue.** A history read opens an async transaction after the user-turn commit. It is still open while the provider streams. A PostgreSQL probe observed a chat connection in `idle in transaction` while a mocked provider was paused. Lore and fallback template reads can also hold a synchronous connection for the request. LLM audit writes are awaited and acquire a separate session from the same async pool. Slow providers therefore increase connection occupancy in both pools. Title and suggestion generation also read before waiting on the model. [Chat flow](backend/src/chat_message/service.py#L623) · [Prompt assembly](backend/src/chat_message/context.py#L63) · [Eager loading](backend/src/chat_session/repository_async.py#L25) · [Audit writer](backend/src/audit/writer.py#L120) · [Auxiliary generation](backend/src/chat_message/auxiliary.py#L165)

  - [x] Load the transcript, template, character, persona, lore inputs, and resolved provider settings into a typed snapshot in a bounded read phase. Finish the sync and async transactions before waiting on the model or embedding service. Open a fresh, short transaction for vector lookup after embedding and release it before remote reranking.
  - [x] Use the snapshot in streaming, JSON, title, and suggestion flows. Give final persistence its own transaction and make early exits, cancellation, and failures release resources. Keep audit failures isolated from generation so audit work can complete independently of the chat transaction.
  - [x] Pause a fake provider and verify the waiting request has released its database connections. Exercise a deliberately small pool with overlapping generations and a concurrent database read. Check that completion, cancellation, and failure release resources and leave the expected transcript state.

- [x] **BE-03 — Distinguish model finish reason, trailing accounting, and stream completion**

  **Issue.** The gateway exits on the first finish reason. A replay through the real gateway showed it discarding the subsequent OpenAI usage-only frame that the adapter already understands. Another replay supplied text and then EOF without a terminal frame. The classifier accepted the text and the service would report `stop`. Both streaming and JSON also classify text before extracting reasoning and stripping markup. A raw reply that becomes empty, such as a reasoning-only `<think>` block, can pass classification. [Gateway loop](backend/src/provider/gateway.py#L108) · [OpenAI adapter](backend/src/provider/adapters/openai.py#L193) · [Classifier](backend/src/provider/completion_outcome.py#L42) · [Chat stream consumer](backend/src/chat_message/service.py#L515) · [SSE router](backend/src/chat_message/router.py#L116)

  - [x] Give adapters a way to signal their actual terminal event independently of the model's finish reason. Drain trailing usage when the protocol supports it, preserve the original finish reason, and classify EOF without the required terminal as interrupted. Keep each provider's valid terminal sequence explicit, including protocols that finish in a single event.
  - [x] Normalize narrative and extract reasoning before making the persistence decision in both response modes. Preserve the provider's filter and length signals, reject empty normalized replies, and retain typed provider errors through both the HTTP and SSE paths. Close the upstream iterator on disconnect or cancellation.
  - [x] Replay raw protocol frames through the real gateway. Cover finish reason followed by accounting, clean terminal, premature EOF, malformed or error frames, and client cancellation. Verify the SSE result, persisted reply, and audit usage. Add JSON and streaming cases for reasoning-only and markup-only replies.

- [x] **BE-04 — Budget the complete prompt and preserve the current turn**

  **Issue.** History eviction rounds up in blocks of eight for cache reuse. With two messages and room for the latest one, a direct probe showed it dropping both. Depth reminders are inserted after counting, and a fixed prompt that alone exceeds the window can still be sent with zero history. Persisted history counts can reflect a previous model or provider output accounting instead of the tokenizer used to build the current prompt. [Prompt assembly](backend/src/prompt_template/prompt_builder.py#L117) · [Output reservation and eviction](backend/src/prompt_template/prompt_builder.py#L362) · [Stored reply counts](backend/src/chat_message/service.py#L347)

  - [x] Reserve output using the resolved parameters for the active route. Count the actual assembled input with the active tokenizer, including depth injections and any final instruction added by an auxiliary flow. Reuse stored counts only when they are valid for the current tokenizer and stored narrative.
  - [x] Pin the source turn needed for the request. Define which optional context is trimmed first, such as older history and retrieval context, and apply block eviction only where it preserves required input. Surface an actionable validation error when required context plus reserved output cannot fit. Apply the budget to the fallback prompt path too.
  - [x] Verify a short history that previously lost its current turn, oversized depth and fixed instructions, disabled or reordered components, a model or tokenizer switch, and a near-limit auxiliary prompt. Assert both retained content and the final token budget.

## Derived data and persistence

- [x] **BE-05 — Keep stale embeddings out of retrieval and make indexing recoverable**

  **Issue.** The data-bank write commits the new source text before reindexing. A PostgreSQL probe confirmed that when embedding failed, the saved entry contained `new text` but retrieval still returned `old text`. Edits and alternative switches also commit message text before vector replacement. Assistant indexing is awaited before SSE `done`, so embedding latency can delay completion after the reply is saved. Search can mix vectors from different embedding models with the same dimensions because it does not filter by model. [Data-bank writes](backend/src/rag/write_service.py#L46) · [Vector replacement](backend/src/rag/retrieval_service.py#L154) · [Vector search](backend/src/rag/repository_async.py#L103) · [Reply indexing](backend/src/chat_message/service.py#L404)

  - [x] Record source revision and embedding configuration on indexed rows. Make older revisions ineligible for retrieval as soon as the source changes. Exclude incompatible vectors when the embedding configuration changes and give existing rows a rebuild path.
  - [x] Compute vectors outside the database write transaction. Publish a complete replacement only if its source revision and configuration still match. Persist enough indexing state to retry after provider failure or restart and to rebuild after a model switch. Keep background indexing off the foreground reply-completion path.
  - [x] With PostgreSQL and VectorChord, verify that a failed reindex never retrieves superseded text, retries make the current text searchable, an older job cannot overwrite a newer revision, and a same-dimension model switch excludes old vectors. Include message edits, alternative activation, and the data-bank write path.

- [x] **BE-06 — Make avatar replacement and deletion consistent with database commits**

  **Issue.** Persona deletion removes files before the database commit, while character deletion removes them after committing. Avatar updates write to stable filenames before committing, so a failed update can overwrite content still referenced by the saved row. Derivative generation finds an original by scanning the directory, so keeping multiple original extensions makes the choice ambiguous. [Persona writes](backend/src/persona/service.py#L59) · [Character writes](backend/src/character/service.py#L261) · [Avatar storage](backend/src/core/utils/storage.py#L87)

  - [x] Share a storage lifecycle across character and persona create, update, import, and deletion. Stage each replacement under a distinct versioned path and render derivatives from that exact original. Publish the new paths in the database and remove staged files on failure.
  - [x] Delete obsolete files only after a successful commit and make cleanup safe to retry. Account for existing avatar paths and concurrent replacements so cleanup cannot delete files still referenced by the current row.
  - [x] Use temporary storage to verify commit failure during create, replacement, and deletion. Check replacement across file extensions, derivative consistency, preservation of the old avatar on rollback, and cleanup after a successful commit.

## Deployment and module boundaries

- [x] **BE-07 — Run catalog seeding once and expose incomplete startup state**

  **Issue.** The production launcher starts four workers. Each runs startup seeding, which performs check-then-insert work across several commits. The seed helper suppresses failures and health checks only test connectivity and storage. Concurrent startup can race on missing rows, and a partial catalog can be reported as healthy. This risk was identified from code inspection. The architecture review did not reproduce a four-worker startup race. [Launcher](scripts/start-backend.sh#L31) · [App lifespan](backend/src/main.py#L38) · [Provider seeder](backend/src/fixtures/seed_providers.py#L37) · [Error handling](backend/src/fixtures/service.py#L60) · [Health endpoint](backend/src/health/router.py#L21)

  - [x] Seed required defaults in a single deployment step or coordinate startup through PostgreSQL so one process initializes the catalog. Keep reruns idempotent and preserve user-customized values such as provider endpoints. Make failure actionable and tie readiness to successful initialization of required data.
  - [x] Verify concurrent startup on a fresh migrated database, then simulate a failed seed stage and recovery. Confirm workers agree on readiness, required rows appear exactly once, and a rerun preserves customized values.

- [ ] **BE-08 — Enforce model and provider availability when resolving a route**

  **Issue.** The model exposes availability based on route and provider flags. The generation gateway uses the active route and checks credentials without consistently checking whether the model, route, or provider is enabled. A previously configured chat can therefore dispatch calls through a disabled provider. [Availability flag](backend/src/core/persistence/models/model.py#L112) · [Gateway factories](backend/src/chat_message/gateway_factory.py#L15)

  - [ ] Define dispatch eligibility in one resolver used by ordinary chat and auxiliary task models. Check the model, route, provider, and credentials before dispatch. Keep the catalog's advertised availability aligned with that rule. Define and test how a configured but unavailable task model behaves.
  - [ ] Verify that disabling any of the three levels prevents new calls from existing chats over JSON, SSE, and the auxiliary paths. Assert that the provider transport is never invoked and that callers get a useful reason.

- [ ] **BE-09 — Guard actual application boundaries across the backend**

  **Issue.** The repository-import guard scans only files named `service.py`. Application code in extracted modules such as `auxiliary.py` and `retrieval_service.py` runs outside the check. The current test already acknowledges that chat messages and sessions share a lifecycle. [Architecture guard](backend/tests/test_service_import_boundaries.py#L59) · [Auxiliary flow](backend/src/chat_message/auxiliary.py) · [Retrieval flow](backend/src/rag/retrieval_service.py)

  - [ ] Document chat session and transcript ownership together for generation and writes. Use small published interfaces for cross-domain access where it improves ownership or transaction control.
  - [ ] Extend the import guard to application modules regardless of filename. Permit explicit, documented exceptions for composition, startup seeding, and the shared chat aggregate. Review the imports newly covered by the guard and fix unjustified repository dependencies.
  - [ ] Verify that representative foreign repository imports fail the guard in both ordinary and extracted application modules. Confirm approved composition points still pass.

## Regression coverage and completion

- [ ] **BE-10 — Verify exact outcomes on production-style database sessions**

  **Issue.** The current concurrent-stream test checks the SSE results but accepts any nonempty subset of the assistant rows. Independent sessions still share a SQLite connection in that fixture. The test can pass even when a successful stream has no corresponding persisted response. [Concurrent streaming fixture](backend/tests/chat_message/test_concurrent_streaming.py#L47) · [Persistence assertion](backend/tests/chat_message/test_concurrent_streaming.py#L140) · [PostgreSQL tests](backend/tests/integration/test_postgres_integration.py)

  - [ ] Keep the fast default suite and add a focused PostgreSQL regression with independent connections, controlled latency, and deterministic request ordering. Exercise both independent chats and overlapping operations on the same chat. Assert exactly which sends succeeded and match every successful terminal event to its persisted reply and transcript order.
  - [ ] Run the affected backend gates and the PostgreSQL suite against a disposable migrated database. For router or schema changes, regenerate `openapi.json` and `frontend/src/api/schema.d.ts` and verify affected frontend flows.

The baseline review was performed at `ff63328`. It reported 1,172 passed and 1 skipped in the default backend suite, and 11 passed on a freshly migrated disposable PostgreSQL/VectorChord database. The targeted probes used mock providers. Live provider integration remains outside that verification.
