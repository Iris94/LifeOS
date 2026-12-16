# Life OS — Frontend

App shell built section by section: sidebar (Overview, Health, Settings icon

- clock at the bottom), Neuro header placeholder, chat dock, neural-network
  background and blank section pages. All data comes from MSW mocks — there is
  no backend yet.

## Run

```bash
npm install
cp .env.example .env   # VITE_USE_MOCKS=true, VITE_API_URL empty
npm run dev
```

Open the printed URL (default http://localhost:5173). Try `?phase=day` or
`?phase=night` to preview the two themes at any hour, or use the theme
toggle on the Settings page.

## Scripts

- `npm run dev` — Vite dev server (MSW mocks when `VITE_USE_MOCKS=true`)
- `npm run build` — type-check + production build (PWA app shell)
- `npm run test` — Vitest unit/component tests
- `npm run lint` — oxlint
- `npm run format` — Prettier (includes Tailwind class sorting)

## Notes

- There are only two themes, selected automatically by time of day:
  Day (06:00–17:59, light) and Night (dark). The palettes (layered
  background gradient with static radial washes, translucent card surfaces,
  text, gold accent, neural-network colours) live in `src/styles/index.css`;
  components use the CSS variables, never hard-coded colours.
- The neural background uses the tsParticles links preset
  (`@tsparticles/react` + `@tsparticles/preset-links`), lazy-loaded behind
  the `NeuralBackground` component API. Colours are read from the CSS design
  tokens and refresh when the phase flips.
- Performance policy: no `backdrop-filter` blur and no blurred/animated
  blobs anywhere. Panels use translucent tokens from `src/styles/index.css`,
  and the background radial washes are static gradients (painted once, no
  filter or animation), so the neural network stays visible through panels.
- In dev with mocks enabled the PWA service worker is disabled so it cannot
  collide with the MSW service worker.
- Installed dependency majors are newer than the original spec's examples in
  places (MSW v3, React Router v8): adapters live in `src/main.tsx`
  (`onUnhandledFrame`) and `src/app/router.tsx` (`react-router`) — see
  those files.
