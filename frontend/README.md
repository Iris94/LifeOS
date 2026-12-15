# Life OS — Frontend (Phase 0)

Phase 0 dashboard shell per `../docs/DASHBOARD_SPEC.md`: day-phase gradient,
animated neural background, Neuro header, glass sidebar, reusable widgets,
mobile card table and chat dock. All data comes from MSW mocks — there is no
backend yet.

## Run

```bash
npm install
cp .env.example .env   # VITE_USE_MOCKS=true, VITE_API_URL empty
npm run dev
```

Open the printed URL (default http://localhost:5173). Try `?phase=night`,
`?phase=morning`, `?phase=afternoon` or `?phase=evening` to preview every
day palette.

## Scripts

- `npm run dev` — Vite dev server (MSW mocks when `VITE_USE_MOCKS=true`)
- `npm run build` — type-check + production build (PWA app shell)
- `npm run test` — Vitest unit/component tests
- `npm run lint` — oxlint
- `npm run format` — Prettier (includes Tailwind class sorting)

## Notes

- The neural background uses the tsParticles links preset
  (`@tsparticles/react` + `@tsparticles/preset-links`), lazy-loaded behind
  the `NeuralBackground` component API. Colours are read from the CSS design
  tokens and refresh when the day phase changes.
- Performance policy: no `backdrop-filter` blur and no blurred/animated
  background blobs anywhere — panels use translucent solid tokens from
  `src/styles/index.css` instead.
- Design tokens live only in `src/styles/index.css`; components use CSS
  variables, never hard-coded colours.
- In dev with mocks enabled the PWA service worker is disabled so it cannot
  collide with the MSW service worker.
- Installed dependency majors are newer than the spec's examples in places
  (MSW v3, TanStack Table v9, React Router v8): adapters live in
  `src/main.tsx` (`onUnhandledFrame`), `src/components/data/` (v9 `/legacy`
  API) and `src/app/router.tsx` (`react-router`) — see those files.
