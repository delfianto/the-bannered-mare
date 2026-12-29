# Main Screens

The client is a single-page application (SPA) built around routed views defined in
[router/index.ts](https://github.com/delfianto/the-bannered-mare/blob/main/frontend/src/router/index.ts),
each covering a feature of the app. Detail and edit pages for connection resources are under
`views/settings/`.


## 1. Home Dashboard (`HomeView.vue`)

- **Route**: `/`
- **Role**: The landing page.
- **Key Elements**:
  - **Setup Prompt**: `SetupPromptBanner` prompts first-run users to open the setup wizard when no ready profile exists.
  - **Continue Your Tale**: A row of recent chat sessions loaded from the API.
  - **Discover**: Character cards to open or start a chat, plus a `SearchBar`.
  - **Empty State**: A prompt to create the first character when none exist yet.


## 2. Chat Workspace (`views/chat/ChatView.vue`)

- **Routes**: `/chats` and `/chats/:chatId`
- **Role**: Main chat screen.
- **Key Features**:
  - **Session List**: `ChatSessionList` in a side column; selects the first session automatically when none is in the route.
  - **Dialogue Panel**: `MessageBubble` list with a `QuillTypingIndicator` while generating. Supports editing, regenerating, and swiping through alternative responses. Messages stream over SSE (see [Backend Connection](backend-connection.md)).
  - **Chat Header**: `ChatHeader` displays the character and title (props `character`, `sessionTitle`) and emits `back` / `openMenu`. The per-session **profile picker** (applying a different model, template, and preset loadout to the active chat) is in the chat drawer's **Settings tab** (`ChatDrawerSettingsTab.vue`, which emits `chooseProfile` / `applyProfile`), opened from the header's menu button. `ChatView.vue` owns `drawerOpen` and handles `applyProfile`.


## 3. Characters / Discover (`CharactersView.vue`)

- **Route**: `/characters`
- **Role**: Browses and manages the character library.
- **Key Functions**:
  - **Filtering & Searching**: `useLibraryFilters` filters and sorts the fetched characters client-side (search, category, sort, grid/list view mode).
  - **Grid / List**: Renders `CharacterCard` (grid) or `CharacterListRow` (list) with a `DiscoverHeader`, `FilterBar`, and `CategoryPills`.
  - **Selection & Bulk Actions**: A multi-select mode with a `BulkActionBar` and delete confirmation.
  - **Start a Tale**: Uses `useCreateChat`; if multiple profiles exist, a `ProfilePickerModal` asks which loadout to use.


## 4. Character Detail & Creator

- **`CharacterDetailView.vue`** (`/characters/:id`): Read-only character sheet fetched by id, showing the avatar and narrative fields with a "start a tale" action.
- **`CharacterCreateView.vue`** (`/characters/create` and `/characters/:id/edit`): Character creator and editor, tabbed across **Character**, **Behavior**, and **World** (`CharacterTab` / `BehaviorTab` / `WorldTab`) with a `CharacterPreview` powered by `useCharacterForm`. In edit mode it also loads the character's lorebook entries.


## 5. Connections Manager (`ConnectionsView.vue`)

- **Route**: `/connections`
- **Role**: Hub for model infrastructure. Tabs are selected via the `?tab=` query param.
- **Tabs**:
  - **Providers** (`ProvidersTab`): Configure API endpoints, env-var status, live model sync, and local load/unload (OpenAI, Anthropic, Google, OpenRouter, xAI, Ollama, LM Studio, OpenCode Zen, OpenCode Go, Custom).
  - **Models** (`ModelsTab`): Manage canonical models, their resolved capability profiles, upstream availability badges, and provider routes.
- Prompt-side configuration (presets, templates, fragments) is on the **Loadouts** page. Editing a row opens a detail view under `views/settings/` (see §10).


## 6. Loadouts / Profiles (`ProfilesView.vue`)

- **Route**: `/loadouts`
- **Role**: Manages roleplay "profiles" (loadouts) and the prompt-building resources they compose. Tabs via `?tab=`.
- **Tabs**:
  - **Profiles** (`ProfilesTab`): Named loadouts bundling a model, template, preset, persona, and an optional task model.
  - **Personas** (`PersonaTab`): The user's own roleplay identities (name and description), moved here from Settings alongside the other loadout pieces.
  - **Presets** (`PresetsTab`): Inference-parameter sets (temperature, penalties, …).
  - **Templates** (`TemplatesTab`): Prompt templates (component order, system template, history limits).
  - **Fragments** (`FragmentsTab`): Reusable prompt fragments (system, NSFW, jailbreak, instruction, context).


## 7. Lorebooks (`LorebooksView.vue`)

- **Route**: `/lorebooks`
- **Role**: Manage lorebooks and their keyword-triggered lore entries. Provides inline lorebook create/edit and entry create/edit/delete (`LoreEntryCard`, `LoreEntryForm`) backed by `useLorebooks`.


## 8. Data Bank / Memory (`MemoryView.vue`)

- **Route**: `/memory` (labeled "Data Bank" in navigation)
- **Role**: Manage the RAG data bank and test retrieval.
- **Key Functions**:
  - **Data Bank Entries**: CRUD over entries with a scope filter (all / global / character / chat), via `useDataBank`.
  - **RAG Search**: Runs a semantic search (`POST /api/rag/search`) and lists retrieved chunks annotated with similarity scores; also surfaces the indexed-chunk count from `/api/rag/status`.


## 9. Bookmarks (`BookmarksView.vue`)

- **Route**: `/bookmarks`
- **Role**: A saved-items view collecting bookmarked characters, sessions, and messages (via `useBookmarks`), with an empty state when nothing is bookmarked.


## 10. Settings & Detail Views (`views/settings/`)

- **`SettingsView.vue`** (`/settings`): App settings with **Interface**, **Logs**, and **About** tabs. (Persona management moved to **Loadouts**; see §6.)
- **Detail / edit pages** opened from Connections and Loadouts rows:
  - `ProviderView.vue` (`/settings/providers/:id`): provider credentials, model sync, and load/unload actions (see [LLM Harness](llm-harness.md)).
  - `ModelView.vue` (`/settings/models/:id`): edits a model's capability summary, routes, and inference parameters. There is no `/settings/models/create` route; new models are created in `ModelCreateModal.vue`.
  - `TemplateView.vue`, `FragmentView.vue`, `PresetView.vue` (`/settings/templates|fragments|presets/:id`): edit a prompt template, fragment, or preset.

> The legacy `/persona` route redirects to `/loadouts?tab=personas`.


## 11. Setup Wizard (`SetupWizardView.vue`)

- **Route**: `/setup`
- **Role**: Guides new users to a working first profile.
- **Steps**:
  - **Provider readiness**: Confirms at least one provider/model is available.
  - **Create a profile**: Either build one manually or import a SillyTavern preset (`ImportPresetModal`); can quick-create a persona inline when none exists.
  - **Done**: Confirmation before returning to the app.
