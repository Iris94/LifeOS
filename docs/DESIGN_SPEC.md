# Design spec — "Obsidian & Bronze" redesign

Status: implemented (steps 1-7, 2026-12-21); the rules live in `AGENTS.md`,
this file keeps the rationale and token tables. Colour roles and button
rules: `docs/DESIGN_PATTERNS.md`. Replaces the colour language of
"Graphite & Gold" while keeping its structure (tokens in
`frontend/src/styles/theme.css`, rules in `docs/TAILWIND_V4.md`, components
listed in `AGENTS.md`). Layout, breakpoints, component set and the
`AgentAvatar` drawing do not change.

## 1. Why

Today the app speaks three colour languages at once:

1. the graphite/gold shell,
2. pastel washes on cards (workout pink/mint, agent tints),
3. a rainbow data palette (`--chart-1..6`: orange, teal, amber, violet,
   pink, blue) that makes the Finances donut the loudest thing on screen.

The light theme also lacks definition: background, sidebar, wrap and cards
all sit between `#f0eeea` and `#d2d4d7`, so the layers melt together.

## 2. Reference (concept art, personal mood board)

What the reference does, and what we take from it:

| Observation | Rule for LifeOS |
| --- | --- |
| Matte black / cool graphite dominates (#141518 – #2a2b2f) | Dark theme stays graphite; one neutral ramp for everything structural |
| Concrete grey mid-tones around the figures | Light theme background is concrete grey, not near-white |
| Bone / cream paper as the light contrast, never pure white | Light surfaces are bone (#ecebe6), never #fff |
| Gold is metal: bronze → champagne; shine comes from neighbouring facets of different lightness | Gold is a 5-step ramp; "metal" comes from adjacent solid steps, not glow |
| Gold covers little area but is clustered | Gold only for state/action and the single top data series |
| Hard diagonal cuts, triangles, facets, no rounding | Facets (hard-stop gradients, corner triangles) instead of soft washes |

## 3. Principles

1. **One neutral, one metal.** Graphite/concrete/bone for structure, the gold
   ramp for meaning. Every other hue must earn its place (money flow,
   identity tag) and is desaturated to an "industrial" tone (patina, oxide,
   steel, rust, brass).
2. **Lightness separates, hue explains.** Data series are separated by
   lightness steps of the gold and graphite ramps; a hue appears only when it
   means something (income/expense/savings).
3. **Facets, not washes.** Colour on a card fills its darker facet (a hard
   diagonal cut), in a cell it is a thin edge — never a soft tinted wash.
4. **Light theme has anchors.** Dark graphite elements (active nav item,
   table header band) give the light theme its definition, as the black
   figure does on the grey reference.
5. Existing rules stay: interactive states are SOLID tokens, translucency
   only in surface tokens and the overlay, shadows only on clickable cards,
   one `--gold` per theme.

## 4. Tokens

All values are starting points, to be tuned on screen. Every text/background
pair must keep ≥ 4.5:1 (≥ 3:1 for large numbers and non-text marks).

### 4.1 Gold ramp (new, both themes)

| Token | Night | Day | Use |
| --- | --- | --- | --- |
| `--gold-900` | #5c4317 | #4a3510 | pressed, deep facet |
| `--gold-700` | #8a6526 | #7a5a1c | facet shade, data series 2 |
| `--gold-500` | #b38a3e | #a87a22 | = `--gold` (buttons, active, logo, avatar) |
| `--gold-300` | #d2ad66 | #c9a14a | = `--gold-hover`, light facet |
| `--gold-100` | #e9d4a2 | #e2c88e | highlight facet, data series 3 |

`--gold-text`: night #d2ad66, day #5c4317 (check ≥ 4.5:1 on bone and on the
table head). Hover = one step lighter, pressed = one step darker — still solid.

### 4.2 Neutrals

| Token | Night | Day ("Concrete") |
| --- | --- | --- |
| `--bg` | linear 165deg #0c0d0f → #141518 → #0e0f11; gold radial only behind the avatar, ≤ 0.10 alpha | linear 165deg #cfcfcb → #bdbdb9 → #a9aaa7; gold radial behind the avatar ≤ 0.18 |
| `--surface-wrap` | facet: 135deg rgba(30,31,35,.72) 0 58%, rgba(24,25,28,.66) 58% | facet: 135deg rgba(226,225,220,.72) 0 58%, rgba(214,213,208,.68) 58% |
| `--surface-side` | soft 180deg fade of the wrap colours (a hard facet reads as a seam on a tall panel) | same |
| `--surface-card` | facet: 135deg rgba(34,35,39,.94) 0 60%, rgba(29,30,34,.95) 60% | facet: 135deg #eeede8 0 60%, #e4e3dd 60% |
| `--surface-pop` | #222327 → #1a1b1e | #f0efea → #e2e1db |
| `--surface-table` | = card | #dddcd6 (flat) |
| `--table-head` | #2a2b2f | #2a2b2f with `--on-table-head` #ecebe6 (anchor band) |
| `--edge` | rgba(255,255,255,.06) | rgba(20,21,24,.10) |
| `--rule` | rgba(255,255,255,.10) | rgba(20,21,24,.22) |
| `--text` | #ecebe6 | #141518 |
| `--text-muted` | #a19f99 | #4a4b50 |
| `--field` | #141518 | #f3f2ee |

The facet = hard-stop gradient with a 2–4 % lightness difference. It must be
barely visible; if it reads as a stripe, lower the difference.

### 4.3 Money flows (semantic, desaturated)

| Token | Night | Day |
| --- | --- | --- |
| `--flow-income` (patina) | #7fa08e | #4f7562 |
| `--flow-expense` (oxide) | #b0604a | #96452f |
| `--flow-savings` (steel) | #6f8a9c | #4a6577 |

These also drive the CRUD action colours (`action-delete`, `action-repeat`,
`action-done`) through the existing tokens — no change in `button.css`.

### 4.4 Data series (replaces `--chart-1..6` for charts)

New `--data-1..6` + `--data-other`. Order = lightness alternation, so
neighbours in a donut always differ in lightness.

| Token | Night | Day |
| --- | --- | --- |
| `--data-1` | #c9a14a (gold) | #a87a22 |
| `--data-2` | #8b8d92 (steel) | #4a4c51 |
| `--data-3` | #e2c88e (champagne) | #5c4317 (deep bronze) |
| `--data-4` | #5a5c61 (graphite) | #8b8d92 |
| `--data-5` | #8a6526 (bronze) | #d2ad66 |
| `--data-6` | #b9bbbe (silver) | #2a2b2f |
| `--data-other` | #3c3e43 | #b3b4b1 |

### 4.5 Identity palette (agents, workouts)

Sixteen colours, the only ones an agent, workout or project may wear
(`components/widgets/palette.ts`). Stored `color_key` values are never
renamed; the workout key `gold` shows as Brass (gold is never an identity).
Agents can store six keys (orange, teal, amber, violet, rose, blue) until the
backend enum grows.

| Key | Night | Day | Name |
| --- | --- | --- | --- |
| amber | #b8954a | #8f6d24 | Brass |
| orange | #c07440 | #9c5426 | Rust |
| red | #a5473b | #8a3529 | Oxide |
| rose | #9a5f78 | #7a4058 | Mauve |
| violet | #7a7396 | #574f75 | Slate violet |
| blue | #5f7d9c | #3e5b79 | Steel |
| teal | #4f8f86 | #2f6a62 | Patina |
| green | #6f8a55 | #4b6136 | Moss |
| yellow | #a8a070 | #7f7843 | Sand |
| slate | #7c7e84 | #55575d | Iron |
| clay | #c08f78 | #87563f | Clay |
| wine | #b0596c | #692a3a | Garnet |
| cobalt | #7485c0 | #35477f | Cobalt |
| petrol | #4c94ad | #1d586b | Petrol |
| pine | #58a07c | #245a40 | Pine |
| olive | #96923c | #5e5c1e | Olive |

On a card the colour fills the darker facet: `color-mix(in oklab, tag
--facet-mix, --facet-base)` (night 55 % into #1d1e22, day 45 % into
#e4e3dd); muted text there becomes `--text-on-facet-muted`.

## 5. Components

### 5.1 Charts (`Chart`, `SliceList`, `features/finances/display.ts`)

- Breakdown donuts (income, expenses, savings) show **only the main
  groups** (`components/charts/groups.ts`), each in one industrial hue:
  categories gold, monthly steel, yearly slate, a domain its agent's colour
  (fallback: brass/rust/oxblood/patina). The entries are in the lists next
  to the donut; the list title carries the group's dot. Shading every entry
  inside its group was tried before and was hard to read.
- The overview donut keeps the flow colours and always has the same four
  parts: spent, reserved, savings, left.
- Line/area charts: one series = gold; comparison series = steel; flows keep
  `--flow-*`. Area fill = the series colour at a flat low alpha (chart fills
  are surfaces, so translucency is allowed there).
- Expected (not yet happened) stays at 50 % opacity.

### 5.2 Cards (`CardButton`, `Card`, `workoutAppearance.ts`, `agentAppearance.ts`)

- Drop the colour wash (`color-mix` gradient over `--surface-card`).
- Identity colour fills the card's **darker facet** (the part past the
  60 % diagonal cut), mixed into the theme's facet base; muted text on the
  card switches to `--text-on-facet-muted` (`facetCardStyle` in
  `components/widgets/facet.ts`). No colour key → the plain card. History
  cells get a hard 3px left edge (`edgeBackground`).
- `.cut-sm` chamfer stays the small-element motif; cards may get the same
  chamfer on the top-right corner so the facet sits in the cut.
- `AddCardButton` (`--surface-add`): replace the gold spill with a facet: card
  surface + a gold-100/gold-300 diagonal band in the top-left third, hard
  edges.
- Finance table washes (`TransactionsTable`) keep `meta.style`, but take the
  flow token as a flat tint instead of a fading gradient.

### 5.3 Shell

- Sidebar active item: night = solid `--gold` with `--on-gold` (as now);
  day = solid graphite #1c1d20 with `--gold-300` text and icon. This changes
  the "active states use `--gold`" rule for the day theme only.
- Briefing badge stays gold in both themes.
- Composer and wrap keep their 3px backdrop blur.
- Section labels (`PageSection`) unchanged.

### 5.4 Background network

- Keep lines and nodes only. Triangle fills were tried (engine triangles,
  then a slow-fade overlay) and dropped: not worth the extra drawing. The
  particle count is 25 % lower than the original network.
- The gold radial moves to sit behind the `AgentColumn` avatar only.

### 5.5 Unchanged

`AgentAvatar` drawing, layout and breakpoints, component set, `CoreLoader`,
`Modal` sizes, `SegmentedPill` shape, typography.

## 6. Implementation order

Each step is one commit and is checked in both themes on Overview, Body and
Finances before the next.

1. **Tokens.** Add the gold ramp, `--data-*`, `--tag-*`, new neutrals and
   flows in `theme.css`; keep `--chart-*` as aliases to `--tag-*` for one step
   so nothing breaks.
2. **Charts.** `display.ts` → `--data-*`; top-5 + Other grouping; `Chart`
   line/area colours; `CouncilPage`/`GoalsPage` usages of `--chart-*`.
3. **Identity.** `agentAppearance.ts` and `workoutAppearance.ts` → `--tag-*`
   and the corner facet; remove `--chart-*` aliases; update picker labels.
4. **Cards & add button.** Facet surfaces, `facet-corner` utility,
   `AddCardButton`, table washes.
5. **Light theme shell.** Active nav, table head band, contrast pass.
6. **Background.** Radial behind the avatar; triangle fills.
7. **Docs.** Update `AGENTS.md` (rename the theme to "Obsidian & Bronze",
   day active-state rule, chart/tag rules),
   `docs/TAILWIND_V4.md`, and remove anything this spec contradicts.

## 7. Acceptance

- No pastel washes and no rainbow series anywhere; the only saturated hues are
  gold, the three flows and identity facets.
- In the day theme, sidebar, wrap, cards and background are distinguishable
  at a glance (no layer melts into the next).
- All text pairs ≥ 4.5:1; chart marks ≥ 3:1 against their surface.
- Existing tests pass; tests that assert `--chart-*` strings are updated.

## 8. Decisions (2026-12-21)

- Day active nav: solid graphite #1c1d20 with `--gold-300` text and icon;
  night keeps solid `--gold`.
- Donuts: top 5 categories + "Other"; the list next to the donut shows all.
- Background network: a few closed triangles get a flat low-poly fill.
- The theme is renamed "Obsidian & Bronze" in all docs (step 7).
