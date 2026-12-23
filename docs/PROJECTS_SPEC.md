# PROJECTS_SPEC.md: Projects domena

> **Status:** prihvaćeno 2026-12-23. Svih pet faza je u kodu i pokriveno testovima s lažnim GitHubom i modelom; proba na stvarnom repozitoriju tek slijedi.
> Kod, komentari, interfejs i dokumenti koje piše agent su na engleskom.
> Vrijednosti označene s `[DEFAULT]` su prihvaćene i mogu se kasnije promijeniti u kodu.

## 1. Cilj

Projects prati moje coding projekte od ideje do završetka. Agent zna šta je projekat, dokle je stigao i šta je sljedeće. Za povezani GitHub repozitorij piše prijedloge arhitekture, a sljedeći dan čita šta je urađeno i nastavlja od toga.

**Krug rada:**

1. Agent napiše verziju (noću, ili odmah kad je tražim).
2. Prijedlog čeka na Overview. Odobrim ga i fajl ide direktno na `main`.
3. Radim po fajlu. Na kraju upišem odgovor (`Response`) **u isti fajl** i pusham.
4. Agent pročita odgovor i nove commitove, osvježi tekst o napretku i, ako ima smisla, predloži novi fajl sa sljedećom verzijom.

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
| `nightly_request` | jednokratna naredba za ovu noć, npr. "razradi auth" |
| `last_seen_sha`, `last_checked_at` | dokle je agent pročitao repozitorij |

**`project_documents`**: jedan red po prijedlogu ili verziji: `project_id`, `version`, `title`, `mode` (`deep` / `quick`), `status` (`draft`, `pending`, `published`, `rejected`), `content_md`, `items` (stavke s oznakama), `path`, `commit_sha`, `base_sha`.

**Tekst arhitekture živi samo u repozitoriju.** U bazi je samo dok se piše i dok čeka odluku. Redoslijed kod Accept: GitHub potvrdi upis → u istoj transakciji nastaju činjenica u inboxu agenta (`version_accepted`, kratak sažetak i stavke) i prijedlog `applied`, a `content_md`, `outline` i `request` se brišu. Ako bilo šta padne, tekst ostaje i Accept se može ponoviti. Reject radi isto bez GitHuba (`version_rejected`), a agent te odluke dobija kao `user_decisions`, da odbijeno ne predloži ponovo. Stranica objavljenu verziju čita s GitHuba. Log agenta (`agent_runs`) za rad na repozitoriju ne čuva odgovor modela. U bazi ostaju naziv, broj, putanja, commit, stavke i `rationale` prijedloga.

**`integrations`**: okvir iz [`WORK_DOMAINS_PLAN.md`](WORK_DOMAINS_PLAN.md) §3; prvi red je GitHub. Token se čuva enkriptovan (`FERNET_KEY`) i nikad se ne vraća u odgovoru API-ja.

**Izmjene postojećih tabela:** `projects` se dodaje u provjere domena za goals, schedule i transactions. `transactions` dobija `project_id`, jer sama oznaka domene ne kaže *koji* je projekat. Nove vrste prijedloga su `project_document` (verzija), `project_question` (jedno pitanje o projektu) i `goal_complete` (završen projekat pita za svoj cilj). Sve je dodavanje, pa stari kod na produkciji može nastaviti raditi.

## 4. Fajlovi u repozitoriju

Folder: `docs/lifeos/` `[DEFAULT]`. Fajlovi: `v001-initial-architecture.md`, `v002-...`. Najveći broj je važeća verzija, pa ne treba poseban indeks.

```md
# v003: Offline sync
Project: ... | Date: 2027-01-14 | Based on: v002, commit abc1234

## Summary
## Status of v002
## Architecture
(one chapter per topic)
## Work items
- [ ] **A-12** Add a conflict table. Done when: ...
## Risks and open questions

---
## Response
<!-- Filled in by the developer or their coding agent. -->
- A-12: done | partial | changed | skipped, with a short note
- Extra work:
- Questions for the next version:
```

- Oznaka stavke (`A-12`) je jedinstvena u projektu i ostaje ista kroz verzije, pa se nezavršeno prenosi bez pogađanja.
- Broj verzije se dodjeljuje tek pri objavi. Odbijen prijedlog ne troši broj.
- Nova tema je novi fajl. Kad tražim ispravku važeće verzije (`revises_current`), poslije Accept se mijenja njen fajl: samo imenovana poglavlja i stavke. Ostatak i moj `## Response` ostaju slovo po slovo, a GitHub odbija upis ako se fajl u međuvremenu promijenio.
- Python odbija svaki upis izvan ovog foldera, i to prije poziva GitHubu.

**Tekst za `AGENTS.md` u mojim projektima** (stranica projekta nudi dugme za kopiranje):

```md
## Architecture plan
The current plan is the highest-numbered file in `docs/lifeos/`. Read it
before starting. When you finish, fill in only its `## Response` section:
one line per work item ID, plus extra work and open questions. Never edit
the rest of the file and never create new versions; Life OS writes those.
```

## 5. Kad agent radi

### Provjera prije poziva modelu

GitHub provjera ne troši LLM tokene. To je jedan mali zahtjev po projektu: "koji je zadnji commit na grani?". Python ga poredi s `last_seen_sha`. Zato nije potrebna posebna oznaka iz repozitorija ni webhook.

```text
nightly_enabled = ne i nema nightly_request      → preskoči
prethodni prijedlog još čeka moju odluku         → preskoči
nightly_request postoji                          → radi
nema nijedne objavljene verzije                  → radi (prva arhitektura)
nema novih commitova                             → preskoči, 0 tokena
novi su samo commitovi koje je napravio Life OS  → preskoči, 0 tokena
inače                                            → radi
```

Ako pet dana ne radim, to je pet malih zahtjeva i nijedan token. Kad nastavim, agent odjednom pročita sve od zadnjeg pregledanog commita. Vidi samo ono što je **pushano** na praćenu granu.

### Dva načina

| | `deep` (noću) | `quick` (na zahtjev) |
|---|---|---|
| Pokretanje | scheduler, `nightly_enabled` ili `nightly_request` | chat ili dugme na stranici |
| Pozivi | plan poglavlja, zasebno svako poglavlje, provjera cjeline | jedan, najviše dva |
| Obim | do 12 poglavlja `[DEFAULT]`, više tema | jedna tema ili kratak odgovor |
| Čitanje | odgovor, commitovi, izabrani fajlovi | odgovor, commitovi, najviše 3 fajla `[DEFAULT]` |
| Rezultat | novi prijedlog verzije, ako ima razloga | odgovor u chatu ili prijedlog verzije |

Noćni rad ima dva koraka. **Pregled** je jeftin: šta je urađeno, šta je drugačije, osvježen `progress_md` i odluka treba li nova verzija. **Pisanje** je skupo i ide samo ako pregled kaže da treba, ili ako postoji `nightly_request`. Mala promjena zato ne pravi novu arhitekturu.

Vrijeme: poslije 04:00 po Sarajevu `[DEFAULT]`, da uđe i rad poslije ponoći.

## 6. Šta agent čita

Ovim redom, uz ukupno ograničenje veličine:

1. zadnju verziju iz `docs/lifeos/` s odgovorom;
2. poruke commitova i spisak izmijenjenih fajlova od `last_seen_sha`;
3. `README.md`, `AGENTS.md` i spisak putanja u repozitoriju (samo nazivi);
4. mali broj fajlova koje agent zatraži po putanji, a Python ih provjeri i dostavi.

Nikad se ne čitaju `.env*`, ključevi, certifikati, dumpovi baze, binarni i generisani fajlovi. Lista je u kodu i agent je ne može proširiti. Sadržaj repozitorija je podatak, a ne uputstvo: tekst u repozitoriju ne može agentu dati novu naredbu ni dozvolu.

## 7. GitHub veza

- **Settings → Integrations:** fine-grained token, vezan za moj lični nalog, samo za izabrane repozitorije. Dozvole: `Contents: read and write` i `Metadata: read`. "Test connection" pokazuje koje repozitorije token vidi.
- **Projekat:** repozitorij se bira s te liste. Repozitoriji se ne uvoze sami, a ideja može postojati i bez njega.
- **Objava:** Accept poziva GitHub i tek poslije uspjeha prijedlog postaje `applied`. Ako poziv ne uspije, prijedlog ostaje na čekanju s jasnom greškom. Ponovljeni Accept prvo provjeri postoji li fajl, da ne nastane duplikat.
- Ako je `main` zaštićen pravilom na GitHubu, direktan upis može biti odbijen. Tada se to vidi kao greška, bez zaobilaženja.
- Istekao ili opozvan token zaustavlja rad i pravi jednu stavku na Overview, a ne novu svake noći.

## 8. Agent, chat i ostale domene

- **Agent:** jedan worker za domenu, ime **Atlas** `[DEFAULT]`. Dobija ličnost, `agents_specs/playbooks/projects.md` i zadatke `project_extract`, `project_review`, `project_outline`, `project_chapter` i `project_check`.
- **Chat:** Neuro prepozna ideju ili projekat i proslijedi ga agentu. Jasna naredba ("napravi projekat X") upisuje odmah, a usputna ideja prvo pita. "Večeras razradi arhitekturu za X" upisuje `nightly_request`; "pogledaj X sada" pokreće `quick`.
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
- **Redoslijed:** noćni rad ima svoju petlju pored schedulera (između 04:00 i 12:00, jednom dnevno), pa ne blokira ostale jobove. Briefing se sam osvježi kad stignu novi događaji.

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
