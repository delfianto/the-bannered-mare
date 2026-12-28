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
