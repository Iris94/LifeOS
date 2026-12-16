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
  future phases early.
- Secondary routes (`/settings`, `/health`, `/finances`, …) never get a
  big `<h1>` page title — the active sidebar item already shows where the
  user is. Every secondary route uses the reusable `PageContainer`
  wrapper (100% width, `h-full` remaining height above the ChatDock with
  internal `overflow-y-auto` scroll, `GlassPanel` `wrap` variant:
  `--surface-wrap` gradient, 14px radius, 1px `--edge` border, no shadow).
  Dashboard cards use the `card` variant (`--surface-card` gradient) so
  they stay readable over the background.
- Visual design is "Graphite & Gold" (tokens in
  `frontend/src/styles/index.css`): interactive states (hover, active,
  selected, focus) are always SOLID tokens — never translucent gold or
  opacity variants; translucency lives only in surface tokens and the
  dialog overlay. Gold means state or action. All surfaces go through
  `GlassPanel` variants (`wrap`/`card`/`side`/`pop`); chamfered small
  elements use `.cut-sm`; the triangle motif is the single
  `TriangleMark` component. `AgentAvatar` is never restyled — only its
  container may change.
- Performance policy: no blurred/animated background blobs anywhere; the
  background is the static `--bg` gradient plus the neural network.
  Exception: the HUD surfaces (sidebar, agent header box, chat composer,
  and the content wrap) intentionally use `backdrop-blur-md` over their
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
alembic current        # expect 0001_initial (head): shared DB already migrated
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
