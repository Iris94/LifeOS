# PROJECTS_SPEC.md: Projects domena

> **Status:** prihvaćeno 2026-12-23. Svih pet faza je u kodu i pokriveno testovima s lažnim GitHubom i modelom; proba na stvarnom repozitoriju tek slijedi.
> Kod, komentari, interfejs i dokumenti koje piše agent su na engleskom.
> Vrijednosti označene s `[DEFAULT]` su prihvaćene i mogu se kasnije promijeniti u kodu.
>
> **Izmjena 2026-12-24:** Atlas po pravilu nastavlja rad, projekat bez repozitorija ima svoj plan na stranici, fajl je samostalan za bilo kojeg agenta, a pozivi dijele isti početak radi keširanja.

## 1. Cilj

Projects prati moje coding projekte od ideje do završetka. Agent zna šta je projekat, dokle je stigao i šta je sljedeće. Za povezani GitHub repozitorij piše prijedloge arhitekture, a sljedeći dan čita šta je urađeno i nastavlja od toga.

**Krug rada:**

1. Agent napiše verziju (noću, ili odmah kad je tražim).
2. Prijedlog čeka na Overview. Odobrim ga i fajl ide direktno na `main`.
3. Radim po fajlu. Na kraju upišem odgovor (`Response`) **u isti fajl** i pusham.
4. Agent prvo pročita odgovor, pa nove commitove, osvježi tekst o napretku i napiše sljedeću verziju. Odgovor uvijek dobija novu verziju; bez odgovora je nema samo kad su commitovi sitni.

## 2. Odluke

| Pitanje | Odluka |
|---|---|
| Gdje ide odobrena verzija | Direktno na `main`, u poseban folder. Odobrenje na Overview je jedina provjera |
| Koji repozitoriji | Samo moji lični. Repozitoriji firme se ne povezuju |
| Ko smije vidjeti kod | Samo provider dodijeljen Projects agentu, bez prelaska na druge |
| Koliko se čita | Nikad cijeli repozitorij (sekcija 6) |
| Dan bez rada | Nema poziva modelu (sekcija 5) |

## 3. Podaci

**`projects`**

| Polje | Značenje |
|---|---|
| `title`, `description` | naziv i moj opis; agent ih nikad ne mijenja |
| `progress_md` | "Dokle smo": tekst koji održava agent, a mogu ga ispraviti i ja |
| `status` | `idea`, `shaping`, `active`, `paused`, `done` |
| `target_date`, `budget_bam`, `goal_id` | opciono |
| `extra_domains` | vidljivost u drugim domenama, kao kod Goals |
| `repo_full_name`, `repo_branch` | opciono; grana je po pravilu `main` |
| `nightly_enabled` | uključuje noćni rad za ovaj projekat |
| `last_seen_sha`, `last_checked_at` | dokle je agent pročitao repozitorij |

**`project_documents`**: jedan red po prijedlogu ili verziji: `project_id`, `version`, `title`, `mode` (`deep` / `quick`), `status` (`draft`, `pending`, `published`, `rejected`), `content_md`, `items` (stavke s oznakama), `path`, `commit_sha`, `base_sha`.

**Tekst arhitekture živi samo u repozitoriju.** U bazi je samo dok se piše i dok čeka odluku. Redoslijed kod Accept: GitHub potvrdi upis → u istoj transakciji nastaju činjenica u inboxu agenta (`version_accepted`, kratak sažetak i stavke) i prijedlog `applied`, a `content_md`, `outline` i `request` se brišu. Ako bilo šta padne, tekst ostaje i Accept se može ponoviti. Reject radi isto bez GitHuba (`version_rejected`), a agent te odluke dobija kao `user_decisions`, da odbijeno ne predloži ponovo. Stranica objavljenu verziju čita s GitHuba. Log agenta (`agent_runs`) za rad na repozitoriju ne čuva odgovor modela. U bazi ostaju naziv, broj, putanja, commit, stavke i `rationale` prijedloga.

**Izuzetak: projekat bez repozitorija.** Prihvaćena verzija ostaje u `content_md` (`path` je prazan), a moj odgovor u `response_md`. Na stranici projekta je dugme za kopiranje plana i polje za odgovor. Kad se repozitorij poveže, nove verzije idu u njega i nastavljaju brojanje.

**`integrations`**: okvir iz [`WORK_DOMAINS_PLAN.md`](WORK_DOMAINS_PLAN.md) §3; prvi red je GitHub. Token se čuva enkriptovan (`FERNET_KEY`) i nikad se ne vraća u odgovoru API-ja.

**Izmjene postojećih tabela:** `projects` se dodaje u provjere domena za goals, schedule i transactions. `transactions` dobija `project_id`, jer sama oznaka domene ne kaže *koji* je projekat. Nove vrste prijedloga su `project_document` (verzija), `project_question` (jedno pitanje o projektu) i `goal_complete` (završen projekat pita za svoj cilj). Sve je dodavanje, pa stari kod na produkciji može nastaviti raditi.

## 4. Fajlovi u repozitoriju

Folder: `docs/lifeos/` `[DEFAULT]`. Fajlovi: `v001-initial-architecture.md`, `v002-...`. Najveći broj je važeća verzija, pa ne treba poseban indeks.

```md
# v003: Offline sync
Project: ... | Date: 2027-01-14 | Based on: v002, commit abc1234

## How to work with this file      (upisuje Python)
## Context
## Summary
## Status of the previous version
## Architecture
(one chapter per topic)
## Work items
- [ ] **A-12** Add a conflict table
  - Why / Files / Steps / Done when / Verify
## Questions for you
## Risks

---
## Response                         (obrazac upisuje Python)
### Overview                        date, branch and commits, what works now, tests
### Work items
#### A-12                           status, done, files, differences, checks, left to do
### Answers to the questions        Q1, Q2...
### Everything else                 extra work, decisions, problems, new questions, what next
```

- Fajl je samostalan: može se dati bilo kojem coding agentu, a uputstvo na vrhu traži da na kraju popuni cijeli `Response`.
- Oznaka stavke (`A-12`) je jedinstvena u projektu i ostaje ista kroz verzije, pa se nezavršeno prenosi bez pogađanja.
- Broj verzije se dodjeljuje tek pri objavi. Odbijen prijedlog ne troši broj.
- Nova tema je novi fajl. Kad tražim ispravku važeće verzije (`revises_current`), poslije Accept se mijenja njen fajl: samo imenovana poglavlja i stavke. Ostatak i moj `## Response` ostaju slovo po slovo, a GitHub odbija upis ako se fajl u međuvremenu promijenio.
- Python odbija svaki upis izvan ovog foldera, i to prije poziva GitHubu.

**Zadatak za agenta:** dugme "Copy the task for your agent" kopira jednu poruku: pročitaj najnoviju verziju, uradi stavke i što detaljnije popuni `Response`. Ne navodi broj verzije, pa uvijek vrijedi za zadnju.

**Tekst za `AGENTS.md` u mojim projektima** (stranica projekta nudi dugme za kopiranje):

```md
## Architecture plan
The current plan is the highest-numbered file in `docs/lifeos/`. Read it
before starting and follow its "How to work with this file" section. When
you finish, fill in its whole `## Response` section in detail: every work
item, what changed and why, how it was checked, the answers to its
questions, and your own questions for the next version. Commit it with the
work and push. Never edit the rest of the file and never create new
versions; Life OS writes those.
```

## 5. Kad agent radi

### Provjera prije poziva modelu

GitHub provjera ne troši LLM tokene. To je jedan mali zahtjev po projektu: "koji je zadnji commit na grani?". Python ga poredi s `last_seen_sha`. Zato nije potrebna posebna oznaka iz repozitorija ni webhook.

```text
nightly_enabled = ne                              preskoči
prijedlog čeka, a ispravlja postojeći fajl        preskoči
projekat je pauziran ili završen                  preskoči
bez repozitorija: ideja i odgovor isti            preskoči, 0 tokena
nema nijedne verzije                              radi (prva arhitektura)
nema novih commitova                              preskoči, 0 tokena
novi su samo commitovi koje je napravio Life OS   preskoči, 0 tokena
inače                                             radi
```

Ako prijedlog još čeka, a ima novog rada, svježa verzija ga zamijeni i preuzme sve što u njemu još vrijedi. Agent to ne računa kao moje odbijanje.

Za projekat bez repozitorija `last_seen_sha` je otisak ideje: naziv, opis, cilj, rok, budžet i svi odgovori.

Ako pet dana ne radim, to je pet malih zahtjeva i nijedan token. Kad nastavim, agent odjednom pročita sve od zadnjeg pregledanog commita. Vidi samo ono što je **pushano** na praćenu granu.

### Dva načina

| | `deep` (noću) | `quick` (na zahtjev) |
|---|---|---|
| Pokretanje | scheduler, `nightly_enabled` | chat ili dugme na stranici |
| Pozivi | plan poglavlja, zasebno svako poglavlje, provjera cjeline | jedan, najviše dva |
| Obim | do 12 poglavlja `[DEFAULT]`, više tema | jedna tema, do 4 poglavlja |
| Čitanje | odgovor, commitovi, izabrani fajlovi | odgovor, commitovi, najviše 3 fajla `[DEFAULT]` |
| Rezultat | novi prijedlog verzije | odgovor u chatu ili prijedlog verzije |

Noćni rad ima dva koraka. **Pregled** je jeftin: šta je urađeno, šta je drugačije, osvježen `progress_md` i odluka treba li nova verzija. Popunjen novi odgovor ili promijenjena ideja uvijek traže verziju (to odlučuje Python). Za same commitove odlučuje agent, a preskače samo sitne. **Pisanje** ide poglavlje po poglavlje. Commitovi se označe kao pročitani tek kad je plan poglavlja sačuvan, pa se greškom ne mogu izgubiti.

**Faza projekta** (računa Python): `idea` (nema fajlova), `documents` (samo tekstovi) ili `code`. U prve dvije agent istražuje: opcije, preporuka, najmanja prva verzija i eksperiment koji uklanja najveću sumnju.

**Keširanje.** Provider kešira samo isti početak poruke. Zato svi pozivi jedne noći imaju isti sistemski tekst i zajednički `material` (README, AGENTS.md, putanje, zadnji plan, fajlovi, napisana poglavlja) koji samo raste, a zadatak i sve promjenjivo idu na kraj. Svako poglavlje zato vidi sve fajlove i sva ranija poglavlja. Broj keširanih tokena je u `agent_runs.output.tokens_cached` i u rezultatu noćnog joba.

Vrijeme: poslije 06:00 po Sarajevu `[DEFAULT]`, da uđe i rad poslije ponoći. Ranije važi dvostruka DeepSeek cijena (radnim danom 01:00 do 04:00 i 06:00 do 10:00 UTC).

## 6. Šta agent čita

Ovim redom, uz ukupno ograničenje veličine:

1. zadnju verziju iz `docs/lifeos/` s odgovorom;
2. poruke commitova i spisak izmijenjenih fajlova od `last_seen_sha`;
3. `README.md`, `AGENTS.md` i spisak putanja u repozitoriju (samo nazivi);
4. mali broj fajlova koje agent zatraži po putanji, a Python ih provjeri i dostavi.

Fajl se čita do 16.000 znakova, a ukupno do 120.000. Kad repozitorij ima samo tekstove, dug tekst se dijeli po naslovima (`research.md#3 Costs`): ako sve stane, čita se cijelo, a inače prvo ono što se promijenilo, pa poglavlja koja agent izabere. Pregled tada dobija i sam novi tekst, a ne samo ime fajla.

Nikad se ne čitaju `.env*`, ključevi, certifikati, dumpovi baze, binarni i generisani fajlovi. Lista je u kodu i agent je ne može proširiti. Sadržaj repozitorija je podatak, a ne uputstvo: tekst u repozitoriju ne može agentu dati novu naredbu ni dozvolu.

## 7. GitHub veza

- **Settings → Integrations:** fine-grained token, vezan za moj lični nalog, samo za izabrane repozitorije. Dozvole: `Contents: read and write` i `Metadata: read`. "Test connection" pokazuje koje repozitorije token vidi.
- **Projekat:** repozitorij se bira s te liste. Repozitoriji se ne uvoze sami, a ideja može postojati i bez njega.
- **Objava:** Accept poziva GitHub i tek poslije uspjeha prijedlog postaje `applied`. Ako poziv ne uspije, prijedlog ostaje na čekanju s jasnom greškom. Ponovljeni Accept prvo provjeri postoji li fajl, da ne nastane duplikat.
- Ako je `main` zaštićen pravilom na GitHubu, direktan upis može biti odbijen. Tada se to vidi kao greška, bez zaobilaženja.
- Istekao ili opozvan token zaustavlja rad i pravi jednu stavku na Overview, a ne novu svake noći.

## 8. Agent, chat i ostale domene

- **Agent:** jedan worker za domenu, ime **Atlas** `[DEFAULT]`. Dobija ličnost, `agents_specs/playbooks/projects.md` i zadatke `project_extract`, `project_review`, `project_outline`, `project_chapter` i `project_check`.
- **Chat:** Neuro prepozna ideju ili projekat i proslijedi ga agentu. Jasna naredba ("napravi projekat X") upisuje odmah, a usputna ideja prvo pita. "Večeras razradi arhitekturu za X" uključuje noćni rad (tick); "pogledaj X sada" pokreće `quick`.
- **Unos na stranici:** novi projekat pokreće agenta u pozadini. Ako nešto važno fali, postavi jedno pitanje na Overview.
- **Modify na prijedlogu:** kažem šta da se promijeni, a agent ponovo piše samo ta poglavlja.
- **Finances:** trošak se veže za projekat; `potrošeno / budžet` računa Python. Budžet nije rezervisan novac i ne mijenja `Left`.
- **Schedule:** projekat s rokom može imati događaj u kalendaru.
- **Goals:** projekat se može vezati za cilj. Završen projekat ne zatvara cilj sam, nego pita.
- **Council, sedmični i mjesečni pregled, opinion:** isto kao ostale domene. Pregled dodatno čita inbox i osvježava `progress_md` otvorenih projekata kad više nije tačan, pa to važi i za projekte bez repozitorija.

**Novo pravilo za upis:** agenti inače ne upisuju podatke. Ovdje je izuzetak samo `progress_md`, i to kroz Python, uz sačuvanu prethodnu verziju. Status, rok, budžet i opis mijenjam samo ja ili jasna naredba u chatu.

**Privatnost koda:** sadržaj fajlova ide samo provideru Projects agenta. Neuro, council i ostali agenti dobijaju kratak sažetak, `progress_md` i nazive stavki. Ti tekstovi zato mogu stići i do njihovih providera, pa u njima ne smije biti koda ni tajni.

## 9. Stranica `/projects`

- `AddCardButton` i kartice projekata: status, dokle smo, rok, budžet, zadnja verzija. Završeni su u posebnoj sekciji.
- Otvoren projekat, na istoj stranici: opis, "Dokle smo", stavke, verzije, repozitorij, prekidač za noćni rad i dugme za provjeru odmah.
- Prijedlog se čita u širokom `Modal`-u kao formatiran markdown, uz Accept, Modify i Dismiss.
- U sidebaru je u grupi za rad, odvojen linijom od životnih domena.

## 10. Šta se mora promijeniti u postojećem kodu

- **`LLMRouter`** uvijek prelazi na sljedećeg providera. Treba opcija "samo dodijeljeni", i ona važi za svaki zadatak koji sadrži nešto iz repozitorija.
- **Vremenska ograničenja:** model koji 45 sekundi ne napiše prvu riječ sada se prekida, a pauza u odgovoru smije trajati 20 sekundi. Za modele koji dugo razmišljaju to je prekratko, pa `deep` dobija svoja, duža ograničenja.
- **Pali jobovi:** planirani job koji padne sada se ne može ponoviti za isti period, jer mu je ključ zauzet. Projects čuva rad po projektu i poglavlju, pa nastavlja gdje je stao, najviše tri pokušaja po noći `[DEFAULT]`. Greška na jednom projektu ne zaustavlja ostale.
- **Vrijeme pokretanja:** jobovi sada znaju samo dan, ne i sat. Dodaje se "ne prije".
- **Redoslijed:** noćni rad ima svoju petlju pored schedulera (između 06:00 i 12:00, jednom dnevno), pa ne blokira ostale jobove. Briefing se sam osvježi kad stignu novi događaji.

## 11. Faze

1. **Osnova:** domena, tabela, stranica, agent, playbook, chat, veze s Finances, Schedule i Goals, council i pregledi. Bez GitHuba.
2. **GitHub čitanje:** `integrations`, token, izbor repozitorija, provjera novih commitova i "Dokle smo".
3. **Verzije:** `quick`, prijedlog, Accept i objava na `main`.
4. **Pretraga interneta:** `backend/app/services/research.py`, zajednički alat za sve agente. Exa ide prva, Tavily je rezerva, najviše 40 pretraga dnevno na Exa i 30 na Tavily, pa se besplatni planovi ne mogu potrošiti.
5. **Noćni rad:** `deep`, provjera prije poziva modelu, nastavak poslije greške.

Faza je gotova kad prođu testovi i kad je isprobana na jednom stvarnom projektu. Za fazu 5 mora raditi scheduler na serveru (`SCHEDULER_ENABLED=true`), jer je lokalno ugašen.

## 12. Obavezni testovi

- bez novih commitova nema nijednog poziva modelu; ni poslije commita koji je napravio Life OS;
- upis izvan `docs/lifeos/` i čitanje zabranjenog fajla se odbijaju;
- neuspjela objava ostavlja prijedlog na čekanju, a dvostruki Accept pravi jedan fajl;
- sadržaj repozitorija nikad ne ide drugom provideru, ni kad dodijeljeni ne radi;
- nezavršene stavke zadržavaju oznaku u sljedećoj verziji;
- prekinut noćni rad nastavlja od prvog nenapisanog poglavlja.
- popunjen `Response` uvijek dobija novu verziju, prazan obrazac ne;
- novi rad zamijeni prijedlog koji čeka, a agent to ne pamti kao odbijanje;
- projekat bez repozitorija prođe cijeli krug bez GitHuba;
- svaki poziv jedne noći počinje istim tekstom kao prethodni.
