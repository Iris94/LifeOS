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
- Visual design is "Graphite & Gold" (tokens in
  `frontend/src/styles/theme.css`; styling rules in
  [`docs/TAILWIND_V4.md`](docs/TAILWIND_V4.md) — canonical classes only,
  component looks in `@layer components` via `@apply`, one-off custom
  utilities via `@utility`, plain CSS only in the base/theme/animations
  files): interactive states (hover, active,
  selected, focus) are always SOLID tokens — never translucent gold or
  opacity variants; translucency lives only in surface tokens and the
  dialog overlay. Gold means state or action. All surfaces go through
  `GlassPanel` variants (`wrap`/`card`/`side`/`pop`); chamfered small
  elements use `.cut-sm`; the triangle motif is the single
  `TriangleMark` component. `AgentAvatar` is never restyled — only its
  container may change. One gold per theme: logo, avatar, primary buttons and
  active states all use `--gold`; `--gold-text` is only for text. Buttons:
  `primary` is gold, `secondary` (`--btn-2`) is always the opposite of the
  theme (charcoal by day, platinum at night). Surface tokens are gradients:
  always paint them with `bg-origin-border bg-(image:--surface-…)`, because
  `bg-(--surface-…)` compiles to `background-color` and paints nothing, and
  without `bg-origin-border` the gradient repeats under the border. `wrap` and
  `side` stay see-through with a 3px blur so the network behind them is just
  visible. The light theme is grey, not white:
  the background and every surface run from light to mid grey, with a more
  saturated `--gold` and a darker `--gold-text`.
- Shell layout: the side padding (`px-4 sm:px-6 lg:px-8`) lives once, on the
  `AppShell` root; header, sidebar and content never add their own. From `lg`
  up there are two columns: the main one (header 3rem, 3.75rem from 1600px;
  sidebar `clamp(10.5rem, 9.1vw, 14.5rem)`; content centred at max 1920px) and
  `AgentColumn`, a fixed narrow column for the avatar (6rem, 8rem from 1920px)
  that never grows, so all other width goes to the content. Settings and the
  clock sit at the foot of the sidebar (short date until the sidebar is full
  width). Neuro's message is an absolute
  bubble over the content that closes by itself once read (a click on the avatar reopens it),
  and the chat composer floats over the full-height content at 60% opacity
  until hovered, focused or filled in (the one allowed opacity state). Below
  `lg` the chat stays docked under the content.
- **No pop-ups.** No modals, dialogs, confirm boxes, popovers or hover
  tooltips for actions and forms: create, edit and results happen in place,
  inside the page's `PageContainer`. The only exceptions are Neuro's
  message bubble, the chat, and the one `Modal` component, used for exactly
  three things described in [`docs/BODY_SPEC.md`](docs/BODY_SPEC.md):
  adding/editing workouts, adding/editing food entries, and adding/editing
  agents and providers (Settings opens them from its `AddCardButton`
  cards, the same logic as creating a workout). Icon-only tooltips in the collapsed tablet
  sidebar and the phone navigation sheet stay, they are navigation.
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
  saving; `size="wide"` is 75% of the screen capped at 1920px (the
  workout editor). `SegmentedPill` (`components/ui/segmented-pill.tsx`) is
  the one floating pill: no inner padding at all, every segment flat with
  no radius of its own and an equal share of the width — never rebuild a
  pill by hand. `DataTable` (`components/data/DataTable.tsx`) renders a table
  from `md` up and one card per row below it from the same columns
  (column `meta.mobile` roles), with loading/error/empty states inside;
  column `meta.style(row)` washes a cell (and the matching mobile title/
  value block) — that is how workout colours and numeric tints are done.
  Tables page on the server: 25 rows at a time on desktop (Previous/Next),
  10 cards at a time on phones behind "Load more"; rows beyond the page
  are not fetched. A column that shows a number is always tinted with the
  primary (gold) — the whole cell on desktop, the value block on mobile,
  text in `--gold-text` — and before building any new table, ask which
  columns should get that treatment and propose candidates.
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
  prefers them over the spec file). Chat has no memory: each message goes
  to the model alone, although every run is logged with its input and
  output in `agent_runs`.
- Domains are fixed code keys (`body`, `goals`, `finances`, `car`) in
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
- Domain jobs and proposals: one generic runner (`backend/app/services/jobs.py`,
  registry of domain/cadence definitions) executed by the in-app scheduler
  (`SCHEDULER_ENABLED=true`, off by default locally), the CLI
  (`python -m app.jobs_cli run|due|list`) or `POST /api/jobs/run` — all the
  same code path, so manual tests exercise cron exactly. Python decides
  *when* (schedule + watermark + data gates) and assembles the context;
  the agent only interprets it under a `TASK_CONTRACTS` schema. Agents
  never write data or apply their own output: reviews append to the one
  living markdown document per domain (`domain_documents`, snapshot per
  revision in `domain_document_revisions`) and write `agent_reports`;
  suggestions become validated `agent_proposals` (pending until the user
  accepts in Briefing, `/briefing` — always the last sidebar item, badge
  counts unseen events — which then calls the existing domain services;
  a stale `base_snapshot` conflicts with 409 instead of overwriting).
  Proposal details open as button-card → wide `Modal` with a per-domain
  diff renderer (body: `WorkoutProposalDiff`). Neuro's daily briefing
  (`GET /api/dashboard/briefing`, max 10 sentences, regenerated when new
  events land the same day; opening Briefing marks events seen via
  `user_seen_at`) and Neuro chat (fullscreen themed overlay sibling to
  the footer, session-only thread; memory = the `neuro` document
  compressed every 10 messages plus structured `memory_notes`) live in
  `backend/app/services/neuro.py`. Chat context is topical, never the
  current route: Neuro receives its memory, notes and an excerpt of
  every living domain document and picks by what the user talks about.
  Neuro's personality (`agents_specs/neuro.md`) is TARS-primary with a
  CASE serious mode (humor off for serious topics) in chat and briefings
  alike; the avatar bubble shows only DB briefings/replies, no canned text.
  Personality/instructions never carry tables, methods or formats —
  those belong to code and task contracts.
- Finances (`docs/FINANCES_SPEC.md`): own services under
  `backend/app/services/finances/` (parser, ingest, stats, reviews) and
  frontend under `frontend/src/features/finances/` — same principles as
  Body, no shared domain logic. Categories are rows rolling up to fixed
  groups; subscriptions are out of the UI/matching for now (tables stay
  dormant — a recurring-payment detector asking "is this a subscription?"
  lands next, with prepaid expenses/savings). Transaction types are one
  enum (`expense`/`income`/`atm_withdrawal`, red/green/blue washes in
  `features/finances/constants.ts`) used by the form, table and charts.
  Charts read
  transactions live; jobs (daily/weekly/monthly + 5–10d opinion) only
  write documents/reports. Until `finance_settings.suggestions_enabled`
  flips on after the 90-day learning window, the finance agent reports
  opinions only — no proposals. SMS ingestion is deterministic
  (`POST /api/webhooks/sms`, `X-API-Key`), FX from the balance delta.
  A domain is the chain
  boundary: a job loads only its own domain's data and its own workers
  (slug = unique instance ID, name = display name sent to Neuro);
  Neuro alone reads every domain's summaries.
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
