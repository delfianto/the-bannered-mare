# Design System

The Bannered Mare uses parchment, walnut ink, and muted dark tones built on **Tailwind CSS v4**
and **DaisyUI 5**. DaisyUI supplies semantic colour tokens and component classes, and each
palette is a DaisyUI theme switched at runtime via `data-theme`.


## 1. Colour Tokens

DaisyUI themes expose semantic CSS variables consumed via utility classes (`bg-base-100`,
`text-base-content`, `bg-primary`, `text-error`, …). Surface tokens follow three levels:
`base-100` (page), `base-200` (raised cards and panels), and `base-300` (recessed fills and
hover states), paired with a `primary` brand colour. A few tokens DaisyUI does not include are
defined separately: `--color-border` and `--color-input` (hairlines), `--color-ring` (focus),
and `--color-muted-foreground` (secondary text). Here is the default **Amber Dawn** palette:

| Mode      | Token (utility)                      | Value                    | Visual role                              |
| :-------- | :----------------------------------- | :----------------------- | :--------------------------------------- |
| **Light** | `base-100` (`bg-base-100`)           | `#FFFFFF` (Parchment)    | Page background                          |
|           | `base-200` (`bg-base-200`)           | `#FFFFFF`                | Raised card / panel surface              |
|           | `base-300` (`bg-base-300`)           | `#F5F0E8`                | Recessed fills, hover states             |
|           | `base-content` (`text-base-content`) | `#2C2418` (Walnut Ink)   | Headings + body text                     |
|           | `primary` (`bg-primary`)             | `#C9922E` (Deep Gold)    | Focus rings, selections, primary buttons |
| **Dark**  | `base-100`                           | `#0F0D0B` (Deep Walnut)  | Page background                          |
|           | `base-200`                           | `#1E1B17`                | Raised card / panel surface              |
|           | `base-300`                           | `#2A2520`                | Recessed fills, hover states             |
|           | `base-content`                       | `#E8DFD0` (Soft Cream)   | Headings + body text                     |
|           | `primary`                            | `#D4A544` (Bright Amber) | Focus rings, selections, primary buttons |

- **Cards**: Translucent raised surfaces (`bg-base-200/50`) with a hairline border (`border`, using `--color-border`).
- **Legacy aliases**: `text-foreground` aliases `base-content`, and `text-muted-foreground` maps to the custom token above. Other styles use DaisyUI tokens directly. Definitions are in [main.css](https://github.com/delfianto/the-bannered-mare/blob/main/frontend/src/assets/main.css).


## 2. Palettes (DaisyUI themes)

Amber is the default among **six palettes**. Each is a pair of DaisyUI themes
(`tbm-<palette>` and `tbm-<palette>-dark`) defined in
[themes.css](https://github.com/delfianto/the-bannered-mare/blob/main/frontend/src/assets/themes.css)
and listed in `constants/colorPresets.ts`:

| Palette             | Feel                    |
| :------------------ | :---------------------- |
| **Amber Dawn**      | Warm gold & parchment (default) |
| **Emerald Glade**   | Sage green & earth      |
| **Sapphire Archive**| Scholarly ink & paper   |
| **Crimson Sanctum** | Wine & aged leather     |
| **Violet Arcane**   | Moonlight indigo        |
| **Obsidian Night**  | Antique bronze & shadow |

Switching uses only the `data-theme` attribute on `<html>` (for example,
`data-theme="tbm-emerald-dark"`), with no `.dark` class. Tailwind's `dark:` variant targets
any active theme name ending in `-dark`, so `dark:` utilities still apply.


## 3. Typography

Four font families are configured and can be paired in **Settings → Interface → Typography**:

1. **Newsreader** (`font-story`):
   - **Role**: Serif with optical sizing, loaded from Google Fonts.
   - **Usage**: Default page headers, character card titles, dialogue names, and narrative text.
2. **Inter** (`font-sans`, default):
   - **Role**: Sans-serif UI font.
   - **Usage**: Interface labels, settings controls, and parameter fields.
3. **Literata**:
   - **Role**: Alternative serif with optical sizing.
   - **Usage**: Optional display or chat font.
4. **BlackChancery** (`font-medieval`):
   - **Role**: Medieval script font bundled locally via `@font-face` (`blackchancery.ttf`).
   - **Usage**: Used only for "The Bannered Mare" brand wordmark.

`useTypography.ts` saves the global type-pair preset, an optional chat-font override, and whether action text is italicized. `index.html` restores the matching data attributes before paint, and `main.css` maps them to `--app-ui-font`, `--app-display-font`, and `--app-chat-font`.


## 4. Theme State (`useTheme`)

Theme state is a singleton composable
([useTheme.ts](https://github.com/delfianto/the-bannered-mare/blob/main/frontend/src/composables/useTheme.ts)):

- `useTheme()` holds a shared `isDark` boolean ref and a `colorScheme` string ref (module-level singletons).
- **Dark-mode persistence**: `localStorage["theme-mode"]` (`"dark"` / `"light"`); on first run with no stored value it falls back to the OS `prefers-color-scheme: dark` media query.
- **Palette persistence**: `localStorage["color-scheme"]` (the preset id, e.g. `emerald`).
- **DOM injection**: it computes the theme name from palette + mode and writes it to `document.documentElement.dataset.theme` (e.g. `tbm-crimson`, `tbm-amber-dark`). An inline snippet in `index.html` applies the stored theme **before paint** to avoid a flash of the default theme.


## 5. Theme Builder (custom palettes)

In addition to the six presets, users can define a custom palette. The **Interface** settings
tab includes a **Custom** card that opens
[ThemeEditor.vue](https://github.com/delfianto/the-bannered-mare/blob/main/frontend/src/components/settings/ThemeEditor.vue)
with five colour pickers (primary, background, surface, muted, and text), backed by
[useCustomTheme.ts](https://github.com/delfianto/the-bannered-mare/blob/main/frontend/src/composables/useCustomTheme.ts):

- Selecting **Custom** sets `data-theme="tbm-custom"` (a base theme in `themes.css`) and writes the chosen colours as inline CSS custom properties on `<html>` (`--color-base-100`, `--color-primary`, …). Because CSS variables inherit and inline styles override theme rules, the whole app, including DaisyUI components, updates immediately as colours change.
- Derived tokens are computed automatically: `primary-content` (black or white based on luminance for text contrast), `ring` (same as `primary`), `border` and `input` (the muted surface colour), and `muted-foreground` (a `color-mix` of text over background).
- The custom palette is saved to `localStorage["custom-theme"]` and restored before paint by the same inline script in `index.html`.

This follows the same format as DaisyUI's built-in themes (a named theme plus CSS variables), so
the rest of the app handles custom and preset palettes the same way.


## 6. UI Transitions and Animations

The app uses short CSS transitions and entry animations:

- **Entry Animation**: `animate-fade-in-up` nudges elements upward while fading them in when switching views.
- **Transitions**: Buttons and input borders use `transition-all duration-200` on hover and focus.
