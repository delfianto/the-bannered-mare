# Project Structure

The frontend is a **Vue 3 single-page app** organized by feature. Each feature follows the same
four layers: a routed **view** composes **components**, components use a feature-scoped
**composable** for state and data, and only composables call the **typed API client**. Keeping
dependencies pointed in one direction prevents components from fetching data directly.

## 1. Directory Structure Atlas

All application source is under `src/`:

```text
frontend/
├── src/
│   ├── api/                # Typed backend client
│   │   ├── client.ts       # openapi-fetch client + avatar-URL helpers + APIError
│   │   └── schema.d.ts     # GENERATED from the root openapi.json; do not edit by hand
│   ├── assets/             # Global CSS (Tailwind v4 entry + theme tokens), fonts, provider icons
│   ├── components/         # Reusable SFCs, grouped by feature (chat/, creator/, discover/, …)
│   │   └── shared/         # Cross-feature building blocks (Modal, DataTable, SearchBar, …)
│   ├── composables/        # Feature-scoped state + data fetching (use* functions)
│   ├── constants/          # Static, non-reactive data (app info, dropdown options, placeholders)
│   ├── locales/            # vue-i18n catalogs: en, fr, de, es, pt (JSON)
│   ├── mocks/              # MSW mock harness (handlers, fixtures, YAML chat scenarios)
│   ├── router/             # Vue Router 5 route table (index.ts)
│   ├── stores/             # Pinia store for global state (settings.ts)
│   ├── types/              # Hand-written TS types: API aliases from schema + UI-only shapes
│   ├── utils/              # Framework-agnostic helpers (pure functions)
│   ├── views/              # Routed pages (*View.vue), incl. chat/ and settings/ sub-trees
│   ├── App.vue             # Root component: mounts AppShell + ToastContainer
│   ├── main.ts             # Entrypoint: installs Pinia, Router, i18n; boots MSW in mock mode
│   └── i18n.ts             # vue-i18n setup (locale detection + localStorage persistence)
├── package.json            # Scripts, dependencies
└── vite.config.ts          # Vite+ / DaisyUI / Tailwind config
```

A few notes before walking through the layers. `api/schema.d.ts` is **generated** from the
repo-root `openapi.json` and should not be edited by hand; it defines every request and response
shape (see [Keeping the API contract in sync](/guide/#keeping-the-api-contract-in-sync)). The
`mocks/` directory provides an offline stand-in for the backend (see
[Mock Harness](/architecture/frontend/mock-harness)). `stores/` contains only one Pinia store
because most state belongs to individual features and stays in composables.

## 2. The Layering Pattern

Every feature uses the same four layers, with dependencies pointing downward. Views do not call
`fetch`, components do not import the API client, and the API client does not import components.
Data flows up as reactive state; actions flow down as function calls.

<Figure tag="Figure 1" title="How a feature is layered" id="fig-fe-layers">
<svg viewBox="0 0 760 470" role="img" aria-label="Frontend feature layering" style="font-family:var(--vp-font-family-base)">
  <defs>
    <marker id="tbm-ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-arrow)"/>
    </marker>
  </defs>
  <rect x="250" y="16" width="260" height="40" rx="10" fill="var(--tbm-dgm-surface-3)" stroke="var(--tbm-dgm-border-strong)"/>
  <text x="380" y="41" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">Vue Router: /chats/:id</text>
  <rect x="150" y="86" width="460" height="60" rx="10" fill="var(--tbm-dgm-frontend-soft)" stroke="var(--tbm-dgm-frontend)"/>
  <text x="380" y="111" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">views/: routed page (ChatView.vue)</text>
  <text x="380" y="130" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">reads route params · composes components · owns page layout</text>
  <rect x="150" y="172" width="460" height="60" rx="10" fill="var(--tbm-dgm-frontend-soft)" stroke="var(--tbm-dgm-frontend)"/>
  <text x="380" y="197" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">components/: presentational SFCs</text>
  <text x="380" y="216" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">props in · events out · DaisyUI primitives · no data fetching</text>
  <rect x="150" y="258" width="460" height="60" rx="10" fill="var(--tbm-dgm-accent-soft)" stroke="var(--tbm-dgm-accent)"/>
  <text x="380" y="283" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">composables/: useChatMessages()</text>
  <text x="380" y="302" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">reactive feature state · CRUD + SSE streaming · the only caller of the client</text>
  <rect x="150" y="344" width="460" height="60" rx="10" fill="var(--tbm-dgm-backend-soft)" stroke="var(--tbm-dgm-backend)"/>
  <text x="380" y="369" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">api/client.ts: typed openapi-fetch</text>
  <text x="380" y="388" text-anchor="middle" font-size="11" fill="var(--tbm-dgm-ink-2)">every call typed against schema.d.ts · returns { data, error }</text>
  <rect x="250" y="428" width="260" height="34" rx="8" fill="var(--tbm-dgm-surface-2)" stroke="var(--tbm-dgm-border)"/>
  <text x="380" y="450" text-anchor="middle" font-size="12" font-weight="600" fill="var(--tbm-dgm-ink)">→ backend (HTTP · JSON · SSE)</text>
  <g stroke="var(--tbm-dgm-arrow)" stroke-width="1.6" fill="none" marker-end="url(#tbm-ah)">
    <path d="M380 56 L380 84"/>
    <path d="M380 146 L380 170"/>
    <path d="M380 232 L380 256"/>
    <path d="M380 318 L380 342"/>
    <path d="M380 404 L380 426"/>
  </g>
  <g font-size="11" fill="var(--tbm-dgm-frontend)" text-anchor="start">
    <rect x="628" y="196" width="118" height="122" rx="9" fill="var(--tbm-dgm-surface-2)" stroke="var(--tbm-dgm-border)"/>
    <text x="640" y="218" font-weight="700" fill="var(--tbm-dgm-ink)">Pinia store</text>
    <text x="640" y="238" fill="var(--tbm-dgm-ink-2)">global state</text>
    <text x="640" y="254" fill="var(--tbm-dgm-ink-2)">only (settings)</text>
    <text x="640" y="286" font-weight="700" fill="var(--tbm-dgm-ink)">constants/</text>
    <text x="640" y="304" fill="var(--tbm-dgm-ink-2)">static data</text>
  </g>
</svg>
<template #caption>

A routed **view** composes **components** and connects them to a **composable**. Only
composables import the **API client**, which is typed against `schema.d.ts`. Presentational
components take props, emit events, and do not fetch data. Global app-wide state (parameter docs
and the provider list) is kept in the single Pinia store; feature state stays in composables.

</template>
</Figure>

### Views (`views/`)

The 21 routed pages, one per top-level page, named `*View.vue` and registered in
[`router/index.ts`](https://github.com/delfianto/the-bannered-mare/blob/main/frontend/src/router/index.ts).
Views read route params, compose components, and handle page layout without business logic or
direct API calls. Two subdirectories group related pages: `views/chat/` (the chat workspace) and
`views/settings/` (app settings plus detail and edit pages opened from the Connections and
Loadouts tables). See [Main Screens](/architecture/frontend/main-screens) for each screen.

### Components (`components/`)

82 single-file components grouped by feature:

| Folder | Contents |
|--------|----------|
| `chat/` | Conversation UI: `MessageBubble`, `ChatHeader`, `ChatSessionList`, typing indicator, and narrative text rendering |
| `connections/` | Tabs and inputs for providers, models, routes, and parameter fields |
| `creator/` | Character creator: tabs, avatar upload, dialogue and tag editors, and live preview |
| `discover/` | Character library: cards, list rows, filter bar, category pills, and bulk actions |
| `profiles/` | Loadout ("profile") cards, forms, picker modal, and persona tab |
| `lorebooks/` | Lore entry cards and edit form |
| `settings/` | Settings tabs (interface, logs, about) and log detail modal |
| `layout/` | App shell, navigation sidebar, and page container |
| `shared/` | Shared UI pieces: `Modal`, `ConfirmModal`, `DataTable`, `AppPagination`, `SearchBar`, `EmptyState`, and the toast container |

Components are presentational: they receive props, emit events, use
[DaisyUI 5](/architecture/frontend/design-system) classes, and leave state and data operations
to composables. Reusable controls are listed in [Core Components](/architecture/frontend/core-components).

### Composables (`composables/`)

44 feature-scoped `use*` functions hold the app's reactive state and data operations.
Composables are the only layer that imports the API client. Common patterns include list/CRUD
pairs (`useCharacters` + `useCharacterForm`, `useModels` + `useModel`, `usePromptTemplates` +
`usePromptTemplate`), the chat trio (`useChatSessions`, `useChatMessages`, which also handles SSE
streaming, and `useCreateChat`), client-side helpers (`useLibraryFilters`), UI-state singletons
persisted to `localStorage` (`useTheme`, `useSidebar`), and an in-memory toast store singleton
(`useAppToast`, which is not persisted). API calls go through the typed client and return
`{ data, error }`, so callers check errors directly. See
[Backend Connection](/architecture/frontend/backend-connection) for the client and stream
parser, and [LLM Harness](/architecture/frontend/llm-harness) for inference management.

### API client (`api/`)

Two files make up `api/`. `client.ts` creates the `openapi-fetch` client using the `paths` type
from `schema.d.ts`, exports an `APIError` class, and provides avatar URL helpers. `schema.d.ts`
is generated from the repo-root `openapi.json` so frontend types match the backend contract.

### Everything else

`stores/` holds the single global Pinia store (`settings`, which lazy-loads and caches parameter
docs and the provider list). `constants/` stores static data such as app info and dropdown
options. `types/` contains API-type aliases re-exported from `schema.d.ts` alongside UI-only
types for forms and filters. `locales/` and `i18n.ts` handle five languages, and `assets/`
holds the Tailwind entry, theme tokens, fonts, and provider icons. See
[State & Localization](/architecture/frontend/state-and-localization) for Pinia and i18n,
[Design System](/architecture/frontend/design-system) for themes and fonts, and
[Mock Harness](/architecture/frontend/mock-harness) for `mocks/`.
