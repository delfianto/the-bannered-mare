# Frontend refactor tracker

Work through the rows in order. Mark each row complete after its regression checks and frontend gates pass.

| ID | Status | Change | Verification |
| --- | --- | --- | --- |
| FE-01 | Done | Keep a passage edit open when saving fails | Reject a save, preserve the draft, and retry (8 component tests, desktop and mobile browser regression, check, build) |
| FE-02 | Done | Reconcile sent passage IDs across stream outcomes | Stop after the player turn is saved, then bookmark it (13 unit and 18 browser cases, check, build) |
| FE-03 | Done | Render missing character portraits locally | Show usable fallbacks without an external request (33 component and workflow cases, check, build) |
| FE-04 | Done | Preserve unsaved identity edits through model route changes | Switch routes while identity and parameters are dirty (11 model cases, check, build) |
| FE-05 | Done | Complete template fragment attachment and clarify preview scope | Attach a fragment and identify the saved-template preview (5 template cases, check, build) |
| FE-06 | Done | Keep loaded history during regeneration recovery and remove per-row scans | Stop regeneration with older history loaded (41 unit and 18 browser cases, check, build) |
| FE-07 | Done | Separate chat transcript, reading viewport, composer, and stream decoding | Exercise both presentations, scroll anchoring, suggestions, and streaming (496 unit and 72 browser cases, check, build) |
| FE-08 | Done | Extract distinct model and provider workflows | Verify identity, routes, parameters, inventory, and local model actions (41 connection cases, check, build) |
| FE-09 | Done | Separate template editor sections and structured parameter inputs | Verify fragment controls, preview, recursive values, and invalid JSON (42 connection and Workshop cases, check, build) |
| FE-10 | Done | Extract Interface sections and onboarding steps | Verify settings and complete first-run setup (502 unit and 72 browser cases, check, build) |
| FE-11 | Done | Reassess frontend test coverage | Record aggregate and per-area gaps, with interaction scenarios coverage alone misses (502 unit and 74 browser cases) |

## Final frontend coverage review

Vitest measured 217 product files. The suite includes source files that no test imports and excludes generated declarations, mock fixtures, test infrastructure, type-only files, and the application entry point. Browser results are reported separately from V8 coverage. The existing CI floors were kept.

| Metric | Before this pass | After this pass |
| --- | ---: | ---: |
| Statements | 93.05% | 93.16% (6,857 of 7,360) |
| Branches | 85.22% | 85.46% (4,615 of 5,400) |
| Functions | 90.97% | 91.15% (1,823 of 2,000) |
| Lines | 94.74% | 94.81% (6,216 of 6,556) |

The API client and stores have strong direct tests. The larger gap is how the UI handles alternative paths after the user acts. Routed views cover 93.18% of lines and 81.82% of branches. The chat UI covers 86.87% of branches across the view and its components, while the chat view alone covers 77.68%. Connections and Workshop UI cover 83.33% of branches, with the provider inventory at 47.36%. Interface settings cover 92.17% of branches. Onboarding covers 79.13% across the wizard, its steps, and provider readiness.

### Coverage backlog

These are scenarios for a follow-up test pass. The refactor rows above are verified against the current suite.

| Priority | Area | What to test |
| --- | --- | --- |
| 1 | [Provider inventory](frontend/src/components/connections/ProviderModelInventory.vue) and [local model management](frontend/src/composables/useLocalModelManagement.ts) | Exercise load and unload success and failure through their menus, check the pending state and retry, and cover empty and failed discovery plus delayed search results. Test that a registered route outside the first 100 registry rows is recognized before the user adds it again. Inventory branch coverage is 47.36%. Local model management covers 9 of 16 branches. |
| 2 | [Chat viewport](frontend/src/composables/useReadingViewport.ts), [composer](frontend/src/composables/useChatComposer.ts), and [stream state](frontend/src/composables/useChatMessages.ts) | Open a bookmark while a history page is already loading, switch tales during a delayed request, and test a missed sent-ID reconciliation separately from a committed turn. Exercise stale suggestion responses, including failures that arrive after switching tales. The viewport and composer have 77.55% and 72.09% branch coverage. Browser tests already exercise normal Stop, retry, focus, and reading layout. |
| 3 | [Fragment picker](frontend/src/components/workshop/TemplateFragmentPicker.vue) and [onboarding profile step](frontend/src/components/setup/SetupProfileStep.vue) | Exercise pagination with all first-page fragments already attached, retry a failed page load, and check cancellation and keyboard focus in the picker. Exercise a fresh preset import through to a usable first tale, including failure recovery. The picker covers 55.81% of branches. The profile step covers 70.42%. |
| 4 | [Lorebook screen](frontend/src/views/LorebooksView.vue), [lorebook persistence](frontend/src/composables/useLorebooks.ts), and [character World tab](frontend/src/components/creator/WorldTab.vue) | Cover narrow-screen selection and focus after an entry mutation, plus imported lorebook data that is invalid, incompatible, or only partly saved. The main lorebook screen covers 72.07% of branches. The World tab covers 67.56% of lines. |
| 5 | [Library](frontend/src/views/CharactersView.vue), [shared dialogs](frontend/src/components/shared/Modal.vue), and [select menus](frontend/src/components/shared/SelectMenu.vue) | Exercise list and grid selection across filters, partial bulk failures, and keyboard focus when a teleported selector opens inside a dialog or drawer. Current browser tests cover a standalone selector and a basic modal focus trap. |
| 6 | [Browser suite](frontend/playwright.config.ts) and [app startup](frontend/src/main.ts) | Validate a real MSW startup, at least one frontend-to-backend smoke workflow, keyboard and screen-reader behavior across nested overlays, and narrow reading layouts in another browser engine. The automated browser project uses desktop and mobile Chromium with intercepted API traffic and service workers disabled. Its assertions on reading widths and scroll positions cover geometry. Portrait blending and other visual details still lack image-diff baselines. |

[useOverlayTransition](frontend/src/composables/useOverlayTransition.ts) has no current callers and accounts for 21 uncovered lines and 18 uncovered branches. Decide whether to retain it before spending test effort on it. [ModelCreateModal](frontend/src/components/connections/ModelCreateModal.vue) has 53.33% measured line coverage, while the browser suite already covers successful creation. Dismissal and rejected creation are better targets than duplicating the successful path.

The generated reports are available locally at `frontend/coverage/index.html`, `frontend/coverage/coverage-summary.json`, and `frontend/coverage/lcov.info`.

## Coverage follow-up

| Area | Branch coverage before | Branch coverage after | Regression coverage added |
| --- | ---: | ---: | --- |
| Provider model inventory | 47.36% | 91.17% | Catalog errors and empty results, stale search, registration across pages, and confirmed local model load/unload including a failed unload and retry |
| Fragment picker | 55.81% | 93.02% | An entirely attached first page, retrying the failed second page, going back, and restoring focus on Escape |
| Reading viewport | 77.55% | 83.67% | Jumping to a bookmark across two pages while an earlier history request is active |
| Chat message state | 85.79% | 86.51% | Ignoring an old tale's suggestion failure and keeping an unconfirmed repeat separate from a previously saved passage |
| Onboarding profile step | 70.42% | 78.87% | Retrying an invalid preset upload, attaching a model to a newly imported profile, and using it to start a tale after a rejected setup save |
| Lorebook persistence | 73.52% | 74.32% | Keeping the latest book selected even when a previous detail request returns late or fails |
| Select menu | 82.00% | 83.92% | Tab, Shift+Tab, and Escape through a teleported picker nested inside the profile dialog |

The suite now covers **95.32% of lines, 86.92% of branches, 93.66% of statements, and 92.05% of functions**. All 514 unit and component tests and 78 desktop and mobile Chromium cases passed. A manual Chromium smoke check on the mock dev server also confirmed a successful API response served by the MSW service worker.

The most useful remaining tests cover partial lorebook writes, unconfirmed sends that persist after reconciliation, and a real frontend-to-backend smoke workflow. Browser verification still uses Chromium.

### Second coverage pass (functional regression sweep)

| Area | Before | After | Key behavior verified |
| --- | ---: | ---: | --- |
| Chat composer | 93.33% L / 72.09% B | 100.00% L / 97.67% B | Per-session draft persistence, clearing suggestions on generation or opt-out, single-shot auto-generated tones, stale reply cancellation, and empty-response error toasts |
| Chat session list | 82.60% L / 48.00% B | 100.00% L / 96.00% B | Empty loading state, title/character filtering, untitled fallback, active marker, and disabled pagination while loading |
| Reading viewport | 98.33% L / 83.67% B | 100.00% L / 93.87% B | Stopping pagination when no earlier rows arrive, cancelling superseded jumps, scroll-delta anchoring on prepend, and focus-exchange toggling |
| Chat message state | 97.91% L / 86.51% B | 100.00% L / 91.57% B | Dangling-turn regeneration recovery, unconfirmed-send persistence across reconciliation failures, stale alternative lookup cancellation, and safe swipe handling |
| Chat sessions & chapters | 83.33% L / 71.87% B (`useChatSessions`), 92.85% L / 65.00% B (`useChapters`) | 96.29% L / 81.25% B, 100.00% L / 90.00% B | Cursor deduplication, reactive character filtering, chapter load/save cancellation across chat switches, chronological sorting, and network errors |
| World tab & download helper | 67.56% L / 86.84% B (`WorldTab`), 0.00% L (`download`) | 100.00% L / 100.00% B, 100.00% L / 100.00% B | Valid/invalid/unnamed JSON character import handling, lorebook toggle, export trigger, Blob download, and object URL revocation |
| Lorebook screen | 86.87% L / 72.07% B | 97.50% L / 81.08% B | Sidebar create/cancel, confirmed delete selecting the next book, empty-state create rejection recovery, and failed entry-edit draft preservation |
| Library & character detail | 87.50% L / 74.13% B (`CharactersView`), 95.74% L / 82.35% B (`CharacterDetailView`) | 94.53% L / 81.03% B, 100.00% L / 96.07% B | Background loading of remaining pages on filter activation, partial bulk-delete failure, context-menu Start Tale, cold back-navigation fallback, previous-tales pagination, and 404 vs. 500 error distinction |
| Settings, models & setup | 90.72% L / 73.11% B (`TemplateView`), 92.39% L / 78.87% B (`SetupProfileStep`), 53.33% L (`ModelCreateModal`) | 96.90% L / 87.09% B, 96.73% L / 91.54% B, 93.33% L / 100.00% B | Load error states and Go Back, rejected save/delete/detach/set-default feedback, model creation rejection and retry from `ModelsTab`, fragment badge colors, and inline persona failures during setup |
| Chat view | 92.60% L / 77.68% B | 94.55% L / 80.47% B | Auto-selecting the first tale from `/chats`, Zen mode toggle, auto-titling after first exchange, Enter rename, suggestion Back/Replace Draft, missing deep-linked sessions, and bookmark load failure |

Real bug fixed: [`useCharacterOverview`](frontend/src/composables/useCharacterOverview.ts) now sets `failed = true` for non-404 API errors instead of displaying "Character not found" when the server returns an error such as HTTP 500 (since `openapi-fetch` resolves `{ error, response }` rather than throwing).

Aggregate Vitest coverage across all 217 product files (567 unit/component tests across 78 files):

| Metric | After first pass | After second pass |
| --- | ---: | ---: |
| Statements | 93.66% (6,936 / 7,405) | **96.04%** (7,114 / 7,407) |
| Branches | 86.92% (4,726 / 5,437) | **89.66%** (4,875 / 5,437) |
| Functions | 92.05% (1,843 / 2,002) | **95.00%** (1,902 / 2,002) |
| Lines | 95.32% (6,280 / 6,588) | **97.42%** (6,420 / 6,590) |

### Third pass (cleanup, save guards, and full-stack smoke)

- Removed the five unused product files (`useOverlayTransition.ts`, `MessageActions.vue`, `PersonaView.vue`, `pinnedCharacters.ts`, `placeholders.ts`) and updated the stale `PersonaView.vue` note in [main-screens.md](docs/architecture/frontend/main-screens.md).
- Fixed the unreachable "no changes" save check in [PresetView.vue](frontend/src/views/settings/PresetView.vue) (canonical JSON parameter comparison) and [TemplateView.vue](frontend/src/views/settings/TemplateView.vue) (order/enabled comparison and `max_history_tokens ?? null` normalization), with regression assertions for both no-op saves and real edits.
- Parameterized the Vite proxy target via `VITE_API_TARGET` in [vite.config.ts](frontend/vite.config.ts), added opt-in Firefox/WebKit projects gated by `PW_CROSS_BROWSER=true` in [playwright.config.ts](frontend/playwright.config.ts), and added an isolated full-stack smoke runner ([fullstack-smoke.py](scripts/fullstack-smoke.py), [smoke.fullstack.ts](frontend/e2e/smoke.fullstack.ts), [playwright.smoke.config.ts](frontend/playwright.smoke.config.ts), and [fullstack-smoke.yml](.github/workflows/fullstack-smoke.yml)). Verified live against a disposable `tensorchord/vchord-postgres:pg18-v1.1.1` container, FastAPI, a fake LM Studio SSE server (`HF_HUB_OFFLINE=1`, RAG/audit disabled), and the built Vue SPA in Chromium (`1 passed` in `2.6s`).

Aggregate Vitest coverage across all 212 product files (567 unit/component tests across 78 files):

| Metric | After second pass | After cleanup & fixes |
| --- | ---: | ---: |
| Statements | 96.04% (7,114 / 7,407) | **96.62%** (7,135 / 7,384) |
| Branches | 89.66% (4,875 / 5,437) | **90.08%** (4,898 / 5,437) |
| Functions | 95.00% (1,902 / 2,002) | **95.44%** (1,908 / 1,999) |
| Lines | 97.42% (6,420 / 6,590) | **97.93%** (6,438 / 6,574) |

Remaining items outside this machine's local install: running the opt-in `PW_CROSS_BROWSER=true` Firefox/WebKit matrix (browsers are not installed locally; configured in `.github/workflows/fullstack-smoke.yml`) and optional visual image-diff baselines.
