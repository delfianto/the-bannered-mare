---
title: Using the App
---

# Using the App

Once the app is running and at least one provider has a saved model, the sidebar walks you through
three areas: **Play**, **World Building**, and **Workshop**.

## First-run Setup Wizard

If you're starting fresh with no profiles yet, open **`/setup`** (the Setup Wizard):

1. Confirms at least one provider and model are ready.
2. Lets you create your first **Persona** (optional — your own character/identity in the story).
3. Lets you create your first **Loadout** (Profile) either **manually** or by **importing a
   SillyTavern preset** JSON file.

Once you have a default loadout, starting a tale from any character takes one click.

## Play

- **Home (`/`)** — Quick dashboard to jump back into recent tales and your library.
- **My Tales (`/chats`)** — Active and past conversations. Inside a tale you can:
  - **Stream** replies live (including collapsible **reasoning/thinking** blocks on reasoning
    models).
  - **Regenerate & swipe** between saved alternative replies without losing earlier takes.
  - **Edit** any message directly.
  - **Branch** a tale from an earlier message to explore a different storyline without overwriting
    the original.
  - **Bookmark** memorable passages and add **chapter markers** or scene notes.
- **Characters (`/characters`)** — Browse, filter, create, edit, and organize character cards.
  - **TavernCard V1/V2 support:** Import community PNG or JSON character cards directly, and export
    your own cards as PNGs with embedded metadata.
- **Bookmarks (`/bookmarks`)** — Quick access to your bookmarked characters, tales, and passages.

## World Building

- **Lorebooks (`/lorebooks`)** — Create keyword-triggered lore entries that are injected into the
  prompt automatically when relevant words appear in chat. Supports primary/secondary key logic,
  insertion position/depth, priority ordering, and both global and character-specific books.
- **Memory / Data Bank (`/memory`)** — Store background facts scoped to **global**, a specific
  **character**, or a single **chat**. When RAG is enabled, entries and past messages are indexed
  into PostgreSQL + VectorChord and retrieved semantically as you play; you can also test search
  queries directly from this screen.
- **Personas (`/loadouts?tab=personas`)** — Define who *you* are in a story (name, description,
  avatar) and pick a default persona for new tales.

## Workshop

- **Loadouts / Profiles (`/loadouts`)** — Reusable bundles pairing a **Model**, optional **Task
  Model** (a cheaper/faster model used for automatic titles and reply suggestions), **Template**,
  **Preset**, and **Persona**. Applying a loadout copies its choices onto the chat, so editing or
  deleting a loadout later never breaks old tales.
- **Templates (`/loadouts?tab=templates`)** — Control the prompt assembly order, system prompt
  template (Jinja2), enabled components, and context history limits.
- **Fragments (`/loadouts?tab=fragments`)** — Reusable instruction blocks (system rules, style
  guides, jailbreaks, NSFW rules, context snippets) that can be attached across multiple templates.
- **Presets (`/loadouts?tab=presets`)** — Named sampler configurations (temperature, top-p,
  penalties, output token limits, etc.). You can also import SillyTavern preset files.
- **Connections (`/connections`)** — Manage **Providers** (endpoints, env-var status, live model
  sync, allow-lists, local load/unload) and **Models** (display names, multi-provider routes,
  resolved capabilities, and parameter overrides).

## Appearance, logs, and settings

Open **Settings (`/settings`)**:

- **Interface** — Switch light/dark mode, choose among 6 built-in palettes (*Amber Dawn*, *Emerald
  Glade*, *Sapphire Archive*, *Crimson Sanctum*, *Violet Arcane*, *Obsidian Night*), or build your
  own **Custom** palette live. Also switch the UI language (`en`, `de`, `es`, `fr`, `pt`).
- **Logs** — Inspect recent HTTP requests, LLM call token usage/latency/errors, and application
  errors stored in the PostgreSQL audit log.
- **About** — Version and instance information.

Next: [Configuration & Troubleshooting](/guide/configuration).
