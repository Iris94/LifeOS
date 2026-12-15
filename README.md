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
├── docs/            # ARCHITECTURE.md, DASHBOARD_SPEC.md
├── frontend/        # Vite + React + TypeScript SPA (Phase 0 dashboard)
├── backend/         # FastAPI backend (Phase 1+)
└── agents_specs/    # Agent character/rule specs (Phase 1+)
```

## Frontend (Phase 0)

```bash
cd frontend
npm install
cp .env.example .env   # VITE_USE_MOCKS=true, VITE_API_URL empty
npm run dev
```

Phase 0 is the dashboard shell with MSW mock data — no backend yet.
See [`frontend/README.md`](frontend/README.md) for scripts and notes.
