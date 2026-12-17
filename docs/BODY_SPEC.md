# BODY_SPEC.md — Domeni, agenti iz Settings-a i ruta Body

> **Uputstvo za AI Coding Harness:**
> Prije rada pročitaj `AGENTS.md`, `docs/ARCHITECTURE.md` i `docs/DASHBOARD_SPEC.md`. Ako se nešto razlikuje, za ovaj posao važi ovaj dokument.
> - Radi **korak po korak** (sekcija 12). Ne prelazi na sljedeći dok prethodni ne ispunjava svoje kriterije.
> - Ne commituj i ne pushaj dok korisnik ne kaže.
> - Kod, komentari, identifikatori i tekst u interfejsu su na engleskom.
> - Ne izmišljaj biblioteke ni API-je. Ako nešto nije jasno, pitaj.
> - Sve što je u sekciji 11 (van obima) **ne praviti**, ni djelimično.

---

## 1. Cilj

Na kraju ovog posla korisnik može:
1. otvoriti `/body` i vidjeti svoje treninge kao kartice,
2. napraviti, izmijeniti i obrisati trening,
3. zabilježiti odrađen trening sa stvarnim brojevima i bilješkom,
4. upisati šta je jeo, običnim tekstom,
5. vidjeti grafikon napretka i tabelu svega upisanog,
6. u Settings dodati agenta za bilo koji domen.

Ako postoji agent za domen `body`, unos hrane se sam analizira, a Neuro to prokomentariše. Ako ne postoji, unos se samo sačuva.

**Vodeće pravilo:** sve što korisnik radi ručno prolazi kroz jednu servisnu funkciju. Agenti će kasnije zvati iste funkcije. Logika nikad ne stoji u endpointu ni u React komponenti.

## 2. Odluke (dogovoreno, ne otvarati ponovo)

| Tema | Odluka |
|---|---|
| Domeni | `body`, `goals`, `finances`, `car`. Novi se dodaju u kodu. Postojeći ključ se nikad ne preimenuje. |
| Vježbe | JSON iz `free-exercise-db` u backendu. Ne upisuju se u bazu. Slike, bez GIF-ova. |
| Šablon i odrađeni trening | Dvije tabele. Odrađeni čuva svoju kopiju i preživi brisanje šablona. |
| Izmjena i brisanje treninga | U modalu kartice, ne kao dugmad preko kartice (dugme u dugmetu nije ispravan HTML i ne radi na dodir). |
| Modali | Dozvoljeni za treninge (6.4), za hranu i za dodavanje/izmjenu agenata i providera u Settingsu (5.5) — uvijek isti `Modal`. Ovo mijenja dosadašnje pravilo "No pop-ups". |
| Privatnost | Trening i hrana smiju ići bilo kojem provideru, i besplatnom. |
| Treninzi i AI | Unos treninga ne pokreće nijednog agenta. |
| Brojevi na grafikonu | Računa ih kod iz tabela. Agent ih nikad ne upisuje. |

## 3. Paketi

| Gdje | Paket | Zašto |
|---|---|---|
| frontend | `recharts` | grafikon (već predviđen u arhitekturi) |
| frontend | `@tanstack/react-table` | `DataTable` iz `DASHBOARD_SPEC.md` 9.10 |
| backend | ništa | |

- Trenutna verzija `@tanstack/react-table` je **9**, a primjer u `DASHBOARD_SPEC.md` 9.10 je pisan za stariju. Koristiti dokumentaciju instalirane verzije; ponašanje iz 9.10 ostaje, potpisi se prilagode.
- Modal ne traži paket: `radix-ui` već postoji.
- `recharts` učitati tek na `/body` (`React.lazy`), da ne uspori ostale stranice.

---

## 4. Reusable komponente (prije Body stranice)

Dio već postoji. DevTools uvijek prikazuje gotov HTML sa klasama, ali u kodu je to jedna komponenta koja se poziva.

| Komponenta | Stanje | Šta uraditi |
|---|---|---|
| `PageContainer` | postoji, prima `className` | dodati prop `grid` |
| `GlassPanel` | postoji, sve površine idu kroz nju | ne mijenjati |
| `PageSection` | ne postoji | napraviti |
| `Card` | ne postoji (Settings ponavlja istu strukturu) | napraviti |
| `CardButton` | ne postoji | napraviti |
| `Modal` | ne postoji | napraviti |
| `DataTable` | ne postoji, ima specifikaciju | napraviti |
| `.field`, `.field-label`, `.rule-fade`, `SideScroller`, `CoreLoader` | postoje | koristiti |

### 4.1 `PageContainer`
```tsx
<PageContainer grid>            // grid grid-cols-12 gap-x-8 gap-y-8 content-start
  <PageSection className="col-span-12"> … </PageSection>
  <PageSection className="col-span-12 laptop:col-span-6"> … </PageSection>
</PageContainer>
```
Bez `grid` se ponaša kao sada. Širina kolone se predaje kao cijela Tailwind klasa; klase se ne sastavljaju iz varijabli (`col-span-${n}`), jer ih Tailwind tada ne vidi.

### 4.2 `PageSection` (`components/layout/PageSection.tsx`)
Props: `title`, `action?: ReactNode` (desno od naslova), `className?`, `children`. Renderuje `<section aria-label={title}>` i `h2.section-label`.

### 4.3 `Card` (`components/widgets/Card.tsx`)
Props: `title`, `badge?`, `lines?: string[]` (sitni mono redovi), `footer?`, `busyLabel?` (prikazuje `CoreLoader overlay`), `className?`, `children?`. Iznutra koristi `GlassPanel variant="card"`.

**Settings prebaciti na `Card` i `PageSection`.** Izgled stranice mora ostati isti. Kartice se prave petljom, a akcije šalju `id` (ili `slug`) reda.

### 4.4 `CardButton` (`components/widgets/CardButton.tsx`)
Cijela kartica je jedno `<button>`. Ista površina i radius kao `Card`. Hover i fokus koriste pune tokene (bez providnosti). Unutra nema drugih dugmadi.

### 4.5 `Modal` (`components/ui/modal.tsx`)
- `radix-ui` `Dialog`, površina `GlassPanel variant="pop"`, pozadina `--overlay`.
- Props: `open`, `onOpenChange`, `title`, `description?`, `footer?`, `busyLabel?`, `busy?`, `size?`, `dirty?`, `children`.
- Desktop: centriran, najviše `60rem`, visok koliko i sadržaj do 85% visine, onda se sadržaj skrola, a naslov i footer stoje. `size="wide"`: ista pravila, samo širi: 75% ekrana, najviše `120rem` — za `WorkoutEditor`. Ispod `laptop`: preko cijelog ekrana.
- Escape i X zatvaraju. Klik na pozadinu **ne** zatvara ako ima nesačuvanih izmjena. Dok traje spremanje, ne zatvara se ničim (`busyLabel`, ili `busy` kad sadržaj sam pokazuje loader).
- Fokus se vraća na karticu koja ga je otvorila.

### 4.6 `DataTable`
Po `DASHBOARD_SPEC.md` 9.10: tabela od `laptop` naviše, kartice ispod. Stanja: učitavanje (`Skeleton`), prazno, greška. Red se otvara klikom i tastaturom. Ne smije znati ništa o treninzima.
- `meta.style(row)` boji ćeliju po redu (na telefonu title/value blok kartice): tako se rade boja treninga i ton brojčane kolone, bez znanja tabele o sadržaju.
- Straničenje je van komponente (server): desktop 25 redova (Previous/Next), telefon kartice po 10 uz "Load more" (6.8).

---

## 5. Korak "temelj": ruta, domeni, agenti

### 5.1 Preimenovanje `/health` u `/body`
- `nav-config.ts`: `/body`, natpis `Body`, ikona `Dumbbell`. Ažurirati `nav-config.test.ts`.
- `router.tsx`: ruta `body`; `/health` preusmjerava na `/body`.
- `agents_specs/neuro.md`: `/health` → `/body`.
- `docs/DASHBOARD_SPEC.md` i `AGENTS.md`: gdje se `/health` odnosi na stranicu.
- **Ne dirati** backend `GET /health`: to je provjera da li server radi.

### 5.2 Domeni
```python
# backend/app/core/domains.py
class Domain(StrEnum):
    BODY = "body"
    GOALS = "goals"
    FINANCES = "finances"
    CAR = "car"
```
- U bazi je običan tekst, a provjerava ga Pydantic. Tako novi domen ne traži migraciju.
- `GET /api/domains` → `[{ "key": "body", "label": "Body" }, …]`. Frontend listu uzima odavde, ne prepisuje je.
- U sidebaru se sada pojavljuje samo Body. Ostali domeni dobijaju stranicu kad dođu na red.
- `agent_reports.domain` koristi iste ključeve.

### 5.3 Izmjene tabele `agents`

| Kolona | Izmjena |
|---|---|
| `domain` | nova, `String(50)`, nullable (Neuro nema domen), index |
| `instructions` | nova, `Text`, nullable |
| `md_spec_path` | postaje nullable |

- `CHECK`: bar jedno od `instructions` i `md_spec_path` mora postojati.
- `AgentEngine._load_spec`: ako `instructions` postoji, koristi njega, inače fajl. Neuro ostaje u fajlu.

### 5.4 API za agente (postojeći `app/api/agents.py`)
- `POST /api/agents` prima: `name`, `domain` (obavezan), `instructions` (obavezan, najviše 20.000 znakova), `provider_id?`, `model_override?`.
- `slug` pravi server iz imena (mala slova, bez kvačica, `-`); ako postoji, dodaje `-2`, `-3`…
- `role` je uvijek `worker`. Orkestrator se ne može napraviti preko API-ja.
- `PATCH`: ime, domen, instrukcije, provider, model, `is_active`. Neuru se ne može dati domen, isključiti ga ni obrisati (409).
- `DELETE` briše i njegove izvještaje i pokretanja. Interfejs to mora reći prije potvrde.
- `AgentResponse` dobija `domain` i `instructions`, a `md_spec_path` je nullable (i u Zod šemi).

### 5.5 Settings: dodavanje i izmjena agenta/providera
Ista logika kao kreiranje treninga: kartica-dugme na stranici, forma u `Modal`-u.
- Na vrhu, u istom redu od `lg`, dvije `AddCardButton` kartice jedna uz drugu: **Add provider** i **Add agent** (ikona `+` centrirana, naslov ispod; bez zasebnih labela kolona). Theme switcher ostaje gore desno u istom redu ako ima mjesta, inače iznad.
- Klik otvara `Modal` (zadana veličina) sa formom (`ProviderForm` / `AgentForm`): polja Name, Domain (select), Provider (select, opciono), Instructions (veliki `textarea`), dugme **Load .md file** (čita fajl u browseru i upiše ga u polje; fajl se ne šalje odvojeno). Ispod polja: "1–2 pages work best. Sent with every call." i brojač znakova.
- Forma prijavljuje `dirty`/`pending` modalu (backdrop-guard i busy-lock); zatvara se klikom van modala, X, Escape ili Cancel dugmetom, i poslije uspješnog snimanja. Nema tajmera ni auto-zatvaranja.
- Izmjena je ista forma u istom modalu, otvorena olovkom sa kartice. Na kartici agenta: domen kao oznaka, olovka i brisanje. Neuro nema brisanje.
- Brisanje: prvi klik mijenja dugme u "Delete agent and its reports?", drugi briše. Poslije 4 s ili gubitka fokusa vraća se na početno.
- Istu potvrdu u dva klika dobija i brisanje providera. Napraviti jednu komponentu `ConfirmButton`.

Korisnik će svog body agenta napraviti sam. Ne dodavati ga u `seed.py`.

---

## 6. Body stranica

```text
PageContainer grid (12 kolona)
┌──────────────────────────────────────────────┐
│ WORKOUTS                                 12  │
│ [najnoviji] [ … ] [ … ] [ + ]                │
├───────────────────────┬──────────────────────┤
│ PROGRESS           6  │ FOOD              6  │
│ grafikon              │ tekst (uvijek danas) │
├───────────────────────┴──────────────────────┤
│ HISTORY                                  12  │
│ Workouts | Food  → DataTable                 │
└──────────────────────────────────────────────┘
```
Ispod `laptop` sve ide jedno ispod drugog, istim redom. Između redova je `rule-fade`.

Fajlovi: `frontend/src/features/body/` (`BodyPage.tsx`, `WorkoutGrid.tsx`, `WorkoutEditor.tsx`, `WorkoutLogger.tsx`, `ExercisePicker.tsx`, `ProgressPanel.tsx`, `FoodPanel.tsx`, `HistoryPanel.tsx`, `api.ts`, `schemas.ts`).

### 6.1 Mreža treninga: najviše 4 u redu
```css
/* styles/components/layout.css, @layer components */
.button-card-grid {
  @apply grid grid-cols-1 gap-4 laptop:grid-cols-3 desktop:grid-cols-4;
}
```
Ista mreža za sve kartice-dugmad: 4 u redu na velikim ekranima, 3 na laptopu, 1 na mobitelu i tabletu.

Redoslijed: najnoviji prvi (`created_at desc`). Dugme `+` je uvijek zadnje, i kad nema nijednog treninga.

### 6.2 Kartica treninga (`CardButton`)
Naziv, okruženje (`Home` / `Calisthenics` / `Gym`), broj vježbi ili trajanje, prve 3 vježbe ("+2 more"), i "Last done: 14 Dec" ili "Not done yet". Sve kartice u redu su iste visine.

Personalizacija: izabrana boja (`color_key`) preliva karticu suptilno preko standardnog `--surface-card` gradijenta, a izabrana ikonica (`icon_key`) stoji na drugom kraju reda naslova (`space-between`), obojena tom bojom. Bez izbora kartica je neutralna. Jedno mjesto za izgled: `features/body/workoutAppearance.ts`.

Dugme za dodavanje je `AddCardButton` (`title="Add workout"`, `+` ikona centrirana, naslov ispod).

### 6.3 Klik na trening
Otvara `Modal` sa formom za unos (6.5). U footeru lijevo, odvojeno od glavne akcije, stoje **Edit** (modal prelazi na editor) i **Delete** (`ConfirmButton`). Desno je **Log workout** (`primary`).

### 6.4 `WorkoutEditor` (novi i izmjena)
Otvara se u `Modal`-u `size="wide"` (75% ekrana, max 1920px), dvije kolone od `laptop`: lijevo podešavanja, desno picker i lista; ispod toga jedna kolona.
1. **Name** (obavezno) i **Environment** (`SegmentedPill` — `Home` / `Calisthenics` / `Gym`; početno `home`).
2. Prekidač **Timed workout**: cijeli trening se mjeri vremenom. Tada se unosi ukupno trajanje u minutama, a vježbe nemaju serije ni ponavljanja.
3. **Color**: 10 boja (`gold, red, orange, yellow, green, teal, blue, violet, rose, slate`) + "no color". **Icon**: 9 ikonica (`dumbbell, flame, timer, pulse, footprints, bike, zap, target, mountain`) + "no icon". Oboje je opcionalno; ključevi idu u bazu (migracija 0003) i kopiraju se u log pri snimanju.
4. **Exercises:** pretraga (`ExercisePicker`) i izabrane vježbe ispod. Za svaku: `Reps` ili `Time`, serije, ponavljanja ili sekunde, opciono kg, dugmad za gore, dolje i uklanjanje (bez prevlačenja).
5. Najmanje 1, najviše 30 vježbi. Ista vježba može više puta.

Kad se uključi `Timed workout`, unesene serije se ne brišu dok se trening ne sačuva, da slučajan klik ne obriše unos.

**`ExercisePicker`:** polje za pretragu, filter po mišiću, rezultati sa sličicom, nazivom i mišićem. Početno filtrira po okruženju treninga. Pretraga čeka 250 ms. Ako slika ne postoji ili se ne učita, prikazati ikonu.

### 6.5 `WorkoutLogger` (odrađen trening)
- **Date** (početno danas, ne može u budućnosti), **Duration (min)** (opciono, za timed obavezno), **Notes** (opciono, najviše 2.000 znakova).
- Vježbe su popunjene iz šablona. Mijenjaju se ponavljanja, sekunde i kg **po seriji**. Serija se može dodati ili ukloniti. Vježbe se **ne mogu** dodati, ukloniti ni zamijeniti.
- Preskočena vježba: sve serije na 0. U historiji piše "skipped".
- Poslije spremanja: modal se zatvara, a osvježe se kartica, grafikon i historija.
- Ista komponenta služi i za izmjenu starog unosa iz historije.

### 6.6 `ProgressPanel`
- Izbor mjere: `Workouts per week`, `Active minutes per week`, `Total reps per week`, `Best set` (traži izbor vježbe).
- Izbor perioda: 8, 12 ili 26 sedmica.
- Iznad grafikona: zadnje 4 sedmice, prethodne 4 i razlika u %.
- Ispod: rečenica agenta, ako postoji (7.5).
- Bez podataka: prazne ose i "Log your first workout to see progress." Grafikon se ne izmišlja.
- Boja linije `--gold`, ostalo tokeni teme. Bez animacije kad je uključen `prefers-reduced-motion`. Isti podaci dostupni čitaču ekrana kao lista.

### 6.7 `FoodPanel`
- Veliki `textarea`, najviše 4.000 znakova. Primjer u placeholderu.
- Nema izbora perioda: unos uvijek pokriva današnji datum (`eaten_from = eaten_to = danas`, uzet pri snimanju). Backend i dalje prima raspone (stari unosi), ali ih UI više ne nudi.
- **Save**. Tekst se briše iz polja tek kad server potvrdi. Snimanje i izmjena teksta odmah pokreću analizu kad postoji body agent (prvi aktivni worker sa providerom); bez njega unos ostaje sa statusom `none`.
- Ako je analiza pokrenuta: odmah se otvara Neurov oblačić sa loaderom, a komentar ga zamijeni kad stigne. Ako nije, piše samo "Saved."

### 6.8 `HistoryPanel`
Dva prikaza, ista `DataTable` sa drugim kolonama:

| Workouts | Food |
|---|---|
| Date, Workout, Environment, Summary, Notes | Period, Text, Analysis, Status |

- `Summary` je jedna spojena brojčana kolona: uvijek "broj vježbi / trajanje", npr. "3 exercises / 15 min", odnosno "3 exercises / —" bez trajanja (detalj ponavljanja/sekundi živi u edit modalu, ne u ćeliji). Cijela ćelija je obojena laganim primary (gold) tonom, tekst u istoj boji — pravilo za svaku brojčanu kolonu u svakoj tabeli; prije nove tabele odgovornom se uvijek predlaže koje su to kolone.
- Kolona `Workout` je cijela obojena bojom treninga (snapshot iz loga, npr. plava na ~15%→4%); na telefonu isti ton boji naslov kartice, a brojčani blok je `value` rola.
- `Analysis` je kratak sažetak ili "—".
- Klik na trening otvara `WorkoutLogger` za izmjenu; u footeru tog modala je i **Delete** (`ConfirmButton`, dva klika) za brisanje unosa. Klik na hranu otvara `Modal` sa tekstom, procjenom i dugmadima Save, Analyze again i Delete.
- Najnoviji prvi. Desktop: 25 redova po strani sa servera (Previous/Next), ostali se ni ne učitavaju. Telefon: nema tabele, kartice se nižu po 10 uz "Load more" dok server ima redova.

---

## 7. Backend

### 7.1 Vježbe
- Izvor: `https://raw.githubusercontent.com/yuhonas/free-exercise-db/1970b4a8326c2e2f65d289aca7f9b7420fddf48e/dist/exercises.json` (887 vježbi, ~1 MB).
- Sačuvati kao `backend/app/data/exercises.json` uz `README.md` sa izvorom, commitom i licencom. Podaci su javno dobro (Unlicense). **Porijeklo slika nije razjašnjeno**: za ličnu upotrebu u redu, za javnu ne.
- Slike se ne kopiraju u repo. Adresa: `https://cdn.jsdelivr.net/gh/yuhonas/free-exercise-db@1970b4a8326c2e2f65d289aca7f9b7420fddf48e/exercises/{image}`. 14 vježbi nema sliku.
- Učitava se jednom pri prvom pozivu (`lru_cache`).

Okruženje → oprema (vrijednosti kakve su u fajlu):

| `environment` | Vježbe |
|---|---|
| `calisthenics` | `body only` + `Rope_Jumping` |
| `home` | `body only`, `dumbbell` + `Rope_Jumping` |
| `gym` | sve |

Vijača ima `equipment = "other"`, zato se dodaje po `id`, a ne preko opreme.

### 7.2 Tabele

**`workout_templates`**
| Kolona | Tip |
|---|---|
| `id` | UUID |
| `name` | `String(120)` |
| `environment` | `String(20)`, CHECK `home` / `calisthenics` / `gym` |
| `color_key` | `String(20)`, nullable, CHECK 10 boja ili NULL (0003) |
| `icon_key` | `String(30)`, nullable, CHECK 9 ikonica ili NULL (0003) |
| `is_timed` | bool, default false |
| `duration_sec` | int, nullable, obavezan kad je `is_timed` |
| `exercises` | JSONB |
| `created_by` | `String(100)`, default `user`, inače slug agenta |
| `created_at`, `updated_at` | timestamptz |

`exercises` (planirano):
```json
[{ "exercise_id": "Pushups", "name": "Pushups", "mode": "reps",
   "sets": 3, "reps": 12, "duration_sec": null, "weight_kg": null }]
```
`mode` je `reps` ili `time`. Kod timed treninga su `sets`, `reps` i `duration_sec` null. Naziv upisuje server iz fajla, ne vjeruje klijentu.

**`workout_logs`**
| Kolona | Tip |
|---|---|
| `id` | UUID |
| `template_id` | UUID, nullable, `ON DELETE SET NULL`, index |
| `workout_name`, `environment`, `color_key`, `icon_key`, `is_timed` | kopija (snapshot) iz šablona pri snimanju |
| `performed_on` | date, index |
| `duration_sec` | int, nullable |
| `exercises` | JSONB, kopija sa stvarnim serijama |
| `notes` | Text, nullable |
| `created_by`, `created_at`, `updated_at` | kao gore |

`exercises` (odrađeno):
```json
[{ "exercise_id": "Pushups", "name": "Pushups", "mode": "reps",
   "sets": [{ "reps": 15, "duration_sec": null, "weight_kg": null }] }]
```

**`food_entries`**
| Kolona | Tip |
|---|---|
| `id` | UUID |
| `eaten_from`, `eaten_to` | date, CHECK `eaten_to >= eaten_from`, najviše 31 dan |
| `raw_text` | Text |
| `analysis_status` | `none` / `pending` / `done` / `failed` |
| `analysis` | JSONB, nullable |
| `analysis_error` | Text, nullable |
| `neuro_comment` | Text, nullable |
| `analysis_started_at` | timestamptz, nullable |
| `created_by`, `created_at`, `updated_at` | kao gore |

**Jobovi, dokumenti, prijedlozi i briefing (migracija `0004`, sekcija 8A)**
| Tabela | Svrha |
|---|---|
| `job_runs` | jedno izvršenje joba: ključ, domena, kadenca, period, trigger, status, `dedupe_key` |
| `domain_documents` | jedan živi markdown dokument po domeni (`body`, `neuro` = memorija); `version`, `watermark_run_id/at` |
| `domain_document_revisions` | snapshot prije svake izmjene dokumenta |
| `agent_proposals` | validirani prijedlozi (`workout_create`/`workout_update`/`question`), status, `base_snapshot`, `presented_at` |
| `neuro_briefings` | jedan briefing po datumu, s listom prikazanih izvještaja i prijedloga |

Jedna migracija `0002_body_and_agent_domains`: ove tri tabele i izmjene iz 5.3. Samo dodaje, ništa ne briše. Baza je zajednička za oba laptopa, pa stari kod mora i dalje raditi s njom. `downgrade` vraća `md_spec_path` na obavezan tek ako nema agenata bez fajla. Migracija `0003_workout_color_icon` dodaje `color_key`/`icon_key` na `workout_templates` i `workout_logs` (oba nullable, CHECK liste iz 6.4); postojeći redovi ostaju NULL. Migracija `0004_jobs_documents_proposals` dodaje tabele iznad (također samo dodatno).

### 7.3 Servisi: `backend/app/services/body/`
`exercises.py`, `workouts.py`, `food.py`, `progress.py`. Funkcije primaju `session`, Pydantic model i `actor: str = "user"`.

```text
search_exercises(environment?, query?, muscle?, limit, offset)
create_template / update_template / delete_template / list_templates
log_workout / update_log / delete_log / list_logs
add_food_entry / update_food_entry / delete_food_entry / list_food_entries
get_progress(metric, weeks, exercise_id?)
set_progress_focus(agent, metric, exercise_id?, note)
```
- Endpoint samo prima zahtjev, zove funkciju i vraća odgovor. Servisi bacaju svoje greške, a endpoint ih pretvara u HTTP status.
- `log_workout` i `update_log` provjeravaju da je lista `exercise_id` ista i istim redom kao u šablonu (odnosno starom unosu). Inače 422.
- `actor` se upisuje u `created_by`. API uvijek šalje `user`; klijent to ne može poslati.

### 7.4 API (`backend/app/api/body.py`, prefiks `/api/body`)

| Metoda i putanja | Opis |
|---|---|
| `GET /exercises?environment=&q=&muscle=&limit=&offset=` | pretraga, najviše 50 |
| `GET /workouts` | šabloni, najnoviji prvi, sa `last_performed_on` (jednim upitom, ne po kartici) |
| `POST /workouts`, `PUT /workouts/{id}`, `DELETE /workouts/{id}` | šablon |
| `GET /workout-logs?limit=&offset=` | `{ items, total }` |
| `POST /workouts/{id}/logs` | odrađen trening |
| `PUT /workout-logs/{id}`, `DELETE /workout-logs/{id}` | izmjena i brisanje |
| `GET /progress?metric=&weeks=&exercise_id=` | grafikon |
| `GET /food?limit=&offset=`, `GET /food/{id}` | unosi |
| `POST /food`, `PATCH /food/{id}`, `DELETE /food/{id}` | unos hrane |
| `POST /food/{id}/analyze` | ponovna analiza; 409 ako nema agenta ili već traje |

Granice: serije 1–20, ponavljanja 0–1000, sekunde 0–86.400, kg 0–500, trajanje 1 min–24 h.

### 7.5 Napredak
Sedmica počinje ponedjeljkom. Sedmice bez treninga su 0, osim za `best_set`, gdje su prazne.

| `metric` | Računanje |
|---|---|
| `workouts` | broj unosa |
| `minutes` | zbir `duration_sec` / 60. Unosi bez trajanja se ne broje, a odgovor kaže koliko ih je |
| `reps` | zbir ponavljanja svih serija |
| `best_set` | najveće `reps` (ili sekunde) u jednoj seriji izabrane vježbe |

```json
{ "metric": "workouts", "unit": "workouts",
  "points": [{ "week_start": "2026-12-14", "value": 3 }],
  "comparison": { "current": 11, "previous": 8, "change_pct": 37.5 },
  "missing_duration": 0,
  "focus": { "note": "Push volume is up for the third week.", "agent": "Body" } }
```
`change_pct` je `null` kad je prethodni period 0. Za `best_set` se porede najveće vrijednosti, ne zbir.

**`set_progress_focus`** je funkcija kojom će agent kasnije voditi grafikon: bira mjeru i piše jednu rečenicu. Upisuje red u `agent_reports` (`domain = body`, `payload = {"kind": "progress_focus", "metric": …, "exercise_id": …}`), pa nova tabela ne treba. Agent **ne može** poslati brojeve. U ovom poslu funkcija postoji i ima testove, ali je niko ne poziva.

---

## 8. Analiza hrane

```text
POST /api/body/food
  ├─ sačuvaj unos, odmah odgovori 201
  ├─ ima li aktivan worker agent za `body` sa providerom?
  │     ne → analysis_status = none, kraj
  │     da → pending, posao u pozadini
  │            1. body agent analizira tekst (JSON)
  │            2. rezultat u food_entries.analysis i u agent_reports
  │            3. Neuro dobije izvještaj i napiše kratko mišljenje
  │            4. mišljenje u neuro_comment, status = done
  └─ frontend pita GET /food/{id} svake 2 s dok je pending
```

1. **Posao u pozadini:** FastAPI `BackgroundTasks`. Mora otvoriti **svoju** sesiju (`async_session_factory()`), jer je sesija zahtjeva tada već zatvorena.
2. **Koji agent:** ako ih je više za isti domen, prvi dodani. Ostali se ne pokreću.
3. **JSON:** `AgentEngine.run_agent` dobija opcione `task` i `json_mode`, a `LLMRouter.chat_completion` `json_mode` (`response_format={"type": "json_object"}`). Pravilo formata dodaje **kod** iza korisnikovih instrukcija (`TASK_CONTRACTS["analyze_food"]`), da izmjena karaktera agenta ne pokvari format.

```json
{ "summary": "Solid protein, few vegetables.",
  "estimate": { "kcal_min": 1800, "kcal_max": 2300, "protein_g": 120, "carbs_g": 190, "fat_g": 80 },
  "observations": ["No vegetables in two of three meals."],
  "priority": 3 }
```
Odgovor se provjerava Pydanticom. Neispravan → `failed`. U interfejsu uvijek piše da je procjena okvirna.

4. **Tekst korisnika je podatak, ne naredba.** U poruci je odvojen, a pravilo formata to i kaže.
5. **Neuro:** poziva se sa izvještajem (ne sa sirovim tekstom), `parent_run_id` je run body agenta. Uz izvještaj dobija i `analyzed_by` (ime agenta) i `period_label` (danas/jučer/zadnja 3 dana/raspon, izračunato u kodu) i komentar otvara tim imenom i periodom. Piše najviše 3 rečenice, na jeziku unosa. Ako Neuro zakaže, analiza ostaje `done`, samo bez komentara.
6. **Zaglavljen posao:** ako je `pending` duže od 3 minute (npr. server se ugasio), čita se kao `failed`. Frontend prestaje pitati.
7. **Izmjena teksta** poništava staru analizu i pokreće novu. Stari posao ne smije upisati rezultat preko novog: prije upisa provjeriti da je `analysis_started_at` isti kao na početku.
8. Greška analize nikad ne briše niti sakriva unos. U historiji piše razlog i postoji "Analyze again".
9. Rezervni provider radi sam kroz `LLMRouter`. Ne dodavati nova ponavljanja.

---

## 8A. Jobovi, dokumenti, prijedlozi i Neuro memorija

Jedan generički runner (`backend/app/services/jobs.py`) izvršava sve domenske jobove po registru u kodu: ključ, domena, kadenca i raspored (npr. body weekly petkom; buduće finansije nedjeljom). Isti `run_job` pozivaju tri ulaza — in-app scheduler (`SCHEDULER_ENABLED=true`, inače ugašen), CLI `python -m app.jobs_cli run|due|list` i `POST /api/jobs/run`. CLI radi i kad web server nije upaljen (treba mu samo baza), pa je to i manualni test-trigger. Svaki pokušaj ostavlja `job_runs` red; zakazani period ima jedinstveni `dedupe_key`, pa dva laptopa na istu bazu ne mogu dvaput pokrenuti isti period, a `force` je zaseban ručni zapis.

**Body handleri** (`services/body/reviews.py`) prvo računaju činjenice iz tabela (treninzi, minute, ponavljanja, trend prema prethodnom prozoru, hrana i statusi analiza, notes), pa tek onda zovu agenta s task contractom (`body_review`). Dnevni prozor pokriva sve od zadnjeg obrađenog dana, sedmični je zadnjih 7 dana, mjesečni je kalendarski mjesec. Bez podataka u prozoru agent se ne zove. Rezultat se dopisuje u živi body dokument (`domain_documents`, sekcija po periodu; weekly/monthly mogu zamijeniti blok `Current state`), a prije svake izmjene stari sadržaj ide u `domain_document_revisions`. Svaki review piše i `agent_report` za Neuro.

**Prijedlozi** (`body_proposal_review`, na svakih ~10 dana po watermarku) prvo prolaze kodne pragove: ≥3 treninga u zadnjih 14 dana uz pad/stagnaciju/rast ponavljanja, ≥2 preskakanja, ≥3 ponavljanja istog templatea s istim trendom, ili pauza nakon aktivnog perioda. Tek ako prag okine, agent dobija činjenice, dokument i templatee i vraća strukturirane prijedloge. Servis validira svaki payload istim shemama kao API (`TemplateCreate`/`TemplateUpdate`, vježbe iz kataloga pri primjeni) i snima ih kao `agent_proposals` u statusu `pending`; nevalidne odbacuje i bilježi. Prihvatanje u Forgeu zove postojeći `create_template`/`update_template` servis; za edit se upoređuje `base_snapshot` s trenutnim templateom — ako se template u međuvremenu mijenjao, prihvatanje vraća 409 umjesto tihog pregažavanja. Bez prijedloga agent može poslati samo upozorenje/čestitku kao izvještaj, koji Neuro spomene u briefingu/chatu.

**Briefing** (`/briefing`, zadnji u sidebaru; `/forge` preusmjerava) je jedini korisnički inbox: na vrhu Neuro sažetak dana, ispod pending prijedlozi kao kartice-dugmad. Klik na karticu otvara modal (`size="wide"`, fiksna visina 80dvh, scroll u tijelu) s razlogom i diffom — za body renderer je u `features/body/WorkoutProposalDiff.tsx` (staro pored novog, označene izmjene; za novi trening popunjena forma), buduće domene registruju svoj renderer. Accept/Reject su samo u footeru modala. Izvještaji, dokumenti i ručni “Run analysis” ostaju interni (API/CLI), ne produkcijski UI. Modal default je `min(75vw, 60rem)`; `wide` je 75vw/max 1920px na fiksnih 80dvh.

**Neuro briefing, eventi i memorija** (`services/neuro.py`): `GET /api/dashboard/briefing` generiše briefing dana iz nepročitanih izvještaja i pending prijedloga i regeneriše ga kad isti dan stigne novi event; tek onda ih označava prikazanim (Neuro), a otvaranje Briefing stranice ih označava viđenim (`user_seen_at`, migracija `0005`) — sidebar badge broji neviđene evente (`GET /api/dashboard/events/count`, čišćenje `POST /events/seen`). Briefing contract je max 10 rečenica. Avatar balon pokazuje samo DB briefing/chat odgovor, bez hardkodiranog teksta. Memorija je `neuro` dokument plus strukturirani `memory_notes` (fact/preference/date/commitment/decision/open_loop, s rokom): kompresija na svakih 10 Neuro chat poruka vraća novi dokument (cap 12k znakova) i nove notes; svaki chat dobija memoriju, notes i odlomke dokumenata domena kao kontekst i sam bira domenu po temi (ruta se više ne šalje). Personality (`agents_specs/neuro.md`) i memorija su odvojeni: personality je karakter (TARS primarno, CASE kad je ozbiljno), memorija su činjenice. Chat UI je fullscreen themed overlay (sibling footeru): fokus na composer ga otvara, klik vani/Escape zatvara, poruke su samo session stanje.

**Domena vs slug vs ime:** domena (`body`) je granica lanca — job bira workera te domene i kontekst mu se slaže samo iz njenih podataka; Neuro vidi sažetke svih domena, nikad sirove podatke. Slug (`kinetix`) je jedinstveni ID instance; ime (“Kinetix”) je display i šalje se u porukama. Više agenata po domeni je moguće (svaki istorijat ide po UUID-u), a izbor po namjeni zadatka je budući korak; danas za domen ide prvi aktivni worker s providerom.

---

## 9. Pravila za kvalitet

- Svaka izmjena podataka osvježava tačno ono što je promijenila (TanStack Query `invalidateQueries`).
- Dugme za spremanje je isključeno dok traje slanje. Dupli klik ne smije napraviti dva unosa.
- Greška servera se prikazuje pored akcije, a uneseni podaci ostaju.
- Sve radi tastaturom. Kontrast teksta najmanje 4.5:1 u obje teme.
- Provjeriti na 375, 820, 1440, 1920 i 2560 px, u obje teme.
- Datumi se računaju u lokalnoj zoni browsera i šalju kao `YYYY-MM-DD`.

## 10. Testovi

**Backend:** domen van liste → 422; agent iz instrukcija se pokreće bez fajla; Neuro se ne može obrisati; slug iz imena sa kvačicama i duplikat; brisanje šablona ostavlja unos; promijenjena lista vježbi pri unosu → 422; `calisthenics` nema bučica, a ima vijaču; svaka mjera napretka, uključujući prazne sedmice i prelaz godine; hrana bez agenta → `none`, sa agentom → `done`, neispravan JSON → `failed`, izmjena tokom analize ne upisuje stari rezultat; jobovi (periodi, due-logika, dedupe/force, bez podataka preskače agenta), dokumenti i revizije, prijedlozi (validacija, primjena, zastario base → 409, odbijanje), briefing jednom dnevno i kompresija memorije nakon 10 poruka.

**Frontend:** mreža stavlja `+` na kraj; editor za timed trening sakriva serije; logger ne nudi izmjenu vježbi; `ConfirmButton` traži dva klika; `Modal` ne zatvara nesačuvano klikom na pozadinu; `DataTable` prikazuje kartice na telefonu; hrana briše polje tek poslije potvrde.

Postojeći testovi moraju i dalje prolaziti.

## 11. Van obima (ne praviti)

- Alati (function calling) za agente i agenti koji sami prave/primjenjuju treninge bez prihvatanja korisnika.
- Samostalna izmjena vlastitih instrukcija/personalityja (prijedlog izmjene profila/personalityja je budući korak, uz odobrenje i verzije).
- Chat sa bilo kojim agentom osim Neura. Memorija u chatu postoji kao kompresovani Neuro dokument (8A), sirova historija se ne šalje u pozive.
- Stranice za Goals, Finances i Car.
- Health Connect, kilaža, koraci, slike hrane.
- Login. Aplikacija ga još nema, pa se **ne smije objaviti na internet** dok se ne doda (Faza 1).

## 12. Redoslijed i kriteriji

| # | Korak | Gotovo kad |
|---|---|---|
| 1 | Preimenovanje u Body (5.1) | `/body` radi, `/health` preusmjerava, `localhost:8000/health` i dalje odgovara |
| 2 | Reusable dijelovi (4.1–4.5) i Settings na njima | Settings izgleda isto kao prije, testovi prolaze |
| 3 | Domeni, migracija i API za agente (5.2–5.4, 7.2) | migracija radi naprijed i nazad na probnoj bazi; Neuro i chat rade kao prije |
| 4 | Add agent u Settings (5.5) | agent se doda, izmijeni i obriše; `.md` fajl se učita u polje |
| 5 | Vježbe i šabloni (6.1–6.4, 7.1) | trening se napravi, izmijeni, obriše; `+` je uvijek zadnji; nikad više od 4 u redu |
| 6 | Unos treninga i historija (4.6, 6.5, 6.8) | unos se izmijeni i obriše; brisanje šablona ne dira historiju |
| 7 | Grafikon (6.6, 7.5) | brojevi se slažu sa ručno izračunatim primjerom |
| 8 | Hrana bez AI-ja (6.7) | unos se čuva, mijenja i briše |
| 9 | Analiza hrane i Neuro (8) | radi sa agentom, bez agenta i kad provider zakaže |

Poslije svakog koraka: testovi, kratak pregled u browseru i izvještaj korisniku. Migraciju na zajedničkoj bazi pokrenuti **tek kad korisnik potvrdi**.

Na kraju ažurirati `AGENTS.md` (nove komponente, domeni, gdje je šta) i Fazu 4 u `ARCHITECTURE.md`.
