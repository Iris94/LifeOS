# ARCHITECTURE.md — Life OS (glavni agent: Neuro)

> **Uputstvo za AI Coding Harness (DeepSeek / Cline / Aider / Claude):**
> Ovo je glavni arhitekturni nacrt projekta. Gradi se strogo fazno (Faza 0 → Faza 8). Ne implementiraj buduće faze unaprijed.
> - Svaki AI poziv ide kroz standardizovani OpenAI-kompatibilni interfejs sa dinamičkim `base_url` i `api_key` iz baze. Nikad ne vezuj kod za jednog providera.
> - Striktno poštuj razdvajanje `debug` i `production` okruženja.
> - Kod, komentari, identifikatori i commit poruke su na engleskom.
> - Ako nešto u ovom dokumentu nije jasno ili je označeno `[TO CONFIRM]`, pitaj prije implementacije. Ne izmišljaj biblioteke ni API-je.
> - Frontend specifikacija početnog ekrana je u `docs/DASHBOARD_SPEC.md`.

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
- Tabele `transactions` (prihod/rashod, kategorija, izvor) i `financial_goals` (naziv, ciljni iznos, trenutni iznos, rok).
- `seed.py` za finansijske mock podatke.
- Finance stranica: balans, unos transakcija, napredak ka ciljevima (npr. auto).

### Faza 3: SMS webhook i Finance Mentor
- `POST /api/webhooks/sms`.
- `finance_mentor` izvlači iznos, trgovca i kategoriju (JSON) i upisuje u bazu.
- Sedmični job: analiza potrošnje → `agent_reports` → Neuro brifing i ntfy.

### Faza 4: Lifestyle, trening, ishrana, dnevnik, auto
- Tabele `meals`, `workouts`, `health_metrics`, `journal_entries`, `vehicle`, `vehicle_events` (servis, registracija, gorivo).
- `POST /api/webhooks/health`.
- AI analiza obroka (tekst ili slika → kalorije i makrosi).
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

---

## 10. Otvorene odluke
- `[TO CONFIRM]` VPS provider i plan.
- `[TO CONFIRM]` Supabase Auth ili vlastiti JWT.
- `[TO CONFIRM]` Gemini uslovi korištenja podataka na free tieru.
- `[TO CONFIRM]` ntfy.sh sa tokenom ili self-hosted.
- `[TO CONFIRM]` Valuta i format brojeva (KM, `1.234,56` ili `1,234.56`).
