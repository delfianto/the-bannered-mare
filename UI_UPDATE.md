# The Bannered Mare UI update

**Reviewed 2026-12-28 · Baseline `d56813c` · Design proposal and implementation tracker**

The first release should let a player open a tale, read the last exchange, write a reply and recover from a failed generation without fighting the layout. Start with [UI-01](#ui-01) and [UI-02](#ui-02). Keep the current frontend stack and transport. A new illustration pipeline, additional model calls and persistent story features can wait.

[Tracker](#implementation-tracker) · [Evidence](#what-the-review-found) · [Design](#the-living-chronicle) · [P0](#p0--reading-and-writing) · [P1](#p1--returning-to-the-world) · [P2](#p2--story-tools) · [P3](#p3--optional-extensions) · [Verification](#verification) · [Research](#research-and-references)

## Implementation tracker

The audit and concept are complete. **All 13 items have implementation and verification recorded below.** Priorities, effort and acceptance targets are proposals. The checkboxes below are the source of truth for delivery. Each ID links to its scope and completion criteria.

| Milestone | Outcome | Verified |
| --- | --- | ---: |
| P0 | Read, navigate and write comfortably on desktop and mobile | 4/4 |
| P1 | Resume a tale, discover characters and find tools | 4/4 |
| P2 | Consult the world and navigate longer stories | 3/3 |
| P3 | Explore alternate histories and optional sound | 2/2 |
| Total | All proposed work | 13/13 |

### Delivery checklist

- [x] [UI-01](#ui-01) **P0 · S · Verified** — Reading layout and session navigation. No dependencies.
- [x] [UI-02](#ui-02) **P0 · M · Verified** — Mobile and tablet repairs. Coordinate the chat header with UI-01.
- [x] [UI-03](#ui-03) **P0 · M · Verified** — Chronicle and Dialogue, passage controls and reading position. Depends on UI-01.
- [x] [UI-04](#ui-04) **P0 · M · Verified** — Writing surface and editable suggestions. Integrate with UI-02 and UI-03 before release.
- [x] [UI-05](#ui-05) **P1 · M · Verified** — Story-led Home. Use UI-06 for art, with a text fallback.
- [x] [UI-06](#ui-06) **P1 · M · Verified** — Scene artwork and chapter presentation. Depends on UI-03 for chat integration.
- [x] [UI-07](#ui-07) **P1 · M · Verified** — Cast gallery and character introductions. Depends on UI-02.
- [x] [UI-08](#ui-08) **P1 · M · Verified** — Library, world building and Workshop navigation. Depends on UI-01 and UI-02.
- [x] [UI-09](#ui-09) **P2 · M · Verified** — Scene drawer, references and saved passages. Depends on UI-03 and UI-08.
- [x] [UI-10](#ui-10) **P2 · L · Verified** — Chapters, navigation and recaps. Depends on UI-06 and a persistence decision.
- [x] [UI-11](#ui-11) **P2 · L · Verified** — Cinematic mode. Depends on UI-03 and UI-06.
- [x] [UI-12](#ui-12) **P3 · L · Verified** — Persistent timeline branches. Requires a backend design.
- [x] [UI-13](#ui-13) **P3 · M · Verified** — Optional ambience. Depends on UI-06 and cleared audio assets.

**Maintenance.** S means a localized change, M spans several components or states, and L involves substantial interaction or data design. These are relative sizes. Ready work can start now. Planned work has sequencing constraints. Discovery needs a feasibility decision. Change the status to In progress when starting, or Blocked with the reason and next action. Record the owner, commit and evidence in the [delivery log](#delivery-log). Mark Verified, check the box and update the counts only after the acceptance criteria and relevant checks pass. Keep IDs stable. Record deferrals explicitly and leave unfinished items unchecked.

### Session layout follow-up

- [x] **UI-01 / UI-09 follow-up** — On a wide screen, Tales opens on the left with the title, character, recency and active state for each session. Collapse it with **Sessions**. The same search follows the list into its drawer at smaller widths and larger text sizes.
- [x] **UI-09 follow-up** — **Scene tools** starts closed. **Story** brings together chapters, bookmarks, ambience, character details, memories and lorebook entries. **Setup** holds the persona, models, loadout and session settings. **Inspect prompt and logs** provides diagnostic access within Setup. The right-edge overlay leaves the story and composer in place. It stays interactive beside the story when the reading gutter can fit it and opens as a dialog with a light dim at narrower widths.
- [x] **UI-03 / UI-11 follow-up** — Keep the reading view selector in the session header. **Zen** hides navigation and the side panels while keeping the story, composer and generation feedback accessible. **Exit Zen** restores the open panels and selected tool tab. The reading view, draft and reading position survive both actions.
- [x] **UI-01 / UI-08 follow-up** — Keep the same global destinations, icons, ordering and active state in the session as in the library and Workshop. On desktop the session uses the compact sidebar with the full labeled menu behind the flame button. Smaller screens use the same branded menu button throughout the app. Active Tales now has a 306px desktop rail at the default text size, taller rows and two-line titles.
- [x] **UI-03 follow-up** — Full fills the available conversation pane and is the default for fresh preferences. Cozy targets 32rem (576px at the default size), and Wide targets 40rem (720px). Saved Narrow choices become Cozy. Dialogue reserves portrait and bubble space where the viewport can fit it. Phone layouts shrink to fit, and Zen keeps the selected preset.

## What the review found

The review used Chromium with `just fe-mock` and the default 18px root font. It covered Home, the active Nerys Dren conversation and the character gallery. The measurements below are CSS pixels from the last assistant passage in that fixture, rounded to whole pixels. They describe the default layout with expanded navigation. They do not measure every possible message or font.

| Viewport width | Global sidebar | Tales list | Chat pane | Prose |
| ---: | ---: | ---: | ---: | ---: |
| 1440 | 324 | 338 | 741 | 595 |
| 1024 | 324 | 338 | 325 | 179 |
| 390 | Hidden | Hidden | 366 | 220 |

**The tablet layout is the worst case.** Both columns appear together at the large breakpoint. Their widths scale with the user's text size. At 1024px, the two columns take about 65% of the viewport before the workspace frame, gutters, avatar and bubble padding. At 390px the prose begins 110px from the left edge. Increasing the font size can make the remaining space even tighter.

To reproduce, open `/chats/chat-nerys-01` with a fresh browser profile. Wait for fonts and the conversation to load. Set the viewport height to 844px, resize to each width above and inspect the bounding boxes of the sidebar, session list, active header and last `.font-chat` element. Record font choice, text size and sidebar state for future comparisons. The full browser review also used 1440 × 900 and 390 × 844. Mobile evidence comes from viewport emulation. Real soft keyboards, assistive technology and live provider behavior still need testing.

### Why it feels like a portal

| Observation | Consequence for the player | Work |
| --- | --- | --- |
| Global contents, active tales and the conversation sit side by side like a mail client. | Other sessions and configuration compete with the current scene. | UI-01, UI-08 |
| The sidebar and workspace each have a frame, ring, blur and shadow. The conversation adds cards, pills and another input frame. | The eye follows boxes and separators before the words. | UI-01, UI-03, UI-04 |
| Repeated faces, green presence dots, sender labels, timestamps and icon rows surround long passages. | Fiction reads like a series of notifications. | UI-03 |
| Five mood chips and two suggestion actions can follow a dramatic line. | Writing assistance becomes the focus before the player has time to respond. | UI-04 |
| The featured Home section repeats “Continue your tale” three times and crops a portrait into a landscape banner. | The title and reason to resume are easy to miss. | UI-05, UI-06 |
| The 390px session picker repeats the header title. Global navigation disappears. Create New is clipped and gallery text spills beyond short cards. | Basic navigation and authoring lose usable space. | UI-02, UI-07 |

The mock portraits are contemporary stock photos. Their mismatch with the fantasy scenarios amplifies the effect. Evaluate the new layout with representative character art, awkward crops, missing art and long translated names before judging the visual direction.

### Code findings worth keeping separate from visual changes

- [AppShell](frontend/src/components/layout/AppShell.vue) wraps every route in [WorkspacePanel](frontend/src/components/layout/WorkspacePanel.vue). [AppSidebar](frontend/src/components/layout/AppSidebar.vue) and [ChatSessionList](frontend/src/components/chat/ChatSessionList.vue) reserve their own widths. [useSidebar](frontend/src/composables/useSidebar.ts) persists manual collapse globally. A temporary reading layout should leave that preference intact.
- [useChatWidth](frontend/src/composables/useChatWidth.ts) supplies 56rem, 72rem, 88rem and full width to the outer column. [MessageBubble](frontend/src/components/chat/MessageBubble.vue) also caps each message at `max-w-2xl`. Changing the width preference can move the composer while leaving prose unchanged.
- [ChatView](frontend/src/views/chat/ChatView.vue) watches message count and scrolls to the bottom. Prepending history also changes that count. Test opening older pages and returning from edits before reusing the watcher. The per-message entrance delay grows with the message index.
- **Correction to the initial review.** MessageBubble emits Copy, Bookmark and Delete actions, but the inline action listener in ChatView only handles regeneration on the last message. Editing and swiping have separate handlers. [BookmarksView](frontend/src/views/BookmarksView.vue) describes the message list endpoint as a stub. Verify actual persistence before promising saved passages. UI-03 covers honest controls and UI-09 covers persistence discovery.
- [ParchmentInput](frontend/src/components/chat/ParchmentInput.vue) exposes `setDraft`. Tone selection already uses it. Full replies currently flow from [ReplySuggestions](frontend/src/components/chat/ReplySuggestions.vue) straight to `handleSend`. Moving both paths through a draft is a deliberate behavior change.

## The Living Chronicle

The [existing design brief](.superdesign/design-system.md) describes an illuminated archive after dusk. Carry that idea into the layout. The player should recognize the world from the opening image, recognize the speaker from the writing and find the next action without scanning a toolbar.

| Surface | First thing to notice | Supporting treatment |
| --- | --- | --- |
| Active story | The latest exchange | One reading column, unobtrusive writing area |
| Home | The story waiting for you | Scene illustration, title, excerpt, one continuation action |
| Characters | A face and a compelling hook | Portrait gallery with detail on demand |
| Lorebooks | The selected entry | Book-like index, readable article and cross-references |
| Bookmarks | A remembered moment | Excerpts with source and return path where available |
| Connections, logs and settings | The task being configured | Conventional forms, tables, explicit labels and status feedback |

### Visual language

Use the following as starting values for visual testing. Keep text and spacing responsive to the existing size and typography controls.

| Element | Proposed treatment |
| --- | --- |
| Prose | Newsreader by default, Literata or the user's chosen chat face. Aim for 19–21px at the default setting with 1.65–1.8 line height. The present 1.75 is a good starting point. |
| Reading width | Aim for roughly 60–75 characters per line when space permits. Measure rendered paragraphs because `ch` varies by typeface. Let narrow devices wrap naturally. |
| Dialogue | Slightly heavier and stronger foreground. Preserve quotes and paragraph breaks. |
| Narration | Regular weight with comfortable contrast. Respect optional action italics. Avoid long blocks of faint text. |
| Player turn | A short inset rule, modest indentation and a speaker label. Support long player prose without forcing italics. |
| Titles | Newsreader at roughly 32–42px for chapter openings on desktop. Scale and wrap on phones. BlackChancery stays exclusive to the wordmark. |
| Controls | Inter, explicit names and clear keyboard focus. Secondary metadata appears on demand. |
| Color | Walnut, charcoal, warm paper and antique brass. Try restrained oxblood or forest green as optional accents through palette tokens. Keep semantic colors for actual states. |
| Texture and depth | Quiet paper grain if legibility holds, hairlines and a small flourish at meaningful breaks. Reserve shadow for raised surfaces and overlays. |
| Motion | Brief fades for transitions. Avoid replaying a staggered animation over loaded history. Respect reduced motion. |

Keep all six built-in palette families in both appearances and the custom theme. Avoid compulsory dark mode, texture behind dense text, decorative fonts in controls, fake wood buttons, constant particles and ornamental frames around every passage. The design should also suit science fiction and contemporary stories.

### Reference scene

The review concept used the repository's [library illustration](frontend/src/assets/candlekeep-library.png) and an invented exchange inspired by the [Nerys fixture](frontend/src/mocks/data/scenarios/nerys.yaml). This is a layout example. Do not add these lines to saved stories or treat the example as a new fixture requirement.

```text
┌───────────────────────────────────────────────────────────┐
│ Tales                                         Scene notes │
│                  [library at dusk]                        │
│       COLLEGE OF WINTERHOLD                               │
│       First Week at the College                           │
└───────────────────────────────────────────────────────────┘

       │ YOU
       │ I pick up the last book. “Is the Magister
       │ making you read all these tonight?”

       NERYS DREN
       She adjusts the stack, settling it in her arms.
       A slip of paper flutters from between the pages.
       This time you both reach for it.

       “Please,” she says, suddenly very still.
       “Don’t read that.”

       ──────────────────────────────────────────────
       What do you do?

       Suggest a reply                          Send ↑
```

The illustration scrolls out of view. A compact header retains access to Tales and scene tools. Opening an existing session should preserve the player's place. Avoid forcing a return to the opening illustration.

## P0 — Reading and writing

### UI-01

**Give active tales a reading layout.** Start in [AppShell](frontend/src/components/layout/AppShell.vue), [AppSidebar](frontend/src/components/layout/AppSidebar.vue), [ChatView](frontend/src/views/chat/ChatView.vue) and [ChatHeader](frontend/src/components/chat/ChatHeader.vue).

- Use the library shell for browsing and administration. For an active session, remove the outer rounded workspace frame and hide the expanded global sidebar by default. Preserve the server status banner and route error recovery.
- Place a labeled Tales trigger near the story title. Reuse the searchable, paginated session list in a drawer. Leave global navigation reachable independently. Keep scene controls on the opposite side.
- Allow optional pinning when the actual remaining width accommodates prose and the composer. Base this decision on available space at the chosen font size. Temporarily unpin when space runs out.
- Keep the existing `/chats` auto-selection, direct `/chats/:chatId` links, empty state and session switching. Do not remount the active chat just to open a drawer.

**Accept when** opening a tale at 1024px no longer displays both expanded columns, the reader can switch tales and reach Home without browser controls, and leaving the tale restores the prior library preference. Verify search, session deletion, back navigation, reload and resizing during a stream. Focus should return to the opener after dismissing a drawer.

### UI-02

**Repair small screens and intermediate widths.** Review [DiscoverHeader](frontend/src/components/discover/DiscoverHeader.vue), [FilterBar](frontend/src/components/discover/FilterBar.vue), [CharacterCard](frontend/src/components/discover/CharacterCard.vue) and the UI-01 shell.

- Provide a reachable global menu at every width. Merge the mobile session selector and repeated title into a single compact header with a flexible center. Keep the active tale distinguishable when a character has several sessions.
- Remove the wide avatar gutter and nested horizontal padding on phones. Start with 16–20px side margins. Keep alternative controls within the reading column and use explicit touch actions.
- Let the app adapt to dynamic viewport height, safe areas and the open keyboard. Keep the draft and Send or Stop in view. Hide desktop-only key hints on touch layouts.
- Wrap the gallery heading and actions. Move low-frequency bulk tools into a clearly labeled menu if necessary. Keep Create and Import reachable. Reduce overlay text before reducing font size. Offer a single-column fallback for large text.
- Use approximately 44px touch areas for frequent controls. Test narrow widths with long translated strings and unbroken names.

**Accept when** the default Chronicle sample has at least 340px of usable prose at 390px and at least 540px at 1024px with default settings. These are proposed regression thresholds for the sample, not minimum CSS widths. Verify no page-level horizontal scrolling, clipped creation actions, overlapping names or inaccessible session controls at 320, 390, 768, 1024 and 1440px. At enlarged text sizes prioritize reflow over numeric targets.

### UI-03

**Render the story as continuous prose while retaining message identity.** Reuse [NarrativeText](frontend/src/components/chat/NarrativeText.vue), [QuillTypingIndicator](frontend/src/components/chat/QuillTypingIndicator.vue), [useTypography](frontend/src/composables/useTypography.ts), [useChatWidth](frontend/src/composables/useChatWidth.ts) and [useChatMessages](frontend/src/composables/useChatMessages.ts).

| Presentation | Layout | Intended use |
| --- | --- | --- |
| Chronicle | Single column, passage spacing, subtle speaker treatment, no routine bubbles | Proposed default for long-form reading |
| Dialogue | Grouped turns with portraits and speaker names, quieter message backgrounds | Conversation-heavy sessions and familiar chat layout |
| Cinematic | Character artwork and stage with a readable foreground passage | Optional P2 extension in UI-11 |

- Persist a presentation preference independently of theme, font, width and italics. Keep Dialogue available to existing users. Decide how existing installs enter the new default before rolling it out.
- Keep stable message IDs and one source of truth for streams, alternatives, edits and errors. Reuse the sanitized GFX rendering path. Give wide content its own overflow handling. Avoid rendering a second hidden transcript.
- Align the composer and story along the same edges. Reconcile the outer width setting with the inner bubble cap. A user changing width should see predictable results in both modes.
- Keep speaker identity available without relying on color. Remove green presence dots for fictional characters. Show the latest available regeneration action and a compact alternative indicator such as “2 of 4”. Move timestamps and secondary actions into a focusable menu reachable by touch, hover and keyboard.
- Wire Copy with failure feedback. Preserve user edits and assistant alternatives. Only expose Delete or Bookmark when a working handler, appropriate confirmation and persistence are available. Track missing integrations in UI-09. Distinguish moving to an existing alternative from generating another.
- Anchor the first visible passage when older history is prepended. Follow new output only while the reader is near the bottom. Offer a return-to-latest action when they scroll up. Preserve the visible turn across drawer and presentation changes.
- Show the quill while waiting for the first token, retain Stop during generation, keep inline failure recovery and preserve the previous response after an aborted regeneration.

**Accept when** switching modes mid-session preserves the draft, selected alternative, visible turn and stream without another generation request. Load older messages without jumping to the bottom. Test a long narrative, short dialogue, a player monologue, GFX, edit cancellation, copying, failed generation, retry and aborted regeneration. Every visible action must produce a result or explain its disabled state.

### UI-04

**Make writing the primary action.** Update [ParchmentInput](frontend/src/components/chat/ParchmentInput.vue), [MoodChips](frontend/src/components/chat/MoodChips.vue), [ReplySuggestions](frontend/src/components/chat/ReplySuggestions.vue), [useSuggestionSettings](frontend/src/composables/useSuggestionSettings.ts) and ChatView.

- Use the chosen prose face, a quiet top rule, an expanding multiline draft and an obvious Send button. Display the active persona when known. Keep the existing keyboard behavior, including a newline shortcut, and avoid sending during IME composition.
- Replace the permanently expanded suggestion stack with one “Suggest a reply” entry point. Expose full replies, tone drafts and scene-specific tone generation inside. Honor disabled suggestions and the existing automatic-tone preference. Opening a menu alone should not trigger unexpected paid requests.
- Put both full suggestions and tone results into an editable draft. If the player already wrote something, offer to insert, replace or cancel. Ignore stale results after a session change. An error must leave the original draft intact.
- Example choices for the library scene include **Reassure her** — “You have nothing to apologize for.” **Ask directly** — “What are you hiding?” **Remain silent** — I return the letter without unfolding it. Use actual provider results in production.
- Keep Freeform as the baseline. Explore optional Say, Act and Narrate helpers that insert editable formatting. Treat OOC as a separate design question. Formatting alone cannot guarantee an instruction stays outside the fiction.

**Accept when** clicking a suggestion makes zero send requests, pressing Send once creates exactly one user turn, and cancelling suggestions preserves the draft. Verify empty and multiline inputs, keyboard and touch, a slow suggestion returning after navigation, disabled assistance, Stop and retry. Optional writing helpers do not block P0.

## P1 — Returning to the world

### UI-05

**Open Home on the story waiting for the player.** Start with [HomeView](frontend/src/views/HomeView.vue), [ContinueTaleSection](frontend/src/components/shared/ContinueTaleSection.vue) and [DiscoverSection](frontend/src/components/shared/DiscoverSection.vue).

```text
The Bannered Mare                          Search    Menu

[Scene artwork with a quiet area for text]
First Week at the College
“Please,” she whispered. “Don’t read that.”
Nerys Dren                              Continue story →

Other adventures                                View all
[Cover]       [Cover]       [Cover]       [Cover]

Meet someone new
[Portrait]    [Portrait]    [Portrait]    [Portrait]
```

- Lead with the most recent resumable session. Use the title once, character name, relative time, a short excerpt and one continuation action. Remove the generic greeting for returning players. Keep search reachable in the header.
- Use the existing optional `ChatResponse.preview` as plain text. A summary should read as a summary. Only quote actual dialogue. Avoid fetching every transcript or calling an LLM on Home.
- Present other adventures as covers without repeating the featured session. Retain access to the complete collection. Give character discovery a separate, quieter row.
- For a first visit, prioritize setup if required and offer character selection, creation or import. For an empty history with existing characters, offer to begin a tale. Distinguish loading, empty and failed requests.

**Accept when** one action resumes the correct session, a missing preview or image leaves a usable feature, and zero, one and many sessions have coherent layouts. Verify a long title, a deleted session, a first visit and keyboard access to every row.

### UI-06

**Use artwork to establish place.** Prototype with [candlekeep-library.png](frontend/src/assets/candlekeep-library.png) and [fantasy-tavern.png](frontend/src/assets/fantasy-tavern.png). Check [the tavern source note](frontend/src/assets/fantasy-tavern.txt) and confirm reuse rights before distributing art. Presence in the repository alone does not settle licensing.

1. Prefer explicit session artwork if supported.
2. Fall back to a character background if supported.
3. Use a suitable bundled environment where the player or existing metadata identifies a match.
4. Otherwise use the title, a quiet color field and an optional inset portrait.

Use the library for study, an inn for a meeting, a moonlit forest for travel or a neon skyline for a cyberpunk scene. Avoid inventing a location from the transcript. Keep the scene header in normal document flow at openings and chapter breaks. Use an opaque reading surface, responsive crops, restrained gradients and reserved image dimensions. Let players turn artwork off. Avoid remote image dependencies for the default local experience.

**Accept when** landscape, portrait-only, missing, failed and disabled artwork all yield legible titles and stable scroll positions. Test bright and dark images in both theme appearances. The first pass must work without a new API field. Track per-session uploads and storage separately if required.

### UI-07

**Make discovery feel like meeting a cast.** Start in [CharactersView](frontend/src/views/CharactersView.vue), [CharacterCard](frontend/src/components/discover/CharacterCard.vue), [CharacterListRow](frontend/src/components/discover/CharacterListRow.vue) and [CharacterDetailView](frontend/src/views/CharacterDetailView.vue).

- Prioritize portrait, name and one short hook such as “Nerys Dren · The Dunmer Apprentice”. Move tag clusters and longer descriptions into details. Reserve enough space for names, use deliberate focal crops and provide a fallback for absent artwork.
- Keep grid and list views, favorites, categories, search, sorting, import, creation and selection. Offer a compact filter summary and expose advanced filters on demand. Keep management actions discoverable for large local libraries.
- On the detail page, pair a portrait with a memorable authored line, scenario, available greetings and previous tales together. Distinguish “Begin a story” from resuming an existing session. Put editing, exporting, raw card inspection and deletion in a management menu where supported.
- Support keyboard focus and touch selection for anything available on hover. Preserve filters and scroll position when returning from details.

**Accept when** a player can find a character, compare greetings, begin a new tale or reopen an old one without guessing which action creates a session. Verify missing descriptions, long names, no greetings, multiple sessions, bulk selection and narrow layouts.

### UI-08

**Organize navigation around player intent.** Reuse current routes and [router definitions](frontend/src/router/index.ts). Proposed labels are copy decisions, not database renames.

| Group | Destinations |
| --- | --- |
| Play | Home, My Tales (Sessions), Characters (Discover), Bookmarks |
| World building | Lorebooks, Memories (Data Bank), Personas |
| Workshop | Connections, loadouts, providers, models, model families, presets, prompt templates, fragments and generation logs |
| Settings | Appearance, reading preferences, language and application behavior |

Keep favorites close to Play. Make loadout and persona selection available during setup and inside the active session. Preserve direct settings links and existing redirects. If Workshop groups links to existing settings tabs, retain a single underlying editor for each entity. Keep operational errors obvious even while technical controls are tucked away.

**Accept when** desktop and mobile expose the same destinations, existing deep links still work, selected states identify the current route and keyboard users can move from a story to configuration and back. Verify labels in all five locales.

## P2 — Story tools

### UI-09

**Consult the world without leaving the conversation.** Extend [ChatDrawer](frontend/src/components/chat/ChatDrawer.vue), which currently exposes Character, Settings, Session and Logs. Reuse its existing overlay behavior and preserve model overrides, task model, loadout, persona, rename, deletion and debugging.

- Put character, active persona, known location, relevant lore, remembered facts and saved moments within reach. Scope data to the active session and clearly distinguish authored facts from generated summaries. Omit unavailable fields.
- Let the player read an excerpt or reference, then return to the same draft and passage. Preserve keyboard focus, close on Escape and prevent background interaction while modal.
- Inspect the contract and real handlers for message bookmarks and deletion. Record which operations persist, how an excerpt maps to its source turn and what happens after edits, alternatives or deletion. Treat missing operations as explicit backend work.
- When supported, show a margin ribbon for saved passages and a source link in Bookmarks. Keep favorite characters, saved sessions and individual excerpts distinct. Expose removal on keyboard and touch.

**Accept when** references do not leak across sessions, closing the drawer preserves reading position and all existing session operations remain reachable. Verify add, reload, jump, remove and failure recovery against persistent data before checking off saved passages. Record a separate blocker if the API cannot support them.

### UI-10

**Give long tales chapters and a way back in.** A player should be able to insert a titled divider at a stable turn and jump to it from a chapter index.

```text
                         ✦
                     Chapter IV
                A Debt Left Unpaid
                  Riften · Midnight
```

- Define whether chapters belong to a session or branch, how they anchor to messages and how renaming, reordering, deletion, alternative selection and export behave. Decide how to reach anchors outside the currently loaded page.
- Allow a title alone. Location, time and artwork are optional. Reserve the large treatment for true breaks.
- Offer “Previously…” on return with a skip action. Prefer an existing summary with known scope and freshness. Make new generation explicit, cancellable and failure-tolerant. A recap must never prevent resuming or silently rewrite the transcript.

**Accept when** chapter anchors survive reload, older-page navigation and ordinary edits. Test missing anchors, no summary, stale summary, interrupted generation and returning to the exact passage. Verify chapter operations preserve story text.

### UI-11

**Offer Cinematic as a third presentation.** Use scene artwork, an optional portrait or expression sprite and a high-contrast dialogue area. Allow a player to focus on the latest exchange and open full history. Make the currently speaking character clear through text. Preserve the composer and Stop button.

Reuse the same messages, streaming lifecycle and controls as Chronicle. Standard portrait cards should work without expression sprites. Fall back to Dialogue when assets are unavailable or the user chooses a simpler layout. Do not require a new image generation service.

**Accept when** long narrative responses remain readable, history is accessible, switching modes keeps the draft and selected response, and missing assets, reduced motion and small screens have usable fallbacks.

## P3 — Optional extensions

### UI-12

**Explore alternate histories without losing the original.** Existing response alternatives provide a starting interaction. A persistent branch also needs its own continuation, ancestry and retrieval rules.

- Prototype “Branch from here” on a chosen turn. Show the source tale, branch point and selected alternative before creating a named continuation.
- Define storage, inherited history, branch-specific memory, prompt context, summaries, chapter anchors, bookmarks, exports and deletion semantics. Decide how a branch behaves if its source changes.
- Keep the original reachable and unchanged. Make the active timeline unmistakable before sending a message. Review failure and cancellation paths before enabling writes.

**Accept when** two continuations can diverge, reload and resume independently. Verify prompt isolation, source preservation, failed creation and deletion behavior with integration tests. A visual timeline alone does not complete this item.

### UI-13

**Offer optional environmental sound.** Consider a fireplace, quiet tavern, rain, forest, library or distant thunder. Start silent and require intentional playback. Provide obvious mute, stop and volume controls, remember preferences locally and define behavior on navigation, backgrounding and device interruption.

Use cleared local assets with recorded provenance. Load only on demand. No scene information should depend on sound. A missing file or blocked playback must leave the story usable.

**Accept when** a fresh visit is silent, sound starts only after user action, changing tales never layers two tracks and mute works immediately. Verify unavailable audio, playback rejection and navigation away.

## Implementation boundaries

Follow [root instructions](AGENTS.md), [frontend instructions](frontend/AGENTS.md) and [frontend testing guidance](frontend/TESTING.md). Keep Vue, TypeScript, Tailwind, DaisyUI, Pinia, the typed API client and MSW. Reuse existing components before introducing wrappers.

1. **API and schema.** P0 layout and writing changes can use the current contract. Check [generated types](frontend/src/api/schema.d.ts) and [mock handlers](frontend/src/mocks/handlers.ts) before assuming any new field or operation. For backend work read [backend instructions](backend/AGENTS.md). After router or schema changes run `scripts/openapi.sh` at the root, then `bun run api:gen` in `frontend/`. Update fixtures and handlers alongside the contract. Never hand-edit generated types.
2. **Composables.** Keep generation, cancellation, history, regeneration and alternatives in useChatMessages. Keep preference persistence in a composable or store. Derive temporary layout from route and space. Separate reading preferences from story data.
3. **Components.** Possible extractions include ReadingLayout, MobileNavigation, StoryPassage, SceneHeader, ChapterDivider and StoryCover. Add ChronicleView, DialogueView or CinematicView only where layout differences warrant them. Share event handlers and sanitized text rendering. Keep ChatDrawer and ParchmentInput unless their responsibilities actually change.
4. **Views and routing.** Let ChatView own the session lifecycle and compose one active presentation. Avoid separate routes or duplicate message requests for purely visual modes. Keep Library and Workshop on shared navigation.
5. **Design system.** Use [main.css](frontend/src/assets/main.css), [themes.css](frontend/src/assets/themes.css) and existing token utilities. Use AppIcon, established overlays and input primitives. Keep Newsreader, Literata, Inter and the wordmark configurable through existing mechanisms. Mirror new English copy into German, Spanish, French and Portuguese with matching placeholders.

### Decisions to record before rollout

| ID | Decision | Proposed starting point | Resolve with |
| --- | --- | --- | --- |
| D-01 | First experience for current users | Chronicle for new installations. Preserve an explicit preference and offer existing users a visible switch. | UI-03 |
| D-02 | Full reply selection | Draft first, explicit Send. Document the change from immediate sending. | UI-04 |
| D-03 | Scene art ownership | Begin with cleared bundled art and a text-only fallback. Assess uploads separately. | UI-06 |
| D-04 | Navigation vocabulary | Test My Tales, Characters, Memories and Workshop against current labels while keeping URLs. | UI-08 |
| D-05 | Saved passages and destructive actions | Verify real handlers and permissions before surfacing controls. | UI-03, UI-09 |
| D-06 | Long-term story data | Define chapter anchors, summary scope and timeline ownership before migrations. | UI-10, UI-12 |

## Verification

### Release verification

- Frontend checks passed, including format, lint, native TypeScript, production build, 492 unit and component tests with coverage, and 58 Chromium end-to-end tests across desktop and mobile profiles.
- The running MSW app kept the composer and gallery actions in view at 24px text size. The reader loaded all six palette families in light and dark appearance plus the Custom theme. Gallery actions were checked at 320, 390, 768, 1024 and 1440px.
- All five locales contain the same 778 keys and interpolation placeholders.
- Backend checks passed, including Ruff, Basedpyright, 1,172 unit tests, 11 PostgreSQL integration tests, migration replay, and a clean Alembic schema drift check. The saved-passage, chapter and branch migrations were verified on an isolated database.
- Physical soft-keyboard testing, screen-reader testing and a live provider pass remain manual verification. Audio files were checked for decoding, duration, levels and browser playback controls. Listening review remains open.
- The mock app does not require migrations. Apply the checked-in migrations before using this revision with a regular backend database.

### Browser matrix

Record observed results for each affected milestone in the delivery log. The following checks are pending for the proposed UI. The earlier audit supplies baseline evidence only.

| Check | Exercise | Pass condition |
| --- | --- | --- |
| V-01 · Narrow phone | 320px and 390 × 844, portrait and landscape | No clipped actions, hidden navigation, overlapping controls or page-wide horizontal scrolling |
| V-02 · Tablet | 768px and 1024 × 844, resize with drawers open | No double navigation squeeze. UI-02 sample width targets pass. |
| V-03 · Desktop | 1440 × 900 and a wider window, pinned and unpinned | Stable column, aligned composer, predictable width changes and no stretched prose |
| V-04 · Type and color | 14, 18 and 24px root size, browser zoom, alternate fonts, italics, all built-in light/dark themes and Custom | Text reflows and controls, focus, errors and excerpts remain readable over every surface |
| V-05 · Input and access | Keyboard only, screen reader, reduced motion, real touch device and soft keyboard | Logical order, visible focus, named controls, modal focus restoration, reachable Stop and no hover-only operations |
| V-06 · Conversation | Long MSW scenario, load more, edit, switch alternatives, scroll up, open drawer, change presentation | Same passage and draft remain visible. No duplicate request or replay of history animations. |
| V-07 · Generation | First-token delay, stream, Stop, cancelled regeneration, retry, empty or filtered answer, provider outage | Useful feedback, recoverable errors, preserved prior content and no unintended send |
| V-08 · Data extremes | Empty history, first visit, missing image, failed image, long names, no preview, many sessions and all five locales | Useful fallback, accurate labels, no invented content or stranded user |
| V-09 · Session isolation | Switch tales while suggestions or references are loading, then navigate back | No stale draft, reply, lore or model state crosses into another tale |
| V-10 · Persistence | Reload settings, bookmarks, chapters and branches as applicable | Only supported operations appear. Persistent changes survive reload and match the correct story. |

### Automated and manual checks

Run the mock server from the repository root with `just fe-mock`. Use `localhost:5173` for MSW. Check it with `just status` and stop the frontend you started with `just fe-stop`. Do not treat a fixture response as evidence of production persistence.

For implementation changes, add focused Vitest and Vue Test Utils coverage for the relevant behavior. Use MSW for success, stale requests and failures. Test derived sidebar state, draft replacement, keyboard handling, pagination anchors and mode changes. Use a browser for actual layout, viewport and focus checks. Run the frontend gates from `frontend/`.

```sh
bun run check
bun run test:coverage
bun run build
```

For any backend work, also run the applicable backend checks and verify generated contract changes. Keep screenshots of the same fixture before and after at 390px, 1024px and 1440px. Record viewport, palette, font size, test outcomes and outstanding device gaps. Avoid real private transcripts in shared evidence.

### Delivery log

Append a row per change or verification pass. A milestone closes when all its delivery items are verified, relevant browser checks have evidence and unresolved scope is recorded.

| Date | ID | Owner | Status | Commit or baseline | Evidence and next action |
| --- | --- | --- | --- | --- | --- |
| 2026-12-28 | Review | Codex | Complete | `d56813c` | Source review, Chromium mock baseline and separate layout concept. Begin UI-01 and UI-02. |
| 2026-12-28 | UI-01 | Codex | Verified | Reading layout commit | Production build and checks, 471 unit tests with coverage, 38 Chromium and mobile Chromium tests including pinning, focus and streaming. |
| 2026-12-28 | UI-02 | Codex | Verified | Responsive layout commit | Build, checks and 471 unit tests passed. Chromium and mobile emulation passed width and clipping checks at 320, 390, 768, 1024 and 1440px. Physical soft keyboard testing remains in V-05. |
| 2026-12-28 | UI-03 | Codex | Verified | Chronicle commit | Chronicle is the default when no presentation preference exists. 473 unit and 42 browser tests passed. Verified copying, alternatives, reading position, draft retention and stream cancellation. Message bookmark and delete persistence remain in UI-09. |
| 2026-12-28 | UI-04 | Codex | Verified | Composer commit | 473 unit tests and 44 browser tests passed. Suggestions became editable drafts, existing text could be inserted after or replaced, and sending required an explicit action. Drafts survive tale switching while the view is open. |
| 2026-12-28 | UI-05 | Codex | Verified | Home commit | 475 unit tests, checks and build passed. Verified search and resume in the 390px MSW view. Home searches the loaded preview and uses text covers until UI-06. |
| 2026-12-28 | UI-06 | Codex | Verified | Scene artwork commit | Original archive illustration generated for this project and shipped as a 94 KiB WebP. Browser-local choice, text-only fallback and per-tale isolation verified. The Nerys mock opts in by default. 476 unit tests and 46 browser tests passed. |
| 2026-12-28 | UI-07 | Codex | Verified | Character gallery commit | 480 unit tests and 46 browser tests passed. Existing card greetings can be previewed, with the existing default used when creating a tale. Prior tales use the character filter. Gallery filters and scroll restore on return. |
| 2026-12-28 | UI-08 | Codex | Verified | Workshop navigation commit | Play and World building links share the sidebar and mobile drawer. Workshop links to existing editors and adds a direct Logs link. 480 unit tests and 48 browser tests passed. |
| 2026-12-28 | UI-09 | Codex | Verified | Saved passages commit | Added durable message bookmarks and the scene notes drawer. Browser tests verify save, reload, source jump and removal. PostgreSQL migration and drift check passed. Passage deletion remains intentionally unavailable and no location is inferred. |
| 2026-12-28 | UI-10 | Codex | Verified | Chapter anchors commit | One chapter label per passage, ordered by the passage timeline. Chapter edits leave text intact. Returning after at least 24 hours can show the existing saved preview without new generation. Chapter browser workflow, 487 frontend tests, 1,171 backend tests and migration checks passed. |
| 2026-12-28 | UI-11 | Codex | Verified | Cinematic view commit | Shows the latest two turns with an optional scene illustration and portrait. Full history is available on demand and opens automatically for passage links. The draft and message state are shared. 488 unit tests and 54 browser tests passed. |
| 2026-12-28 | UI-12 | Codex | Verified | Tale branches commit | Transactionally copies the transcript and chapter labels through the chosen turn, optionally substituting a selected alternative. Preserves chapter order and model axes. Bookmarks, chat-scoped memories and subsequent turns are independent. PostgreSQL verifies parent deletion preserves the branch. Branch browser workflow, mock reload, 489 frontend and 1,172 backend unit tests passed. |
| 2026-12-28 | UI-13 | Codex | Verified | Ambience commit | Rain and hearth are original environmental sounds generated with Sound for this project. Bundled MP3s use a crossfaded loop and load only on request. Includes volume, mute, and stop. Playback stops on tale changes, navigation, backgrounding, or interruption. 58 browser tests passed. |
| 2026-12-28 | UI-08 follow-up | Codex | Verified | Direct navigation commit | Loadouts, Prompts, Presets and Connections open their lists from the sidebar and mobile menu. Prompts keeps Templates and Fragments together. The existing Workshop URL still opens the original index. |
| 2026-12-28 | Session layout follow-up | Codex | Verified | Session workspace commit | Frontend checks and build, 492 unit tests with coverage, and 62 desktop and mobile Chromium workflows. Verified responsive rails, keyboard focus, saved passage jumps, and preservation of draft, reading mode and scroll when toggling Zen. |
| 2026-12-28 | Navigation follow-up | Codex | Verified | Compact session navigation commit | Production build, frontend checks, 492 unit tests with coverage and 64 Chromium workflows. Verified identical destinations and order in the library and session, the active route marker, and opening the menu across viewport sizes. |
| 2026-12-28 | Scene tools overlay | Codex | Verified | Scene tools overlay commit | Frontend checks and production build, 492 unit tests with coverage and 66 Chromium workflows. Compared individual lines and composer positions before, during and after opening and switching tabs at 390, 1440 and 2200px. Verified that the wide-screen panel leaves the composer clickable. |
| 2026-12-28 | Reading measure follow-up | Codex | Verified | Reading measure commit | Measured the Nerys mock fixture at 82 median characters per full line with the old Cozy width and 69 at 32rem. Checked the same default width across presentations and Zen, larger text and saved presets. The production build, 492 unit tests with coverage and 68 browser tests passed. |
| 2026-12-28 | Turn presentation follow-up | Codex | Verified | Chronicle and Chat Style commit | Production build, 493 unit tests with coverage and 70 Chromium workflows. Verified style selection in both directions, passage menu geometry and keyboard focus, player attribution after changing persona, regeneration and bookmarks. |
| 2026-12-28 | Artwork-led Cinematic follow-up | Codex | Verified | Cinematic stage commit | Production build, 493 unit tests with coverage and 70 Chromium workflows. Verified the full-height backdrop and margin portrait at 1440px, the compact portrait and composer at 390px, history controls and missing-image fallback. |
| 2026-12-28 | Illustrated turns follow-up | Codex | Verified | Independent Scene art commit | Production build, 495 unit tests with coverage, and 70 Chromium workflows. Verified migration, current persona and character panels, the same 576px Cozy text measure in illustrated Dialogue, compact portraits on phones, and independent history controls. |
| 2026-12-28 | Illustrated history and width follow-up | Codex | Verified | Portrait and width presets commit | Verified portraits on earlier Dialogue turns, Narrow migration, and Full filling the conversation pane. At 1280px, Cozy, Wide and Full yielded 576px, 720px and 790px of illustrated prose. At 1440px, Full used the 995px available panel and yielded 815px of prose. |
| 2026-12-28 | Dialogue portrait insets | Codex | Verified | Inset portraits commit | Production build, 495 unit tests with coverage and 70 Chromium workflows. Verified left/right insets, full-width lines below each image, the loaded default portrait, and responsive previews at 1440px and 390px. |
| 2026-12-28 | Portrait blend and default width follow-up | Codex | Verified | Portrait edge and width commit | Production build, 495 unit tests with coverage and 70 Chromium workflows. Verified a fresh browser fills the pane, migrated Narrow stays Cozy, and the soft portrait edge preserves wrapped prose. At 1440px, the portrait widths are approximately 154px, 185px and 234px in Cozy, Wide and Full. |

## Turn presentation follow-up

**UI-03 follow-up.** Chronicle reads as a continuous scene while preserving the turns that support editing, regeneration, alternatives, bookmarks and branching. Opening passage actions leaves the reading width and passage position in place.

| Reference | What the implementation or documentation shows | Design implication |
| --- | --- | --- |
| SillyTavern | Flat, Bubbles and Document are display styles. Document de-emphasizes avatars, timestamps and older turn controls. The message formatter distinguishes quoted passages inline, and editing, swipes and other actions operate on individual messages. | Keep the turn model and use a light visual cue for authorship. Render quotation and emphasis within the prose. [Display styles](https://docs.sillytavern.app/usage/core-concepts/uicustomization/) · [Chat controls](https://docs.sillytavern.app/usage/chatting/) · [Message formatter](https://github.com/SillyTavern/SillyTavern/blob/release/public/script.js#L1844) |
| Xoul | Its interface guide documents actions on individual speech bubbles. Roleplay and Novel are response instructions. The documented character-focused format uses asterisks for narration and quotes for speech. | Keep display style independent from prompt style. Long replies can read as prose while keeping a per-turn menu. [Chat interface and response styles](https://xoul-ai-official-documentation.gitbook.io/xoul.ai-official-guide/navigation-and-information/navigation-and-interfaces/chat-interface) |
| AI Dungeon and NovelAI | AI Dungeon distinguishes Do and Say with icons while Story inputs and AI outputs share the same visual flow. NovelAI offers optional inline speech highlighting. | Small cues and readable prose can coexist. Keep distinguishing player turns enough to find and edit them. [AI Dungeon Actions](https://help.voyage.io/faq/what-are-adventures) · [NovelAI speech highlighting](https://docs.novelai.net/en/text/editor/#highlight-speech) |

The Chronicle revision removes the repeated visible character labels from replies after the opening. Dialogue uses bubbles, and Cinematic keeps the portrait and stage. All three views use the same prose renderer. [Turn component](frontend/src/components/chat/MessageBubble.vue) · [Prose renderer](frontend/src/components/chat/NarrativeText.vue)

### Delivery checklist

- [x] **Chronicle turn hierarchy.** Player turns use a subtle margin rule and a **You** marker. Model replies use the same prose typography. The opening reply shows its character name and later replies retain an accessible name. The text retains its own speaker cues.
- [x] **Contextual controls.** The latest eligible reply shows **Regenerate** and any available alternatives. Earlier passages keep their actions and alternatives in a compact menu that works with keyboard and touch. Escape closes the menu and returns focus. Opening the menu leaves the passage in place.
- [x] **Preserve authorship.** Keep **Writing as** in the composer and **You** on past player turns. The message contract stores a role and content. Historical persona names would need a per-turn snapshot. SillyTavern retains the original attribution when a persona changes mid-chat. [Message contract](backend/src/chat_message/schemas.py) · [SillyTavern Personas](https://docs.sillytavern.app/usage/core-concepts/personas/)
- [x] **Chat Style setting.** Offer Chronicle, Dialogue and Cinematic in Settings → Interface with a short description of each. The session and settings read and write the same saved preference.

## Artwork-led Cinematic follow-up

- [x] **UI-11 follow-up** — Use the selected scene artwork as a full-height backdrop. On wide layouts, place the main character portrait in the spare margin beside the reading column. On narrow layouts, show a compact illustrated header. Keep the same reading width, composer, and on-demand full history.
- [x] **Preview the artwork with a representative fixture.** The Nerys mock tale uses an original [Nerys portrait](frontend/public/mock/nerys-portrait.webp) with the existing archive scene. Live tales continue to use their character art and scene artwork selection. Without a scene image, the stage uses the current theme.
- [x] **Presentation split.** The standalone Cinematic choice has been replaced by the [Scene art and focus controls](#illustrated-turns). Chronicle stays the default for a fresh browser. Existing Cinematic choices migrate with their art and focus enabled.

The reference screenshot is from the RPG Companion extension for SillyTavern. Its illustration beside the transcript motivated the stage composition. The extension's RPG stats and dice belong to its own interaction model. [Original post](https://www.reddit.com/r/SillyTavernAI/comments/1o6jhfm/rpg_companion_extension_for_sillytavern/) · [RPG Companion extension](https://github.com/SpicyMarinara/rpg-companion-sillytavern)

<details>
<summary>Mock portrait prompt</summary>

Generated with the built-in ImageGen tool and exported as a 660 × 880 WebP for the mock fixture.

> Create one original portrait illustration to serve as the portrait for Nerys Dren, a mock character in an immersive fantasy collaborative fiction web app. Vertical portrait around 3:4, designed for both an arched portrait frame and small avatar crops. A young adult female ash-gray elf apprentice scholar, pointed ears, dark black-brown hair pinned into a loose coil, a few strands loose, dark red-brown eyes, thoughtful shy expression and strength, wearing layered charcoal and weathered navy wool robes with restrained hand-stitched gold detailing, carrying one well-worn muted russet book. Face in upper third, centered, chest and arms visible, portrait framed from waist up, clean silhouette, eye contact just off camera. On the edge of an old snowy collegiate archive, soft cool daylight and a touch of amber reflected candlelight, blurred deep blue-gray carved stone behind her, believable textures. Fantasy illustrated realism, softly painterly book-cover quality with legible details at small size. Design an original character appearance and costume. No game screenshots, no replicas of existing characters, no iconography, no text, no UI, no logo, no border. The subject should have enough space above head and beside shoulders to work within an arch.

</details>

## Illustrated turns

**UI-03 / UI-11 follow-up.** **Chronicle** and **Dialogue** set the reading style. **Scene art** is an independent toggle beside the style selector and in Settings → Interface. The scene artwork picker in Scene tools chooses the backdrop. **Focus on exchange** and **Show history** control the transcript independently of artwork.

SillyTavern exposes Visual Novel Mode as a toggle. Ren'Py's side images can represent the speaking character or the player character and its NVL mode supports a continuous text presentation. Use the relationship between portrait and turn without copying either interface. [SillyTavern Visual Novel Mode](https://docs.sillytavern.app/usage/user-settings/visual-novel/) · [Ren'Py side images](https://www.renpy.org/doc/html/side_image.html) · [Ren'Py dialogue and narration](https://www.renpy.org/doc/html/dialogue.html)

| Reading style | Scene art off | Scene art on |
| --- | --- | --- |
| Dialogue | Compact bubbles with the existing speaker labels. | Illustrated panels throughout the visible transcript. A small player persona portrait sits inside the leading edge and the character portrait inside the trailing edge. The prose wraps beside each inset and returns to the full text width below it. Portraits load as their turns approach the viewport. Insets scale with the prose column, so choosing Wide or Full enlarges the portraits even at the same viewport size. They use at most 30% of the column and cap at 13rem. A soft edge blends each portrait into the panel while leaving the face sharp. |
| Chronicle | The continuous prose layout and its quiet player-turn markers. | Keep portrait art in the scene margin or the opening scene header. Avoid repeating large portraits on each paragraph or turn. Leave both authors' text on the same column. |

### Delivery checklist

- [x] **Keep text width stable.** Cozy and Wide use 32rem and 40rem text columns where space allows. Full expands the panels to the available conversation width. Reserved portrait dimensions prevent a reflow on image load. The inset is smaller on phones, and lower lines of long turns reclaim the entire measure. [WCAG reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html)
- [x] **Keep portraits readable and honest.** The fade and blur are confined to the portrait edges inside the opaque panel. Built-in light and dark palettes measured at least 6.57:1 for the checked prose colors on that surface. A missing portrait leaves the name and actions readable. Illustrated player turns retain **You** and use the active persona image as session art. The latest player turn identifies the active persona separately with **Writing as**. [WCAG contrast technique G18](https://www.w3.org/WAI/WCAG21/Techniques/general/G18)
- [x] **Preserve choices.** Existing Cinematic preferences migrate to Chronicle with Scene art and exchange focus enabled. Users with Dialogue or Chronicle selected keep their style. Browser checks cover style and artwork persistence, history independent of artwork, wide and narrow layout, and opening Scene tools around prose.

### Default player portrait

The [default player portrait](frontend/public/portraits/default-persona.webp) appears in illustrated player turns and Persona cards when no custom image is available. The fallback is visual. It leaves the persona and its saved artwork fields unchanged.

<details>
<summary>Default player portrait prompt</summary>

Generated with the built-in ImageGen tool and exported as a 400 × 480 WebP.

> Create an original, neutral fallback avatar for the player persona of a medieval fantasy roleplaying writing app. One unidentified adult traveler in a simple charcoal-brown hood and layered travel cloak, face mostly in gentle shadow with an understated nose and chin, no visible age, gender markers, facial hair, race markers, weapons, or emblems. Tight head-and-shoulders composition, centered with balanced clearance for square or circular crop, silhouette especially clear at 48 pixels. Warm, low candlelight rims the hood, a subtle chestnut and parchment-brown softly blurred background. Natural hand-painted book illustration in muted warm earth colors, understated and legible, no text, no borders, no icons, no UI, no recognizable existing character. Portrait crop slightly taller than wide, eye level.

</details>

## Research and references

- [SillyTavern — Visual Novel mode](https://docs.sillytavern.app/usage/user-settings/visual-novel/) shows how a distinct presentation can use existing character art or sprites. This informs UI-11 and its fallback behavior.
- [NovelAI — Editor](https://docs.novelai.net/en/text/editor/) integrates writing, generation, contextual tools and branching edit history. This informs UI-03, UI-04 and UI-12. Its history model is a reference, not evidence that this repository supports branching.
- [W3C — Understanding Visual Presentation](https://www.w3.org/WAI/WCAG21/Understanding/visual-presentation) explains adjustable reading conditions, line length and spacing under WCAG 1.4.8, Level AAA. The proposed 60–75 character target is a design choice. Passing this tracker alone does not establish accessibility conformance.
- [Frontend design system](docs/architecture/frontend/design-system.md), [main screens](docs/architecture/frontend/main-screens.md) and [mock harness](docs/architecture/frontend/mock-harness.md) provide project context. Check the current source when documentation and behavior differ.
