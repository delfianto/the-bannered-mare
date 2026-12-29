# Core Components

This page covers the frontend component layout: Vue 3 components styled with Tailwind CSS and
DaisyUI 5 classes.


## 1. App Shell and Navigation Layout

### `AppShell.vue` and `AppSidebar.vue`

- **`AppShell.vue`**: The root layout, a flex row containing `AppSidebar` and a `<main>` scroll container that renders the active `<RouterView />`.
- **`AppSidebar.vue`**: The fixed left navigation rail. It collapses and expands between a 68px icon rail and a 260px panel; `useSidebar()` stores the state, and clicking the brand flame button toggles it.
- **Sidebar Actions**:
  - Lists the main navigation links: **Home**, **Sessions** (`/chats`), **Discover** (`/characters`), **Lorebooks**, **Data Bank** (`/memory`), **Bookmarks**, **Connections**, and **Loadouts** (`/loadouts`, the profiles page).
  - Displays the app name as the **Brand Wordmark** in `font-cinzel` (the `font-medieval` BlackChancery face is used elsewhere for the wordmark).
  - Shows a **Favorites** list of recent bookmarked sessions with avatars linking directly to each chat.
  - Includes the **Settings** link and **Theme Switcher** in the footer, wired to `useTheme().toggleTheme()`. When expanded it renders an `AppToggle` (DaisyUI `toggle`); when collapsed it renders an icon button.


## 2. Message and Narrative Rendering

### `MessageBubble.vue`

- **Role**: Renders user and assistant message bubbles, including inline editing, per-message actions, and swipe arrows with an alternative-count badge on assistant replies.
- **Narrative Rendering**: Delegates message text to `NarrativeText.vue`, which splits content with a regex into typed nodes instead of parsing Markdown: `*action*` (asterisk-wrapped stage directions), `"dialogue"` (quoted speech), plain narration, `break` paragraph gaps, and `gfx` blocks (model-drawn HTML cards wrapped in `<!-- GFX_START -->…<!-- GFX_END -->` markers). Each node type gets its own styling. Regular text renders through standard Vue template bindings; each `gfx` block is sanitized with `DOMPurify.sanitize` (using a presentational tag and attribute allowlist matching the backend's `nh3` config) and injected with `v-html`.
- **Note**: `markdown-it` is still listed as a dependency, though the chat renderer does not use it. `dompurify` is actively used to sanitize the `gfx` HTML blocks above before injection.


## 3. Specialized Parameter Input Handlers

### `ParamInput.vue`

- **Role**: Recursive component that picks an input control from a parameter's schema definition (`schema.type`).
- **Type mapping**: Branches on the schema type:
  - **`boolean`** → toggle switch.
  - **enabled/disabled enum** → a two-state toggle (special-cased when an `enum` has exactly the `str_values` `enabled` / `disabled`).
  - **`enum`** → dropdown selector over `str_values`.
  - **`int` / `float` with `min_value` + `max_value`** → slider (step `0.01` for floats, `1` for ints).
  - **`int` / `float` without a range** → plain numeric input.
  - **`string`** → text input, or a textarea in the vertical layout.
  - **`list`** → a tag/row editor; a `list` of `object` items recurses into `ParamInput` per property.
  - **`object`** → recurses into `ParamInput` for each declared property.
  - **`json`** → a raw JSON text area.
  - Anything else falls through to an "Unsupported type" label.


## 4. Chat Input Elements

### `ParchmentInput.vue`

- **Role**: Main chat message input.
- **Features**:
  - **Auto-Grow**: Expands vertically for multi-line messages and resets after submission.
  - **Styling**: Cream borders, warm box shadows, and transitions.
  - **Key Bindings**: Submits on `Enter`; `Shift+Enter` inserts a newline.


## 5. Modals and Action Banners

- **`ProfilePickerModal.vue`**: Opens when starting a new chat if more than one profile (loadout) exists. Lists each profile with its resolved model and template names and emits the selected `profileId`.
- **`ImportPresetModal.vue`**: Imports a SillyTavern preset JSON via file picker or drag-and-drop, calls `usePresetImport`, and displays the `STImportResult`.
- **`SetupPromptBanner.vue`**: Inline banner on Home prompting users to create their first profile when none has a model attached. Links to `/setup` and can be dismissed (saved in `localStorage` under `"bannered-mare:setup-dismissed"`).


## 6. Shared UI Primitives

DaisyUI is CSS-only, so shared interactive controls are small Vue components in
`components/shared/`. **Three** are registered globally in `main.ts` and can be used without
importing: `AppIcon`, `SelectMenu`, and `AppToggle`. The rest (such as `AppTooltip`) are
imported from `@/components/shared/` as needed:

- **`AppIcon`** (global): The single icon component, backed by `lucide-vue-next` (using a name-to-component map in `icons.ts`). Use `<AppIcon name="i-lucide-*" />` instead of raw icon `<span>` elements.
- **`SelectMenu`** (global): A searchable, teleported dropdown that replaces a listbox. Supports `v-model`, `items`, `value-key`, `search-input`, and keyboard navigation; the default slot is the trigger button, and the dropdown matches its width automatically.
- **`AppToggle`** (global): A DaisyUI `toggle` switch (`v-model`, `change`, `disabled`) used for on/off controls.
- **`AppTooltip`** (imported per component, **not** global): A hover and focus tooltip that teleports its bubble to `<body>`, escaping parent `overflow-hidden` clipping (such as the collapsed sidebar). Props: `text`, `side`, `disabled`.

All other UI elements use Tailwind utilities with DaisyUI component classes (`btn`, `badge`,
`tabs`, `card`, …) and the theme tokens described in the [Design System](./design-system).
