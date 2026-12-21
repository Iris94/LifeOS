# AGENT_UNIFORMITY.md — ujednačen capability ugovor po domenima

> Zapisano 2026-12-20 na osnovu piramidalnog audita svih metoda agenata
> (22 task kontrakta, 18 job definicija). **Status: odluka i backlog, ne
> implementacija.** Kod se mijenja tek kad korisnik eksplicitno kaže da
> krenemo — prvo se raspravlja opseg (vidi otvorena pitanja na dnu).

## Načelo

Svaka domena mora imati **isti skup agentskih sposobnosti**, implementiran
zasebno u svom folderu (`backend/app/services/<domain>/`, bez dijeljene
logike među domenima). Razlike među domenima smiju postojati samo u
*činjenicama* koje assembler skuplja (tabele, izvori), nikad u tome šta
agent smije ili umije.

Domensko-specifične *funkcije proizvoda* nisu kršenje načela (body food
analiza, car VIN katalog, finance SMS sortiranje kao ingest), ali
domensko-specifične *agentske sposobnosti* jesu: ako jedan agent može da
predlaže, ekstrahuje akcije iz chata, čita žive liste ili linkuje entrije
odmah — mogu svi.

## Trenutni inventar (provjeren u kodu, 2026-12-20)

| Sposobnost | body | finances | car | goals | schedule |
|---|---|---|---|---|---|
| Dnevni job | ✓ review | ✓ ops (sort/link/pitanja) | ✗ | ✗ | ✓ watch |
| Sedmični review → MD | ✓ | ✓ | ✓ | ✓ | ✗ |
| Mjesečni review → MD | ✓ | ✓ | ✓ | ✓ | ✗ |
| Opinion job | ✗ | ✓ (ugašen) | ✓ | ✓ | ✗ |
| Prijedlozi (proposals) | ✓ workout | ✓ finance_question | ✗ | ✗ | ✗ |
| Žive liste u chat delegaciji | ✗ (samo MD) | ✗ (samo MD) | ✓ vozila | ✓ otvoreni ciljevi | ✓ eventi/notes |
| Extract/action zadatak u chatu | ✗ samo sažetak | ✗ samo sažetak | ✓ | ✓ | ✓ |
| Clarify hook na unosu | ✓ | ✓ | ✓ | ✗ | ✗ |
| Cross-domain tagovano čitanje u assembleru | ✓ | djelimično | djelimično | djelimično | djelimično |
| Outerpart red odmah pri chat applyju | ✗ | ✗ | ✗ | ✓ goal savings | ✗ (tek finance_daily) |

## Rupe (gap lista)

- **G1 — Live kontekst asimetričan.** Car/goals/schedule u chatu vide žive
  tabele; body/finances vide samo MD excerpt koji je zadnji pisao job.
  Isti upis u tabelu je vidljiv agentu jedne domene odmah, drugoj tek na
  sljedećem jobu.
- **G2 — Prijedlozi postoje samo u body i finances.** Car, goals i schedule
  reviewi proizvode samo report/MD sekciju; nemaju `agent_proposals` put,
  pa nemaju ni Briefing primjenu.
- **G3 — Kadence neujednačene.** Schedule ima samo daily; car i goals
  nemaju daily; body nema opinion (ima proposal_review umjesto njega);
  finance opinion postoji ali je ugašen zastavicom.
- **G4 — Chat akcije neujednačene.** Samo goals/schedule/car imaju extract
  zadatak s `actions[]` i apply politikom; body/finances u chatu mogu samo
  sažeti. Korisnik ne može kroz chat npr. logovati trening ili dodati
  transakciju, a može cilj, event i kilometražu.
- **G5 — Povezivanje entrija samo na jednom mjestu i kasno.**
  `create_due_schedule_expenses` i goal savings nastaju u finance_daily
  jobu; schedule event s iznosom iz chata ne dobija finance red odmah.
  Jedina iznimka je goal savings pri applyju (dodano 2026-12-20).
- **G6 — Propagacija tabela → MD samo na kadencu joba.** Dokumenti su
  jedini kontekst sažimajućih agenata (G1) i Neuroovih delegiranih turnova;
  uz ugašen lokalni scheduler mogu kasniti danima. Vezano za problem
  “agent ne vidi upravo rečeno iz druge domene”.
- **G7 — Clarify hookovi samo na 3 endpointa** (body, car, finances unos).
  Goals i schedule unosi nikad ne prolaze `maybe_clarification`.
- **G8 — Cross-domain čitanje ad hoc.** Body assembler eksplicitno bira
  tagovane redove iz tri domene; ostali assembleri miješano (schedule_daily
  čita rokove/registracije/mjesečne stavke, goals čita tagovane troškove
  za spend-pitanja), bez zajedničkog ugovora šta se smije birati.

## Ciljni ugovor po domenskom folderu

Svaki `services/<domain>/` folder treba, zasebno napisan a istog oblika:

1. **Assembler činjenica** — jedan builder koji hrani i job reviewe i
   live chat snapshot (oivičen, isti capovi). Nema drugog puta do podataka.
2. **Reviews** — tri ulazne tačke u svim domenima: dnevni (watch/ops,
   Python-gated), sedmični i mjesečni (sinteza u MD + report), plus opinion
   (gated, `notify` disciplina). Kadence se registruju u `jobs.py` jednako.
3. **Proposals** — svaka domena smije emitovati prijedloge; primjena ide
   kroz jedinstveni dispatch u `services/proposals.py` po `kind`-u domene.
4. **Chat** — `live_context()` za svaki domen (žive tabele, oivičeno) i
   extract zadatak ujednačenog oblika `{reply, requires_confirmation,
   actions[]}` koji Python validira i primjenjuje kroz servise domene.
   Niko ne smije biti “samo sažetak”.
5. **Links** — counterpart redovi nastaju odmah pri applyju (chat ili
   forma) i job ih samo rekonsilira idempotentno, nikad kao jedini put.
6. **Entry hookovi** — svaki endpoint koji kreira entry prolazi
   `maybe_clarification` prije odgovora.

Izuzeci od ujednačenosti moraju biti eksplicitno navedeni ovdje (npr.
`analyze_food` kao body funkcija proizvoda), nikad prećutno.

## Otvorena pitanja prije implementacije

- Da li uniformni extract za body/finances znači i nove chat akcije
  (log treninga, dodaj transakciju) — proizvodna odluka, ne tehnička.
- Da li car/goals dobijaju daily watch jobove ili se “daily” svodi na
  Python-gated provjeru “ima li novih činjenica” bez LLM poziva.
- Veličina live snapshot-a po domenu u chatu (token budžet delegacije).
- Redoslijed ujednačavanja: prvo G1+G6 (vidljivost u chatu), pa G2/G4
  (sposobnosti), pa G3/G5/G7/G8 (kadence, linkovi, hookovi) — prijedlog,
  potvrditi u raspravi.

## Pravilo

Nijedna nova agentska sposobnost se ne dodaje jednoj domeni prije nego što
je upisana u ciljni ugovor iznad i implementirana u svim folderima.

## Playbooks — implemented 2026-12-21 (step 1)

Domain playbooks now ship in code at `agents_specs/playbooks/<domain>.md`
(`neuro`, `body`, `finances`, `car`, `goals`, `schedule`), in English.
`AgentEngine.run_agent` assembles the system prefix as personality spec
(DB `agents.instructions` or `agents_specs/*.md`) → domain playbook →
task contract. The playbook is keyed by domain (any worker of that
domain gets it automatically; Neuro by slug), so Settings-created agents
need no file of their own. Missing playbook = unchanged behaviour.

Each playbook encodes the same two decision levels:

- **L1 — Apply now:** explicit command or stated fact, key parameters
  complete or uniquely resolvable from context, reversible/record-only.
- **L2 — Propose and ask:** implied intent, missing parameter, money,
  plan/template changes, other-domain writes. Python confirmation policy
  (`orchestrator/actions.decide`) remains the final guard; the playbook
  calibrates the model's `requires_confirmation`, it does not replace it.

**Amendments (permission via Briefing).** An agent may *propose* a
playbook amendment — currently produced from `clarify_answer` turns
(`playbook_amendment` field) — as an `agent_proposals` row of kind
`playbook_amendment`. Nothing changes until the user accepts it in
Briefing; acceptance appends the text to
`agents_specs/playbooks/<domain>.amendments.md` (gitignored runtime
state), which `AgentEngine` loads right after the base playbook.
Amendments may add rules/examples; they may never weaken confirmation
or safety rules. Producers for the remaining domains (reviews, chat
delegations) are deliberately pending — proposals still exist only for
body/finances/car clarify paths until the uniformity gaps above close.

Still open from the gap list: G1/G6 live-context propagation in chat,
G2 proposals beyond body/finances, G3 cadences, G4 uniform chat actions,
G5 immediate cross-domain linking, G7 clarify hooks for goals/schedule,
G8 assembler contract. Playbooks describe the target behaviour for
chat actions marked uniformly; until G4 lands, agents must not claim
actions their current task cannot return.

## Decided target design — 2026-12-21 (supersedes "Ciljni ugovor" above)

Agreed direction after reviewing every gap:

- **Scheduler:** no cron library; the existing due-check loop stays, but
  `as_of` is Europe/Sarajevo (`finances.dates.local_today`). Every domain
  gets the same cadence set. Daily = deterministic gate/ops first, LLM
  only when the gate passes (new data, due soon) — daily must not mean a
  daily LLM call. Weekly = one fixed weekday per domain (rotation, not
  one shared day). Monthly = one fixed month-day per domain, always over
  the previous calendar month. Jobs still run sequentially per domain in
  one tick (batch scheduling, individual LLM calls — never one mega-call
  across domains).
- **Opinion:** every domain, summarising existing analysis/documents,
  pseudo-random **14–21 days** seeded per job key so domains do not fire
  together. The old global `OPINION_JOB_ENABLED` gate in `is_due` (which
  silently disabled *all* opinion jobs) is removed.
- **Briefing events:** two kinds everywhere — `agent_reports` (standalone
  unseen) and `agent_proposals` (pending unseen). Every domain may emit
  reports (gated on data) and proposals when it has a concrete,
  service-applicable payload. Proposal `domain` = the domain that
  *applies* the action; the proposing agent is recorded separately.
- **Live facts (replaces ad-hoc live lists):** a DB `agent_inbox` table
  (domain, source entity, payload, origin domain, consumed_at). Domain
  services emit on create/update to every tagged domain; chat and
  assemblers read unconsumed rows first (latest facts), jobs mark
  consumed after synthesising them into the MD document. Immediate
  stopgap (phase 2): per-domain live snapshots injected into chat
  delegation for body/finances.
- **Multi-domain entries:** primary `domain` (ownership, counting,
  charts group by it exactly once) + `extra_domains` array (visibility
  only). Assemblers format foreign rows under a visible origin heading
  (`## finances (tagged)`), never bare text. Disconnect is Python-owned:
  untagging tombstones inbox rows and the next synthesis drops the fact
  from `current_state`; agents never keyword-delete document history.
- **Counterpart rows** (schedule event amount → planned finance expense,
  money goal → monthly savings row) are created immediately on apply by
  linking code, and the daily job only reconciles idempotently.
- **Chat actions:** uniform extract contract (`reply`,
  `requires_confirmation`, `actions[]`) for every domain; body/finances
  gain action tasks in the uniformity phases, summaries remain the
  no-action answer.

### Execution phases

1. **Scheduler/opinion uniformity** — month-day + weekday rotation,
   previous-month windows, 14–21d opinion per domain, daily definitions
   for car/goals (gated), Sarajevo `as_of`. *(implemented 2026-12-21)*
2. **Live snapshots in chat** — body/finances delegation reads current
   tagged/overview facts instead of only the MD excerpt. *(implemented
   2026-12-21 for the summarising delegation path)*
3. `agent_inbox` table + emit points in domain services + consumption
   in assemblers (replaces phase-2 snapshots). *(implemented 2026-12-21:
   `agent_inbox` + `services/inbox.py`; emit from finance transactions,
   schedule events, goals, food entries, workout logs, car entries,
   domain-entry creation; tombstones on delete/untag. Read in
   `_domain_input` and summarising delegation; consumed by `run_job`
   only after weekly/monthly synthesis reviews (daily ops/opinion never
   consume unread facts), with a created-at cutoff so mid-run emits
   survive. Phase-2 live snapshots remain as computed facts on top.)*
4. `extra_domains` on finance transactions first (then goals/schedule
   events if needed), queries via `ANY`, frontend checkboxes, inbox
   fan-out per tag. *(implemented 2026-12-21 for finance transactions:
   primary `domain` owns counting, `extra_domains` array is visibility;
   stats exclusion, domain-entry lists, body/goals assemblers and the
   transaction form checkboxes updated.)*
5. Proposal kinds for all domains (schedule/car/goals) + apply dispatch;
   opinion jobs may emit proposals with concrete payloads. *(implemented
   2026-12-21: `goal_create` + `schedule_event_create` kinds, apply
   dispatch, Briefing rendering; deterministic car-opinion producer for
   due services (also when the car was idle — no entries needed) and a
   schedule producer (goal deadline without calendar entry →
   `schedule_event_create` proposal; dedupe covers pending+rejected
   and existence checks all calendar events by date).
   Goals-domain producer is still pending. Opinion definitions now
   exist for all five domains (body/schedule added with this fix round).)*
6. Uniform extract tasks for body/finances; schedule weekly/monthly
   synthesis writing MD sections. *(body/finances extract implemented
   2026-12-21: `body_extract` = food entry / workout log / create
   template, `finance_extract` = create transaction, both through
   orchestrator `apply_items` with summary fallback on parse failure.
   Schedule weekly (Thu) / monthly (5th) synthesis implemented
   2026-12-21 via `run_schedule_review` (facts anchored at period_end;
   monthly sees a snapshot window rather than every in-month event —
   known residual).)*
7. Clarify hooks on goals/schedule entry endpoints; immediate
   counterpart creation on chat apply (schedule→finance expense).
   *(implemented 2026-12-21 backend-side: hooks on goal/event creation
   with `clarification` on the response schemas; schedule amount events
   create their finance expense immediately in `apply_actions_detailed`.
   Frontend surfacing of goal/schedule clarifications is pending.)*
8. **Chaining (wave 2) + manual-entry triggers** *(implemented
   2026-12-21)*: schedule birthday/deadline events emit a finances
   inbox fact even without an amount; in a Neuro turn, if wave-1
   actions applied and emitted fresh inbox facts for an untouched
   domain, that domain is delegated in the same turn (max 2, same
   streaming events, sequentially visible in the right panel).
   Manual form entries tagged for other domains (transaction
   domain/extras, goal domain/amount, event domain/amount/occasion)
   trigger `run_ondemand_analysis` for the tagged domains in the
   background — the domain's normal review pipeline with
   `cadence="ondemand"`, no LLM reasoning beyond its review contract.
   Schedule daily now also produces `schedule_event_create` proposals
   for goal deadlines that have no calendar entry. Verified live:
   "girlfriend's birthday 15 August" (no money words) chained
   Herald → Ledger inside one turn.
9. **CRUD parity via chat + batch food analysis** *(implemented
   2026-12-21)*: every domain service CRUD method is now also reachable
   from chat delegation/direct turns — body (template/log/food
   create+update+delete), finances (transaction
   create+update+delete+status), car (vehicle create/update/delete,
   entry create incl. note/service, delete entry), goals (create,
   field merge, complete/fail/extend/delete), schedule (full actions
   already). All write paths funnel through `orchestrator.apply_items`
   (one policy: explicit imperative applies, inferred
   money/update/delete waits as pending) or the domain's own turn
   services for direct chat. Food analysis is batch-on-demand:
   `analyze_food_batch` amortises the fixed prompt prefix over a
   day's entries (no per-entry Neuro comment in batch mode), entries
   store optional micronutrients, and assemblers read
   summary+estimate first once analysed. On-demand endpoint triggers
   are throttled (one review per domain per 30 min, in-process) and
   de-duplicated; routing stems match at word start (no more
   `gum`⊂argument / `may`⊂maybe false positives) and bare amounts
   like `50.00` are not dates. Verified live: agent-created tagged
   transaction emits inbox rows to the tagged domain immediately.
10. **Council** *(implemented 2026-12-21)*: `council_sessions` table
    (migration 0027); cron cadence `council` fires once per calendar
    quarter on a pseudo-random day in the quarter's first 14 days
    (gaps 78–104 days, exactly four per year uptime permitting);
    failed generations persist nothing and do not consume the slot. Generation is
    choreographed in Python (`services/council.py`): Neuro opens with
    the cross-domain picture + 1–2 questions, each domain agent gives
    a ≤120-word statement from its own document + inbox facts, Neuro
    interjects twice, agents answer in round 2, Neuro closes with the
    summary stored on the row. Only the latest session is staged: an
    unseen council stays until opened, a viewed one leaves three days
    after viewing, a newer council replaces an unseen older one.
    Briefing prioritises an unseen council summary (first sentence).
    Frontend `/council` route renders the round table (participants
    seated around Neuro) and a read-only transcript grouped by round;
    opening it marks the session viewed. Chat context ordering is
    Python-enforced in `AgentEngine.run_agent`
    (`_CONTEXT_PRIORITY_KEYS`: live facts/inbox → recent messages →
    memory notes → documents) with the hierarchy also stated in the
    Neuro playbook.
11. **Multi-domain completion + uniform CRUD chaining** *(implemented
    2026-12-21)*: `extra_domains` on schedule events and goals
    (migration 0029; primary `domain` owns, extras are visibility —
    same contract as finance transactions), goal domain check gains
    `schedule`; emits and on-demand triggers fan out per tag, the body
    assembler reads extra-tagged events, and both forms offer the
    primary select + "Also visible in" checkboxes. Goal status changes
    (complete/fail/extend/reopen) emit inbox facts like create/update
    did; manual PATCH/DELETE/status endpoints for goals, schedule and
    finances queue on-demand analysis for the tagged domains (30-min
    in-process throttle unchanged, no two-domain cap). Schedule form
    create/update/delete reconciles the expected finance expense
    immediately (marker-idempotent; daily job stays the backstop).
    Inbox tombstones carry the last-known snapshot (title/status/…).
    The goals daily job deterministically proposes `goal_extend` for
    overdue open goals (migration 0030; apply goes through
    `set_status`, stale goals conflict) — the pending goals-domain
    producer from phase 5. Goal/event creation clarifications open
    chat in the frontend (phase 7 frontend), and finished goals render
    in a separate Finished section instead of the active grid.
    Residual: schedule monthly review sees a snapshot window rather
    than every in-month event (phase 6 note).
