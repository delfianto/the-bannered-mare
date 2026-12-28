# Frontend refactor tracker

Work through the rows in order. Mark each row complete after its regression checks and frontend gates pass.

| ID | Status | Change | Verification |
| --- | --- | --- | --- |
| FE-01 | Done | Keep a passage edit open when saving fails | Reject a save, preserve the draft, and retry (8 component tests, check, build) |
| FE-02 | Done | Reconcile sent passage IDs across stream outcomes | Stop after the player turn is saved, then bookmark it (13 unit and 18 browser cases, check, build) |
| FE-03 | Done | Render missing character portraits locally | Show usable fallbacks without an external request (33 component and workflow cases, check, build) |
| FE-04 | Done | Preserve unsaved identity edits through model route changes | Switch routes while identity and parameters are dirty (11 model cases, check, build) |
| FE-05 | Done | Complete template fragment attachment and clarify preview scope | Attach a fragment and identify the saved-template preview (5 template cases, check, build) |
| FE-06 | Done | Keep loaded history during regeneration recovery and remove per-row scans | Stop regeneration with older history loaded (41 unit and 18 browser cases, check, build) |
| FE-07 | Done | Separate chat transcript, reading viewport, composer, and stream decoding | Exercise both presentations, scroll anchoring, suggestions, and streaming (496 unit and 72 browser cases, check, build) |
| FE-08 | Done | Extract distinct model and provider workflows | Verify identity, routes, parameters, inventory, and local model actions (41 connection cases, check, build) |
| FE-09 | Done | Separate template editor sections and structured parameter inputs | Verify fragment controls, preview, recursive values, and invalid JSON (42 connection and Workshop cases, check, build) |
| FE-10 | Done | Extract Interface sections and onboarding steps | Verify settings and complete first-run setup (502 unit and 72 browser cases, check, build) |
| FE-11 | Pending | Reassess frontend test coverage | Record aggregate and per-area gaps, with interaction scenarios coverage alone misses |
