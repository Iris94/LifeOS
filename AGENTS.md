# AGENTS.md — Life OS working rules

## Repository (single source of truth)

- **All LifeOS work goes into this one repository:**
  `https://github.com/Iris94/LifeOS` (remote `origin`, branch `main`).
- Never create a separate repository for LifeOS — not per laptop, not per
  machine, not per subsystem (frontend/backend/docs all live here).
- The project is developed on two laptops from this same repo: pull before
  work, push after. Keep `main` as the shared, working branch.
- Commit messages, code, comments and identifiers are in English.
- Never commit secrets: `.env` files, API keys, tokens or credentials
  (see `.gitignore`). `.env.example` stays committed as the template.

## Direction

- Build strictly phase by phase (Phase 0 → 8) per
  [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md); the Phase 0 frontend spec
  is [`docs/DASHBOARD_SPEC.md`](docs/DASHBOARD_SPEC.md). Do not implement
  future phases early. The Body domain is built per
  [`docs/BODY_SPEC.md`](docs/BODY_SPEC.md) (workout templates and logs,
  progress from the logs, food entries with optional agent analysis;
  worker agents are added from Settings).
- Secondary routes (`/settings`, `/body`, `/finances`, …) never get a
  big `<h1>` page title — the active sidebar item already shows where the
  user is. Every secondary route uses the reusable `PageContainer`
  wrapper (100% width, `h-full` height under the header with
  internal `overflow-y-auto` scroll, `GlassPanel` `wrap` variant:
  `--surface-wrap` gradient, 14px radius, 1px `--edge` border, no shadow).
  Dashboard cards use the `card` variant (`--surface-card` gradient) so
  they stay readable over the background.
- **Colour roles, button variants, text on fills, action vs. state and
  opacity are defined in [`docs/DESIGN_PATTERNS.md`](docs/DESIGN_PATTERNS.md)
  — read it before styling anything; it wins over any older wording here.**
- Visual design is "Obsidian & Bronze" (rationale and token tables in
  [`docs/DESIGN_SPEC.md`](docs/DESIGN_SPEC.md); tokens in
  `frontend/src/styles/theme.css`; styling rules in
  [`docs/TAILWIND_V4.md`](docs/TAILWIND_V4.md) — canonical classes only,
  component looks in `@layer components` via `@apply`, one-off custom
  utilities via `@utility`, plain CSS only in the base/theme/animations
  files): interactive states (hover, active,
  selected, focus) are always SOLID tokens — never translucent gold or
  opacity variants; translucency lives only in surface tokens and the
  dialog overlay. Gold means state or action. All surfaces go through
  `GlassPanel` variants (`wrap`/`card`/`table`/`side`/`pop`; `table` is
  only for `DataTable` and is greyer by day, with a header band and darker
  lines, so tables stand out without a shadow); chamfered small
  elements use `.cut-sm`; the triangle motif is the single
  `TriangleMark` component. `AgentAvatar` is Neuro's alone: its shape never changes, its
  colours are solid tokens, and only its container may change (a 3D mesh was
  tried on 2026-12-24 and dropped because it lagged). Worker
  agents use `DomainAvatar`. One neutral, one metal: graphite/concrete/bone for
  structure and the gold ramp (`--gold-900…100`, `--gold` = 500,
  `--gold-hover` = 300) for meaning; every other hue is a desaturated
  industrial tone (patina, oxide, steel, rust…) and must mean something.
  One gold per theme: logo, avatar and the primary button use `--gold`;
  `--gold-text` is only for text. One anchor per theme (`--btn-2`, the
  opposite neutral: graphite #1c1d20 by day, platinum at night) for
  secondary buttons, the day table header band and the day selected
  state. Selected choices (sidebar item, pill segment, tab, picker) use
  `--selected`: gold at night, the anchor with gold text by day. Buttons:
  `primary` is the one main action (gold), `secondary` every other action
  (anchor), a chosen tab is `selected`. CRUD icon buttons carry their
  action colour by meaning (`action-edit` gold-text, `action-delete`
  flow-expense oxide, `action-repeat` flow-savings steel, `action-done`
  flow-income patina — all existing theme tokens, defined in
  `styles/components/button.css`), never one colour for every action.
  Surface tokens are gradients:
  always paint them with `bg-origin-border bg-(image:--surface-…)`, because
  `bg-(--surface-…)` compiles to `background-color` and paints nothing, and
  without `bg-origin-border` the gradient repeats under the border. `wrap` and
  `side` stay see-through with a 3px blur so the network behind them is just
  visible. Surfaces are facets: hard-stop gradients 2–4 % apart in
  lightness, never soft fades. The light theme ("Concrete") is never white:
  a concrete-grey background, bone surfaces (#eeede8), a graphite table
  header band (`--table-head`/`--on-table-head`) and graphite active nav as
  anchors, a darker `--gold` and `--gold-text`. Identity colour on a card
  (agent or workout `color_key`, only from the 16-colour palette in
  `components/widgets/palette.ts`) fills the card's darker facet
  (`facetCardStyle` in `components/widgets/facet.ts`), in a table cell a
  3px left edge (`edgeBackground`) — never a pastel wash. Table tints are
  flat (`flatTint`), never fading.
- **Three screen sizes, nothing else.** They are defined once, as
  `--breakpoint-*` in `frontend/src/styles/theme.css`, and Tailwind's own
  `sm`/`md`/`lg`/`xl` are removed (those prefixes do nothing):
  no prefix = phone and tablet, one layout; `laptop:` from 1024px (13" to
  19" screens); `desktop:` from 1600px (everything larger or wider). Every
  grid, column and layout decision uses these three. JavaScript uses
  `LAPTOP_QUERY` from `hooks/useMediaQuery.ts`, never its own number. Pages
  are 12 columns: on phones every section takes all 12. A panel inside a
  section may follow its own width (auto-fill or a container query), and
  the shell's few fluid sizes below stay as they are.
- **Button cards** (`CardButton`, `AddCardButton`) always sit in
  `.button-card-grid`: never wider than 3 of 12 columns on desktop, 4 on
  laptop, 12 on phones. Their minimum height is 11rem, built into the
  components, so pages never set one, and they never share a grid row with
  something taller (a chart) that would stretch them. Icons and text inside
  are in rem so they scale with the card.
- Shell layout: the side padding (`px-4 laptop:px-8`) lives once, on the
  `AppShell` root; header, sidebar and content never add their own. From `laptop`
  up there are two columns: the main one (header 3rem, 3.75rem from 1600px;
  sidebar `clamp(10.5rem, 9.1vw, 14.5rem)`; content centred at max 1920px) and
  `AgentColumn`, a fixed narrow column for the avatar (6rem, 8rem from 1920px)
  that never grows, so all other width goes to the content. While the chat
  overlay is open the column hides and Neuro's avatar heads the overlay's
  right panel instead. Settings and the
  clock sit at the foot of the sidebar (short date until the sidebar is full
  width). Neuro's message is an absolute
  bubble over the content that closes by itself once read (a click on the avatar reopens it),
  and the chat composer floats over the full-height content at 60% opacity
  until hovered, focused or filled in (the one allowed opacity state). Below
  `laptop` there is no sidebar (the navigation is a sheet) and the chat stays docked under the content.
- **No pop-ups.** No modals, dialogs, confirm boxes, popovers or hover
  tooltips for actions and forms: create, edit and results happen in place,
  inside the page's `PageContainer`. The only exceptions are Neuro's
  message bubble, the chat, and the one `Modal` component, used only for
  adding/editing workouts, food entries and finance transactions, the
  finance Monthly list, proposal details on the Overview, adding/editing
  hunts, and adding/editing
  agents and providers (Settings opens them from its `AddCardButton`
  cards, the same logic as creating a workout). The navigation
  sheet on phones and tablets stays, it is navigation.
- Waiting: every wait the user can see uses `CoreLoader`
  (`components/feedback/CoreLoader.tsx`) — `overlay` over the card or form that
  is busy (never the whole screen), `inline` in text. Never a spinner. Its
  label must say what really happens ("Establishing connection" only while a
  connection is being tested).
- Reusable layout pieces: `<hr className="rule-fade" />` is the only divider
  between page sections (token `--rule` per theme). `SideScroller`
  (`components/layout/SideScroller.tsx`) is for panels that sit next to each
  other on desktop and scroll sideways on phones; its gold bar on top shows
  that there is more. Use these two instead of building new ones.
  `PageSection` (`components/layout/PageSection.tsx`) titles a page
  section; `Card`/`CardButton` (`components/widgets/`) are the one card
  surface (whole-card button where a card opens something, no nested
  buttons); `AddCardButton` (`components/widgets/AddCardButton.tsx`) is the
  card-shaped add button (centred icon, title under it, `--surface-add`
  gradient spilling into light gold; props `title`, `icon?` — the title is
  the label, no column labels); `ConfirmButton`
  (`components/widgets/ConfirmButton.tsx`) is
  the two-click destructive action (4 s or blur resets it); `Modal`
  (`components/ui/modal.tsx`) is the one modal — backdrop clicks do not
  close it while `dirty`, and `busyLabel` (or `busy`, when the content
  shows its own loader) blocks closing entirely while
  saving. It is always as tall as its content, up to 85% of the screen,
  and then scrolls. Two widths only: default (max 60rem: forms, lists) and
  `size="wide"` (75% of the screen, max 120rem: the workout editor,
  proposal details, agent forms and the finance Monthly list).
  Form footers live in the Modal `footer` (pinned while the body
  scrolls): normal-width Cancel/Save at the right, submitted via
  `form="<id>"`; forms never render their own full-width button row.
  `SegmentedPill` (`components/ui/segmented-pill.tsx`) is
  the one pill: no shadow, no inner padding at all, every segment flat with
  no radius of its own, an equal share of the width and at least 20px, the
  chosen one in `--selected` — never rebuild a
  pill by hand. `DataTable` (`components/data/DataTable.tsx`) renders a table
  from `laptop` up and one card per row below it from the same columns
  (column `meta.mobile` roles), with loading/error/empty states inside;
  column `meta.style(row)` tints a cell (and the matching mobile title/
  value block) — that is how workout colours and numeric tints are done.
  Tables page on the server (`Pager`/`LoadMore` in
  `components/data/Paging.tsx`): 25 rows at a time on desktop (Previous/Next),
  10 cards at a time on phones behind "Load more"; rows beyond the page
  are not fetched. A column that shows a number is always tinted with the
  primary (gold) — the whole cell on desktop, the value block on mobile,
  text in `--gold-text` — and before building any new table, ask which
  columns should get that treatment and propose candidates.
- **Charts:** there is one `Chart` (`components/charts/Chart.tsx`): pick the
  `type` (`line`, `area`, `donut`) and send the data; it loads recharts
  itself and brings its own skeleton. A new kind of chart is a new `type`
  there, never a chart inside a feature. Charts sit directly on the page in
  a plain `div`, never in a card or panel. `SliceList`
  (`components/charts/SliceList.tsx`) is the list of amounts next to a
  donut; what has not happened yet is drawn at 50% opacity. Data colours
  are `--data-1…6`/`--data-other` (gold and graphite steps that alternate
  in lightness), never identity tags. Breakdown donuts (finance income/
  expenses/savings) show **only the main groups** (`groupSlices` in
  `components/charts/groups.ts`), each in one hue: categories gold, monthly
  steel, yearly slate, a domain its agent's colour. The entries are in the
  lists next to the donut, with the group's dot at the list title.
  Hue appears in charts only as meaning (`--flow-*`).
- **Shadows:** a drop shadow means "you can click this whole card", so only
  `CardButton`, `AddCardButton` and clickable mobile rows of `DataTable`
  have one. Tables, panels, `Card`, pills and plain buttons never do. Layers
  that really float over the page (modal, sheet, tooltip, Neuro's bubble)
  keep `shadow-raised-pop`.
- **Tabs** inside a section use `Tabs` (`components/ui/tabs.tsx`): plain
  buttons next to each other, as wide as their text. `SegmentedPill` is for
  short choices (a period), never stretched over a page or a modal; Income/
  Expense and Subscription/Recurring in the finance modals are `Tabs`.
- Form fields are styled once, in `styles/components/forms.css`: `.field` on every input,
  select and textarea (`Input` and `Textarea` already have it), `.field-label`
  on the wrapping label. Never repeat those styles on a page. Placeholders use
  `--placeholder`, which is barely visible on purpose, so an example never
  looks like a typed value; anything the user must read goes in the label or in
  the text under the field.
- Every LLM call goes through `LLMRouter.chat_completion`, which hands over to
  the next active provider by itself (order, limits and cooldown live in
  `backend/app/services/provider_fallback.py`): the agent's provider first,
  then the others in the order they were added. A model that writes nothing
  for 8 s loses its turn (the last one gets 45 s), an answer that has started
  is never cut off, and a failed provider goes to the back for 2 minutes. The
  override model is sent only to the agent's own provider. `agent_runs.output`
  records who answered and why the others did not. Never add retries or a
  second fallback in an endpoint or agent.
- Worker agents are added in Settings (name, domain, instructions — typed
  or loaded from a `.md` file — optional provider/model; the server makes
  the slug from the name and the role is always `worker`). Neuro is seeded
  by hand (`backend/app/seed.py` plus `agents_specs/neuro.md`) and stays
  protected: no domain, no deactivating, no deleting (409). An agent's
  instructions live in `agents.instructions` (`AgentEngine._load_spec`
  prefers them over the spec file). An agent may carry an optional
  `color_key` from the identity palette (`--tag-*`, `palette.ts`, never gold;
  projects and workouts use the same one, projects as `ProjectMark`); null is the plain card. Keys are
  stored and never renamed; only token values and labels may change.
  Neuro's colour cannot be set (409) — his gold is the avatar's. Chat has no memory: each message goes
  to the model alone, although every run is logged with its input and
  output in `agent_runs`.
- Domains are fixed code keys (`body`, `goals`, `finances`, `car`, `schedule`,
  `projects`, `hunt`) in
  `backend/app/core/domains.py`, served by `GET /api/domains` — the
  frontend takes the list from there and never rewrites it.
  `agent_reports.domain` uses the same keys. A new domain is a code
  change, never a migration; an existing key is never renamed.
- The Body domain: frontend `frontend/src/features/body/` (`BodyPage` on
  the `grid` `PageContainer`, `WorkoutGrid`/`WorkoutEditor` (wide
  `Modal`, two columns: settings incl. the colour/icon pickers, then the
  exercise picker and list)/
  `WorkoutLogger` in the `Modal`, `ExercisePicker`, `ProgressPanel` with
  lazy-loaded recharts, `FoodPanel` (always today's date — there is no
  period choice any more; the backend still accepts ranges for history),
  `HistoryPanel` on `DataTable`)
  talks to `backend/app/api/body.py` (`/api/body`) and the services in
  `backend/app/services/body/`. The exercise catalogue is
  `backend/app/data/exercises.json` (free-exercise-db, loaded once,
  images via jsDelivr — provenance unresolved, personal use only), never
  rows in the database. Templates and done workouts are separate tables;
  a log keeps its own copy (including the template's `color_key` /
  `icon_key` snapshot) and survives template deletion. Progress
  numbers are computed from the logs in `services/body/progress.py` —
  agents only pick the metric and write one note
  (`set_progress_focus` → `agent_reports`), never numbers. Food analysis
  runs as a FastAPI background task in its own session
  (`services/body/food.py`): body agent JSON via `LLMRouter` `json_mode`
  plus the `TASK_CONTRACTS` format rules in `AgentEngine`, then Neuro's
  comment; a stale-token guard keeps an old job from overwriting a newer
  edit, and `pending` older than 3 minutes reads as `failed`. On the
  frontend a running analysis is followed by `useFoodAnalysisWatcher` in
  `AppShell` (never by the page, so leaving `/body` does not strand the
  bubble); whatever starts one calls `useFollowFoodAnalysis`.
- The Car domain (`docs/CAR_SPEC.md`): frontend `frontend/src/features/car/`
  (`CarPage` on the `grid` `PageContainer`: vehicle switcher when several
  vehicles exist, vehicle summary panel with a gold `CarSilhouette` per
  body type, mileage `Chart`, "Your take" note input, entries table on
  `DataTable`; adding is VIN-only — the decode fills the summary and one
  button creates the vehicle, the full form remains the manual fallback
  and for edits in the `Modal`) talks to
  `backend/app/api/car.py` (`/api/car`) and `backend/app/services/car/`
  (vehicles/entries CRUD — every vehicle is its own row, entries carry
  its id; `catalog.py` proxying the free NHTSA vPIC
  makes/models/VIN-decode endpoints — called only while picking a vehicle,
  summary fields copied into the row, no images in the free catalog).
  The next small service is a user-set odometer (`next_service_km`); the
  big service is a fixed 60,000 km interval computed in Python (anchored
  at the last logged big service, or the purchase mileage), never
  input. Weekly/monthly/opinion jobs only — no daily job. Worker agent Apex
  (`agents_specs/car.md`) interprets computed facts; it never invents
  mechanical facts about the specific car. Chat edits (`car_extract`:
  vehicle field updates, mileage entries) apply through the same
  vehicle/entry services under the chat confirmation policy.
- The Goals domain (`docs/GOALS_SPEC.md`): frontend `frontend/src/features/goals/`
  (goal cards with Complete/Extend/Failed/Reopen only — goals are created
  in chat, never from a form on the route; the target date, domain and
  amount are all optional, and an untagged goal simply belongs to no
  domain's facts; a primary domain tag plus `extra_domains` visibility
  tags work exactly like finance transactions, and every status change
  emits inbox facts to the tagged domains; finished goals render in a
  separate Finished section) talks to `backend/app/api/goals.py` (`/api/goals`) and
  `backend/app/services/goals/`. Money estimates are Python-only
  (`refresh_goal_estimates` in the finance daily job); an expense that might
  fulfil a money goal becomes a `goal_spend` finance question and never
  completes the goal by itself. Neuro delegation to the goals agent
  (Summit, `agents_specs/goals.md`) runs `goal_extract` and saves stated
  goals through the same `create_goal` service (subject to the chat
  confirmation policy below).
- The Schedule domain (`docs/SCHEDULE_SPEC.md`): frontend
  `frontend/src/features/schedule/` (month calendar directly on the
  `PageContainer`, day detail, agent-managed notes) talks to
  `backend/app/api/schedule.py` (`/api/schedule`) and
  `backend/app/services/schedule/`. Events carry a primary domain tag
  plus `extra_domains` visibility tags (checkboxes in the form, fan-out
  into those domains' inbox and on-demand analysis); an amount-carrying
  event's expected finance expense is reconciled immediately on
  create/update/delete, not only by the finance daily job. There are no personality/fashion
  cards — preferences live in Neuro's memory, purchases in Finances.
  Herald edits only through `apply_actions` (chat `schedule_extract`
  intents validated by Python); its daily job is Python-gated and reports
  through the Overview. Agent Herald (`agents_specs/schedule.md`).
- Domain jobs and proposals: one generic runner (`backend/app/services/jobs.py`,
  registry of domain/cadence definitions) executed by the in-app scheduler
  (`SCHEDULER_ENABLED=true`, off by default locally), the CLI
  (`python -m app.jobs_cli run|due|list`) or `POST /api/jobs/run` — all the
  same code path, so manual tests exercise cron exactly. Python decides
  *when* (schedule + watermark + data gates) and assembles the context;
  the agent only interprets it under a `TASK_CONTRACTS` schema. Agents
  never write data or apply their own output (the one exception is
  finance sorting, below): reviews append to the one
  living markdown document per domain (`domain_documents`, snapshot per
  revision in `domain_document_revisions`) and write `agent_reports`;
  suggestions become validated `agent_proposals` (pending until the user
  accepts on the Overview, `/`, which then calls the existing domain
  services;
  a stale `base_snapshot` conflicts with 409 instead of overwriting).
  The Overview (`frontend/src/features/dashboard/`) is the one inbox; there
  is no Briefing page (`/briefing` redirects). It never shows a number
  without a reason: `overviewItems.ts` (pure functions) decides what gets
  on it. Three sections that look different on purpose: Needs action
  (`OverviewRow`, solved in the row through the domain's own mutation;
  every row has the same three equal columns in `RowActions.tsx`: solve,
  change, dismiss, an unused one stays empty, only the first row's solve is
  gold), Coming up (`DateLeaf`, only for things with a date) and To
  read (`ReadingNote`, written like an agent's chat message). Flat rows,
  never cards or widgets. Opening it marks nothing as seen; only the Seen
  button does (`user_seen_at`). Its badge counts pending proposals and
  unread reports.
  Proposal details open from a row's button → wide `Modal` with a per-domain
  diff renderer (body: `WorkoutProposalDiff`). Neuro's daily briefing
  (`GET /api/dashboard/briefing`, max 3 sentences, regenerated when new
  events land the same day; shown under To read; it is spoken by the
  avatar, so `speakable()` in `neuro.py` drops any sentence with digits,
  quotes, titles or Bosnian letters) and chat (fullscreen
  themed overlay sibling to the footer; stored threads per agent in `chat_messages` grouped into
  conversations by `conversation_id` (client-generated per chat session,
  kept in sessionStorage: opening the chat resumes it only in the same tab
  and within `CHAT_IDLE_MS` (4 h) of its last message, otherwise a new chat
  starts; chats started by an event, Modify or an entry clarification, use
  `startEventChat`, are never stored, listed or reopened; the history panel
  lists sessions and starts new ones), but one conversational surface: Neuro's. Sub-agents are never chat targets —
  in the overlay they sit as indicators under Neuro's avatar in the
  right panel (equal width to the history panel on the left, the chat
  column widest between them, the footer composer centred under it)
  and appear only through delegation, their bubbles in Neuro's thread;
  memory = the `neuro` document compressed every 10 messages plus
  structured `memory_notes`) live in
  `backend/app/services/neuro.py` and `backend/app/services/chat_history.py`.
  Chat context is topical, never the current route: the model receives the
  last 20 messages of that agent's thread, its memory/document context,
  never the route. When a Neuro message clearly belongs to one domain
  (deterministic routing in `chat_routing.py`), that domain's agent first
  returns a ≤120-word summary — except goals and schedule, whose
  delegation runs their action tasks (`goal_extract`/`schedule_extract`)
  — Neuro answers with it in context, and the summary is also recorded
  in the worker's own thread. Extracted actions follow a deterministic
  policy in `services/orchestrator/actions.py`: explicit imperatives
  apply immediately; inferred low-risk creations (a birthday mentioned
  in passing) apply as `applied_auto` with an Undo card; inferred
  actions touching money, updates or deletes wait as pending
  `chat_pending_actions` cards in the thread and apply from their
  stored payload on Confirm (no second LLM call). The dialogue is
  presentation only — stored are the user message, the final reply and
  the summary. The turn streams NDJSON phases (`?stream=true`: routed →
  progress → subagent_summary → final) so the UI shows who is working,
  and at which step, instead of a generic thinking bubble. Chat
  `agent_runs`
  persist only slim metadata (`persist_input`), never copies of
  memory/documents; the monthly `chat_retention` job compresses threads
  older than 90 days into memory/domain documents, deletes the raw
  messages, then slims old runs.
  Free-text entries (food text, domain finance notes, car notes) may return
  a `clarification` (`services/clarifications.py`, Python-gated on
  uncertainty markers, never blocking the save): the UI opens the main
  chat, Neuro delegates the answer back to the owning agent, and the
  answer is stored as an entry rule in that domain's living document
  (`clarify_answer`).
  Neuro's personality (`agents_specs/neuro.md`) is TARS-primary with a
  CASE serious mode (humor off for serious topics) in chat and briefings
  alike; the avatar bubble shows only DB briefings/replies, no canned text.
  Personality/instructions never carry tables, methods or formats —
  those belong to code and task contracts.
  Agents write only English, chat replies included, whatever language the
  user writes in: `LANGUAGE_RULE` in `agent_engine.py` is appended last to
  every run. The only exceptions are the council's Bosnian translation and
  the subject and text of an outreach email (the recipient's language).
- The Projects domain (`docs/PROJECTS_SPEC.md`): frontend
  `frontend/src/features/projects/` (cards, one project opened in place via
  `?project=<id>`) talks to `backend/app/api/projects.py` (`/api/projects`)
  and `backend/app/services/projects/`. Worker agent Atlas
  (`agents_specs/projects.md`) writes architecture versions for a linked
  GitHub repository. A version is a `project_document` proposal; Accept on
  the Overview is the only approval and commits it straight to the branch,
  only ever inside `docs/lifeos/`. A correction of the current version changes
  only the named chapters of its file and never the user's `## Response`.
  Architecture text never stays in the database: after GitHub confirms, one
  transaction writes the fact to the agent's inbox and clears the text. The
  one exception is a project without a repository: its versions and their
  `response_md` stay in `project_documents` (`path` null) and are shown,
  copied and answered on the project page. Every published file explains
  itself to a coding agent and ends with a detailed `## Response` form, both
  written by Python (`plans.py`), never by the model. A filled-in Response
  or a changed idea always gets the next version; for bare commits the check
  decides, and only small ones get none. `quick` (page or chat) is one short
  piece of work; `deep` runs at night in its own loop next to the scheduler
  (06:00 to 12:00 Sarajevo, `SCHEDULER_ENABLED=true`) or with
  `python -m app.jobs_cli run --domain projects --cadence nightly --force`.
  New work replaces a version that still waits on the Overview
  (`plans.withdraw`), except one that corrects an existing file. Without new
  commits, an answer, a changed idea or a missing first version no model is
  called. The calls of one run share a growing `material` at the start of the
  prompt (`run_agent(material=...)`), because a provider caches only an
  identical beginning: only append to it, never reorder it, and put whatever
  differs between calls into the input. `tokens_cached` in `agent_runs.output`
  shows whether it works. Never read a whole repository; the forbidden-file list is in code.
  Tasks with repository content (`OWN_PROVIDER_TASKS`) go only to the
  agent's own provider and never fall back. The one text the agent writes
  without asking is `progress_md`, through Python, with the previous text
  kept. Chat never links a repository. Money belongs to a project through
  `transactions.project_id`; the budget reserves nothing.
- The Hunt domain (`docs/HUNT_SPEC.md`): frontend
  `frontend/src/features/hunt/` (cards, one hunt opened in place via
  `?hunt=<id>`) talks to `backend/app/api/hunt.py` (`/api/hunt`) and
  `backend/app/services/hunt/`. Worker agent Argus
  (`agents_specs/hunt.md`, playbook `playbooks/hunt.md`) watches
  standing searches — jobs, freelance, offers, deals, providers —
  **only on each hunt's own cadence** through the daily `hunt_scan`
  tick; there is no immediate search anywhere. A request in chat to find
  clients, jobs or offers becomes a hunt (`_HUNT_REQUEST_RE`), by default a
  one-time one (`once`): it runs the coming night, reports on the Overview
  and is done. Python builds the base
  queries from the hunt parameters, the agent may add at most two, and
  `research.py` runs them under the daily caps. Results are stored
  once per hunt (canonical-URL dedupe, `seen_count` on repeats);
  dismissed/stale entries lose their text and keep a tombstone.
  Hunt dates never become schedule events and hunt prices never
  become transactions. Outreach drafts are `hunt_outreach` proposals;
  nothing is ever sent by Life OS.
- Integrations (`/api/integrations`, Settings) hold one encrypted secret per
  outside service (`github`, `exa`, `tavily`, `groq`); a secret is never returned.
  Web search is a shared tool, `backend/app/services/research.py`, never a
  domain or an agent: the agent asks for queries in JSON, Python runs them
  (Exa 40 a day, then Tavily 30 a day; the free plans can never run out). Neuro searches only when the user asks.
- Voice is English only and never uses the browser's own speech recognition
  (Firefox, Zen and Linux cannot be relied on for it). The page records
  (`public/voice-capture.js`, `lib/voice-audio.ts` cuts the stream into
  utterances, `hooks/useVoiceInput.ts`), `POST /api/voice/transcribe` sends
  the WAV to Groq Whisper (`services/voice_stt.py`, 100 recordings a day,
  nothing stored), and `POST /api/voice/speak` answers in Ryan's voice
  (`services/voice_tts.py`). A browser that blocks sound before the first
  click shows Play in Neuro's bubble (`blockedSpeech`).
  The voice layer (`VoiceOverlay`) has the chat's background (`bg-app-gradient`)
  and bubbles (`ChatBubble`, shared by both): from `laptop` up the avatar is the
  exact centre of the screen and the chat floats on the right without a panel;
  on phones the chat is under the avatar. From `laptop` up it has its own,
  thinner `NeuralBackground`, which stands still while Neuro speaks; the one
  behind the pages is off meanwhile, so only one ever runs. There the status line
  shows that Neuro is thinking; `CoreLoader` is not used (it halves Firefox's
  frame rate).
- Finances (`docs/FINANCES_SPEC.md`): own services under
  `backend/app/services/finances/` and frontend under
  `frontend/src/features/finances/` — same principles as Body, no shared
  domain logic. The `transactions` table is the single source: every number
  and chart is computed from it live in `stats.py`, never stored. `type` is
  `income`/`expense`/`savings`, `kind` is `subscription`/`recurring`/
  `planned` or empty, `status` is `expected`/`completed`/`skipped`; expected
  always shows at 50% opacity. Available = received − spent − reserved − set
  aside; expected income is never counted before it arrives. Repeating
  items (`finance_monthly_items`, `cadence` `monthly` or `yearly`) are made
  only from a table row and get one row per month or per year
  (`months.py`); a yearly item has no row outside its month, so the
  overview lists it in `yearly` with its next date. What is left of a closed month becomes one
  savings row, recounted until the user corrects it. The overview sends
  one-off totals per category and the monthly rows separately, so the
  Expenses donut shows every expense exactly once; a linked domain will be
  one more group in `monthGroups`. Sample data:
  `python -m app.finance_test_scenario seed|cleanup --apply`. Days and months are
  Europe/Sarajevo (`dates.py`), never UTC. Colours and labels live in
  `display.ts`; a chart colour belongs to its group (`groupSlices`), not
  to the entry's rank across groups.
- The finance agent may do exactly one write, and Python does it for the
  agent: the daily job sorts new titles into categories (at most one new
  category per run). When unsure it asks on the Overview (`finance_question`
  proposals: `category`, `overdue`, `savings`; the answer travels with
  accept). A category the user picked is the rule for that title and is
  never changed back. The opinion job stays off (`OPINION_JOB_ENABLED`)
  until there are about three months of data. SMS ingestion is
  deterministic (`POST /api/webhooks/sms`, `X-API-Key`), FX from the
  balance delta; cash withdrawals are recognised but not recorded.
  There are no connection toggles between Finances and a domain: a
  transaction may carry one origin `domain` tag (set in the Finances
  form/modal), grouped separately in the charts (counted once) and read
  by that domain's page Connected services cards and job facts — tagged
  rows only, never the whole table. Schedule events with an amount
  become expected planned expenses in their month (finance daily,
  ungated). Neuro always receives computed finance facts in context;
  the tag never gates agent knowledge.
- A domain is the chain boundary: exactly one worker agent per domain
  (enforced in the agents API and by a partial unique index; slug =
  unique instance ID, name = display name sent to Neuro). A job loads
  its own domain's data plus only the cross-domain rows its Python
  assembler explicitly selects (tagged rows, dated goals) — agents
  never query tables themselves and jobs never call other agents, so
  no delegation loops can form; Neuro alone reads every domain's
  summaries. A missed weekly or monthly job runs at the next
  opportunity, once per period.
- Performance policy: no blurred/animated background blobs anywhere; the
  background is the static `--bg` gradient plus the neural network.
  Exception: the HUD surfaces (sidebar, chat composer,
  and the content wrap) intentionally use a backdrop blur over their
  translucent gradient surfaces so the network behind them frosts instead
  of bleeding through — do not "fix" those back. Card/pop surfaces use
  no blur.

## Local setup — two laptops (Linux here, Windows there)

Same repo/branch and the same shared Supabase database on both machines.
Machine-local artifacts are gitignored and recreated natively per OS —
never copy `.venv/` or `frontend/node_modules/` between Windows and
Linux. Human-readable version lives in [`README.md`](README.md).

### Machine-local artifacts (never committed)

- `backend/.env` — the only secret file. Copy the exact file to the other
  laptop (USB / password manager, never git, chat or email). It must be
  identical on both machines: same `DATABASE_URL` and same `FERNET_KEY`
  (provider API keys in the shared DB are encrypted with it; a different
  key cannot decrypt them). Plain `postgresql://` Supabase URLs are fine
  (config normalises to `+asyncpg`); on the pooler the username must be
  `postgres.<project-ref>`.
- `frontend/.env` — no secrets; recreate from the example
  (`cp .env.example .env`, Windows: `Copy-Item .env.example .env`).
- `backend/.venv/`, `frontend/node_modules/`, `frontend/dist/`,
  `__pycache__/`, `.pytest_cache/` — recreate per machine, see below.

### First run on Windows

```powershell
git pull
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
# If execution policy blocks activation:
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
pip install -r requirements-dev.txt
# Ensure backend\.env is the copied file from the other laptop.
alembic current        # must end with "(head)"; if not, the API answers 500
alembic upgrade head   # safe no-op when already at head
python -m app.seed     # idempotent; prints that neuro already exists

cd ..\frontend
Copy-Item .env.example .env
npm install            # first time only
```

Without activation, use `.venv\Scripts\python.exe` / `.venv\Scripts\uvicorn.exe`
on Windows and `.venv/bin/...` on Linux/macOS (activation there is
`source .venv/bin/activate`).

### Daily run (both OS)

Shortcut from the repo root (same command on Windows and Linux, via
`scripts/dev.mjs`; uses `backend/.venv` when present, Ctrl+C stops both):

```bash
npm run dev        # backend + frontend
npm run server     # backend only
```

Manual alternative — two terminals: backend
`uvicorn app.main:app --reload --port 8000` from `backend/` with the venv
active, and frontend `npm run dev` from `frontend/`. App:
http://localhost:5173, Settings: `/settings`, health:
http://localhost:8000/health, API docs: `/docs`.

Domain jobs also run without the web server (only the database and
providers are needed) — the manual test trigger:
`python -m app.jobs_cli run --domain body --cadence weekly [--force]
[--as-of YYYY-MM-DD]` or `… due`, from `backend/` with the venv active.
Forge (`/forge`) has the same trigger as a form.

If Vite refuses to start with "Found another Vite dev process …
(PID …)", a dev server for this project is already running — open
http://localhost:5173 instead of using `--bypass-lock`. Kill the listed
PID only when deliberately restarting your own instance. Killing the
frontend never affects the backend (separate process, port 8000).

### Linux note (this machine)

Ubuntu here lacked `python3.14-venv`/ensurepip, so `.venv` was created
with `python3 -m venv --without-pip .venv` plus the get-pip bootstrap.
If recreating the venv here, either install the apt package or repeat
that bootstrap. The Docker image uses `python:3.12-slim`; local venvs
on newer Pythons (3.14 here) work with current dependency versions.

### Database state lives in Supabase, not in files

Migrations, the seeded `neuro` agent and any providers added in Settings
are rows in the shared `life-os-dev` database. The second laptop needs
no data setup beyond the `alembic current` check above, and providers
added on either laptop work from both (same `FERNET_KEY`).
