# Design patterns — colour roles, buttons, states

The binding rules for how colour is used in the LifeOS UI ("Obsidian &
Bronze"). Every agent reads this before styling anything. Token values live
in `frontend/src/styles/theme.css`; why they look like this is in
`docs/DESIGN_SPEC.md`; Tailwind mechanics are in `docs/TAILWIND_V4.md`.

## 1. Colour roles

Every colour in the UI belongs to exactly one role. A role has one token
per theme; never pick a value by eye.

| Role | Tokens | Night | Day | Used for |
| --- | --- | --- | --- | --- |
| Canvas | `--bg` | graphite gradient | concrete-grey gradient | page background only |
| Surfaces | `--surface-wrap/side/card/table/pop/add` | translucent graphite facets | bone facets | every panel, via `GlassPanel` |
| Text | `--text`, `--text-muted` | bone, warm grey | graphite, dark grey | all body text |
| Quiet | `--secondary`, `--secondary-hover` | #31343a | #d3d2cc | quiet controls (chip, icon, ghost hover), row/cell hover and selection, skeletons |
| **Anchor** | `--btn-2`, `--btn-2-hover`, `--btn-2-off`, `--on-btn-2` | platinum #cbc9c3, dark text | graphite #1c1d20, light text | secondary buttons; by day also the table header band and the selected choice |
| **Accent** | `--gold`, `--gold-hover`, `--on-gold` | #b38a3e | #a87a22 | primary button, logo, avatar, badges, focus, progress bars |
| Accent text | `--gold-text` | #d2ad66 | #5c4317 | text and icons that carry the accent (`action-edit`, labels in gold) — never a fill |
| **Selected** | `--selected`, `--selected-hover`, `--on-selected` | = accent, dark text | = anchor, gold text | the chosen option of a choice control |
| Meaning | `--flow-*`, `--data-*`, `--tag-*` | industrial tones | darker industrial tones | money flows, chart series, identity (agent/workout) |

There is exactly **one dark neutral fill** by day (the anchor #1c1d20, hover
#2c2d31) and **one light neutral fill** at night (platinum #cbc9c3, hover
#e0ded8). A button, a selected tab, a pill segment, the active sidebar item
and the table header band therefore never differ in shade. If a new
component seems to need another dark or light fill, it is one of the roles
above.

## 2. Text on a fill

| Fill | Text | Why |
| --- | --- | --- |
| Accent (`--gold`) | `--on-gold` (dark) in both themes | gold is light enough for dark text by day and night |
| Anchor as an **action** (secondary button) | `--on-btn-2` (the opposite neutral) | an action is neutral; only the primary is gold |
| Anchor as a **state** (selected by day) | `--on-selected` = gold | state is gold: by day the gold moves from the fill to the text |
| Surfaces | `--text`, `--text-muted`; `--gold-text` for accent text | `--gold-text` is darker by day so it keeps 4.5:1 |
| A card wearing an identity colour | `--text`; muted text becomes `--text-on-facet-muted` | set by `facetCardStyle`, readable over the coloured facet |

## 3. Action or state

Gold means **action** (the main thing to do) or **state** (what is chosen,
active, unseen). Everything else is neutral.

- **Action → button.** One `primary` (gold) per form or view: Save, Add,
  Send. Every other action is `secondary` (anchor): Test, Cancel, Load
  file. Low-weight inline actions are `ghost`; CRUD icon buttons are
  `ghost` + `action-edit/delete/repeat/done`. Suggestions are `chip`,
  icon-only quiet buttons `icon`.
- **State → selected.** Choice controls show the chosen option with
  `--selected`: `NavItem`, `SettingsLink`, `SegmentedPill`, `Tabs`
  (`variant="selected"`), the picker buttons in forms (workout icon). At
  night that is gold with dark text, by day the anchor with gold text.
  Never use `primary` to mark a selection.
- **Markers** that say "this is current or yours" stay gold fills with
  `--on-gold`: the unseen badge in the sidebar, the NEURO label, a goal's
  status badge, calendar event chips and your own chat message.
- **Selection inside data** (a calendar day, a history entry, a highlighted
  diff row) is not a choice control: it uses `--secondary-hover`.

## 4. Button variants

| Variant | Role | Night | Day |
| --- | --- | --- | --- |
| `primary` | the main action | gold, dark text | gold, dark text |
| `secondary` | every other action | platinum, dark text | graphite, light text |
| `selected` | chosen tab (via `Tabs`) | gold, dark text | graphite, gold text |
| `ghost` | inline action, unselected tab | transparent → `--secondary-hover` | same |
| `chip` / `icon` / `destructive` | quiet controls | `--secondary` | `--secondary` |
| `link` | text link | underline on hover | same |

All variants live in `styles/components/button.css`; pages never restyle a
button's colours with utilities. `glass`/`outline`/`default` are aliases kept
for shadcn internals.

## 5. Identity colours

Agents and workouts may wear only the ten palette colours
(`components/widgets/palette.ts`, tokens `--tag-*`, utilities
`bg-tag-*`/`text-tag-*`): Brass, Rust, Oxide, Mauve, Slate violet, Steel,
Patina, Moss, Sand, Iron. Gold is never an identity colour (it is Neuro's
and the accent). On a card the colour fills the darker facet
(`facetCardStyle`); in a table cell it is a 3px left edge
(`edgeBackground`); as a dot or icon it is the plain tag. Stored keys never
change; agents can currently store six of the ten (the backend enum).

## 6. Opacity

Interactive states never use opacity or `token/NN` utilities. Opacity is
allowed only for:

- what has not happened yet: 50 % (`EXPECTED_OPACITY`, expected money);
- what is out of scope: 40 % (days outside the month, Council speakers
  not in focus);
- the idle chat composer: 60 %;
- show/hide transitions (opacity 0 ↔ 100).

## 7. Mechanics

- A colour reaches a component as a token utility (`bg-selected`,
  `text-gold-text`, `bg-tag-teal`) registered in `@theme inline`. No raw
  hex or `rgb()` outside `theme.css`; no `bg-(--token)` when a utility
  exists.
- Computed colours (facets, flat tints, chart shades) come only from the
  helpers in `components/widgets/facet.ts`, `components/widgets/palette.ts`
  and `components/charts/groups.ts`, which return token-based values.
- A new role or variant is added here first, then in `theme.css` /
  `button.css`, then used.

## 8. Chat

- **Your messages** are dark bronze (`bg-bubble-user`, `--gold-900`) with
  `--on-bubble-user` text in both themes — warm, clearly yours, and not the
  gold action colour.
- **Agent messages** are flat (`bg-bubble`), never a card or facet: a 3px
  left edge in the speaker's identity colour (Neuro gold) and the name in
  `identityText(colour)`, which pulls the tag toward the text colour so it
  reads in both themes.
- Turns are 1.5rem apart (`gap-6`), text `leading-relaxed`.
- **Working** is `AgentActivity` (`components/chat/AgentActivity.tsx`), a
  flat strip on `--facet-base` with the agent's edge, avatar, the live phase
  in small caps and a sweeping bar — never a card. Neuro's strip sits in the
  thread; a worker's strip sits at the foot of the agents panel.
- **Avatars:** Neuro is always `AgentAvatar`, in solid tokens only: a
  neutral dashed ring (`--avatar-ring`), bronze ticks and arcs
  (`--gold-700`), an empty hexagon with a `--gold` edge, and bars in `--gold-300` with the middle one `--gold-100`. Worker agents are
  `DomainAvatar` (`components/agent/DomainAvatar.tsx`): a hexagon in their
  identity colour with the domain's sidebar icon in `--on-tag`, inside a
  dashed ring in the same colour that turns like Neuro's outer ring.
