# ARCHITECTURE.md — Life OS (glavni agent: Neuro)

> **Uputstvo za AI Coding Harness (DeepSeek / Cline / Aider / Claude):**
> Ovo je glavni arhitekturni nacrt projekta. Gradi se strogo fazno (Faza 0 → Faza 8). Ne implementiraj buduće faze unaprijed.
> - Svaki AI poziv ide kroz standardizovani OpenAI-kompatibilni interfejs sa dinamičkim `base_url` i `api_key` iz baze. Nikad ne vezuj kod za jednog providera.
> - Striktno poštuj razdvajanje `debug` i `production` okruženja.
> - Kod, komentari, identifikatori i commit poruke su na engleskom.
> - Ako nešto u ovom dokumentu nije jasno ili je označeno `[TO CONFIRM]`, pitaj prije implementacije. Ne izmišljaj biblioteke ni API-je.
> - Frontend specifikacija početnog ekrana je u `docs/DASHBOARD_SPEC.md`.
> - Domeni, agenti iz Settings-a i ruta Body: `docs/BODY_SPEC.md`.

---

## 1. Vizija

**Life OS** je lični, samostalni "Life & Business OS" koji objedinjuje finansije, auto, zdravlje i trening, dnevnik, ideje i freelance poslove.

**Neuro** je glavni AI agent i jedini sa kojim korisnik direktno razgovara. Neuro je orkestrator: pokreće pod-agente, čita njihove izvještaje, sažima ih i predstavlja korisniku.

Sva poslovna logika, cron jobovi, baza i agenti žive na sopstvenom backendu. Lokalni coding harness služi samo za pisanje koda i povlačenje razrađenih `.md` specifikacija sa servera.

---

## 2. Struktura projekta (monorepo)

```text
life-os/
├── frontend/               # Vite + React + TypeScript SPA (PWA), deploy na Vercel
│   ├── src/                # Detaljno u docs/DASHBOARD_SPEC.md
│   └── public/             # PWA ikone, mockServiceWorker.js
├── backend/                # Python (FastAPI): REST API, AI orkestrator, webhookovi, cron jobovi
│   ├── app/
│   │   ├── api/            # REST endpointi i webhookovi (sms, health, bridge)
│   │   ├── core/           # Config (.env), auth, enkripcija API ključeva, DB konekcija
│   │   ├── models/         # SQLAlchemy modeli i Pydantic šeme
│   │   ├── services/       # LLMRouter, AgentEngine, Orchestrator (Neuro), Mailer, Searcher
│   │   ├── workers/        # APScheduler jobovi (JobHunter, IdeaArchitect, DailyBriefing)
│   │   └── seed.py         # Mock podaci za APP_ENV=debug
│   ├── migrations/         # Alembic migracije
│   └── requirements.txt
├── agents_specs/           # Karakter, pravila i uputstva agenata (.md)
│   ├── neuro.md            # Orkestrator (zamjenjuje morning_briefing.md)
│   ├── finance_mentor.md
│   ├── health_coach.md
│   ├── idea_architect.md
│   └── job_hunter.md
├── local_bridge/           # Skripte za laptop (sync razrađenih .md ideja)
│   └── sync_ideas.py
├── docs/
│   ├── ARCHITECTURE.md
│   └── DASHBOARD_SPEC.md
└── docker-compose.yml      # Lokalni razvoj i VPS produkcija (backend)
```

---

## 3. Okruženja: debug i production

Dva odvojena Supabase projekta: `life-os-dev` i `life-os-prod`.

**Backend `APP_ENV=debug`**
- Spaja se na `life-os-dev`.
- Komanda `python -m app.seed` puni bazu realističnim mock podacima (transakcije, ciljevi, kalorije, oglasi).
- Sigurnosna brava: alati sa spoljnim efektima (`send_email`, `post_social`, `create_ad`, `send_push_notification`) ne izvršavaju stvarne akcije, nego samo upisuju log sa prefiksom `[DEBUG DRY-RUN]`.

**Backend `APP_ENV=production`**
- Spaja se na `life-os-prod`.
- Prima stvarne webhookove sa Androida i izvršava prave cron jobove.

**Frontend**
- `VITE_API_URL`: adresa backenda.
- `VITE_USE_MOCKS=true`: frontend koristi MSW mock API i radi bez backenda (Faza 0).

Napomena: Supabase besplatni projekti se pauziraju nakon perioda neaktivnosti. Dev bazu treba povremeno "probuditi" `[TO CONFIRM: provjeriti trenutna pravila Supabase free tiera]`.

---

## 4. Tech stack

### Backend (Python 3.11+)
- **Web:** FastAPI + Uvicorn (async REST, automatska `/docs` dokumentacija).
- **Baza i ORM:** PostgreSQL (Supabase) + SQLAlchemy 2 (async) + asyncpg + Alembic.
- **AI:** `openai` Python SDK ili LiteLLM, kao jedinstveni klijent za DeepSeek, Gemini, OpenRouter i lokalne modele.
- **Cron:** APScheduler unutar FastAPI lifespana. **Mora raditi u tačno jednom procesu** (vidi sekciju 8).
- **Integracije:** `httpx`, `pydantic-settings`, `cryptography` (Fernet), `telethon`, `edge-tts`.
- **Auth:** vidi sekciju 6.

### Frontend (TypeScript)
- **Build:** Vite + React + TypeScript, kao SPA bez server renderinga.
  - Razlog: sve podatke daje FastAPI, SEO nije potreban. SSR bi pravio hydration probleme sa temom koja zavisi od lokalnog vremena.
- **UI:** Tailwind CSS v4 + shadcn/ui (Radix) + lucide-react.
- **Rute:** React Router.
- **Server state:** TanStack Query. **UI state:** Zustand.
- **Animacije:** Motion (bivši Framer Motion).
- **Grafikoni:** Recharts. **Tabele:** TanStack Table (headless) + shadcn Table.
- **Validacija:** Zod. **Mock API:** MSW.
- **PWA:** `vite-plugin-pwa`.
- Tačna lista paketa i komande za instalaciju: `docs/DASHBOARD_SPEC.md`.

---

## 5. Agenti: Neuro kao orkestrator

### 5.1 Model "hub and spoke"

```text
                 ┌──────────────┐
  korisnik  ⇄    │    NEURO     │  ← jedini agent u chatu i na dashboardu
                 │ (orkestrator)│
                 └──────┬───────┘
        delegate / čita izvještaje (agent_reports)
   ┌──────────┬─────────┼──────────┬─────────────┐
 finance   health    idea_       job_       (budući)
 _mentor   _coach    architect   hunter
```

- **Pod-agenti** rade samostalno (cron ili event) i rezultat upisuju u `agent_reports`. Ne razgovaraju direktno sa korisnikom.
- **Neuro** pri otvaranju dashboarda i u chatu čita **nepročitane sažetke** iz `agent_reports`, a ne sirove podatke. Na osnovu njih generiše brifing.
- **Delegiranje:** Neuro ima alat `delegate_to_agent(slug, task)` koji sinhrono ili asinhrono pokreće pod-agenta i vraća rezultat.
- **Postupno uvođenje:** u Fazama 1–3 Neuro može biti jedan agent sa alatima. Pod-agente izdvajaj kad njihov prompt ili alati postanu preveliki. Šema baze mora to podržavati od početka.

### 5.2 Dinamički AI router

Tabela `ai_providers`: `id, name, base_url, api_key_encrypted, default_model, is_active`.

- **Google Gemini (free tier):** multimodalna analiza slika hrane, brifing.
  - ⚠️ Na besplatnom tieru Google može koristiti poslane podatke za poboljšanje modela. Ne slati mu finansije, zdravlje ni dnevnik dok se ne potvrde uslovi `[TO CONFIRM]`.
- **DeepSeek:** parsiranje SMS-a, ocjenjivanje poslova, cold emailovi, razrada ideja, code review.
- **OpenRouter:** opcioni backup.

### 5.3 Agent-as-data

Tabela **`agents`**:
`slug, name, role ('orchestrator'|'worker'), md_spec_path, provider_id, model_override, allowed_tools (jsonb), cron_schedule, is_active`.

Tabela **`agent_runs`**:
`id, agent_id, triggered_by ('cron'|'user'|'neuro'|'webhook'), parent_run_id (nullable), status ('queued'|'running'|'done'|'failed'), input (jsonb), output (jsonb), tokens_in, tokens_out, cost_estimate, started_at, finished_at, error`.

Tabela **`agent_reports`**:
`id, agent_id, run_id, domain ('finance'|'health'|'car'|'projects'|'jobs'|...), title, summary, priority (1-3), payload (jsonb), read_by_neuro_at, created_at`.

Pravila:
1. Karakter i pravila agenta se učitavaju iz `agents_specs/*.md`.
2. Alati (function calling) su Python funkcije registrovane u backendu. Agent dobija samo alate iz `allowed_tools`.
   - Primjeri: `get_financial_summary`, `save_idea_markdown`, `fetch_new_jobs`, `draft_cold_email`, `send_push_notification`, `delegate_to_agent`, `get_agent_reports`.
3. Proaktivnost: scheduler budi pod-agente → oni pišu u `agent_reports` → Neuro šalje push samo za `priority = 1`, ostalo čeka brifing.
4. Jobovi (implementirano): jedan registar (`services/jobs.py`, ključ/domena/kadenca/raspored) i jedan `run_job` kroz koji idu scheduler, CLI (`python -m app.jobs_cli`) i `POST /api/jobs/run`; period ima `dedupe_key` u `job_runs`, pa isti period ne radi dvaput s dva procesa. Agenti ne upisuju ništa direktno: reviewi dopisuju živi markdown dokument po domeni (`domain_documents` + revizije), a prijedlozi idu kao `agent_proposals` (pending) i korisnik ih primjenjuje u Forge poglavlju kroz postojeće servisne metode domene. Neuro dnevni briefing (`GET /api/dashboard/briefing`) čita nepročitane izvještaje i pending prijedloge jednom dnevno; Neuro memorija je dokument domene `neuro`, kompresovana svakih 10 chat poruka.

### 5.4 Pravila za minimalnu potrošnju tokena
1. **Pre-filtriranje u Pythonu:** duplikati i SQL agregacije se rade prije LLM-a. LLM dobija samo nove, neriješene stavke.
2. **Strict JSON mode:** za ekstrakciju (SMS, oglasi, kalorije) obavezno `response_format={"type": "json_object"}` + Pydantic validacija odgovora.
3. **Prompt caching:** sistemski `.md` uvijek ide na početak system poruke, bez dinamičkih varijabli. Datum i vrijeme idu u user poruku, da provider može keširati prefiks.
4. **Neuro čita sažetke, ne sirove podatke.**
5. Svaki poziv se loguje u `agent_runs` (tokeni i procjena troška), radi kontrole potrošnje.

---

## 6. Sigurnost

- **Autentifikacija korisnika:** dashboard i svi `/api/*` endpointi (osim webhookova) zahtijevaju login.
  - Preporuka: Supabase Auth (email + password ili magic link), FastAPI verifikuje JWT.
  - Sistem je single-user: dozvoljen je samo jedan `user_id` iz `.env` (`OWNER_USER_ID`).
- **Webhookovi** (`/api/webhooks/*`): poseban `X-API-Key` po izvoru (SMS i Health odvojeno). Ključevi su rotirajući i čuvaju se hashirani.
- **Enkripcija:** API ključevi providera su Fernet-enkriptovani u bazi. `FERNET_KEY` je samo u `.env` / secrets, nikad u repou.
- **CORS:** dozvoljen samo Vercel domen frontenda i `localhost` u debug modu.
- **ntfy:** javne teme na ntfy.sh može čitati svako ko zna naziv teme. Koristiti access token (ntfy nalog) ili self-hosted ntfy. Ne slati iznose u tekstu notifikacije, nego samo "Novi finansijski izvještaj".
- **Rate limiting** na webhookove i chat endpoint.
- **Logovi:** ne logovati pune SMS tekstove ni API ključeve u produkciji.

---

## 7. Eksterni servisi

- **Web search (poslovi):** Tavily API ili Brave Search API.
- **Push notifikacije:** ntfy (vidi sekciju 6).
- **Android automatizacija:** MacroDroid hvata bankovne SMS-ove i Health Connect podatke i šalje ih na `/api/webhooks/*` sa `X-API-Key`.
- **Email:** namjenski Gmail (Gmail API) ili Resend za outreach. Prosljeđivanje bitnih poruka na primarni ProtonMail.
- **Code review:** GitHub REST API.
- **Ads (kasnije):** Meta Marketing API, isključivo kampanje u `PAUSED` statusu.

Limiti besplatnih tierova se mijenjaju. Provjeriti ih pri implementaciji svake integracije `[TO CONFIRM]`.

---

## 8. Deploy

- **Backend:** Docker image na zakupljenom VPS-u (npr. manji Hetzner cloud server) `[TO CONFIRM: provider i plan]`.
  - Reverse proxy sa automatskim HTTPS-om (Caddy).
  - **Dva kontejnera iz istog imagea:**
    1. `api`: Uvicorn sa N workera, `SCHEDULER_ENABLED=false`.
    2. `scheduler`: jedan proces, `SCHEDULER_ENABLED=true`. Tako se cron jobovi ne pokreću duplo.
- **Frontend:** Vercel (statički Vite build).
  - SPA rewrite: sve rute → `index.html`.
  - Env varijable `VITE_API_URL` i `VITE_USE_MOCKS=false`.
- **Baza:** Supabase prod.

---

## 9. Fazni plan (roadmap)

### Faza 0: Dashboard shell (mock podaci)
- Frontend po `docs/DASHBOARD_SPEC.md`: početni ekran, dnevna faza i gradijent, neuronska pozadina, Neuro header, sidebar, chat dock, reusable komponente.
- Svi podaci iz MSW mockova. Backend još ne postoji.

### Faza 1: Temelj, okruženja, auth i AI router
- Monorepo i `docker-compose`.
- FastAPI + Supabase (dev i prod) preko `.env`.
- Auth (sekcija 6).
- Tabele `ai_providers`, `agents`, `agent_runs`, `agent_reports` + enkripcija ključeva.
- Settings stranica: dodavanje API ključeva, dodjela providera agentima, dugme "Test Connection".
- Frontend prelazi sa MSW na pravi API, endpoint po endpoint.

### Faza 2: Finansije, ciljevi i seeder
- **Finansije (ručni unos urađen, automatski slijedi): `docs/FINANCES_SPEC.md`.** Jedna tabela transakcija iz koje se sve računa (income, expense, savings), mjesečne stavke s jednim redom po mjesecu, raspoloživi novac, dnevni job koji sortira unose i pita u Briefingu kad nije siguran, sedmične i mjesečne analize.
- Tabele `transactions` (prihod/rashod, kategorija, izvor) i `financial_goals` (naziv, ciljni iznos, trenutni iznos, rok) — ciljevi još nisu napravljeni.
- `seed.py` za finansijske mock podatke.
- Finance stranica: balans, unos transakcija, napredak ka ciljevima (npr. auto).

### Faza 3: SMS webhook i Finance Mentor
- `POST /api/webhooks/sms`.
- `finance_mentor` izvlači iznos, trgovca i kategoriju (JSON) i upisuje u bazu.
- Sedmični job: analiza potrošnje → `agent_reports` → Neuro brifing i ntfy.

### Faza 4: Lifestyle, trening, ishrana, dnevnik, auto
- **Prvi dio (urađen): `docs/BODY_SPEC.md`.** Radi se prije Faza 2 i 3 (odluka 2026-12-16). Za trening i hranu važe njegove tabele, a ne `meals` i `workouts` ispod.
  - Domeni u kodu (`body`, `goals`, `finances`, `car`; `GET /api/domains`), agenti za bilo koji domen iz Settings-a (instrukcije u bazi, slug pravi server), migracija `0002_body_and_agent_domains`.
  - Ruta `/body`: šabloni treninga i odrađeni treninzi kao dvije tabele (odrađeni čuva kopiju i preživi brisanje šablona), katalog vježbi iz `free-exercise-db` JSON-a u backendu (bez upisa u bazu, slike preko CDN-a), grafikon napretka koji brojeve računa iz tabela, historija treninga i hrane.
  - Hrana kao običan tekst; ako postoji aktivan body agent, analiza ide u pozadini (JSON preko `LLMRouter` `json_mode` + `TASK_CONTRACTS` u `AgentEngine`-u), rezultat u `food_entries` i `agent_reports`, Neuro ga prokomentariše u oblačiću (otvara imenom agenta i periodom). Bez agenta unos se samo sačuva.
  - **Drugi dio (urađen):** generički job runner (scheduler/CLI/API, dedupe po periodu), dnevni/sedmični/mjesečni body reviewi nad izračunatim činjenicama u živi dokument domene, trend-gated prijedlozi treninga (`agent_proposals`, primjena kroz postojeće servise uz 409 na zastario base), Forge poglavlje za prihvatanje/odbijanje, Neuro dnevni briefing i kompresovana chat memorija. Detalji: `docs/BODY_SPEC.md` sekcija 8A.
- Tabele `health_metrics`, `journal_entries`, `vehicle`, `vehicle_events` (servis, registracija, gorivo) — kasnije, nisu dio `BODY_SPEC.md`.
- `POST /api/webhooks/health` — kasnije.
- AI analiza obroka sa slike — kasnije (tekst je urađen gore).
- Dnevnik i pregled obaveza.

### Faza 5: Idea Vault i Local Bridge
- Brzi unos ideje (tekst ili glasovna bilješka) iz PWA.
- `idea_architect` razrađuje ideju u `.md` specifikaciju.
- `local_bridge/sync_ideas.py` povlači gotove `.md` fajlove na laptop.

### Faza 6: Job Hunter i cold outreach
- Tabela `job_leads` (url, naslov, opis, ai_score, status, draft_email).
- Job svaka 4 sata: pretraga → deduplikacija → AI ocjena → nacrt emaila → `agent_reports`.
- UI za pregled nacrta i slanje jednim klikom.

### Faza 7: Telegram monitor i GitHub daily review
- Telethon worker prati odabrane kanale i filtrira poslovne prilike.
- Večernji GitHub review commitova → `agent_reports`.

### Faza 8: Cloud deploy i Neuro voice brifing
- Produkcijski deploy (sekcija 8).
- Neuro spaja izvještaje svih pod-agenata u kratak brifing i generiše audio preko `edge-tts`.
- Glasovni unos (Groq Whisper) i glasovni odgovor (`edge-tts`): kompletna specifikacija u sekciji 11.

---

## 10. Otvorene odluke
- `[TO CONFIRM]` VPS provider i plan.
- `[TO CONFIRM]` Supabase Auth ili vlastiti JWT.
- `[TO CONFIRM]` Gemini uslovi korištenja podataka na free tieru, za finansije i dnevnik. Za trening i hranu odlučeno 2026-12-16: smiju ići svakom provideru.
- `[TO CONFIRM]` ntfy.sh sa tokenom ili self-hosted.
- `[TO CONFIRM]` Glas: otvorena pitanja su u sekciji 11.8.
- `[TO CONFIRM]` Valuta i format brojeva (KM, `1.234,56` ili `1,234.56`).

---

## 11. Glas: unos i odgovor (Faza 8)

> Zadnji korak plana. Ne implementirati prije Faze 8 (izuzetak: vidi 11.8, glasovne ideje iz Faze 5).
> Sva obrada ide kroz vlastiti backend, pa radi isto na desktopu i u Android PWA.
> Činjenice o Groq limitima, modelima i glasovima provjerene su 2026-12-24.
>
> **Urađeno (2026-12-24), i ovo važi gdje se razlikuje od teksta ispod:** glasovni chat sa Neurom, samo na engleskom.
> Browser snima 16 kHz WAV i sam prepoznaje kraj govora (`frontend/src/lib/voice-audio.ts`), a `POST /api/voice/transcribe`
> prima WAV kao tijelo zahtjeva i vraća `{ "text": "…" }`. Groq ključ je integracija (`groq`), ne red u `ai_providers`,
> pa kolona `kind` iz 11.5 nije potrebna. Odgovor čita uvijek Ryan.

### 11.1 Tok

Push-to-talk i reprodukcija na zahtjev, bez stalno otvorene WebSocket veze. U mirovanju se ne troši ni baterija ni kvota.

```text
[React / PWA]
  ├─► 1. Unos (mikrofon u ChatComposer-u)
  │      MediaRecorder (WebM/Opus) ──► POST /api/voice/transcribe
  │                                        └─► Groq (whisper-large-v3)
  │      ◄── tekst: ide u polje za unos ili direktno na POST /api/chat
  │
  └─► 2. Odgovor / brifing (Play u Neurovom oblačiću)
         tekst ──► POST /api/voice/speak
                       └─► izbor glasa (BS ili EN) ─► edge-tts
         ◄── audio/mpeg: reprodukuje se, a equalizer u Neuro avataru se animira
```

### 11.2 Govor u tekst (STT): Groq Whisper

- **Provider:** Groq, `base_url = https://api.groq.com/openai/v1`. Koristi postojeći `openai` SDK.
- **Model:** `whisper-large-v3`, zbog bosanskog i miješanja sa engleskim u istoj rečenici.
- **Ključ:** u tabeli `ai_providers`, Fernet-enkriptovan, kao i ostali (uz uslov iz 11.5).

**Limiti free tiera:**

| Limit | Vrijednost |
|---|---|
| Audio po satu | 1.800 s (30 min) |
| Audio dnevno | 7.200 s (2 h) |
| Zahtjevi | 10 u minuti, 100 dnevno |
| Minimalni obračun | 10 s po pozivu, i kad je snimak kraći |

**Obavezne zaštite:**
1. Snimak kraći od 1,5 s se odbacuje i ne šalje (slučajan klik).
2. Snimanje se samo zaustavlja na 120 s.
3. Snima se `audio/webm;codecs=opus`, mono, sa niskim bitrateom (`audioBitsPerSecond`). Gdje WebM nije podržan (Safari), koristi se `audio/mp4`. Groq sam svodi zvuk na 16 kHz.
4. Uz snimak se šalje `prompt` sa čestim pojmovima (`Neuro, LifeOS, FastAPI, Supabase, OpenCode, KM, push day`), najviše 224 tokena.

**Kada se poziva:** samo na izričitu akciju korisnika (mikrofon u chatu ili brzi unos ideje). Nema pasivnog slušanja ni wake worda. Tekst ide u `ChatComposer`, a direktno na `/api/chat` samo ako je uključen `autoSendVoice`.

### 11.3 Tekst u govor (TTS): `edge-tts`, "Jarvis" profil

Bez API ključa. `edge-tts` koristi online servis Microsoft Edgea; nije zvanični Azure API i može prestati raditi bez najave. Zato greška u glasu nikad ne smije sakriti tekst odgovora.

| Jezik | Glavni glas | Rezervni |
|---|---|---|
| Engleski | `en-GB-RyanNeural` | `en-GB-ThomasNeural` |
| Bosanski (i hr/sr) | `bs-BA-GoranNeural` | `bs-BA-VesnaNeural` |

Ton: `rate="+4%"`, `pitch="-2Hz"`.

**Priprema teksta na backendu:**
1. Ukloniti Markdown (`**`, `#`, blokove koda, linkove, oznake lista), da se ne čita naglas.
2. Izabrati glas: brifing je uvijek na engleskom (pravilo iz `neuro.md`). Za chat jednostavna provjera jezika (dijakritici `č ć đ š ž` i česti bosanski veznici, jer se često piše bez kvačica).

**Kada se poziva** (nikad automatski za svaku poruku):
1. Klik na Play u Neurovom oblačiću ili historiji chata.
2. Voice-to-voice: ako je poruka poslana glasom, frontend traži i glasovni odgovor. Zna to sam, pa ugovor `/api/chat` ostaje isti.
3. "Play Morning Briefing", kad se dashboard prvi put otvori između 06:00 i 11:00.

### 11.4 API ugovor (`backend/app/api/voice.py`)

Oba endpointa zahtijevaju login (sekcija 6).

**`POST /api/voice/transcribe`**: `multipart/form-data`, polje `file` (`audio/webm`, `audio/ogg`, `audio/mp4`, najviše 5 MB).
1. Uzima aktivni STT provider iz `ai_providers`.
2. Poziva `audio.transcriptions.create(...)` sa `response_format="verbose_json"`. Običan `json` vraća samo tekst, bez trajanja i jezika.
3. Upisuje poziv u `agent_runs` pod agentom `neuro` (`agent_id` je obavezan), a trajanje u `input`, radi praćenja dnevne kvote.

```json
{ "text": "Dodaj trošak od 45 maraka za gorivo na Ini.", "duration_sec": 4.2, "language": "bs" }
```

`language` svesti na dvoslovni kod, jer ga provider može vratiti kao naziv jezika.

**`POST /api/voice/speak`**: `application/json`.

```json
{ "text": "Good morning. You have two new freelance leads.", "voice_override": null }
```

1. Čisti Markdown i bira glas ako `voice_override` nije poslan. Dozvoljeni su samo glasovi iz tabele u 11.3.
2. Ograničava dužinu teksta.
3. Vraća `audio/mpeg` kroz `StreamingResponse`, iz `edge_tts.Communicate(text, voice, rate=..., pitch=...).stream()`.

### 11.5 Usklađivanje sa postojećim kodom

- **STT provider ne smije u red za chat.** `provider_fallback.py` pita sve aktivne providere redom, pa bi Whisper dobio chat poruku. Prije dodavanja Groqa u `ai_providers` dodati kolonu namjene (npr. `kind`: `chat` | `stt`, default `chat`), Alembic migraciju i filter u redoslijedu. Za glas je to jedina izmjena baze.
- **Dugme Test** šalje chat poruku, što za Whisper ne radi. STT provider treba svoj test (npr. lista modela, bez trošenja audio kvote).
- **Dropdown providera kod agenta** prikazuje samo `kind = chat`.
- Groq može imati i poseban red sa chat modelom, kao još jedan provider u redu za chat.

### 11.6 Frontend

- **`ChatComposer.tsx`:** prop `onVoice` i dugme mikrofona već postoje. Dodati stanja: `idle` (mikrofon), `recording` (pulsirajući `--gold` krug i tajmer `0:04`), `transcribing` (`CoreLoader` `inline`, ne spinner).
- **`AgentAvatar.tsx`:** izgled se ne mijenja. Stanje `speaking` i equalizer već postoje; postaviti ga dok se zvuk reprodukuje.
- **`ui-store.ts`:** `voiceAutoPlay: boolean` (default `false`), `autoSendVoice: boolean` (default `false`), `preferredEnglishVoice: 'en-GB-RyanNeural' | 'en-GB-ThomasNeural'`.
- `<audio>` ne može sam poslati POST: zvuk se uzima preko `fetch` i pušta iz Bloba. Browser može blokirati automatsko puštanje, pa uvijek ostaje i dugme Play.
- Mikrofon radi samo preko HTTPS-a (ili na `localhost`). Odbijena dozvola se objašnjava u chatu, bez pop-upa.

### 11.7 Paketi (tek pri implementaciji)

- **Backend:** `edge-tts` i `python-multipart` (FastAPI ga traži za upload fajla).
- **Frontend:** ništa novo (`MediaRecorder` i `HTMLAudioElement` su dio browsera).

### 11.8 Otvorena pitanja

- `[TO CONFIRM]` Faza 5 već predviđa glasovnu bilješku za ideje. Da li tada uraditi samo `/api/voice/transcribe`, a ostatak u Fazi 8?
- `[TO CONFIRM]` Privatnost: snimak ide Groqu, a tekst koji se čita Microsoftu. Da li brifing sa finansijama i zdravljem smije na te servise?
- `[TO CONFIRM]` Licenca `edge-tts` (LGPL-3.0) i uslovi servisa, ako sistem ikad prestane biti samo lični.

---

## 12. Cost/token optimizacija (odloženo, po zahtjevu)

Analiza troška tokena i LLM poziva je u [`docs/COST_OPTIMIZATION.md`](docs/COST_OPTIMIZATION.md). Trenutno stanje je strukturno štedljivo (Python gating, `no_data` izlazi prije LLM poziva, oivičeni excerpti dokumenata, kratki kontrakta-izlazi), ali cijena se ne mjeri (`cost_estimate` se ne upisuje) i nema `max_tokens` limita.

**Pravilo:** backlog iz tog dokumenta implementirati tek kad korisnik eksplicitno zatraži — tada redom: (1) mjerenje cijene po provideru/modelu i agentu, (2) `max_tokens` po zadatku, (3) tiering modela po zadatku, (4) deterministička pravila prije LLM-a, (5) cjenovno svjestan fallback redoslijed.

---

## 13. Ujednačenost agenata po domenima (zapisano, čeka raspravu)

Načelo da svaka domena mora imati isti skup agentskih sposobnosti (živi kontekst u chatu, prijedlozi, extract akcije, kadence, linkovi, clarify hookovi), implementiran zasebno u svom `services/<domain>/` folderu, zapisano je u [`docs/AGENT_UNIFORMITY.md`](docs/AGENT_UNIFORMITY.md) — zajedno s provjerenim inventarom trenutnog stanja po domenima i gap listom G1–G8 (asimetričan live kontekst, prijedlozi samo u body/finances, kašnjena propagacija tabela→MD, linkovi samo u finance_daily jobu).

**Pravilo:** dok se opseg ujednačavanja ne raspravi i ne odluči, ovo je backlog — ne implementirati unaprijed. Nova sposobnost se ne dodaje jednoj domeni prije nego što je u ugovoru iz `AGENT_UNIFORMITY.md`.

**Update 2026-12-21 (step 1):** domain playbooks (`agents_specs/playbooks/<domain>.md`, English) are now loaded by `AgentEngine` between the personality spec and the task contract on every run, encoding the two decision levels (L1 apply now / L2 confirm first), date rules, domain boundaries and examples. Agents may propose playbook amendments (`playbook_amendment` proposals via `clarify_answer`); they apply only after acceptance in Briefing, appending to the gitignored `<domain>.amendments.md`. Remaining uniformity gaps G1–G8 in `AGENT_UNIFORMITY.md` are still backlog.
