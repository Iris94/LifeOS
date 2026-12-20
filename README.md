# Life OS

Personal "Life & Business OS" — finances, car, health & training, journal,
ideas and freelance jobs, with **Neuro** as the orchestrating AI agent.
Full architecture: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
Phase 0 dashboard spec: [`docs/DASHBOARD_SPEC.md`](docs/DASHBOARD_SPEC.md).

## Repository rule — ONE repo for all LifeOS work

Everything for LifeOS lives in this **single repository**:
**https://github.com/Iris94/LifeOS** (remote `origin`, branch `main`).

- Frontend, backend, docs, agent specs and tooling are all committed here.
  **Never create a separate repository** for a machine, laptop or part of
  the system.
- The project is developed on two laptops: clone this same repo on both,
  `git pull` before starting work and push when done, so both machines
  always work on the same codebase and history.
- Code, comments, identifiers and commit messages are in English.

## Structure

```text
LifeOS/
├── docs/                # ARCHITECTURE.md, DASHBOARD_SPEC.md
├── frontend/            # Vite + React + TypeScript SPA (dashboard shell)
├── backend/             # FastAPI backend (AI router, agents, REST API)
├── agents_specs/        # Agent character/rule specs (neuro.md)
└── docker-compose.yml   # Backend container (local Postgres option inside)
```

## Running locally (daily)

From the repo root, one command starts both the backend API (port 8000)
and the frontend dev server (port 5173) — same on Windows and Linux via
`scripts/dev.mjs` (uses `backend/.venv` when present). Ctrl+C stops both.

```bash
npm run dev        # backend + frontend
npm run server     # backend only
```

The header briefing is mocked (MSW); chat and the Settings page talk to
the real backend.

Manual alternative (two terminals) — backend:

```bash
cd backend
source .venv/bin/activate        # Windows: .venv\Scripts\activate
uvicorn app.main:app --reload --port 8000
```

Frontend, second terminal:

```bash
cd frontend
npm run dev
```

Then open:

- App: http://localhost:5173
- Settings (providers + Neuro): http://localhost:5173/settings
- API health check: http://localhost:8000/health
- API docs (Swagger): http://localhost:8000/docs

## First-time setup (per laptop)

Do this once per machine, after cloning/pulling the repo.

**1. Backend virtual environment and dependencies:**

```bash
cd backend
python3 -m venv .venv            # Windows: py -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

Ubuntu note: if venv creation fails with an `ensurepip` error, either
install the `python3-venv` apt package, or create the venv without pip
and bootstrap it (`python3 -m venv --without-pip .venv`, then run
`https://bootstrap.pypa.io/get-pip.py` with the venv python).

**2. Backend environment (secrets, never committed):**

```bash
cp .env.example .env
```

Fill in `DATABASE_URL` (Supabase **Session pooler** string for the
`life-os-dev` project; the username must be `postgres.<project-ref>`) and
`FERNET_KEY` (generate with
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`).

**Use the exact same `backend/.env` on both laptops.** The database is
shared (Supabase cloud) and provider API keys are encrypted with
`FERNET_KEY` — a different key on the other laptop cannot decrypt them.
Copy the file itself over (USB / password manager), never through git —
`.env` is gitignored. A plain `postgresql://` URL from the Supabase
dashboard is fine; the backend adds the `+asyncpg` driver automatically.

**3. Database migrations and seed** (shared cloud DB — running these on
the second laptop is a safe no-op once applied):

```bash
alembic upgrade head
python -m app.seed
```

**4. Frontend:**

```bash
cd frontend
cp .env.example .env             # Windows: Copy-Item .env.example .env
npm install
npm run dev
```

`frontend/.env` holds no secrets: defaults are correct as-is
(`VITE_USE_MOCKS=true` for the mocked briefing, empty `VITE_API_URL`
means the Vite dev proxy forwards `/api` to `localhost:8000`).

## Environment variables

| File            | Variable         | Notes                                            |
| --------------- | ---------------- | ------------------------------------------------ |
| `backend/.env`  | `DATABASE_URL`   | Supabase pooler URL (Session pooler, port 5432)  |
| `backend/.env`  | `FERNET_KEY`     | Must be **identical on both laptops**            |
| `backend/.env`  | `APP_ENV`        | `debug` locally                                  |
| `backend/.env`  | `CORS_ORIGINS`   | `http://localhost:5173` (+ LAN origin if needed) |
| `backend/.env`  | `OWNER_USER_ID`  | Reserved for auth (later phase)                  |
| `frontend/.env` | `VITE_API_URL`   | Empty in dev (proxy); set for direct/prod calls  |
| `frontend/.env` | `VITE_USE_MOCKS` | `true` mocks only the header briefing            |

## Useful commands

Backend (from `backend/`, venv activated):

```bash
uvicorn app.main:app --reload --port 8000   # run the API
alembic upgrade head                        # apply migrations
alembic current                             # show DB revision
python -m app.seed                          # seed the neuro agent (idempotent)
python -m pytest tests -q                   # backend tests
```

Frontend (from `frontend/`):

```bash
npm run dev      # dev server on http://localhost:5173
npm run build    # type-check + production build
npm run test     # Vitest tests
npm run lint     # oxlint
npm run format   # Prettier
```

Docker alternative for the backend: `docker compose up --build`
(see `docker-compose.yml`; daily development uses the local venv above).

Production hosting (Cloudflare Pages frontend + Hetzner backend,
DNS, deploy and day-2 operations) is documented step by step in
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

## Troubleshooting

- **`cd: frontend: No such file or directory`** — you are in `/` (the
  filesystem root), not in the project. Go to the project folder first,
  e.g. `cd ~/Documents/repositories/LifeOS/frontend` (from `backend/`,
  `cd ..` lands in the project root).
- **Port 8000/5173 already in use** — a server is already running
  (check `http://localhost:8000/health`); stop the old terminal with
  `Ctrl+C` before starting another.
- **Settings shows "Is the backend running?" / chat fails** — the
  backend terminal is not running, or `backend/.env` is missing/wrong.
- **"Agent 'neuro' has no provider assigned"** — open Settings, add a
  provider, run Test Connection, then assign it to Neuro.
- **Provider API keys cannot be decrypted** — `FERNET_KEY` differs
  between laptops; copy the exact same `backend/.env` to both.

See [`frontend/README.md`](frontend/README.md) for frontend scripts and
notes, and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full
phase plan.
