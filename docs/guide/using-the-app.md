---
title: Using the App
---

# Using the App

Once the app is running and at least one provider has a saved model, the sidebar walks you through
three areas: **Play**, **World Building**, and **Workshop**.

## First-run Setup Wizard

If you're starting fresh with no profiles yet, open **`/setup`** (the Setup Wizard):

1. Confirms at least one provider and model are ready.
2. Lets you create your first **Persona** (optional, your own character or identity in the story).
3. Lets you create your first **Loadout** (Profile) either **manually** or by **importing a
   SillyTavern preset** JSON file.

Once you have a default loadout, starting a tale from any character takes one click.

<Figure tag="Screenshot" title="First-run Setup Wizard" id="fig-setup-wizard">

![Setup Wizard step 1 showing local and cloud provider readiness](/screenshots/setup-wizard.webp)

<template #caption>

Step 1 checks local servers (Ollama, LM Studio) and cloud provider API keys before helping you create a default loadout.

</template>
</Figure>

## Play

- **Home (`/`)**: quick dashboard to jump back into recent tales and your library.
- **My Tales (`/chats`)**: active and past conversations. Inside a tale you can:
  - **Stream** replies live (including collapsible **reasoning/thinking** blocks on reasoning
    models).
  - **Regenerate & swipe** between saved alternative replies without losing earlier takes.
  - **Edit** any message directly.
  - **Branch** a tale from an earlier message to explore a different storyline without overwriting
    the original.
  - **Bookmark** memorable passages and add **chapter markers** or scene notes.
- **Characters (`/characters`)**: browse, filter, create, edit, and organize character cards.
  - **TavernCard V1/V2 support:** Import community PNG or JSON character cards directly, and export
    your own cards as PNGs with embedded metadata.
- **Bookmarks (`/bookmarks`)**: quick access to your bookmarked characters, tales, and passages.

<Figure tag="Screenshot" title="Home dashboard" id="fig-home">

![Home dashboard with featured tale card and sidebar navigation](/screenshots/home.webp)

<template #caption>

The Home screen highlights your latest tale and puts Play, World Building, and Workshop links in the sidebar.

</template>
</Figure>

<Figure tag="Screenshot" title="Active tale view" id="fig-chat">

![Active tale view in Chronicle layout with collapsible scene tools and regenerate control](/screenshots/chat.webp)

<template #caption>

A tale opened in Chronicle layout with the active tales list on the left, message actions (`Regenerate`), and `Suggest replies` above the composer.

</template>
</Figure>

<Figure tag="Screenshot" title="Character Library" id="fig-characters">

![Character Library grid with category filters, search, import, and create buttons](/screenshots/characters.webp)

<template #caption>

Browse and filter your collection by tag, import TavernCard PNG or JSON files, or create a new character card.

</template>
</Figure>

<Figure tag="Screenshot" title="Character detail page" id="fig-character-detail">

![Character detail view for Nerys Dren showing portrait, description, Start Tale button, first message, and previous tales](/screenshots/character-detail.webp)

<template #caption>

Start a new tale, inspect the greeting, jump back into previous tales, or manage the character card from the top right.

</template>
</Figure>

### Importing and exporting characters

The **Character Library** (`/characters`) includes an **Import** button in the top right that
uploads community TavernCard V1 or V2 files (both **`.png`** cards with embedded metadata and
**`.json`** files) straight to the backend, creating the character and any embedded lorebook
entries automatically.

- **Export as JSON:** Click **Export** in the character creator header (or **Export as JSON** on
  the **World** tab) to download the character data as a `.json` file.
- **Note on the World tab's Import button:** The **Import Character** box inside the character
  creator's **World** tab currently parses `.json` files in the browser only. For `.png`
  TavernCards, use **Import** on the **Character Library** page (`/characters`).

### Creating and editing characters

Click **+ Create New** on the **Character Library** page (`/characters/create`), or click
**Manage card** on any character detail page (`/characters/:id/edit`). The editor has three tabs
plus a **Live Preview** card on wide screens (click the portrait in the preview to upload or
replace the avatar image):

1. **Character**: name, title/subtitle, species, gender, age, description (backstory, traits,
   motivations), creator notes (shown on library cards), and up to 10 tags.
2. **Behavior**: personality summary, opening greeting, response style, and optional example
   dialogue exchanges.
3. **World**: starting scenario, embedded character lorebook entries, an **Advanced** section for
   a custom per-character system prompt override, and JSON Import / Export controls.

<Figure tag="Screenshot" title="Character Creator: Character tab" id="fig-character-creator">

![Character Creator showing the Character tab with identity fields, description, and live preview portrait](/screenshots/character-creator.webp)

<template #caption>

Set identity fields, description, tags, and portrait. On wide screens, click the portrait inside Live Preview to upload an image.

</template>
</Figure>

<Figure tag="Screenshot" title="Character Creator: Behavior tab" id="fig-character-creator-behavior">

![Character Creator showing the Behavior tab with personality summary, greeting, response style, and example dialogues](/screenshots/character-creator-behavior.webp)

<template #caption>

Write the character's personality summary, opening greeting, response style, and optional example dialogue pairs.

</template>
</Figure>

<Figure tag="Screenshot" title="Character Creator: World tab" id="fig-character-creator-world">

![Character Creator showing the World tab with scenario, lorebook entries, advanced system prompt, and import/export cards](/screenshots/character-creator-world.webp)

<template #caption>

Configure the starting scenario, embedded lorebook entries, optional system prompt override, and JSON import or export.

</template>
</Figure>

## World Building

- **Lorebooks (`/lorebooks`)**: create keyword-triggered lore entries that are injected into the
  prompt automatically when relevant words appear in chat. Supports primary/secondary key logic,
  insertion position/depth, priority ordering, and both global and character-specific books.
- **Memory / Data Bank (`/memory`)**: store background facts scoped to **global**, a specific
  **character**, or a single **chat**. When RAG is enabled, entries and past messages are indexed
  into PostgreSQL + VectorChord and retrieved semantically as you play; you can also test search
  queries directly from this screen.
- **Personas (`/loadouts?tab=personas`)**: define who *you* are in a story (name, description,
  avatar) and pick a default persona for new tales.

<Figure tag="Screenshot" title="Lorebooks" id="fig-lorebooks">

![Lorebooks manager showing Morrowind Lore Compendium entries with keyword triggers and enable toggles](/screenshots/lorebooks.webp)

<template #caption>

Each lore entry lists its keyword triggers, insertion position, and priority order, with a toggle to enable or pause it.

</template>
</Figure>

<Figure tag="Screenshot" title="Data Bank (Memory)" id="fig-memory">

![Data Bank screen with semantic search bar, scope filters, and memory entry cards](/screenshots/memory.webp)

<template #caption>

Filter background notes by scope (`Global`, `Character`, `Chat`) and run semantic searches across indexed memory when RAG is enabled.

</template>
</Figure>

## Workshop

- **Loadouts / Profiles (`/loadouts`)**: reusable bundles pairing a **Model**, optional **Task
  Model** (a cheaper/faster model used for automatic titles and reply suggestions), **Template**,
  **Preset**, and **Persona**. Applying a loadout copies its choices onto the chat, so editing or
  deleting a loadout later never breaks old tales.
- **Templates (`/loadouts?tab=templates`)**: control the prompt assembly order, system prompt
  template (Jinja2), enabled components, and context history limits.
- **Fragments (`/loadouts?tab=fragments`)**: reusable instruction blocks (system rules, style
  guides, jailbreaks, NSFW rules, context snippets) that can be attached across multiple templates.
- **Presets (`/loadouts?tab=presets`)**: named sampler configurations (temperature, top-p,
  penalties, output token limits, etc.). You can also import SillyTavern preset files.
- **Connections (`/connections`)**: manage **Providers** (endpoints, env-var status, live model
  sync, allow-lists, local load/unload) and **Models** (display names, multi-provider routes,
  resolved capabilities, and parameter overrides).

<Figure tag="Screenshot" title="Loadouts (Profiles)" id="fig-loadouts">

![Loadouts screen showing saved profile cards combining model, template, preset, and persona](/screenshots/loadouts.webp)

<template #caption>

Reusable loadouts bundle a model, persona, prompt template, and preset. See [Connect Providers & Models](/guide/connecting-providers) for screenshots of the Connections screens.

</template>
</Figure>

## Appearance, logs, and settings

Open **Settings (`/settings`)**:

- **Interface**: switch light/dark mode, choose among 6 built-in palettes (*Amber Dawn*, *Emerald
  Glade*, *Sapphire Archive*, *Crimson Sanctum*, *Violet Arcane*, *Obsidian Night*), or build your
  own **Custom** palette live. Also switch the UI language (`en`, `de`, `es`, `fr`, `pt`).
- **Logs**: inspect recent HTTP requests, LLM call token usage/latency/errors, and application
  errors stored in the PostgreSQL audit log.
- **About**: version and instance information.

<Figure tag="Screenshot" title="Settings: Interface" id="fig-settings-interface">

![Settings view showing Interface tab with text size slider, chat width, chat style, reply suggestions, and language selector](/screenshots/settings-interface.webp)

<template #caption>

Adjust reading size, column width, Chronicle vs Dialogue layout, suggestion toggles, and UI language.

</template>
</Figure>

Next: [Configuration & Troubleshooting](/guide/configuration).
