# LifeOS — plan za generisanje domena, refaktor i povezivanje

Status: nacrt za zajedničku potvrdu  
Plan mode: bez izmena u repozitorijumu dok korisnik ne prebaci agenta u režim za implementaciju.

## 0. Dogovor o radu

- Svaki korak se radi zasebno: analiza → implementacija → testovi → izveštaj korisniku → potvrda → sledeći korak.
- Posle svakog koraka proverava se da li je cilj stvarno ispunjen, a ne samo da kod radi.
- Commit/push se radi kad korisnik kaže; migracije se uvek testiraju i navodi se da li ih treba pustiti na shared bazi.
- Python radi determinističke stvari: parsiranje, računanje, dostupnost podataka, upis u bazu, zakazivanje i primenu odobrenih akcija.
- Agent radi analizu, mišljenje, predlog ili kratak sažetak nad podacima koje mu Python servira. Agent ne pretražuje bazu i fajlove proizvoljno i ne upisuje podatke direktno, osim postojećeg izuzetka za svrstavanje finansijskih unosa koji takođe izvršava Python.
- Zajednički sistemski mehanizmi su dozvoljeni i poželjni: job runner, living documents, proposals/briefing, provider fallback, chat/memory.
- Poslovna logika domena ostaje odvojena po domenima, čak i kad je slična: `body`, `finances`, `car`, `life/lifestyle`, `goals`.
- Metode koje koristi i korisnik i agent idu kroz isti domain service. Primer: korisnik kreira trening kroz API; kad agentov predlog bude odobren, proposal apply poziva istu `body.workouts` metodu. Isto važi za finansijske transakcije, vozila, kalendarske stavke i ciljeve.
- Svaka ruta/domena prati obrazac: tabela je izvor istine, UI prikazuje unose i akcije, Python priprema kontekst, job pokreće pregled, agent piše living document/report, a predlozi čekaju korisnika u Briefingu.

## Trenutna osnova (posle commit-a abbb0e8)

- Domeni u kodu već postoje kao fiksni ključevi: `body`, `goals`, `finances`, `car`.
- `body` i `finances` imaju servise, UI, living documents, jobove, proposals i briefing integracije.
- Job sistem već ima jedan registry i jedan runner (`run_job`); domenski context builderi i review handleri su odvojeni.
- `agent_proposals` trenutno poznaje statuse `pending`, `accepted`, `rejected`, `applied`; nema zasebnog modify toka.
- Agent model trenutno nema polje za boju.
- Neuro chat se trenutno ne čuva kao zasebna istorija poruka za UI. Svaki zahtev ide Neuro agentu sa memorijskim dokumentom, izvodima domain dokumenata i memory notes; svaki run se loguje u `agent_runs`. Kompresija memorije kreće u pozadini posle svakih 10 obrađenih Neuro poruka.
- Frontend stilovi već nisu jedan `global.css`, nego `index.css` koji uvozi `theme.css`, komponentne slojeve, `forms.css`, `layout.css`, `animations.css` i `utilities.css`.
- U repozitorijumu nema poziva na `/v1/models`; izvor 404 zapisa treba identifikovati pre bilo kakve regulatorne izmene.

---

## Korak 1 — Audit reusable HTML/UI komponenti

Status: **urađeno** (audit + refaktor pronađenih duplikata).

Nalazi i urađeno:

- Stranice (Body, Finances, Briefing, Settings) su već data-driven: kartice, redovi,
  sekcije i tabele idu kroz petlje nad API podacima; nije nađen blok od pet
  hardkodovanih istih kartica.
- Nedostajao je `Select` primitiv: 7 sirovih `<select className="field">` je
  prebačeno na novu `components/ui/select.tsx` (`Select`, data-slot + `.field`,
  isti obrazac kao `Input`/`Textarea`).
- Sirovi `<input>`/`<textarea>` u formama (TransactionModal, FinanceQuestion,
  ExercisePicker search, TransactionsSection search) prebačeni na
  `Input`/`Textarea` primitive; `.field` sada postoji samo u primitivima.
- 29 identičnih `<p role="alert" className="... text-gold-text ...">` error
  linija zamenjeno novom `components/feedback/InlineError.tsx` komponentom
  (layout klase idu kroz `className`).
- Namerno ostavljeno kao specijalne kontrole, ne primitiv: checkbox u
  WorkoutEditoru (jedina upotreba) i skriveni file input u AgentFormu.
  Sirovi `<button>` u WorkoutEditor (color/icon swatches, map petlje),
  ExercisePicker (result red) i AgentInfoLink (avatar/close/expand) su
  interne kontrole tih komponenti, ne kopije plain Buttona.
- Testovi novih primitiva: `select.test.tsx`, `InlineError.test.tsx`.

Cilj: svaki UI element koji se ponavlja dolazi iz reusable komponente, wrappera, kartice, UI primitiva ili petlje nad podacima.

Rad:

1. Inventar ruta i ekrana: shell, dashboard, Body, Finances, Briefing, Settings, chat-overlay, modals, tabele i kartice.
2. Za svaki ponovljeni element proveriti:
   - postoji li komponenta (`Card`, `CardButton`, `AddCardButton`, `DataTable`, `Modal`, `Tabs`, `SegmentedPill`, `Chart`, `SliceList`, `PageSection`, `SideScroller`, `GlassPanel`);
   - da li se nizovi kartica/redova renderuju petljom nad API podacima;
   - da li hardkodovani JSX blokovi treba da postanu komponenta ili data-driven lista.
3. UI primitiva promena ide samo na jednom mestu: button, field, modal, tabs, pill, chart, card, table.
4. Posebno proveriti dugmad-kartice: `.button-card-grid`, pravila širina po tri veličine ekrana i minimalna visina ugrađena u komponente.

Prihvatanje:

- Nema pet ručno napisanih istih kartica; niz dolazi iz podataka i `map`.
- Nema novih lokalnih kopija button/card/table izgleda u feature folderima.
- Testovi postojećih komponenti i stranica prolaze; build prolazi.

Otvoreno pitanje: da li audit radi samo izveštaj, ili sme odmah da refaktoriše pronađene duplikate pre sledećeg koraka?

## Korak 2 — CSS i Tailwind pravila

Status: **urađeno** (audit; struktura je već bila usklađena, bez preimenovanja).

Nalazi i urađeno:

- Zadržana postojeća podela (nije uveden jedan `global.css`): `index.css` =
  importi + `@layer base`, `theme.css` = tokeni, `components/button.css`,
  `forms.css`, `layout.css` = `@layer components` sa `@apply`,
  `animations.css` = keyframes (plain CSS, dokumentovan izuzetak),
  `utilities.css` = `@utility` registracije. To već ispunjava nameru koraka:
  globalno/base odvojeno, komponentni izgledi na jednom mestu po komponenti,
  varijacije kroz propove (`Button` variant/size, `GlassPanel` variant/padding).
- Nema arbitrary var() shorthand klasa u TSX-u (`-(--...)`) osim dokumentovanih
  izuzetaka: Radix tooltip varijabla, SVG stroke/fill atributi i JS vrednosti
  za recharts boje, svi u komponentama koje crtaju.
- Nema `sm:/md:/lg:/xl:` breakpoint klasa; koriste se samo no-prefix,
  `laptop:`, `desktop:` i container `@md:` gde je nameran.
- Inline `style={{}}` postoji samo za dinamičke vrednosti (animaciona
  kašnjenja, boje iz podataka, geometrija scrollbar palca), ne za statičke
  izglede.
- Ispravljen zastareo komentar u `ui/input.tsx` ( `.field` je u
  `styles/components/forms.css`, ne u `index.css`).
- Provera: `npm run build` prolazi (svi `@apply`/`@utility` blokovi se
  kompajliraju), frontend testovi 78/78, `oxlint` bez novih grešaka.

Korisnikova namera: globalni CSS odvojen, ostalo Tailwind/component layers, reusable komponente imaju definisane izglede i menjaju se propovima/atributima.

Predlog usklađivanja sa trenutnim pravilima projekta:

- Zadržati postojeću podelu umesto mehaničkog preimenovanja u jedan `global.css`:
  - `styles/index.css`: ulazi i base sloj;
  - `styles/theme.css`: tokeni i teme;
  - `styles/components/*.css`: component layeri za button/forms/layout;
  - `styles/animations.css`: animacije;
  - `styles/utilities.css`: pojedinačne `@utility` definicije.
- Kanonične Tailwind klase idu u JSX.
- Izgled reusable primitiva stoji u `@layer components` preko `@apply`, na jednom mestu po komponenti.
- Veličina, stanje i varijanta komponente menjaju se propovima/varijantama klasa, ne kopiranjem CSS-a po stranici.
- `sm/md/lg/xl` se ne koriste; koriste se samo no-prefix, `laptop:` od 1024px i `desktop:` od 1600px.

Prihvatanje:

- Audit nađe i ukloni page-level ponavljanje field/button/card stilova.
- Nema plain CSS izvan dozvoljenih base/theme/animations fajlova.
- `docs/TAILWIND_V4.md` i `AGENTS.md` se ažuriraju samo ako se pravilo stvarno menja.

Otvoreno pitanje: da li želiš novi naziv `global.css` kao formalni ulaz, ili je suština podele slojeva i jedno mesto po komponenti, pa trenutna struktura može ostati?

## Korak 3 — Backend reusable logika i granice domena

Status: **urađeno** (audit + uklanjanje pravih sistemskih duplikata).

Nalazi i urađeno:

- Svi LLM pozivi već idu jednim putem: domain servisi → `AgentEngine.run_agent`
  → `LLMRouter.chat_completion` (jedino mesto gde se pravi `AsyncOpenAI`
  klijent). Nema drugog fallbacka ni direktnih provider poziva po domenama.
- Jobs već imaju jedan registry i jedan runner; `run_job` dispatch poziva
  domenske review funkcije. Context builderi (`collect_body_facts`,
  `collect_finance_facts`) i review parseri ostaju odvojeni po domenima —
  namerno, po pravilu koraka.
- `proposals.accept_proposal` već primenjuje akcije kroz iste domain servise
  koje koristi API (`workouts.create_template/update_template`,
  `finances.questions.answer`) — pravilo „ista metoda za korisnika i agenta"
  već važi za Body i Finances.
- Uklonjeni duplikati (sistemska mehanika, ne domenska logika):
  - `_create_report` je postojao identičan u `body/reviews.py` i
    `finances/reviews.py` (samo domen string različit). Sada je jedan
    `app/services/reports.py::create_report`; oba review fronta ga pozivaju
    sa svojim `domain`.
  - `find_body_agent` / `find_finance_agent` su bili identični (prvi aktivni
    worker sa providerom, po datumu kreiranja). Sada je jedan
    `agent_engine.find_domain_agent(session, domain)`; wrapperi u domenima
    ostaju kao tanke delegacije da pozivaoci ne moraju da se menjaju.
  - Body review je slikao `doc.content_md[-12000:]` umesto zajedničkog
    `documents.document_excerpt(..., 12000)` (kao finances); usklađeno.
  - Mapiranje domain grešaka na HTTP (404/422) je bilo u dve varijante
    (`body._raise_service_error`, `finances._http_errors`); sada delegiraju
    na jedan `app/api/errors.py::raise_service_error`.
- Namerno ostavljeno odvojeno (nije duplikat nego domenska logika):
  review flowovi i njihovi JSON izlazni modeli, `TASK_CONTRACTS` tekstovi po
  zadatku, facts/context builderi, metrike, parseri i akcije nad tabelama.
  Mali Pydantic validatori u `schemas.py` (isti 3 reda po modelu) ostaju —
  to je deklarativni lepak po modelu, ne poslovna logika.
- Novi testovi: `tests/test_reports_and_domain_agent.py` (izbor agenta
  domene + clamp/truncate u `create_report`). Backend suite: 121 passed.

Cilj: jedan zajednički mehanizam kad je reč o sistemu, odvojene domenske metode kad je reč o sadržaju.

Deliti obavezno:

- `LLMRouter` i provider fallback;
- generički job runner/registry, zakazivanje i `job_runs` dedupe;
- living documents i revision istorija;
- proposals, briefing i apply prolaz;
- Neuro memorija i chat konteksta;
- zajedničke validacije i schema obrasci gde su stvarno identični.

Ne deliti:

- parsere i context buildere za Body/Finances/Car/Life/Goals;
- računanje metrika domena;
- akcije nad tabelama domena;
- upite koji mešaju domene unutar sub-agent joba.

Svaki domen ima sopstveni `context builder`: prolazi kroz svoje tabele petljom, izdvaja agregate/recentne unose/anomalije i šalje agentu sažet, ograničen kontekst. Tekstualni living document je rezultat pregleda. Posebni predlozi idu kao proposals; obična mišljenja idu kao reports.

Korak obuhvata inventar postojećih metoda i uklanjanje samo pravih duplikata na sistemskom sloju. Slične domenske metode ostaju odvojene i namerno se ne spajaju.

Prihvatanje:

- Dva fajla ne rade istu sistemsku stvar nezavisno.
- API mutacija i proposal apply za istu akciju prolaze kroz istu domain metodu.
- Sub-agent job učitava samo svoj domen; Neuro je jedini koji čita sažetke svih domena.

## Korak 4 — `GET /v1/models` 404 zapisi

Status: **urađeno** (dijagnoza + log filter).

Dijagnoza (2026-12-18): pozive ne pravi LifeOS kod (nema stringa `v1/models` ni u
`frontend/src` ni u `backend/app`), nego OpenChamber/OpenCode desktop proces
(`OpenCode.exe`, User-Agent: `node`) sa iste mašine. Na svakih ~30 s proba
`GET /health`, pa `GET /v1/models` na `localhost:8000` — verovatno otkrivanje
lokalnih LLM servisa / praćenje dev portova. Zapisi se javljaju i kad frontend
nije otvoren i kad nijedan browser tab nije aktivan, što je potvrđeno
privremenim ASGI probe logovanjem (User-Agent i vlasnik TCP konekcije).

Regulacija: endpoint namerno i dalje vraća 404 (LifeOS nije LLM provider i
ne izlaže listu modela), ali `backend/app/main.py` ima
`_SuppressModelsProbe` filter na `uvicorn.access` logeru koji preskače samo
access-log liniju za `GET /v1/models`. Testovi:
`backend/tests/test_models_probe_filter.py`. Ručna provera: server na portu
8000 vraća `/health` 200 (loguje se) i `/v1/models` 404 (ne loguje se).

## Korak 5 — Car domena

Status: **urađeno** (spec: `docs/CAR_SPEC.md`).

- Odluke korisnika: NHTSA katalog + jednokratni VIN decoder (uzimaju se
  samo summary podaci: marka, model, godina, karoserija, motor, gorivo,
  mjenjač, pogon); jedno vozilo; siluete po tipu karoserije u zlatnoj
  akcent boji (`CarSilhouette`, 8 tipova); chart = kilometraža kroz vrijeme.
- Backend: `car_vehicles` + `car_entries` (migracija `0009_car`, primijenjena),
  CRUD API `/api/car`, catalog proxy (makes/models/VIN, bez ključa, 502 na
  kvar), jobovi `car_weekly`/`car_monthly`/`car_opinion` (nema dnevnog).
- Agent **Apex** kreiran u bazi (domain `car`, spec `agents_specs/car.md`):
  vrhunski auto stručnjak (F1/ref race inženjer pristup), ali bez
  izmišljanja mehaničkih činjenica o konkretnom autu van podataka.
- Frontend `/car`: card-button za dodavanje/izmjenu, summary panel (4/12)
  sa siluetom i podacima, mileage chart (6/12) sa formom za novi unos,
  "Your take" tekst input (2/12) koji sprema note u tabelu, entries tabela.

Domen ključ već postoji: `car`.

Plan istraživanja API-ja pre implementacije:

- NHTSA vPIC (besplatni javni API; marke, modeli, godine, tipovi vozila, VIN dekodiranje; dostupnost upotrebljivih slika proveriti);
- alternativni besplatni/provider API-ji tek ako nude proverljivu licencu, limite i slike/marke kroz jedan ugovor;
- mere: brzina odgovora, cache/zavisnost od spoljnog servisa, pravo na čuvanje slike, dostupnost bez ključa ili sa ličnim ključem.

Ako API nije pouzdan za pretraživanje vozila, fallback je unos branda/modela/godine rukom, sa slikom opciono posle. VIN se ne koristi kao izvor za agentovo “pogađanje” podataka; VIN može popuniti samo ako postoji deterministički decoder.

UI predlog iz zadatka:

- Prvi red: `CardButton` → popup/modal za dodavanje vozila.
- Zaslon za dodavanje: pretraga API-ja po marki/modelu ili ručni unos; opciono VIN i registarske tablice.
- Izabrano vozilo prikazano sa osnovnim podacima, slikom ili nacrtom ako API licenca to dozovoljava i poljima: početna kilometraža, godina kupovine, datum registracije, VIN, tablice, notes.
- Ispod: chart-komponenta bez kartice po principu iz Koraka 6; 6 kolona.
- Tekstualni input za mišljenje o autu šalje se kao domain note/document input, ne kao slobodna memorija.
- Tabela vozila i istorija unosa vezuju se za izabrano vozilo; ručni unos kilometraže je izvor za sada. GPS dolazi kasnije kao zaseban collector.

Jobovi:

- `car_weekly`: pregleda promene kilometraže, datum registracije i inpute; upisuje living document.
- `car_monthly`: potrošnja/servisni intervali kad podaci postoje.
- `car_opinion`: standardno mišljenje u ritmu ostalih domena (5–10 dana), samo kad ima smislenih novih podataka.
- Nema dnevnog joba.

Agent: car worker agent, profesionalni automobilski stručnjak/F1 nivo razumevanja vozila i vožnje, ali bez izmišljanja servisnih činjenica o konkretnom autu van podataka/API-ja.

Otvorena pitanja:

- Jedno vozilo po instanci ili više vozila od prvog dana?
- Da li slika mora biti iz API-ja, ili je crtež/siluetra po tipu vozila prihvatljiva?
- Koje kolone tabele želiš posle osnovnih: datum unosa, kilometraža, tip unosa, registracioni događaj, servis, trošak, notes?
- Slika iz screenshot-a iz Koraka 5 treba da se ponovo pročita kao specifikacija kolona kad plan bude odobren.

## Korak 6 — Schedule domena (revidirano od Lifestyle)

Status: **urađeno** (spec: `docs/SCHEDULE_SPEC.md`).

Odluke korisnika posle rasprave:

- Personality/fashion **izbačeni trajno** — ukusi i navike već stoje u
  bazi (Neuro memorija), kupovina odjeće je financijski unos. Ako agent
  ikad nešto iz razgovora treba upisati, upisaće događaj/bilješku, ne karticu.
- Naziv: domena **`schedule`** (labela Schedule), agent **Herald**.
  Šire od "Calendar" (obuhvata rokove i bilješke), uže od "Life".
- Korisnik bilješke ne dodaje ručno — agent ih dinamički dodaje/briše/
  zatvara iz razgovora i analiza, kroz jednu Python metodu
  (`apply_actions`). Kalendar radi isto.
- Dnevni job je gated u Pythonu: bez nadolazećih stvari nema LLM poziva.
  Herald javlja kroz Briefing (report → Neuro), a Neurove memory notes,
  goal rokovi, registracija i neplaćene stavke ulaze u njegove fakte
  deterministički — bez agent↔agent chata.

Lifestyle / kalendar domena (originalni tekst ispod):

Naziv i ključ moraju se odlučiti pre migracije. Predlog za razgovor: javni naziv `Lifestyle`, tehnički ključ `life`; alternativa je zadržati sve pod `goals`, ali korisnik traži zasebnu domenu.

Predloženi obim:

- Kalendar direktno na `PageContainer` wrap-u, bez kartice, po punoj širini ili 12 kolona; nije običan card widget.
- Dinamičke kartice za osobine/stil manje vidljivost od kalendara: fashion stil, omiljeni pravci i slične kategorije sistema koje agent može dodati, izmeniti ili obrisati kroz domain service (ne slobodnim upisom).
- Događaji i datumi: rođendani, važni datumi, ciljni datumi, podsetnici i lične beleške.
- Skrivena memorija: šire personality traits i zaključci iz razgovora ostaju u Neuro/life living documentu i memory notes; vidljive kartice su samo kratki, korisni sažeći. Ovo je važno da UI ne postane privatni dnevnik svake pretpostavke.
- Agent može iz razgovora izdvojiti mini-goal ili datum i predložiti/spremiti ga kroz servis; Python proverava datume i duplikate.

Otvorena pitanja:

- Naziv: `Lifestyle` (ključ `life`) ili drugi?
- Da li osobine/stil kartice uopšte treba da budu vidljive, ili samo kalendar + skriveni dokument?
- Tipovi događaja: rođendan (godišnji), jednokratni podsetnik, goal deadline, navika/streek?
- Da li se događaj briše automatski posle datuma ili ostaje istorija?

Zavisnost: Goals iz Koraka 13 mora se razgraničiti od Lifestyle mini-goals, da se ne naprave dva sistema za istu stvar.

## Korak 7 — Boja agenta

Status: **urađeno**.

- Migracija `0008_agent_color`: nullable `agents.color_key` + check constraint
  (`orange, teal, amber, violet, rose, blue`). Primenjena na shared bazi
  (head = `0008_agent_color`); na drugom laptopu posle pull-a uraditi
  `alembic upgrade head`.
- Paleta je jedan arrays na jednom mestu: `frontend/src/components/agent/
  agentAppearance.ts`, ključevi mapirani na theme `--chart-1..6` tokene
  (prate day/night palete). Zlatna namerno nije u paleti.
- Backend: `AgentColor` Literal u schemas (create/update/response), Neuro
  patch sa `color_key` → 409, worker može postaviti ili obrisati (null).
- Frontend: picker u AgentFormi (No color + 6 swatcheva, samo za worker
  agente — Neuro formu picker ne prikazuje), izbor se šalje u create/update
  bodyju. `Card` dobio `style` prop.
- Prikaz: `agentCardStyle` daje jači gradient od workout tona (44% → 20% →
  transparent preko `--surface-card`); bez boje kartica ostaje obična siva.
  Verifikovano u browseru na Kinetix agentu (teal), pa vraćeno na null —
  podaci u bazi nepromenjeni.

- Dodati opcioni `color_key` na agenta (nullable migracija), sa paletom definisanom na jednom mestu iz theme tokena.
- Neuro je zaštićen: njegova zlatna boja se ne može menjati niti dodeliti drugom agentu.
- Bez boje agent je svetlosiv.
- Settings forma za dodavanje/izmenu agenta nudi paletu; izabrana boja ide preko kartice agenta, avatar kontejnera i (kad stigne Korak 9) chat prisustva.
- `AgentAvatar` svg se ne restilizuje; menja se samo kontejner/pozadina oko njega, po postojećem pravilu.
- Workout color/icon obrazac je referenca za čuvanje `color_key`/`icon_key` snapshot-a.

Otvorena pitanja:

- Boja po agentu ili obavezno po domenu (svi agenti domene ista boja)?
- Koliko boja u paleti: ~6 theme-compatible ili kompletan set iz theme.css?

## Korak 8 — Body hrana: tiha analiza

Status: **preskočen** (2026-12-18, odluka korisnika). Kontradiktuje se sa
kasnijim koracima (Korak 11 — agent pita u chatu kad nešto nije jasno, npr.
da li da računa kalorije; i Korak 9 — vidljiva multi-agent komunikacija).
Ne radimo ga; food analiza ostaje kakva jeste dok se ti koraci ne slože.

- Automatska analiza hrane ostaje u pozadini: agent upiše strukturisane rezultate u bazu.
- Korisniku se ne prikazuje zaseban odgovor, komentar ni obaveštenje za običan unos hrane.
- Ručna akcija ako postoji u UI-ju mora se odvojiti od automatske analize; ako je cilj potpuno tiha analiza, uklanja se i taj prikaz.
- Neuro komentar posle food analize se uklanja za ovaj tok.

Prihvatanje: unos hrane završava analiziran u bazi bez vidljive poruke; postojeći Body testovi i pravila o stale-token zaštiti ostaju validni.

## Korak 9 — Chat: istorija, agenti i višefazni odgovor

Status: **urađeno** (rail i modify u Koraku 12; istorija, delegacija i
retention u nastavku ovog koraka, 2026-12-18).

Odluke korisnika: nova `chat_messages` tabela kao jedini izvor teksta +
tanki `agent_runs` za chat; sirovo 90 dana pa kompresija u
memoriju/domain dokument i brisanje (mjesečni job); jedna nit po agentu;
kontekst = zadnjih 20 poruka + sažeta memorija; Neuro automatski delegira
kad tema pripada domeni; sažetak ≤120 riječi, dijalog samo vizuelni.

- `chat_messages` (migracija `0013_chat_messages`): user/assistant tekst,
  agent slug, run_id, `subagent_summary` na finalnom odgovoru.
  `GET /api/chat/history?agent=` hrani overlay; sesija se spaja sa
  istorijom bez dupliranja. Lijevo (laptop) je indeks dana.
- Delegacija: deterministički routing (`chat_routing.py`, keyword
  score, bez LLM poziva za rutiranje) → domain agent `chat_subagent`
  (≤120 riječi, Python cap) → Neuro final. Segmenti
  (question/summary/answer) se vraćaju u odgovoru za prikaz; u bazu se
  spremaju samo poruka, konačni odgovor i sažetak.
- `agent_runs` za chat persista samo slim metapodatke
  (`persist_input`): poruka + verzije/dužine konteksta, bez kopija
  memorije i dokumenata po svakoj poruci.
- `chat_retention` mjesečno: Neuro kompresija se drenira (force),
  worker niti ≥5 starih poruka se sažmu u domain dokument
  (`chat_compress`), sirove poruke starije od 90 dana se brišu, stari
  chat runovi se tankaju na metapodatke.

Trenutno stanje:

- Frontend chat thread traje dok traje session.
- Backend nema zasebnu tabelu conversacija/poruka za UI istoriju.
- `agent_runs` već skladišti ulaz i izlaz svakog runa, pa chatovi nisu bez traga — ali nisu napravljeni kao pregledna istorija po agentu/conversation-u.
- Neuro već dobija memorijski dokument + memory notes + izvod svakog domain dokumenta i sam bira temu; nije potrebno da čita sve fajlove.
- Memorijska kompresija već postoji i zove se posle svakih 10 Neuro poruka, plus zaseban memory job u registry-ju.

Predloženi dizajn:

1. Uvesti conversation/message model vezan za agenta i `agent_run`, sa porukama user/assistant i metapodacima za prikaz.
2. Leva strana UI-ja: istorija razgovora (kao Gemini/Claude lista), grupisana po agentu ili zajednički feed — odlučiti.
3. Desna strana: agenti kao manje avatar kartice (`AgentAvatar` nepromenjen, boja iz Koraka 7, naziv ispod, opciono mala ikonica domene u sredini SVG-a).
4. Klik na agenta otvara njegov direktan chat; Neuro ostaje default glavni chat.
5. Istorija se šalje modelu ograničeno: poslednji prozor razgovora + compressed memory + relevantan domain document. Ne šalje se svih 90 dana svakog puta.
6. Zadržavanje sirove istorije 90 dana; mesečni job prvo kompresuje starije od compress watermark-a u memoriju odgovarajućeg agenta/domena, pa tek onda briše sirove poruke starije od 90 dana. Brisanje ide tek posle uspešne kompresije.
7. Procena prostora: običan tekst je malen. Grubo, stotine poruka dnevno i dalje znče tek MB-ove mesečno; glavni trošak nije disk nego privatnost, token kontekst i dupliciranje sa `agent_runs`. Zato poruke moraju imati retention i ne smeju se bez ograničenja ubacivati u prompt.

Višeagentni prikaz:

- Neuro dobija pitanje, memoriju i kratke izvode domain dokumenata (već postoji).
- Ako tema pripada domeni, Python/Neuro strukturisano bira najviše jednog do dva domain agenta; domain agent ne čita ceo sistem, dobija svoj domain context builder i vraća kratak sažetak (predlog limit: 80–150 reči).
- UI lažno-višeagentni prikaz gradi se iz strukturisanih segmenata odgovora: Neuro pitanje → domain agent summary → Neuro završno objašnjenje. Dijalozi između agenata se ne čuvaju kao poruke; čuva se samo konačni korisnički vidljiv odgovor i run log.
- Boja chat-a/thinking indikatora prati trenutnog govornika; avatar u uglu se pojačava u njegovoj boji dok “priča”.

Otvorena pitanja:

- Istorija zajedničke za sve agente ili odvojena po agentu?
- Da li direktan chat sa worker agentom ima istu kompresiju memorije kao Neuro ili samo svoj domain document?
- Da li se sirove poruke brišu posle 90 dana ili se arhiviraju sažeto bez brisanja?
- Limit sažetka sub-agenta i kad sme da učestvuje drugi agent.

## Korak 10 — Povezivanje domena sa financijama

Status: **urađeno** (migracija `0012_finance_domains`, primijenjena).

- `finance_domain_links` + `domain` kolone na `transactions` i
  `finance_monthly_items`. Uključivanje/isključivanje iz Finances
  kartice "Connected domains" (modal). Isključivanje samo skriva forme
  i chart grupe; redovi zadržavaju oznaku i ostaju u ciframa.
- Zajednička `DomainFinanceForm` na Body/Car/Goals/Schedule stranici
  (samo kad je domena povezana): type, kind
  (planned/subscription/recurring), title, amount, datum, notes.
  Upis preko `links.create_domain_entry` — monthly vrste koriste
  postojeći monthly sistem, planned je jedan red (expected dok je u
  budućnosti).
- Chartovi: domain redovi izuzeti iz kategorija/monthly grupa i
  grupisani po domeni (brojanje tačno jednom); planned redovi u Monthly
  modalu (grupa Planned) sa istim Mark paid/Skip dugmadima.
- Schedule događaj sa iznosom automatski postaje expected planned
  trošak u svom mjesecu (finance daily, jednom po pojavljivanju).
- Ostaje kasnije: tekstualna pravila tipa "1000 km prije servisa".

Osnova je već opisana u `docs/FINANCES_SPEC.md` (povezane domene), ali se mora uskladiti sa aktuelnom rework verzijom financija.

Dizajn:

- U Finances postoji podešavanje konekcije po domeni (`body`, `car`, `life`, `goals`): connected/disconnected. Postojeći podaci se ne brišu isključivanjem; samo se sakriva prikaz i zaustavlja novi linkovani unos dok je isključeno.
- U povezanoj domeni pojavljuje se reusable finance-link forma, ali poslovna pravila unosa ostaju u finances servisu:
  - `title`, `value`, `income|expense|savings`;
  - tip: `subscription`, `recurring`, jednokratno/`planned`;
  - opciono `domain`, opcioni datum, notes za agenta;
  - više inputa se može dodati u jednoj sesiji.
- Python servis upisuje transakciju/monthly stavku u istu `transactions` tabelu kao ručni unos; frontend domene samo prikupljaju input.
- Ako domain input sadrži datum registracije ili drugi termin, finances/life servis upisuje kalendarsku stavku istom metodom kao Korak 6, označenu kao finance/domain tag — bez tokena.
- Kad mesec dođe, jednokratna stavka se pojavljuje kao expected expense u Monthly toku; plaćeno može označiti korisnik ili daily finance job kad OCR/SMS/manual dokaz to potvrdi po pravilima.
- U Finances Expense prikazu domain trošak je jedna od expense grupa (`expenseGroups`), broji se tačno jednom, uz mini chart/slice iz domene kad je povezana.
- Cilj sa rokovima (Korak 13) može da napravi savings plan; finances job procenjuje mesečni iznos i prioritet, a goal agent ažurira karticu cilja kroz isti servis.

Otvorena pitanja:

- Koja podešavanja konekcije čuvaju se po domeni_globalno ili po povezanom unosu?
- Da li se `savings` unosi iz domena odmah vezuju za cilj ili samo nose domain tag?
- Ko sme da automatski označi expected stavku plaćenom: samo incoming dokaz (SMS) ili i agentovo pitanje/potvrda?

## Korak 11 — Textarea → sub-agent pita u glavnom chatu

Status: **urađeno**.

- Mehanizam (`services/clarifications.py`): jeftina Python kapija
  (markeri neizvjesnosti u tekstu, bez LLM poziva za obične unose), pa
  jedan strukturisani poziv owning agenta (`clarify_entry`). Nikad ne
  blokira snimanje unosa; kvar provjere = tišina.
- Okidači: food tekst (Kinetix), domain finance notes (Ledger), car note
  (Apex). Odgovor nosi `clarification` polje; frontend otvara glavni chat
  sa tim agentom aktivnim i bannerom pitanja.
- Odgovor u chatu (`clarify_answer`) se sprema kao pravilo u living
  document te domene (sekcija "Entry rule — datum"), pa ga budući
  pregledi i provjere unosa čitaju iz dokumenta. Korisnik pitanje može
  i preskočiti (Stop/Skip u banneru).

Pravilo:

- Svaki slobodan unos (`notes`, food, auto mišljenje, finance-link notes, goal notes) može da vrati strukturisan signal `needs_clarification` kad domain servis/agentska analiza ne zna da li da izvrši akciju.
- Frontend tada otvara glavni chat overlay (isti kao footer chat) i ubacuje kontekst: domen, agent, konkretna stavka i jedno pitanje. Agent ne može sam da otvori browser; otvara ga UI na osnovu tog signala.
- Pitanje je jedno, konkretno i vezano za akciju: “Da dodam ovo u kalendar?”, “Da računam kalorije za ovaj unos?”, “Da ovaj trošak vodi kao subscription ili recurring?”
- Odgovor se čuva kao pravilo na pravom mestu, ne kao duga memorija:
  - finansijska kategorija → `category_locked`/title pravilo;
  - datum/kalendar → calendar rule ili memory note sa rokom;
  - food analiza → domain document pravilo;
  - ostalo → kratka memory note ili domain document sekcija, po tipu pravila.
- Korisnik može zanemariti pitanje; ništa se ne primenjuje dok odgovor ne bude jasan.
- Zaštita od spam-a: pita se samo kad akcija nije jasna i kad bi pogrešan default napravio vidljivu grešku.

Otvorena pitanja:

- Koja polja u formama nose ovo pravilo u prvoj implementaciji (samo notes polja ili i title)?
- Da li pravilo važi samo za tu stavku ili trajno za isti obrazac (isti merchant/title/tip unosa)?

## Korak 12 — Proposals: reports vs actions, modify tok

Status: **urađeno** (modify tok + agents rail kao preduslov iz Koraka 9).

- `ProposalModal` ima dugme **Modify with agent** (uz Reject/Accept).
  Klik zatvara modal i otvara chat sa agentom koji je predlog napravio.
- Backend: `POST /api/chat` sa `proposal_id` radi jedan modify turn —
  agentov zadatak `proposal_modify` vraća `{reply, title, rationale,
  payload}`, payload se revalidira istim shemama kao pri acceptu
  (`workout_create`/`workout_update`/`question`; za `finance_question`
  kontekst payload se ne dira, menja se samo tekst). Revizija se upisuje
  **u isti pending proposal** (`services/proposals.revise_proposal`),
  base snapshot ostaje, pa stale provera pri acceptu i dalje važi.
  Decidiran proposal → 409; nepostojeći → 404; loš payload od agenta → 422/502.
- Chat sa izabranim agentom (preduslov iz Koraka 9): `ChatRequest.agent`
  (default `neuro`). Worker chat dobija samo izvod svog domain dokumenta —
  bez Neuro memorije i bez drugih domena. Neuro putanja nepromenjena.
- Frontend: overlay ima agents rail (Neuro prvi, pa worker agenti po
  imenu; avatar + tačka boje + ime; na laptopu kolona desno, na telefonu
  red). Aktivni agent se čuva u ui-store (session), poruke se filtriraju
  po agentu, composer piše tom agentu. Modify kontekst (proposal koji se
  menja) prikazuje banner u chatu; uspešan turn ga skida i invalidira
  briefing proposals listu.

Trenutno: `agent_reports` su tekstualni pregledi/mišljenja; `agent_proposals` su akcije sa `pending/accepted/rejected/applied`. Nema modify.

Predloženi tok:

- Report: običan tekst; korisnik ga potvrdi kao pročitanog ili ostavi u Briefingu.
- Proposal (action): Accept primenjuje akciju kroz domain servis; Reject zatvara bez promene.
- Modify: otvara chat sa agentom koji je predložio akciju, sa proposal kontekstom. Korisnik u chatu kaže izmene; agent odgovara novim predlogom (novi snapshot ili revizija istog proposal-a — odlučiti), pa tek onda korisnik radi Accept/Reject.
- Stale snapshot i dalje daje 409 po postojećem pravilu za body predloge; isto pravilo važi za ostale domene.
- Svaki domen koji ima predloge mora imati Python apply metodu: Body već ima, Finances ima sorting/question tok, Car/Life/Goals dobijaju svoje servise u svojim koracima.

Otvorena pitanja:

- Modify menja postojeći proposal (nova revizija) ili pravi novi i zatvara stari kao superseded?
- Da li chat za modify ide u istoriju tog agenta (Korak 9) sa vezom na proposal?

## Korak 13 — Goals domena

Status: **urađeno** (spec: `docs/GOALS_SPEC.md`).

- Tabela `goals` (migracija `0010_goals`, primijenjena): title, text,
  optional domain, target_date, optional target_amount, finance procjena
  (monthly_saving + note — piše samo Python), status
  active/extended/completed/failed. Extend = novi datum + status extended.
- Finance veza bez tokena: daily job osvježava mjesečne procjene
  (`refresh_goal_estimates`) i za trošak koji liči na ispunjenje cilja
  pravi `goal_spend` pitanje u Briefingu — tek korisnikov odgovor zatvara
  cilj. Finance review facts uključuju otvorene ciljeve sa procjenama.
- Agent **Summit** kreiran u bazi (spec `agents_specs/goals.md`); jobovi
  weekly/monthly/opinion. Chat sa Summitom radi `goal_extract`: poruka
  koja navodi novi cilj sprema se istim `create_goal` servisom.
- Frontend `/goals`: add card-button, goal kartice sa akcijama
  Complete/Extend/Failed/Reopen, edit/delete, modal za add/edit/extend.

Domen ključ `goals` već postoji; gradi se feature, agent i jobovi.

Kartica cilja:

- `title`, opis/notes, opcioni link na domenu, `end_date`, opcioni ciljni iznos;
- statusi: `active`, `completed`, `extended`, `failed` (završni statusi se mogu menjati akcijama korisnika ili agenata kad razgovor/job to opravda);
- isti servis upisuje cilj kad ga unosi korisnik i kad ga Neuro/goal agent predloži kroz razgovor — u drugom slučaju predlog ide kroz proposal tok, osim ako je korisnik u chatu izričito tražio upis.

Povezivanje sa financijama:

- Cilj sa iznosom i rokom: finances job računa potreban mesečni iznos iz `available`, priority i da li se može odložiti; predlog ide u Briefing ili direktno u savings plan po pravilima iz Koraka 10.
- Goal agent ne računa novac; prima procenu od finances servisa i upisuje je na karticu cilja.
- Ručni trošak koji izgleda kao ispunjenje cilja (kupovina laptopa): daily finances job ga predlaže kao moguće povezivanje; nepoznato ide kao pitanje u Briefingu, ne kao automatsko zatvaranje cilja.

Jobovi: standardni daily/weekly/monthly/opinion pregledi nad svojim tabelama; Neuro summary ih čita kao i ostale domene.

Otvorena pitanja:

- Da li je naziv domene `Goals` dovoljan ili želiš drugi javni naziv?
- Da li cilj bez iznosa i dalje može biti savings cilj (samo procena prioriteta)?
- Ko sme da označi cilj `failed` — samo korisnik, ili i agent predlogom?

---

## Predloženi redosled izvođenja

Brojke koraka ostaju korisnikove, ali zavisnosti sugerišu ovaj redosled:

1. Korak 4 (`/v1/models` 404) — brz dijagnostički korak, odvojen od refaktora.
2. Korak 1 + Korak 2 — UI/CSS audit kao jedan paket jer se preklapaju.
3. Korak 3 — backend audit prema istim principima.
4. Korak 7 (boja agenta) — mali, otključava prikaz u chatu.
5. Korak 12 (proposal modify) — potreban svim novim domenama.
6. Korak 8 (tiha food analiza) — mali samostalan korak.
7. Korak 5 (Car) — prva nova domena po postojećem obrascu.
8. Korak 13 (Goals) pre Koraka 6 (Lifestyle), jer Goals/Lifestyle razgraničenje odlučuje šta ide u kalendar, a šta na kartice ciljeva.
9. Korak 6 (Lifestyle/kalendar).
10. Korak 10 (finance povezivanje) — kad sve domene imaju svoje servise i input tačke.
11. Korak 9 (chat istorija + multi-agent prikaz) — zavisi od boja i proposal toka.
12. Korak 11 (textarea clarifying chat) — zavisi od chat overlay istorije i pravila čuvanja.

Za svaki implementacioni korak važi: backend testovi, frontend testovi ako UI diran, build, ručna provera toka i ažuriranje dokumentacije (`AGENTS.md`, domain spec, po potrebi `FINANCES_SPEC.md`/`BODY_SPEC.md`).

## Pitanja za korisnika pre implementacije

1. Korak 1/2: audit sme odmah i da refaktoriše, ili prvo samo izveštaj?
2. Korak 2: ostaje aktuelna podela CSS fajlova ili želiš formalni `global.css`?
3. Korak 4: pojavljuje li se `/v1/models` i kad browser nije otvoren na LifeOS-u?
4. Korak 5: jedno ili više vozila; obavezna prava slika ili prihvatljiva silueta; finalne kolone tabele.
5. Korak 6: naziv domene (`Lifestyle`/`life`), vidljivost personality kartica, tipovi događaja.
6. Korak 7: boja po agentu ili po domeni; veličina palete.
7. Korak 9: istorija po agentu ili zajednička; brisanje posle 90 dana ili arhiva; limit sub-agent sažetka.
8. Korak 10: pravila za automatsko označavanje plaćenog; savings vezivanje za cilj.
9. Korak 11: obim pravila (stavka ili obrazac) i gde se čuva svaka vrsta pravila.
10. Korak 12: modify kao revizija istog proposal-a ili novi proposal?
11. Korak 13: ko može da zatvori cilj kao failed/completed i da li iznos mora postojati za savings vezu?
