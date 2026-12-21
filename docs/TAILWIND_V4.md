# Tailwind v4 conventions (LifeOS)

How styling is written in this repo. Based on the Tailwind v4 docs
(theme variables, adding custom styles, functions and directives).
The VS Code setting `tailwindCSS.lint.suggestCanonicalClasses: "error"`
(.vscode/settings.json) enforces the canonical-class rule in the editor.

## Layers and where things live

Cascade order is `theme, base, components, utilities` — utility classes
always override component classes, which is what makes the
`className` prop the override mechanism for reusable components.

| File | What |
|---|---|
| `frontend/src/styles/index.css` | Entry point: imports + `@layer base` global plain CSS (page defaults, cursor pointer, focus ring, scrollbars, root font scaling). The only place for plain base CSS. |
| `frontend/src/styles/theme.css` | Design tokens: `@property` registrations, day/night palettes (`:root` / `[data-phase]`), and the `@theme inline` mappings that turn tokens into utilities. Plain CSS by design — token values are CSS variables. |
| `frontend/src/styles/components/button.css` | `.btn` base + `.btn-{variant}` + `.btn-{size}` in `@layer components`, built with `@apply`; states via `@variant`. |
| `frontend/src/styles/components/forms.css` | `.field`, `.field-label`, `.section-label` via `@apply`. |
| `frontend/src/styles/components/layout.css` | `.rule-fade`, `.button-card-grid` via `@apply`. |
| `frontend/src/styles/animations.css` | AgentAvatar core + CoreLoader keyframes. Plain CSS — keyframe/SVG animation has no utility equivalent. |
| `frontend/src/styles/utilities.css` | `@utility` registrations: `cut-sm`, `bg-surface-{wrap,card,table,side,pop,add,add-hover}`. |

## Rules

1. **Canonical classes only.** If a value exists as a theme token, use its
   utility (`text-gold-text`, `bg-gold`, `border-edge`, `rounded-chat`,
   `shadow-raised-card`) — never the arbitrary var() shorthand
   (`text-(--gold-text)`, `shadow-[var(--highlight),…]`,
   `rounded-[10px]`). Register the token in `@theme inline` instead
   (theme.css) and the canonical class exists. Namespaces: `--color-*`,
   `--text-*`, `--radius-*`, `--shadow-*`, `--font-*`, `--spacing-*`.
   Remaining arbitrary values are for one-off measures with no token
   (`text-[13px]`, `tracking-[0.18em]`, `w-[88%]`) and for the Radix
   runtime variable in the tooltip.
2. **Reusable UI = component classes.** Anything used in several places
   with several looks (buttons, fields) is a class in
   `@layer components`, written with `@apply` (+ `@variant` for
   hover/disabled/focus states, nested `&` rules for pseudo-elements
   and child selectors). Never plain CSS declarations there except
   values Tailwind cannot express (none today in button/forms/layout;
   animations.css is the documented exception).
3. **Single-purpose custom classes are `@utility`** (utilities.css):
   they work with variants (`hover:bg-surface-add-hover`) and sit in
   the utilities layer.
4. **React wrappers stay thin.** `Button` maps `variant`/`size` props to
   `.btn-*` classes; callers keep using props and override with
   `className` utilities. Same pattern for any future component class.
5. **Plain CSS only where listed above**: palettes/tokens (theme.css),
   base defaults (index.css), keyframes (animations.css). Everything
   else is `@apply` or a utility class in markup.
6. **Surface gradients paint through `bg-surface-*`** — the tokens are
   gradients, and `bg-(--surface-…)` would compile to background-color
   and paint nothing. Gradients also need `bg-origin-border`.

7. **Three screen sizes.** `theme.css` clears Tailwind's breakpoints
   (`--breakpoint-*: initial`) and defines `--breakpoint-laptop` (64rem)
   and `--breakpoint-desktop` (100rem). Use `laptop:`, `desktop:` and
   `max-laptop:`; in CSS files `@variant laptop { … }`. `sm:`/`md:`/`lg:`/
   `xl:` generate nothing. Container queries (`@md:`) are unaffected.

## Token map (theme.css `@theme inline`, additions)

Direct phase tokens: `--color-text`, `--color-text-muted`,
`--color-placeholder`, `--color-secondary-hover`, `--color-edge`,
`--color-underline`, `--color-overlay`, `--color-glass-bg-strong`,
`--color-btn-2{,-hover,-off}`, `--color-on-btn-2{,-off}`,
`--color-selected{,-hover}`, `--color-on-selected`, `--color-on-table-head`,
`--color-tag-*` (identity palette).
Palette-only tokens (used through `var()`, no utility): the gold ramp
`--gold-900…100`, data series `--data-1…6`/`--data-other` and identity tags
`--tag-*` — see `docs/DESIGN_SPEC.md`.
Design radii: `--radius-panel` (14px), `--radius-nav` (12px),
`--radius-chat` (10px), `--radius-thumb` (8px), `--radius-chip` (6px),
`--radius-micro` (2px).
Composite shadows: `--shadow-highlight`, `--shadow-raised-card`,
`--shadow-raised-pop`, `--shadow-glow`.
(Plus the earlier shadcn-semantic mappings — foreground, muted, primary,
sidebar, accent… — which stay for shadcn-internal components.)

## Verifying a styling change

- `npm run build` compiles all `@apply`/`@utility`/`@variant` blocks;
  grep the built CSS (`dist/assets/*.css`) for the expected selectors.
- `rg '-\(--' frontend/src -g '*.ts' -g '*.tsx'` (with `--` before the
  pattern) should return only the Radix tooltip origin variable.
- Editor: no `suggestCanonicalClasses` diagnostics.
