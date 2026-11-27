---
name: "Liverpool — Analizador de Tickets"
description: "Clean white-ground analytics interface for scoring IT incident ticket documentation, anchored by Rosa Liverpool (#E10098) navigation chrome and a data-first hierarchy."
---

## Overview

The Analizador de Tickets is an internal workspace for Liverpool's IT support teams and their leads.
Users upload the BMC Remedy ticket export (`.xlsx`), the system scores how well each ticket is
documented (Dispositivo / Síntoma / Solución, 0–100 pts), and the results are shown as dashboards,
a downloadable Excel and an agent chat that answers questions about the analysis.

The interface pairs a pure white working canvas with the **Rosa Liverpool** (`#E10098`) top
navigation bar: immediate brand recognition, while charts, the upload dropzone and the chat drawer
stay legible and distraction-free.

Style: **Corporate / Modern** clarity with **Minimalism** — generous whitespace, `1px` hairline
borders, tabular numerals for scores, and Rosa Liverpool accents reserved for brand chrome and
primary actions.

Light mode only. There is no dark theme.

## Colors

- **Rosa Liverpool (`rosa-liverpool`):** `#E10098` — navbar background, brand highlights, the main
  series in single-series charts. White text on it is ~4.5:1 (AA minimum): use it only for the
  navbar and large/bold text. **Never use `#E10098` for small text on white.**
- **Primary (`primary`):** `#B50079` — primary buttons, links, active states and focus rings
  (~6.5:1 on white).
- **Surface / background:** `#FFFFFF` — page ground and cards.
- **Neutral containers:** `#F8F9FA` / `#F1F3F5` — dropzone well, chart wells, chat drawer body.
- **Semantic status:** success `#1E7E34` (análisis completo, archivo válido), warning `#B25E09`
  (avisos, datos incompletos), error `#BA1A1A` (archivo inválido, fallo de análisis).
  Status is always shown with an icon or text too, never with color alone.

```yaml
colors:
  rosa-liverpool: "#E10098"
  on-rosa-liverpool: "#FFFFFF"
  primary: "#B50079"
  on-primary: "#FFFFFF"
  primary-container: "#FFECF2"
  on-primary-container: "#620040"
  secondary: "#59404A"
  on-secondary: "#FFFFFF"
  secondary-container: "#F5F0F2"
  on-secondary-container: "#26171E"
  success: "#1E7E34"
  on-success: "#FFFFFF"
  success-container: "#E6F4EA"
  on-success-container: "#134E20"
  warning: "#B25E09"
  warning-container: "#FEF3E2"
  on-warning-container: "#5C2D00"
  error: "#BA1A1A"
  on-error: "#FFFFFF"
  error-container: "#FFDAD6"
  on-error-container: "#93000A"
  background: "#FFFFFF"
  on-background: "#1A1618"
  surface: "#FFFFFF"
  surface-dim: "#F1F3F5"
  surface-container-low: "#F8F9FA"
  surface-container: "#F3F4F6"
  surface-container-high: "#FCEEF4"
  surface-container-highest: "#F7DBE5"
  on-surface: "#1A1618"
  on-surface-variant: "#59404A"
  outline: "#8C6F7B"
  outline-variant: "#E2DCE0"
  inverse-surface: "#26171E"
  inverse-on-surface: "#FFFFFF"
```

## Chart palette (Plotly)

All dashboards are rendered with Plotly. Charts share one palette and one base layout so they read
as a single system.

### Dimensions (categorical)

Used whenever Dispositivo / Síntoma / Solución appear as separate series or legend entries.

| Dimension   | Color     | Notes                                  |
|-------------|-----------|----------------------------------------|
| Dispositivo | `#2F5DA8` | Blue                                   |
| Síntoma     | `#C26A00` | Amber                                  |
| Solución    | `#B50079` | Primary magenta (heaviest weight, 50 pts) |

Rule: dimensions are always **labeled directly** (axis labels, data labels or legend text) —
color is a secondary cue, never the only one.

### Sequential (magnitude)

Single-hue magenta ramp, light = low, dark = high. Used for the heatmap (score por grupo ×
dimensión), the score-range histogram and the priority pie (ordinal).

```yaml
sequential:
  - "#FCEEF4"   # lowest
  - "#F7A8CE"
  - "#E10098"
  - "#8B005C"
  - "#4A0030"   # highest
```

- **Score ranges** (0–20 / 21–40 / 41–60 / 61–80 / 81–100): the 5 steps above, in order.
- **Prioridad** (04-BAJO → 01-CRITICO): 4 steps, darkest = 01-CRITICO.
- **Heatmap:** continuous scale over the same ramp, 0% → 100% cumplimiento; cell text shows the value.

### Special series

| Use                                   | Color     |
|---------------------------------------|-----------|
| Single-series bars / line (default)   | `#E10098` |
| AW lleno (stacked bars)               | `#B50079` |
| AW vacío (stacked bars)               | `#C9BEC4` (neutral, "missing data") |
| Gridlines / axis lines                | `#E2DCE0` |
| Axis text                             | `#59404A` |

"Aprobado / no aprobado" colors depend on the minimum score, still pending from the leader
(CLAUDE.md, pendiente #6). Until then, no pass/fail coloring.

### Plotly base layout

```yaml
plotly:
  font: { family: "Instrument Sans", size: 12, color: "#1A1618" }
  paper_bgcolor: "#FFFFFF"
  plot_bgcolor: "#FFFFFF"
  gridcolor: "#E2DCE0"
  margin: { l: 48, r: 16, t: 16, b: 40 }
  hoverlabel: { bgcolor: "#26171E", font_color: "#FFFFFF", font_family: "Instrument Sans" }
  separators: ".,"            # decimal ".", thousands ","
  config:
    displaylogo: false
    responsive: true
    modeBarButtonsToRemove: [select2d, lasso2d, autoScale2d, toggleSpikelines]
    toImageButtonOptions: { format: png, scale: 2 }
```

Chart titles live in the card header (HTML), not inside the Plotly figure.

**Clean chart rules:**

- Only horizontal, dotted, faint gridlines (`#EFE9EC`); no axis lines or tick marks.
- Bars with `6px` corner radius and `0.35` gap; values as labels outside the bar.
- Horizontal bars hide the value axis (the labels carry the numbers).
- Heatmap cells separated by `4px` gaps; column labels on top.
- Lines are straight between points (no spline: smoothing invents peaks that are not in the data).
- Automatic margins so long group names are never clipped; transparent figure background.

## Typography

**Alata** for page titles, section headings and KPI figures. **Instrument Sans** for all functional
UI copy, table cells, chat messages and button labels. **Red Hat Mono** for ticket IDs
(`IncidentNumber`), filenames and column names.

All numeric figures use `font-variant-numeric: tabular-nums`. Verify Alata renders tabular figures
correctly at KPI sizes; if not, use Instrument Sans for numbers.

```yaml
typography:
  display-md:        { fontFamily: "Alata", fontSize: 36px, fontWeight: 400, lineHeight: 42px, letterSpacing: -0.5px }
  display-md-mobile: { fontFamily: "Alata", fontSize: 28px, fontWeight: 400, lineHeight: 34px, letterSpacing: -0.25px }
  headline-lg:       { fontFamily: "Alata", fontSize: 24px, fontWeight: 400, lineHeight: 30px, letterSpacing: -0.2px }
  headline-md:       { fontFamily: "Alata", fontSize: 18px, fontWeight: 400, lineHeight: 24px, letterSpacing: 0px }
  title-md:          { fontFamily: "Instrument Sans", fontSize: 16px, fontWeight: 600, lineHeight: 22px, letterSpacing: 0px }
  title-sm:          { fontFamily: "Instrument Sans", fontSize: 14px, fontWeight: 600, lineHeight: 20px, letterSpacing: 0px }
  body-md:           { fontFamily: "Instrument Sans", fontSize: 14px, fontWeight: 400, lineHeight: 21px, letterSpacing: 0px }
  body-sm:           { fontFamily: "Instrument Sans", fontSize: 12px, fontWeight: 400, lineHeight: 18px, letterSpacing: 0px }
  label-lg:          { fontFamily: "Instrument Sans", fontSize: 14px, fontWeight: 600, lineHeight: 20px, letterSpacing: 0.1px }
  label-sm:          { fontFamily: "Instrument Sans", fontSize: 11px, fontWeight: 600, lineHeight: 16px, letterSpacing: 0.4px }
  mono-sm:           { fontFamily: "Red Hat Mono", fontSize: 12px, fontWeight: 500, lineHeight: 18px, letterSpacing: 0px }
```

Fonts should be self-hosted under `static/fonts/` in case the corporate network blocks Google Fonts.

## Layout & Spacing

- **Navbar:** full-width, sticky, `72px` high, Rosa Liverpool background.
  Left: **white transparent wordmark** (`static/img/logo-liverpool-blanco.png`, `40px` high — never a logo
  with its own pink background, its pink never matches the navbar exactly), divider and "Analizador de Tickets".
  Right: **"Abrir chat"** pill button (disabled until the analysis finishes).
- **Hero:** gradient band (`#E10098 → #B50079 → #8B005C`, 120°) with decorative stripes echoing the
  Liverpool isotype at 12% opacity, title, intro, 3-step chips and the 3 KPI tiles (translucent white).
  The main content overlaps the hero by `56px` for depth.
- **Page background:** `surface-container-low` (`#F8F9FA`) so white cards stand out. Footer in white.
- **Main area (`.page-container`):** max width `1760px`; side padding `16px` / `24px` (≥640px) /
  `32px` (≥1280px). Two columns on desktop (`≥ 1024px`):
  - **Left — Acciones** (`4/12`, `3/12` from `1536px`): upload card (dropzone, "Analizar", progress
    bar, download buttons) and the scoring explainer. KPIs live in the hero.
  - **Right — Dashboards** (`8/12`, `9/12` from `1536px`): grid of chart cards, 2 per row. Cards that
    need width span the full row: **heatmap**, **AW por grupo**, **evolución temporal** and **tabla Top 10**.
- **Chart heights:** `360px` half-width, `420px` full-width.
- **Chat drawer:** slides in from the **right**, `420px` wide (full width below `640px`), overlays
  the content with a light backdrop. The left column stays visible behind the backdrop.
- **Below `1024px`:** columns stack (acciones first, dashboards after), one chart per row.
- Spacing follows an `8px` base grid (`4px` half-step).

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 40px
  page-margin: 24px
layout:
  navbar-height: 64px
  content-max-width: 1760px
  drawer-width: 420px
  breakpoint-columns: 1024px
  breakpoint-drawer-full: 640px
```

## Elevation & Depth

Hierarchy relies on **low-contrast outlines** (`1px solid outline-variant`) plus soft shadows:

- `card`: `0 1px 2px rgba(26, 22, 24, 0.04)` at rest.
- `card-hover`: `0 8px 24px rgba(26, 22, 24, 0.08)` + `-2px` lift on hover (chart cards only).
- `drawer`: `0 12px 32px rgba(26, 22, 24, 0.10)` for the chat drawer.

Card headers carry an **icon chip** (`36px`, `primary-container` background, `primary` icon);
the Top 10 table uses the error variant.

## Shapes

Cards, chart panels and the dropzone use `12px` (`md`). Buttons, inputs and chat bubbles use `8px`
(`DEFAULT`). Status pills use `9999px` (`full`).

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

Button hovers and dropzone drag-over respond in `120ms`. The chat drawer enters in `250ms` with a
decelerating curve and exits in `180ms`. Additional moments of life:

- **Fade-up** (`400ms`): hero, left cards and each chart on load, staggered `70ms` per chart.
- **KPI count-up** (`700ms`, ease-out cubic) when results load.
- **Progress bar**: animated diagonal stripes while processing; status pill dot pulses.

With `prefers-reduced-motion: reduce`, all transitions and animations are removed (KPIs render the
final value directly).

```yaml
motion:
  state-change: { duration: 120ms, delay: 0ms, timingFunction: ease-out }
  drawer-enter: { duration: 250ms, delay: 0ms, timingFunction: "cubic-bezier(0.2, 0, 0, 1)" }
  drawer-exit:  { duration: 180ms, delay: 0ms, timingFunction: "cubic-bezier(0.3, 0, 1, 1)" }
```

## Page states

| State          | Dropzone             | Analizar  | Progreso | Descargas | Abrir chat | Dashboards       |
|----------------|----------------------|-----------|----------|-----------|------------|------------------|
| Inicial        | Vacío                | Disabled  | Hidden   | Disabled  | Disabled   | Placeholder      |
| Archivo listo  | Nombre + tamaño      | Enabled   | Hidden   | Disabled  | Disabled   | Placeholder      |
| Procesando     | Locked               | Disabled  | Visible  | Disabled  | Disabled   | Logo loader      |
| Completo       | Nombre + "Procesado" | Enabled\* | Hidden   | Enabled\*\* | Enabled  | Charts rendered  |
| Error          | Error message        | Enabled   | Hidden   | Disabled  | Disabled   | Placeholder      |

\* Re-analizar a new file replaces the current analysis (no history).
\*\* "Descargar reporte PDF" stays disabled until the leader delivers the PDF template.

**Logo loader** (`partials/logo_loader.html`): while processing, the whole dashboards column is
replaced by one card with the vectorized Liverpool logo. Its 8 emblem lines draw in, hold and
retract in a 3.2 s loop (staggered 90 ms, outside → inside). The lines use `rosa-liverpool` at
55% opacity, and the wordmark breathes between 20% and 40%. Below the logo: "Analizando tickets…"
plus the progress %. With reduced motion the logo is shown static and complete.

Progress shows tickets processed / total and percentage (e.g. `32,410 / 63,323 · 51.2%`).

## Voice & Content Strategy

- **Audience:** IT support leads and technicians. Neutral Mexican Spanish, clear and direct.
- **Capitalization:** sentence case for headings, labels and buttons.
- **Button labels (canonical):** "Seleccionar archivo", "Analizar", "Descargar Excel",
  "Descargar reporte PDF", "Abrir chat", "Enviar consulta".
- **Copy examples:**
  - Page intro: *"Carga el Excel de tickets para evaluar la calidad de su documentación."*
  - Dropzone: *"Arrastra el archivo .xlsx aquí o selecciónalo en tu equipo."*
  - Chat placeholder: *"Pregunta sobre el análisis…"*
  - Chat out of scope: *"Solo puedo responder preguntas sobre el análisis del Excel cargado."*
- **Chat quick prompts** must match what the agent's tools can answer, e.g.
  "Promedio de score por prioridad", "Top 10 tickets con score más bajo",
  "¿Qué grupo técnico documenta peor?". Never suggest generating charts or editing data.
- **Numbers:**
  - Scores: integers with unit, `72 pts` or `72/100`.
  - Averages: one decimal, `58.4 pts`.
  - Percentages: one decimal, `61.3%`.
  - Counts: thousands separator, `66,652 tickets`.
  - Ticket IDs in Red Hat Mono: `INC000123`.
  - No currency anywhere in this app.

## Components

Canonical specs for the components the app needs. Implemented in Jinja templates + Tailwind
(compiled, not the CDN).

- **Button**
  - `button-primary`: `primary` background, `on-primary` text, `8px` radius, `label-lg`.
  - `button-secondary`: white background, `primary` text, `1px outline-variant` border.
  - Disabled: 40% opacity, `cursor-not-allowed`, plus a `title` explaining why
    (e.g. "Disponible al terminar el análisis").
- **Card:** white, `1px outline-variant` border, `12px` radius, `24px` padding. Header =
  `title-md` title + `body-sm` subtitle + optional download/icon action.
- **Dropzone:** `2px dashed outline-variant` on `surface-container-low`; on drag-over the border
  becomes `primary` and the background `surface-container-high`. Accepts `.xlsx` only.
- **Progress bar:** `8px` track in `surface-container`, fill in `primary`, label below in `body-sm`
  with tabular numerals.
- **KPI tile:** label (`label-sm`, `on-surface-variant`) + value (`headline-lg`, tabular-nums).
  KPIs: tickets totales, score promedio, % con AW vacío.
- **Chart card:** card + Plotly container; chart title in the header, never inside the figure.
  Placeholder before analysis: icon + "Las gráficas aparecerán al terminar el análisis".
- **Data table (Top 10):** `body-sm`, ticket ID in `mono-sm`, score right-aligned with
  tabular-nums, justifications truncated to 2 lines with expand on click.
- **Chat drawer (`drawer-right`):** header in Rosa Liverpool with title "Agente" and close button
  `[×]`; message list; quick prompts; input + "Enviar consulta". Closes with `[×]`, backdrop click
  or `Esc`.
- **Chat bubbles:** user = `primary` background, right-aligned; agent = white with
  `outline-variant` border, left-aligned. Agent text is inserted with `textContent`
  (never `innerHTML`) to avoid injecting model output as HTML.
