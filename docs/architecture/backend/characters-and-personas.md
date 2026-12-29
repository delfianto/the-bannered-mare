# Characters, Personas & Assets

The Bannered Mare models three things for roleplay sessions: **Character cards** (the
non-player characters the LLM plays), **User Personas** (the user's role in the scene),
and the **local media assets** (avatars and thumbnails) attached to both.

## 1. Character Cards (V2-Spec Compatible)

The `Character` entity stores a full character profile compatible with the TavernCard V2
character-card specification. Cards can be imported from a PNG (with base64 JSON embedded
in a `chara` `tEXt` chunk) or plain JSON. Both V2 and the older V1 format (flat,
Pygmalion-style `char_name` / `char_persona` / `char_greeting`) are parsed on import;
export always produces V2 JSON or a V2-embedded PNG.

### Core Data Structure

- **System prompt override (`system_prompt`)**: per-character instructions that replace the
  global template's system prompt when set.
- **Alternate greetings (`alternate_greetings`)**: list of alternative opening messages.
  When starting a chat, the user can choose one or let the app pick one at random.
- **Example dialogues (`example_dialogues`)**: structured exchanges showing the
  character's speech patterns and behavior, inserted into the prompt context.
- **Classification**: `tags`, `species`, `age`, and a `gender` enum (`male`, `female`,
  `non-binary`, `others`). When `gender` is `others`, the free-text `custom_gender` column
  holds the value. On import, species, gender, and age are read from card extensions (the
  `bannered_mare` extension namespace, with fallbacks to `chara_personal_details` and
  top-level fields).
- **Attribution**: `creator`, `creator_notes` (not sent to the LLM), and
  `character_version`.

## 2. User Personas

The `Persona` model defines the profile of the user taking part in the chat session.

- **Name & description**: the name and details for the user's roleplay alias.
- **Prompt integration**: when a persona is active, its details are added to the compiled
  prompt under the `persona` component.

## 3. Storage & Asset Directory Layout

Media assets such as custom avatars and profile images are saved under `STORAGE_PATH`, which
holds all binary and generated files. A relative value (default `./storage`) resolves
against the repo root instead of the process working directory, so the server and the
`just db-seed` importer use the same directory. In Docker or production, set an absolute
path such as `STORAGE_PATH=/data`. The layout is:

```text
$STORAGE_PATH/                       # default ./storage at the repo root
├── characters/
│   └── {character_id}/
│       ├── avatar_original.{ext}    # Original upload, extension preserved
│       ├── avatar_large.jpg         # ≤512² bounding-box portrait, aspect preserved (JPEG q88)
│       └── avatar_thumbnail.jpg     # 256² head-crop, always JPEG (q85)
├── personas/
│   └── {persona_id}/
│       ├── avatar_original.{ext}
│       ├── avatar_large.jpg
│       └── avatar_thumbnail.jpg
├── temp/                            # Created at startup; reserved for file processing
└── backups/                         # pg_dump archives written by `just db-backup`
```

The original keeps its uploaded extension (`.png`, `.jpg`, `.jpeg`, `.gif`, or `.webp`).
Both derivatives (the large portrait and the head-crop thumbnail) are always re-encoded to
JPEG regardless of the source format. The three relative paths (for example
`characters/{id}/avatar_original.png`, `characters/{id}/avatar_large.jpg`, and
`characters/{id}/avatar_thumbnail.jpg`) are stored in the entity's `avatar`, `avatar_large`,
and `avatar_thumbnail` columns.

Startup directories are verified and created by `ensure_storage_directories` in
[storage.py](https://github.com/delfianto/the-bannered-mare/blob/main/backend/src/core/utils/storage.py).

## 4. Image Processing & Thumbnail Generation

Uploaded avatars are validated before anything is written to disk, then saved in the
entity's folder. Two derivatives (a bounded large portrait and a square head-crop thumbnail)
are generated from the original in place. Validation checks the file extension, size,
Pillow integrity, and dimensions up front, so malformed uploads are rejected early:

<Figure tag="Figure 1" title="The avatar upload pipeline" id="fig-asset-pipeline">
<svg viewBox="0 0 820 250" role="img" aria-label="Avatar image processing pipeline" style="font-family:var(--vp-font-family-base)">
  <defs>
    <marker id="tbm-ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-arrow)"/>
    </marker>
  </defs>
  <g font-size="12" text-anchor="middle">
    <!-- Row 1 -->
    <rect x="30" y="44" width="230" height="64" rx="10" fill="var(--tbm-dgm-surface-3)" stroke="var(--tbm-dgm-border-strong)"/>
    <text x="145" y="72" font-weight="700" fill="var(--tbm-dgm-ink)">1 · User uploads image</text>
    <text x="145" y="90" font-size="10.5" fill="var(--tbm-dgm-ink-2)">multipart form upload</text>
    <rect x="295" y="44" width="230" height="64" rx="10" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/>
    <text x="410" y="72" font-weight="700" fill="var(--tbm-dgm-ink)">2 · Validate</text>
    <text x="410" y="90" font-size="10.5" fill="var(--tbm-dgm-ink-2)">ext · ≤20MB · Pillow · ≤4096²</text>
    <rect x="560" y="44" width="230" height="64" rx="10" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/>
    <text x="675" y="72" font-weight="700" fill="var(--tbm-dgm-ink)">3 · Write original</text>
    <text x="675" y="90" font-size="10.5" fill="var(--tbm-dgm-ink-2)">avatar_original.{ext}</text>
    <!-- Row 2 -->
    <rect x="560" y="160" width="230" height="64" rx="10" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/>
    <text x="675" y="188" font-weight="700" fill="var(--tbm-dgm-ink)">4 · Generate derivatives</text>
    <text x="675" y="206" font-size="10.5" fill="var(--tbm-dgm-ink-2)">large ≤512² · head-crop 256² · JPEG</text>
    <rect x="295" y="160" width="230" height="64" rx="10" fill="var(--tbm-dgm-data-soft)" stroke="var(--tbm-dgm-data)"/>
    <text x="410" y="185" font-weight="700" fill="var(--tbm-dgm-ink)">5 · Return paths</text>
    <text x="410" y="203" font-size="10.5" fill="var(--tbm-dgm-ink-2)">stored in avatar columns</text>
    <rect x="30" y="160" width="230" height="64" rx="10" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border)" stroke-dasharray="5 4"/>
    <text x="145" y="188" font-weight="700" fill="var(--tbm-dgm-ink)">DB update</text>
    <text x="145" y="206" font-size="10.5" fill="var(--tbm-dgm-ink-2)">service persists paths</text>
  </g>
  <g stroke="var(--tbm-dgm-arrow)" stroke-width="1.6" fill="none" marker-end="url(#tbm-ah)">
    <path d="M260 76 L292 76"/>
    <path d="M525 76 L557 76"/>
    <path d="M675 108 L675 158"/>
    <path d="M558 192 L527 192"/>
    <path d="M293 192 L262 192"/>
  </g>
</svg>
<template #caption>

The upload is validated before any file is written. The original is saved with its
uploaded extension, and two JPEG derivatives (a bounded large portrait and a square
head-crop thumbnail) are generated from it. The service then saves the three relative paths
on the entity row.

</template>
</Figure>

### Pillow Image Transformation

The **Pillow** library handles validation and resizing:

1. **Validation**: checks the extension against an allow-list (`.png`, `.jpg`, `.jpeg`,
   `.gif`, `.webp`), enforces a 20MB size limit, verifies image integrity, and rejects images
   larger than 4096×4096.
2. **Original**: written as uploaded (extension preserved) to `avatar_original.{ext}`
   without stripping EXIF metadata.
3. **Large portrait**: reopens the saved original, converts it to RGB if needed (RGBA or
   palette modes), scales it into a 512×512 bounding box with `Image.thumbnail((512, 512))`
   (preserving aspect ratio, without upscaling), and saves it as an optimized JPEG (quality
   88) at `avatar_large.jpg`.
4. **Thumbnail**: crops a square from the head region (the largest square that fits,
   centered horizontally and anchored near the top to avoid clipping the top of the head),
   resizes it to 256×256 with LANCZOS resampling, and saves it as an optimized JPEG (quality
   85) at `avatar_thumbnail.jpg`.
5. **Storage paths**: returns the relative paths (for example
   `characters/{id}/avatar_original.png`, `characters/{id}/avatar_large.jpg`, and
   `characters/{id}/avatar_thumbnail.jpg`) to store in the `avatar`, `avatar_large`, and
   `avatar_thumbnail` database columns.

### Asset Deletion & Cleanup

When a character or persona is deleted, the service calls `delete_character_files()` or
`delete_persona_files()`, which recursively removes the entity's storage folder
(`storage/characters/{id}/` or `storage/personas/{id}/`).

Replacing an avatar overwrites files with matching names, but does **not** delete an earlier
original if its extension differed (for example, an old `.png` remains after uploading a
`.jpg`). The folder is only emptied when the entity is deleted.
