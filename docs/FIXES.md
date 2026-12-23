# FIXES.md — Ispravke iz ručnog testiranja (2026-12-18)

> Zapisano iz korisnikovog testiranja uživo + potvrda iz koda.
> Prioriteti se dogovaraju prije izrade. Referentne slike su iz razgovora
> od 18.12.2026 (mobilni snimci ekrana), ovdje opisane svojim riječima.

## F1. Modali — jedna veličinska familija

**Simptomi**

- Nijedan modal nije isti: nekad preširok, nekad premali.
- Edit agenta (velika textarea sa instrukcijama) naraste ogroman; Save
  dugme završi ispod ekrana i mora se scrollati do njega.
- Textarea sama treba da bude scrollable mnogo ranije (ograničena visina),
  a ne da vuče modal sa sobom.
- Save/Cancel dugmad u modalima su 100% širine; u velikim modalima to
  izgleda loše. Željene: normalna dugmad, Save/Cancel desno (flex-end),
  manje bitne akcije lijevo kao outline/ghost.
- Klik van modala ne zatvara (npr. Edit agent). Može ostati (imamo X i
  Cancel), samo je zabilježeno.

**Dogovoreni model (za izradu)**

- Dvije veličine, ništa između:
  - **Minor** (default): za jednostavne forme (jedna forma, par polja).
    Uže i niže; sadržaj scrolla unutar modala, dugmad uvijek vidljiva.
  - **Major** (`size="wide"` već postoji): za sadržaj koji je istovremeno
    jako širok i visok — treninzi, agenti, Monthly lista, detalji predloga.
- Modal je uvijek visok koliko sadržaj, do plafona (~85% ekrana), pa se
  **sadržaj scrolla**, a header/footer (dugmad) ostaju vidljivi.
- Textarea u formama ima ograničenu visinu i sopstveni scroll.
- Footer dugmad: Save ide desno normalnom širinom; Cancel/Skip uz nju;
  destruktivne/sporedne akcije lijevo, outline/ghost stil.
- Backdrop klik: odlučiti eksplicitno (zatvara kad nije dirty je
  trenutna logika u `Modal`-u; zabilježeno da ne zatvara u Edit agentu,
  pa provjeriti dirty/busy stanja pri izradi).

**Prihvatanje:** isti modal komponenta za sve; Edit agent stane na ekran
bez scrollanja stranice do Save; nijedna forma ne vuče modal preko plafona.

## F2. Lista agenata (Settings) — Neuro uvijek prvi, zlatna boja

**Simptomi:** agenti idu abecedno (Apex, Herald, Kinetix, Ledger, Neuro,
Summit). Neuro se gubi u listi.

**Fix**

- Neuro je uvijek prvi u listi (sort u UI ili API sort), ostali iza njega.
- Neurova kartica uvijek nosi primary (zlatnu) boju koja prati temu
  automatski (`var(--gold)` gradient, day/night), bez obzira što mu je
  `color_key` null. Gold se i dalje ne može dodijeliti drugima.
- Isto pravilo vrijedi i za rail u chatu (tamo je Neuro već prvi).

## F3. Avatar bubble (Neuro u ćošku) — životni ciklus

**Simptomi**

- Poslije analize hrane bubble ostane da visi dok ga ručno ne zatvorim.
- Kad stigne nova poruka dok je stara tu: ponašanje nije definisano.
- Dva zahtjeva u letu: prvi se mora poništiti ili pričekati (resolve
  posljednjeg), trećeg nema — sad se oba mogu pojaviti.
- Avatar poruke/sažeci **ne smiju** ulaziti u glavni chat iz footera.
  Sad se pojavljuju tamo iako je chat bio ugašen.

**Uzroci potvrđeni u kodu**

- `AgentInfoLink` ima auto-close poslije 12 s, ali ga blokiraju
  `expanded`/`hovered`/`focused`/`pinned`. Poruka sa "Show less"
  (expanded) nikad se sama ne zatvara; `expanded` stanje se ne resetuje
  ni kad stigne nova poruka.
- `AppShell` svaku event poruku (hrana, briefing) eksplicitno upisuje u
  `chatMessages` — zato avatar sadržaj curi u glavni chat. To treba
  ukloniti: event poruke idu samo u avatar bubble (i u DB istoriju kao
  assistant poruke neuro niti, što već rade kad stignu kroz chat tok).
- Nema generation tokena za bubble: stari async resolve može pregaziti
  noviji.

**Fix**

- Nova poruka u bubbleu zamjenjuje staru (reset expanded/typed stanja).
- Auto-close kreće čim typing završi; expanded stanje ga odlaže samo dok
  je miš/fokus gore, ne zauvijek.
- Samo najnoviji zahtjev smije da resolvea u bubble (generation broj u
  storeu ili watcheru); stariji resolve se ignoriše.
- Event poruke se ne appendaju u chat thread.

## F4. Duplirane poruke u chatu (merge sesije i istorije)

**Simptomi (snimci 5–6):** moja poruka se renderuje dvaput; finalni
Neuro odgovor se vidi dvaput (jednom iz baze sa "Domain summary"
blokom, jednom kao sesijski segment bez njega), a segment "Let me check
with Summit" ispadne **poslije** finalnog odgovora, iako je po toku bio
prvi.

**Uzrok**

- Sesijski segmenti dobijaju `at =` vrijeme prijema odgovora, a DB
  poruka vrijeme upisa na serveru (par sekundi ranije) — pa merge po
  vremenu poreda DB final prije sesijskih segmenata.
- Dedupe je po (uloga, agent, tekst, ±10 min) i puca u praksi za
  final/segment parove.

**Fix**

- Kad DB istorija za turn već postoji (assistant_message_id), sesijski
  segmenti tog turna se ne dodaju u merge — prikazuje se DB tok
  (final + summary blok), a segmenti služe samo dok istorija ne stigne.
- Ili: segmentima dodijeliti server timestamp (uzmi `created_at` DB
  poruke kao bazu pa +0/+1/+2 ms po redoslijedu segmenta) da sort bude
  tačan.
- Provjeriti i dvostruko slanje korisničke poruke (optimistička +
  DB) istim mehanizmom; cilj: jedna poruka = jedan bubble.

## F5. Delegacija mora da radi akcije, ne samo da sumira

**Simptomi**

- Kažem Neurou "mami rođendan 20. februara, odvoji 100 KM kao goal
  poklon": Summit u delegaciji odgovori da "nikad ne upisuje podatke"
  i traži da mu cilj ponovim tačno. Cilj nije napravljen; na
  kalendaru kod Heralda takođe ništa ne postoji.
- Da bih vidio Summitov/Kinetixov odgovor, moram otvoriti chat sa njim
  — njihov odgovor nije trajno u glavnom toku sa Neurom.

**Uzroci potvrđeni u kodu**

- Delegacija zove generički `chat_subagent` (samo sažetak). Iste metode
  postoje i koriste se u direktnom chatu (`goal_extract` → `create_goal`,
  `schedule_extract` → `apply_actions`), ali delegacija ih zaobilazi.
- Summitov spec dodatno kaže "nikad nemoj mijenjati podatke", pa sažetak
  odbija čak i da predloži upis.
- Sažetak delegacije se čuva samo kao polje na Neurovoj poruci; u
  workerovoj niti nema njegovog zapisa, pa poslije reload-a tamo nema
  ničega.

**Fix**

- Delegacija po domenu koristi akcioni zadatak kad poruka navodi novu
  stvar: goals → `goal_extract` (kreira cilj), schedule →
  `schedule_extract` (kreira događaj/bilješku). Ostale domene ostaju
  na `chat_subagent` sažetku.
- Sažetak delegacije se upisuje i kao assistant poruka u niti tog
  agenta (isti run), da se vidi i tamo.
- Specovi agenata se usklađuju: "ne mijenjaj podatke" ostaje za review
  tokove; chat ekstrakcija je izričito dozvoljen put kroz Python servis.

### Da li Summit treba da bude vezan za financije da bi cilj od 100 KM radio?

**Provjereno: nije.** Veza Neuro↔finansije ne postoji i ne treba:
cilj pravi Summit (`create_goal`), a odvajanje novca radi finance
daily job koji već osvježava procjene ciljeva. Ono što danas **nedostaje**
nije konekcija, nego posljednji korak: ništa automatski ne pravi
savings/planned zapis od cilja.

**Elegantno rješenje (za izradu):** kad cilj ima `target_amount_bam`,
finance daily u Pythonu jednom mjesečno upiše planned savings red
(`domain = goals`, notes sa oznakom cilja) u iznosu mjesečne procjene —
deterministički, bez tokena, idempotentno po mjesecu. Tada kartica
cilja pokazuje i "odvojeno ovog mjeseca: X / cilj Y", a Neuro/Summit
samo čitaju stanje. Alternativa "poveži i Neura" se odbacuje: Neuro je
orkestrator koji čita sažetke; on ne unosi novac.

## F6. Tokeni po jednom delegiranom turnu (odgovor na pitanje)

Za poruku o maminom rođendanu potrošeno je **dva LLM poziva**:

1. Summit (`chat_subagent`): ulaz = poruka + izvod goals dokumenta +
   poslednjih 20 poruka njegove niti (prazne). ~1–2k tokena ulaz,
   ~100–150 izlaz. Ništa nije upisao (vidi F5).
2. Neuro final: ulaz = memorija (do 12.000 znakova), memory notes,
   **izvodi svih domain dokumenata** (do 6.000 znakova svaki), zadnjih
   20 poruka niti, plus Summitov sažetak. Red veličine 4–10k tokena
   ulaz zavisno od veličine dokumenata, ~200–300 izlaz.

Rutiranje je Python i troši 0 tokena. Glavni rasipnik je korak 2:
delegirani odgovor ne treba svih pet dokumenata.

**Fix**

- Delegirani finalni poziv dobija samo: memoriju (skraćenu), sažetak i
  izvod **samo rutirane domene**. Ostali dokumenti se izostavljaju —
  sažetak je već destilovao svoju domenu.
- Zadnjih 20 poruka za delegirani turn može pasti na 10.
- Metode (`create_goal`, `apply_actions`) agent **poziva kroz postojeće
  ekstrakcione zadatke**, ne izmišlja ih i ne traži ih po fajlovima —
  to je već postojeći obrazac (F5); samo ga delegacija mora koristiti.

## F7. Chat layout — tri kolone na desktopu

**Cilj (iz snimka 6):** lijevo istorija, sredina chat, desno svi agenti.
Na vrhu desne kolone uvijek Neuro avatar (vidljiv i kad je chat
otvoren), ispod njega sub-agenti.

**Sad:** lijevo je samo indeks dana (w-40), sredina tok, desno uski rail
(w-24). Nije daleko, ali kolone nisu jednake kako je zamišljeno.

**Fix**

- Desktop: tri kolone — istorija (datumi + prve linije poruka po danu,
  klik skroluje), chat (flex, najširi), agenti (Neuro na vrhu, ostali
  ispod, sa bojom i imenom).
- Na telefonu kolone se slažu: agenti kao horizontalni red na vrhu,
  istorija skrivena iza datuma u toku (ili izostavljena).
- Direktni chat sa sub-agentima: **ostaviti** (potreban je za predict:
  Summit goal capture, Herald upisi, proposal modify), ali glavni tok
  je Neuro; delegacija radi iste akcije pa direktni chat nije obavezan
  put. Odluku potvrditi pri izradi.

## F8. Vidljive operacije umjesto "thinking" 20 sekundi

**Želja:** umjesto generičkog thinking balona dok čekam, vidim šta se
dešava: "kontaktiram Summita → kreiram datum → gotovo", sa bojom
agenta koji trenutno radi.

**Istina o izvedbi:** danas backend delegaciju radi server-side i
odgovor vraća odjednom; frontend ne može znati faze. Lažni tajmer
koraci se ne rade.

**Fix (pravi):** streaming faza za `/api/chat` — SSE/NDJSON tok:
`routed {domain, agent}` → `subagent_summary {agent, text}` →
`final {reply, segments}`. Frontend ih slaže u tok kako stižu; thinking
balon pokazuje trenutnog agenta u njegovoj boji. DB upis ostaje isti
kao danas (final + sažetak). Veći zahvat; raditi zasebno od F4/F5.

## F9. Auto — VIN-first tok

**Odluka korisnika:** za auto je dovoljno unijeti samo broj šasije
(VIN); agent/internet pretraga po tome popuni sve ostalo. To je
najskuplja akcija (pretraga), ali se radi jednom pri unosu.

**Fix**

- Forma za vozilo: VIN polje prvo i glavno; decode (NHTSA) + pretraga
  (kad bude Brave u sistemu, Faza integracija) popunjavaju
  marku/model/godinu/motor/gorivo/karoseriju.
- Ručna polja ostaju kao ispravka, ne kao obavezan unos.
- Slika ostaje silueta po tipu karoserije (nema je u besplatnom izvoru).

## F10. Finance unosi iz domena kao kartice

**Princip (slika 8 + tekst):** kad se iz domene doda finance unos, on
treba da zauzme svoje mjesto kao **card-button** u nizu: prvo je uvijek
"+" (add new), pa kartice postojećih unosa te domene. Sa kartice se
može otvoriti izmjena i obrisati — izmjena/brisanje kartice mijenja/
briše isti red u financijama (jedna tabela, bez kopija).

**Sad:** domene imaju samo formu za unos; pregled unosa te domene ne
postoji na njenoj strani.

**Fix**

- `GET /api/finances/domain-entries?domain=body` (redovi sa tom oznakom,
  po mjesecu kao tabela).
- Na svakoj povezanoj domeni: `button-card-grid` — Add finance entry
  kartica prva, pa kartice unosa (title, iznos, datum, vrsta).
  Edit otvara postojeći TransactionModal; Delete je ConfirmButton i
  briše transakciju.
- Forma iz F10 zamjenjuje današnju inline formu (novi unos ide kroz
  istu karticu/modal obrazac kao ostalo), ili ostaje ispod kartica —
  odlučiti pri izradi, ali kartice su obavezna pregledna površina.
- Sporedno iz snimka: tabs (Expense/Income/Savings + One-time/
  Subscription/Recurring) u jednom redu se gužvaju; složiti u dva reda
  ili lijevu grupu tip, desnu grupu vrsta. Datum je nativni input
  (format ovisi o browseru — ne može se suštinski promijeniti bez
  custom pickera; prihvatiti).

## F11. Dopuna playbooka se na produkciji vjerovatno ne može prihvatiti

> Zapisano 2026-12-23. **Status: popravljeno 2026-12-23** — dopune žive u
> bazi (migracija `0035_playbook_amendments`, backfill iz već prihvaćenih
> prijedloga), `AgentEngine` ih učitava odmah poslije osnovnog playbooka.

**Simptom (očekivan):** Accept na prijedlogu `playbook_amendment` na
Overview završi greškom, a prijedlog ostaje na čekanju. Lokalno radi.

**Uzrok**

- `append_playbook_amendment` (`backend/app/services/agent_engine.py`) piše u
  `agents_specs/playbooks/<domena>.amendments.md`.
- `docker-compose.prod.yml` i `docker-compose.yml` montiraju `agents_specs`
  samo za čitanje (`:ro`), pa upis pada. `accept_proposal` tu hvata samo
  `ValueError`, ne i `OSError`.
- I kad upis uspije, fajl je u `.gitignore`: dopuna prihvaćena na jednom
  laptopu ne postoji na drugom ni na serveru.

**Prijedlog**

- Prihvaćene dopune držati u bazi, a `AgentEngine` ih učitava odmah poslije
  osnovnog playbooka, kao i sada. Osnovni playbook ostaje fajl u repozitoriju.
- Vjerovatno traži migraciju (zajednička baza, pa uz odobrenje). Postojeće
  lokalne `*.amendments.md`, ako ih ima, prenijeti pri prelasku.
- Ne rješavati uklanjanjem `:ro`: dopune bi i dalje bile različite po mašini.

**Prihvatanje:** dopuna prihvaćena na produkciji važi u sljedećem pozivu
agenta na serveru i na oba laptopa; ponovljeni Accept je ne duplira.

## Redoslijed predloženih popravki

0. F11 (dopune playbooka), prije prvog Accept takvog prijedloga na produkciji.

1. F4 (duplikati) + F3 (bubble lifecycle i curenje u chat) — vidljive
   greške tokom svakog korištenja.
2. F5 (delegacija radi akcije) + F6 (tokeni) — funkcionalni dug.
3. F1 (modali) + F2 (Neuro prvi/zlatni) — izgled.
4. F10 (finance kartice) + F9 (VIN-first auto).
5. F7 (chat layout) + F8 (streaming faze) — najveći zahvati, na kraju.
