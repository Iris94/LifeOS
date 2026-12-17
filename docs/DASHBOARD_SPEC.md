# DASHBOARD_SPEC.md — Life OS, Faza 0: početni ekran

> **Uputstvo za AI Coding Harness:**
> - Implementiraj ISKLJUČIVO ono što je u ovom dokumentu (Faza 0). Backend ne postoji, a svi podaci dolaze iz MSW mockova.
> - Arhitektura cijelog sistema je u `docs/ARCHITECTURE.md`.
> - Kod, komentari i identifikatori su na engleskom. UI tekst je za sada na engleskom.
> - Instaliraj najnovije stabilne verzije paketa. Za Tailwind v4 i shadcn/ui setup sa Viteom prati njihovu zvaničnu dokumentaciju. Ne pretpostavljaj staru (v3) konfiguraciju sa `tailwind.config.js`.
> - Ako komponenta ili API ne postoji ili nisi siguran, pitaj. Ne izmišljaj.
> - Breakpointi `sm`/`md`/`lg`/`xl` u ovom dokumentu više ne važe: postoje samo tri veličine ekrana (`laptop`, `desktop` i bez prefiksa), vidi `AGENTS.md`.
> - Vizuelna referenca: mockup "V3 · Aurora Timeline" (Life OS dashboard mockups).

---

## 1. Cilj i obim

Početni ekran (`/`) Life OS-a sa:
1. Gradijentom pozadine koji zavisi od doba dana (implementirati sistem faza; za sada se renderuju samo dark palete).
2. Animiranom neuronskom mrežom preko gradijenta.
3. Transparentnim headerom: logo lijevo, a desno Neuro avatar i poruka (samo desktop).
4. Glassmorphism sidebarom lijevo sa navigacijom (ostale rute su placeholder stranice).
5. Sadržajem dashboarda od reusable widgeta.
6. Chat dockom na dnu.
7. Mock podacima kroz MSW.

**Van obima:** light tema (samo pripremljeni tokeni), pravi backend, auth, chat sa pravim LLM-om, sve stranice osim dashboarda.

---

## 2. Instalacija

```bash
# 1. Projekat
npm create vite@latest frontend -- --template react-ts
cd frontend

# 2. Tailwind v4 (Vite plugin)
npm i tailwindcss @tailwindcss/vite
npm i -D @types/node        # za path alias "@/..." u vite.config.ts

# 3. shadcn/ui: prije init-a podesi alias "@" -> "./src" u tsconfig.json,
#    tsconfig.app.json i vite.config.ts (prema shadcn Vite uputstvu)
npx shadcn@latest init
npx shadcn@latest add button input textarea badge progress skeleton tooltip sheet scroll-area separator table dropdown-menu

# 4. Runtime paketi
npm i react-router @tanstack/react-query @tanstack/react-table zustand motion recharts zod date-fns lucide-react @fontsource-variable/sora

# 5. Dev paketi
npm i -D msw vite-plugin-pwa vitest jsdom @testing-library/react @testing-library/jest-dom @testing-library/user-event prettier prettier-plugin-tailwindcss eslint-plugin-react-hooks

# 6. MSW service worker fajl
npx msw init public/ --save
```

| Paket | Namjena |
|---|---|
| `react-router` | Rute (dashboard + placeholder stranice) |
| `@tanstack/react-query` | Dohvat i keširanje podataka sa API-ja (mock ili pravog) |
| `@tanstack/react-table` | Headless logika za reusable `DataTable` |
| `zustand` | UI stanje (sidebar, chat, override faze dana) |
| `motion` | Ulazne animacije, typewriter, tranzicije |
| `recharts` | Sparkline i grafikoni |
| `zod` | Šeme i validacija API odgovora |
| `date-fns` | Formatiranje datuma i vremena |
| `lucide-react` | Ikone |
| `@fontsource-variable/sora` | Self-hostani font (bez Google Fonts poziva) |
| `msw` | Mock API u browseru (Faza 0) |
| `vite-plugin-pwa` | PWA manifest i service worker (instalacija na Android) |
| `vitest` + Testing Library | Testovi komponenti |
| `prettier-plugin-tailwindcss` | Sortiranje Tailwind klasa |

---

## 3. Struktura foldera

```text
frontend/src/
├── app/
│   ├── App.tsx                 # Provideri + router
│   ├── router.tsx
│   └── providers.tsx           # QueryClientProvider, DayPhaseProvider, TooltipProvider
├── components/
│   ├── ui/                     # shadcn generisane komponente (ne mijenjati direktno osim varijanti)
│   ├── layout/
│   │   ├── AppShell.tsx
│   │   ├── AppHeader.tsx
│   │   ├── Sidebar.tsx
│   │   ├── NavItem.tsx
│   │   └── MobileNav.tsx
│   ├── background/
│   │   ├── DayGradient.tsx
│   │   └── NeuralBackground.tsx
│   ├── agent/
│   │   ├── AgentAvatar.tsx
│   │   └── AgentSpeech.tsx
│   ├── chat/
│   │   ├── ChatComposer.tsx
│   │   └── SuggestionChips.tsx
│   ├── data/
│   │   ├── DataTable.tsx
│   │   ├── DataCardList.tsx
│   │   └── types.ts
│   └── widgets/
│       ├── GlassPanel.tsx
│       ├── WidgetGrid.tsx
│       ├── StatCard.tsx
│       ├── ProgressBar.tsx
│       ├── Sparkline.tsx
│       ├── Timeline.tsx
│       ├── SectionHeader.tsx
│       └── EmptyState.tsx
├── features/
│   └── dashboard/
│       ├── DashboardPage.tsx
│       ├── api.ts              # useDashboardQuery, useBriefingQuery
│       └── schemas.ts          # zod šeme
├── hooks/
│   ├── useDayPhase.ts
│   ├── useMediaQuery.ts
│   └── useReducedMotion.ts
├── lib/
│   ├── api-client.ts           # fetch wrapper (VITE_API_URL)
│   ├── format.ts               # formatMoney, formatNumber, formatTime
│   └── utils.ts                # cn() (shadcn)
├── mocks/
│   ├── browser.ts
│   ├── handlers.ts
│   └── fixtures/dashboard.json
├── stores/
│   └── ui-store.ts
├── styles/
│   └── index.css               # Tailwind import, @theme tokeni, faze dana
└── main.tsx                    # pokreće MSW ako je VITE_USE_MOCKS=true, pa render
```

---

## 4. Dizajn tokeni (izvedeno iz V3 Aurora)

Definisati u `styles/index.css` kroz Tailwind v4 `@theme` i CSS varijable. Komponente koriste **isključivo tokene**, nikad hardkodirane hex boje.

| Token | Vrijednost (dark) | Upotreba |
|---|---|---|
| `--bg-1` / `--bg-2` / `--bg-3` | `#071A22` / `#0A2230` / `#061219` | Linearni gradijent pozadine (170°) |
| `--glow-1` | `rgba(56,200,170,0.28)` | Aurora blob gore |
| `--glow-2` | `rgba(255,181,71,0.16)` | Topli blob dole desno |
| `--accent` | `#FFB547` | Primarna akcija, aktivni nav, progress |
| `--accent-fg` | `#1A1206` | Tekst na accent pozadini |
| `--accent-2` | `#7DE3CB` | Sekundarni akcent, pozitivne vrijednosti, mreža |
| `--danger` | `#FF8A8A` | Negativne vrijednosti, rashodi |
| `--text` | `#EAF4F2` | Primarni tekst |
| `--text-muted` | `#C3D6D8` | Sekundarni tekst |
| `--text-subtle` | `#A7C1C6` | Labele |
| `--text-faint` | `#88A6AE` | Vrijeme, sitne labele (min. 13px) |
| `--glass-bg` | `rgba(255,255,255,0.05)` | Paneli |
| `--glass-bg-strong` | `rgba(7,26,34,0.55)` | Sidebar, chat |
| `--glass-border` | `rgba(255,255,255,0.10)` | Ivice panela |
| `--glass-blur` | `16px` (mobilni: `8px`) | `backdrop-filter` |
| `--net-line` / `--net-node` | `#7DE3CB` / `#C9FFF1` | Neuronska mreža |

- **Radius:** paneli `24px`, nav stavke `14px`, chat `20px`, chipovi `full`.
- **Font:** Sora Variable (400/500/600/700), body `15px`.
- **Kontrast:** svaki tekst mora imati min. 4.5:1 na `--bg-2`. Provjeriti `--text-faint`.

---

## 5. Sistem faza dana

### 5.1 Faze

| Faza | Lokalno vrijeme | Pozdrav | Paleta (sada) | Paleta (kasnije) |
|---|---|---|---|---|
| `night` | 00:00–04:59 | Good night | `dark-night` (najtamnija, manje glowa) | dark |
| `morning` | 05:00–11:59 | Good morning | `dark-dawn` (topliji glow-2) | light |
| `afternoon` | 12:00–17:59 | Good afternoon | `dark-day` | light |
| `evening` | 18:00–23:59 | Good evening | `dark-evening` (V3 tokeni) | dark |

- Paleta je skup vrijednosti za `--bg-*`, `--glow-*` i `--net-*` po fazi. **Sve četiri su za sada dark varijante.** Light palete se dodaju kasnije bez izmjene komponenti.
- Faza se postavlja kao `data-phase="evening"` na `<html>`. CSS selektori `[data-phase="..."]` mijenjaju varijable.

### 5.2 `useDayPhase()` i `DayPhaseProvider`
- Računa fazu iz **lokalnog vremena uređaja** (`new Date().getHours()`).
- Re-evaluacija svakih 60 s i na `visibilitychange` (kad se tab vrati).
- Vraća `{ phase, greeting, now }`.
- **Override** (za razvoj i Settings), prioritet:
  1. URL `?phase=night`
  2. `ui-store.phaseOverride`
  3. automatski
- Sa `?phase=` se može provjeriti svaka faza bez mijenjanja sata.
- `themeMode: 'auto' | 'dark' | 'light'` postoji u storeu. U Fazi 0 `light` mapira na dark.

### 5.3 Glatka promjena
- Boje gradijenta se registruju sa `@property` (syntax `<color>`), da bi `transition: --bg-1 2s ease` radio pri promjeni faze.
- Pri prvom renderu nema tranzicije (izbjeći "bljesak").

---

## 6. Layout (`AppShell`)

```text
┌──────────────────────────────────────────────────────────────┐
│ DayGradient + NeuralBackground (fixed, z-0, pointer-events:none)
├──────────────────────────────────────────────────────────────┤
│ AppHeader (transparent):  Logo/datum  ········  AgentSpeech + Avatar │
├───────────┬──────────────────────────────────────────────────┤
│ Sidebar   │ <Outlet/>  (DashboardPage)                        │
│ (glass)   │                                                  │
├───────────┴──────────────────────────────────────────────────┤
│ ChatDock: SuggestionChips + ChatComposer (centrirano, max 680px) │
└──────────────────────────────────────────────────────────────┘
```

| Breakpoint | Sidebar | Agent u headeru | Chat |
|---|---|---|---|
| `< md` (mobilni) | Skriven; hamburger otvara `Sheet` s lijeva | Skriven. Ispod loga jedna linija pozdrava (`greeting`) | Fiksiran na dnu, iznad `safe-area-inset-bottom`; sadržaj ima donji padding |
| `md` – `lg` | Samo ikone (72px), tooltip sa nazivom | Skriven | Dock na dnu |
| `≥ lg` | Pun (228px) sa grupama LIFE / WORK | Prikazan (avatar + poruka, max 620px) | Dock na dnu |

- Sidebar nije `sticky` niti `100vh`. Skrola sa stranicom, a na desktopu staje u visinu ekrana bez skrolanja.
- Navigacija: **LIFE** (Overview, Finances, Body, Car, Journal) i **WORK** (Projects & ideas, Freelance, Agents, Settings). Sve rute osim `/` prikazuju `EmptyState` "Coming in Phase X".

---

## 7. Pozadina

### 7.1 `DayGradient`
- `fixed inset-0`, linearni gradijent iz tokena plus dva radijalna "aurora" bloba (`--glow-1`, `--glow-2`) sa `filter: blur`.
- Gornji blob ima sporu CSS animaciju (`translateX` / `skew`, 18 s, alternate).
- Animacija se gasi uz `prefers-reduced-motion`.

### 7.2 `NeuralBackground` (Canvas 2D, bez biblioteke)

| Pravilo | Vrijednost |
|---|---|
| Rendering | jedan `<canvas>`, `fixed inset-0`, `aria-hidden`, `pointer-events:none` |
| Broj čvorova | `clamp(30, area / 22000, 90)`; mobilni max 40 |
| Spajanje | linija ako je udaljenost < 160px; opacity `0.3 * (1 - d/160)` |
| Kretanje | čvorovi lebde sporo (0.05–0.15 px/frame), odbijaju se od ivica |
| Impulsi | svakih ~400 ms nasumična veza dobija "signal" (kratka svijetla crtica koja putuje duž linije ~2.5 s, boja `--accent`) |
| Treperenje | opacity čvorova osciluje (sinus, različita faza po čvoru) |
| FPS | 60 na desktopu, cap 30 na mobilnom / `hardwareConcurrency <= 4` |
| DPR | `min(devicePixelRatio, 2)` |
| Pauza | `document.hidden` → stop `requestAnimationFrame` |
| Reduced motion | nacrtati jedan statičan frame, bez petlje |
| Resize | debounce 200 ms, regenerisati čvorove |
| Boje | čitaju se iz CSS varijabli `--net-line`, `--net-node`, `--accent` (prate fazu) |
| Performanse | spajanje parova kroz grid buckete (ne O(n²) svaki frame); bez `shadowBlur` |

Props: `density?: number` (default 1), `paused?: boolean`.

---

## 8. Neuro u headeru

### `AgentAvatar`
- Inline SVG glava (iz mockupa V3) u zaobljenom kvadratu 84px sa gradijent pozadinom.
- Props: `state: 'idle' | 'thinking' | 'speaking'`, `size?: number`.
  - `idle`: statusna tačka `--accent-2`.
  - `thinking`: tačka pulsira.
  - `speaking`: neuronske linije u glavi animiraju opacity.
- `role="img"`, `aria-label="Neuro"`.

### `AgentSpeech`
- Props: `title: string` (npr. "Good evening."), `message: string`, `typewriter?: boolean` (default true), `onDone?`.
- Typewriter ~30 znakova/s. Klik na tekst odmah prikazuje cijelu poruku. Uz reduced motion tekst se prikazuje odmah.
- Tekst je desno poravnat, max 620px.
- `aria-live="polite"`: čitač ekrana čita poruku jednom, cijelu, ne slovo po slovo.
- **Podaci:** `GET /api/dashboard/briefing` (mock). `title` se generiše iz faze dana na frontendu, a `message` dolazi sa API-ja.

---

## 9. Reusable komponente

**Opšta pravila:**
- Svaka komponenta prima podatke kroz props i nema fetch unutar sebe. Fetch je u `features/*`.
- Varijante se rade preko `class-variance-authority` (dolazi sa shadcn).
- Svaka prima `className` i spaja ga sa `cn()`.
- Svaka ima stanje `loading` (Skeleton) gdje ima smisla.

### 9.1 `Button`
- shadcn `Button` proširen varijantama:
  - `primary` (accent pozadina)
  - `glass` (glass-bg + border)
  - `ghost`
  - `chip` (zaobljen, mali)
  - `icon` (kvadrat)
- Veličine `sm | md | lg | icon`. Min. visina 44px, osim `chip` (36px).
- Ikona dugme bez teksta obavezno ima `aria-label`.

### 9.2 `GlassPanel`
Bazni wrapper za sve panele.
```ts
interface GlassPanelProps extends React.HTMLAttributes<HTMLElement> {
  as?: 'section' | 'div' | 'aside' | 'nav';
  variant?: 'default' | 'strong';   // glass-bg | glass-bg-strong
  padding?: 'sm' | 'md' | 'lg';     // 16 | 20 | 24 px
}
```

### 9.3 `WidgetGrid`
Tailwind ne vidi dinamički složene klase (`grid-cols-${n}`), pa se **kolone mapiraju na doslovne klase**:
```ts
const COLS = {
  1: 'grid-cols-1',
  2: 'grid-cols-1 md:grid-cols-2',
  3: 'grid-cols-1 md:grid-cols-2 xl:grid-cols-3',
  4: 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-4',
  12: 'grid-cols-1 md:grid-cols-6 xl:grid-cols-12',
} as const;

interface WidgetGridProps {
  cols?: keyof typeof COLS;        // default 3
  gap?: 'sm' | 'md' | 'lg';        // 12 | 20 | 24 px
  className?: string;
  children: React.ReactNode;
}
```
Djeca mogu dobiti `className="md:col-span-2"` itd. Isto pravilo važi za `col-span`: samo doslovne klase.

### 9.4 `StatCard`
Jedan izgled za balans, korake, kilažu, leadove itd.
```ts
interface StatCardProps {
  label: string;                         // "Balance"
  value: string | number;                // formatira se izvana ili preko `format`
  unit?: string;                         // "KM", "steps"
  format?: 'money' | 'number' | 'percent' | 'none';
  icon?: LucideIcon;
  delta?: { value: number; direction: 'up' | 'down'; positiveIsGood?: boolean; label?: string };
  hint?: string;                         // "84% of goal"
  trend?: number[];                      // → Sparkline desno
  progress?: { value: number; max: number; label?: string };   // → ProgressBar ispod
  tone?: 'default' | 'accent' | 'success' | 'danger';
  size?: 'sm' | 'md' | 'lg';             // veličina vrijednosti 24 | 32 | 40 px
  href?: string;                         // cijela kartica postaje <a>
  loading?: boolean;
}
```

### 9.5 `ProgressBar` i `Sparkline`
- `ProgressBar`: `{ value, max, label?, showValue?, tone? }`, visina 6px, `role="progressbar"` sa `aria-valuenow`.
- `Sparkline`: Recharts `LineChart` bez osa, `{ data: number[], tone?, height? }`, `aria-label` opisuje trend ("Rising over 30 days").

### 9.6 `Timeline`
```ts
interface TimelineItem { time: string; title: string; status: 'done' | 'current' | 'upcoming'; meta?: string }
interface TimelineProps { items: TimelineItem[]; emptyText?: string }
```
- `done`: linija `--accent-2`.
- `current`: `--accent`, naglašeno vrijeme.
- `upcoming`: isprekidana linija, `--text-subtle`.

### 9.7 `ChatComposer` (reusable chat box)
Isti box se koristi u dashboard docku i kasnije na punoj Agents/Chat stranici.
```ts
interface ChatComposerProps {
  agentName?: string;                 // "Neuro" → placeholder "Talk to Neuro…"
  placeholder?: string;
  suggestions?: string[];             // → SuggestionChips iznad
  onSend: (text: string) => void | Promise<void>;
  onVoice?: () => void;               // prikazuje mic dugme samo ako postoji
  disabled?: boolean;
  isSending?: boolean;                // spinner u send dugmetu
  variant?: 'dock' | 'page';          // dock: max-w-[680px] centrirano; page: puna širina
  autoFocus?: boolean;
}
```
- `Enter` šalje, a `Shift+Enter` pravi novi red (auto-resize `textarea`, max 5 redova).
- Vidljiv `<label>` (može biti `sr-only`).
- U Fazi 0 `onSend` poziva mock `POST /api/chat`, koji vraća fiksni odgovor. Odgovor se prikazuje u `AgentSpeech` u headeru, a na mobilnom kao toast.

### 9.8 `SuggestionChips`
`{ items: string[]; onPick: (text) => void }`. Chip je `Button variant="chip"`.

### 9.9 `NavItem` i `Sidebar`
- `NavItem`: `{ to, label, icon: LucideIcon, collapsed?: boolean }`. Aktivno stanje dolazi iz `NavLink` (`aria-current="page"`, accent pozadina).
- `Sidebar`: `{ groups: { title: string; items: NavItemProps[] }[]; collapsed?: boolean }`. Konfiguracija navigacije je u jednom fajlu (`nav-config.ts`).

### 9.10 `DataTable` (reusable, mobilno = kartice)
Napisati jednu generičku tabelu i kasnije je samo konfigurisati.
```ts
// components/data/types.ts
import type { ColumnDef, RowData } from '@tanstack/react-table';

declare module '@tanstack/react-table' {
  // type parametri moraju biti identični originalnoj deklaraciji
  interface ColumnMeta<TData extends RowData, TValue> {
    mobile?: 'title' | 'subtitle' | 'value' | 'meta' | 'hidden';  // uloga kolone u kartici
    align?: 'left' | 'right' | 'center';
    className?: string;
  }
}

interface DataTableProps<T> {
  columns: ColumnDef<T, any>[];
  data: T[];
  loading?: boolean;
  emptyText?: string;
  onRowClick?: (row: T) => void;
  getRowId?: (row: T) => string;
  enableSorting?: boolean;              // default true
  pageSize?: number;                    // undefined = bez paginacije
  mobileBreakpoint?: 'sm' | 'md';       // default 'md'
}
```
- **Desktop (`≥ md`):** shadcn `Table` unutar `GlassPanel`; sortiranje klikom na header (`aria-sort`); horizontalni scroll u boxu ako je preširoko.
- **Mobilni (`< md`):** `DataCardList` renderuje **jednu karticu po redu**:
  - `title`: gore lijevo, krupno.
  - `value`: gore desno.
  - `subtitle`: ispod naslova.
  - `meta`: sitno, u redu ispod.
  - `hidden`: ne prikazuje se.
  - Kolone bez `mobile` se prikazuju kao parovi "label: vrijednost".
- Prikaz se bira preko `useMediaQuery`, tako da se renderuje **samo jedan** od dva prikaza, ne oba sakrivena CSS-om.
- Ista `columns` definicija služi za oba prikaza (`cell` renderer se koristi i u kartici).
- Na dashboardu u Fazi 0 tabela se koristi za "Recent transactions" (5 redova).

### 9.11 `SectionHeader` i `EmptyState`
- `SectionHeader`: `{ title, action?: { label, href } }`.
- `EmptyState`: `{ icon?, title, description?, action? }`.

---

## 10. Kompozicija dashboarda (`DashboardPage`)

Redoslijed na desktopu (`WidgetGrid cols={12}`):

| Widget | Komponenta | Span (xl) | Podaci |
|---|---|---|---|
| Today | `GlassPanel` + `Timeline` | `xl:col-span-5` | `today[]` |
| Balance | `StatCard size="lg"` + `trend` + `progress` (car fund) | `xl:col-span-7` | `finance` |
| Steps | `StatCard` + `progress` | `xl:col-span-3` | `health.steps` |
| Weight | `StatCard` + `delta` | `xl:col-span-3` | `health.weight` |
| New leads | `StatCard` | `xl:col-span-3` | `jobs` |
| Car | `StatCard` (next service, `hint` = registration) | `xl:col-span-3` | `car` |
| Recent transactions | `DataTable` | `xl:col-span-12` | `transactions[]` |

- Mobilni redoslijed: Balance, Today, Steps / Weight (2 kolone), Leads / Car, Transactions (kartice).
- Ulazna animacija: kartice se pojavljuju sa `motion` stagger (opacity + 8px y, 40 ms razmak), samo pri prvom učitavanju.

---

## 11. Mock podaci i API ugovor

### 11.1 Pokretanje MSW-a
```ts
// main.tsx
async function enableMocks() {
  if (import.meta.env.VITE_USE_MOCKS !== 'true') return;
  const { worker } = await import('./mocks/browser');
  await worker.start({ onUnhandledRequest: 'bypass' });
}
enableMocks().then(() => createRoot(document.getElementById('root')!).render(<App />));
```
Mock handleri dodaju umjetno kašnjenje 300–600 ms, da se vide skeletoni.

### 11.2 Endpointi (budući FastAPI ugovor)

**`GET /api/dashboard/summary`**
```json
{
  "finance": {
    "balance": 4820.5, "currency": "BAM",
    "monthIn": 3200, "monthOut": 1946,
    "trend30d": [4100, 4180, 4050, 4300, 4260, 4450, 4400, 4620, 4820.5],
    "goal": { "name": "Car fund", "current": 8750, "target": 10000, "deadline": "2027-06-01" }
  },
  "health": {
    "steps": { "value": 8420, "goal": 10000 },
    "weight": { "value": 82.4, "unit": "kg", "deltaWeek": -0.6 },
    "nextWorkout": { "title": "Push day", "durationMin": 45, "at": "2026-12-15T18:00:00" }
  },
  "car": { "nextServiceKm": 1200, "registrationDue": "2027-01-28", "fuelThisMonth": 186 },
  "jobs": { "newLeads": 2, "draftsReady": 2, "topScore": 86 },
  "today": [
    { "time": "08:30", "title": "Morning briefing played", "status": "done" },
    { "time": "11:00", "title": "Client portal · standup", "status": "done" },
    { "time": "14:20", "title": "Bank SMS parsed · 46 KM groceries", "status": "done" },
    { "time": "18:00", "title": "Push day · 45 min", "status": "current" },
    { "time": "21:00", "title": "Journal entry", "status": "upcoming" }
  ]
}
```

**`GET /api/dashboard/briefing`**
```json
{
  "agent": "neuro",
  "message": "You have one call tomorrow at 10:00 and a push session at 18:00. Spending is 12% under plan, and 2 new leads have drafted replies.",
  "suggestions": ["Weekly spending", "Plan tomorrow", "Review leads"],
  "generatedAt": "2026-12-15T17:55:00"
}
```

**`GET /api/transactions?limit=5`**
```json
[
  { "id": "t1", "date": "2026-12-15", "merchant": "Bingo", "category": "Groceries", "amount": -46.2, "source": "sms" },
  { "id": "t2", "date": "2026-12-14", "merchant": "Client payment", "category": "Freelance", "amount": 1200, "source": "manual" }
]
```

**`POST /api/chat`**, body `{ "message": "..." }`, odgovor:
```json
{ "reply": "Mock reply from Neuro.", "agent": "neuro" }
```

- Za svaki odgovor postoji **zod šema** u `features/dashboard/schemas.ts`. Tipovi se izvode sa `z.infer`.
- Kad FastAPI bude gotov, tipovi se mogu generisati iz OpenAPI-ja (`openapi-typescript`) `[TO CONFIRM u Fazi 1]`.

### 11.3 Formatiranje
- Novac preko `Intl.NumberFormat`. Valuta `BAM` prikazuje se kao "KM". Format brojeva `[TO CONFIRM]`.
- Sve formatiranje je u `lib/format.ts`. Komponente ne formatiraju same.

---

## 12. Stanje

- **TanStack Query** ključevi: `['dashboard','summary']`, `['dashboard','briefing']`, `['transactions',{limit}]`.
  - `staleTime` 60 s.
  - `refetchOnWindowFocus` true za briefing.
- **Zustand** `ui-store` (persist u `localStorage`, sa try/catch): `sidebarCollapsed`, `phaseOverride`, `themeMode`, `mobileNavOpen`.

---

## 13. PWA
- `vite-plugin-pwa`, `registerType: 'autoUpdate'`.
- Manifest:
  - `name: "Life OS"`, `short_name: "Life OS"`
  - `display: "standalone"`
  - `background_color` i `theme_color` iz `--bg-2`
  - ikone 192 i 512 + maskable
- U Fazi 0 bez offline keširanja API-ja (samo app shell).
- MSW service worker i PWA service worker ne smiju se sudariti: u dev-u sa mockovima PWA SW je isključen.

---

## 14. Pristupačnost i performanse
- Semantika: `<header>`, `<nav aria-label="Main">`, `<main>`. Pravi `<button>`, `<a>` i `<label>`.
- Fokus prsten je vidljiv na svim interaktivnim elementima (`--accent`, 2px).
- Tekst min. 4.5:1, touch mete min. 44px.
- `prefers-reduced-motion`: gasi mrežu (statični frame), auroru, typewriter i stagger.
- `backdrop-filter` samo na sidebaru, headeru, chatu i panelima. Na mobilnom blur 8px.
- Lighthouse (mobilni, produkcijski build): Performance ≥ 85, Accessibility ≥ 95.
- Bez layout shifta: skeletoni imaju iste dimenzije kao sadržaj.

---

## 15. Kriteriji prihvatanja
- [ ] `npm run dev` sa `VITE_USE_MOCKS=true` prikazuje dashboard sa svim widgetima iz mock podataka.
- [ ] `?phase=night|morning|afternoon|evening` mijenja pozdrav i paletu; promjena faze u radu je glatka (2 s).
- [ ] Neuronska mreža radi glatko i pauzira se kad tab nije aktivan; uz reduced motion je statična.
- [ ] Desktop: pun sidebar, Neuro avatar i poruka gore desno sa typewriter efektom.
- [ ] Tablet: sidebar samo sa ikonama i tooltipovima, agent sakriven.
- [ ] Mobilni: hamburger i `Sheet` navigacija, pozdrav u jednoj liniji, chat fiksiran na dnu, transakcije kao kartice.
- [ ] `StatCard`, `GlassPanel`, `WidgetGrid`, `ChatComposer`, `DataTable` i `Button` se koriste svuda; nema dupliranog markupa za iste vizuelne elemente.
- [ ] Nema hardkodiranih boja izvan `index.css`.
- [ ] Testovi (Vitest): `useDayPhase` granice sati; `DataTable` prikazuje kartice ispod breakpointa; `ChatComposer` šalje na Enter, a ne šalje prazan tekst.
- [ ] Placeholder rute rade iz sidebara.

---

## 16. Kasnije (ne raditi u Fazi 0)
- Light palete za `morning` i `afternoon`.
- Pravi chat sa streamingom (SSE) iz FastAPI-ja.
- Glasovni unos i Neuro audio brifing.
- Auth ekran.
- Ostale stranice (Finances, Body, Car…).

---

## 17. Amandman (2026-12-16): Sporedne rute i PageContainer

Trajna pravila za sve sporedne rute (`/settings`, `/body`, `/finances`,
itd.) — vrijede i nakon Faze 0:

- **Nikad veliki `<h1>` naslov stranice** na sporednim rutama. Aktivni
  item u sidebaru već pokazuje gdje se korisnik nalazi; sekcije unutar
  stranice koriste sitne monospace natpise.
- Svaka sporedna ruta koristi reusable **`<PageContainer>`** wrapper:
  100% širine i 100% preostale visine do ChatDock-a (`h-full`,
  `overflow-y-auto` sa unutrašnjim skrolom), zaobljeni uglovi
  (`rounded-2xl`), tanki border `var(--accent)` sa 25% opacityja i ista
  čvrsta mat pozadina kao Sidebar i InfoLink header (`--surface-firm`).
- Kartice na glavnoj dashboard ruti drže se manje prozirne
  (`--glass-bg` sa višim opacityjem) radi čitljivosti.

---

## 18. Amandman (2026-12-16): Header, Neuro i chat na desktopu

Zamjenjuje raspored iz poglavlja 6 i 8 od `lg` naviše:

- Bočni padding (`px-4 sm:px-6 lg:px-8`) postoji samo na korijenu
  `AppShell`-a. Logo počinje gdje i sidebar.
- Dvije kolone. Lijeva: header (3rem, od 1600px 3.75rem), sidebar i sadržaj.
  Desna (`AgentColumn`) je samo za avatara: 6rem, od 1920px 8rem i više se ne
  širi. Sav ostali prostor dobija sadržaj, centriran na max 1920px.
- Sidebar je širok `clamp(10.5rem, 9.1vw, 14.5rem)`, bez natpisa grupa.
- Na dnu sidebara su Settings lijevo, a sat i datum desno poravnati. U užem
  sidebaru (ispod 2400px) datum je kratak: "Wed, 16 Dec".
- Avatar je 6rem, od 1920px 7rem, bez imena na sebi. Oznaka NEURO stoji samo u
  oblačiću s porukom. Na hover boje posvijetle uz zlatni sjaj.
- Neurova poruka je apsolutni oblačić lijevo od avatara, preko sadržaja.
  Otvara se kad stigne poruka i zatvara se sam 12 s nakon što je ispisana
  (ne dok je miš ili fokus na njemu, niti dok je proširen). Klik na avatar ga
  otvara i zatvara.
- Sadržaj ide do dna ekrana (max širina 1920px) i jedini skrola. Chat lebdi
  preko njega sa 60% opacityja, a punu jačinu ima na hover, fokus ili kad u
  njemu ima teksta. Stranica ostavlja donji padding da zadnji element može
  iznad chata.
- Ispod `lg` chat ostaje ispod sadržaja (mobilni raspored još nije riješen).

---

## 19. Amandman (2026-12-16): Slojevi i light tema

- Slojevi (`wrap`, `side`, `card`, `pop`) su gradijenti i boje se isključivo sa
  `bg-origin-border bg-(image:--surface-…)`. Do sada se nisu iscrtavali ni u jednoj temi.
- Light tema ide od tople platinaste do srednje sive, a isti prelaz imaju i
  wrapper, sidebar, kartice i prozori.
- `wrap` i `side` su poluprovidni sa blurom od 3px, da se mreža iza njih jedva
  nazire.
- Jedna zlatna po temi (`--gold`) za logo, avatar, primarna dugmad i aktivna
  stanja: light `#ad7b14`, dark `#b8914a`. Zlatni tekst na light je `#654a0e`. Tekst ima kontrast min. 4.5:1 i na najtamnijem dijelu pozadine.
- Sekundarno dugme (`--btn-2`) je uvijek suprotno od teme: tamno na light,
  platinasto na dark.

---

## 20. Amandman (2026-12-16): Settings bez pop-upa i CoreLoader

- Nema pop-up prozora za akcije i forme. Izuzetak su Neurov oblačić i chat.
- Settings: na vrhu forma "Add provider", uvijek vidljiva, bez kartice, max
  40rem (Name i Base URL u istom redu, na telefonu jedno ispod drugog), ispod
  linija `.rule-fade`, pa agenti i provideri u dvije polovine (6/6). Na tabletu
  idu jedno ispod drugog, na telefonu jedno pored drugog uz side scroll.
- Agent kartice su široke (dvije u redu od 2400px, inače jedna), provider
  kartice kompaktne (koliko ih stane, najmanje 13rem, a od
  2400px tri u redu).
- `SideScroller`: zlatna traka iznad kartica pokazuje da se može skrolati u
  stranu. Ostaje na vrhu dok se skrola dole i može se povući ili dodirnuti.
- Poslije spremanja providera odmah se testira konekcija, a rezultat stoji na
  njegovoj kartici. Neuspio test ne briše providera.
- Provider se uređuje u samoj kartici (olovka), ista forma kao za dodavanje.
  Prazan API key zadržava sačuvani. Poslije spremanja se odmah testira.
- Test konekcije čeka najviše 20 s, bez ponavljanja, a poruka kaže pravi razlog
  (model preopterećen, ključ odbijen, model ne postoji, kvota, nema veze).
- Tema se bira u lebdećoj piluli sa naslovom "Theme switcher": tri standardna
  dugmeta (Auto, Day, Night) sa ikonom i tekstom.
- `CoreLoader` je jedini loader: signal kruži oko heksagona avatara. Koristi se
  preko forme, preko kartice koja se testira i u Neurovom oblačiću dok se čeka
  odgovor.
- Ako odgovor ne stigne, oblačić to kaže, a poruka ostaje u polju.
