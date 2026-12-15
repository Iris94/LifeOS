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
- Performance policy: no `backdrop-filter` blur and no blurred/animated
  background blobs anywhere (translucent solid tokens instead).
