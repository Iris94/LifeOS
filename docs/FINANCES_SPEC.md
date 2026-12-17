# FINANCES_SPEC.md — Life OS Finances

Status: implemented (manual entry + jobs). SMS phone automation is
implemented in code (parser + webhook) but not yet exercised against a
real phone — samples/wording to be confirmed with the user.

Decided 2026-12-17 (product surface):
- One **Manual transaction** button; the form chooses the type
  (`expense` red, `income` green, `atm_withdrawal` blue — frontend enum
  in `features/finances/constants.ts`, ~15% washes on chips/charts,
  legend under the cash-flow chart; the table Type column uses the same
  wash, Amount stays primary-tinted).
- **Subscriptions are removed from the UI and from ingestion matching.**
  The tables/services stay dormant; tomorrow a recurring-payment
  detector (same merchant paid ~3 months running) raises a Briefing
  event asking "is this a subscription?" and only then links cycles.
  Prepaid expenses / savings accounts also come tomorrow — do not build
  them today.
- Category list origin: the current seed names/keywords in
  `services/finances/categories.py` are provisional examples (mostly
  from the original spec). Target model: groups stay a fixed enum,
  detailed categories are DB rows; tomorrow we decide the merge/creation
  flow for proposals based on real spending patterns.

## Principles

- Domain isolation: the finance agent only ever receives finance facts.
  Neuro reads finance documents/reports like every other domain.
- Numbers come from the `transactions` table (Python aggregates), never
  from the model. Charts are live queries; cron jobs only create
  analysis documents/reports.
- Agents never write money data directly. Deterministic Python does
  ingestion, FX conversion, subscription matching and categorisation.
- Learning period: `finance_settings.suggestions_enabled` starts
  **false** with a 90-day learning window from the first transaction.
  Until it is enabled (and the window has passed), finance jobs produce
  opinions/reports only — no proposals. Future proposal kinds when the
  flag flips: `category_assign`, `category_create`, `category_merge`,
  `subscription_create`, `subscription_pause`, `budget_alert`.
- Code, comments and identifiers are English; UI text is English.

## Tables (migration `0006_finances`)

- `finance_categories`: detailed categories as rows (`name` unique,
  `group` in essential/subscriptions/lifestyle/cash/income/other,
  `merchant_keywords` JSONB, `is_system`). System categories are seeded
  lazily by `services/finances/categories.py`.
- `subscriptions`: standing monthly expectations (name, keywords,
  expected amount, billing day, category, last paid, next due).
- `subscription_cycles`: one expected cycle per month per subscription
  (unique subscription+period_month), status expected/paid/missed/
  skipped, link to the paying transaction. Missed cycles stay open as
  arrears; one payment closes only the oldest open cycle.
- `transactions`: type expense/income/atm_withdrawal, positive
  `amount_bam`, original amount/currency, `fx_estimated`,
  `balance_after_bam`, merchant, category, subscription + cycle links,
  source sms/manual, `occurred_at`, `raw_sms`, unique `external_hash`.
- `finance_settings`: singleton (`suggestions_enabled`,
  `learning_started_at`, `learning_until`).

## Ingestion (`services/finances/ingest.py`)

Shared by manual entry and the SMS webhook:

1. Amount is stored positive in BAM, `type` carries direction.
2. Subscription match (expenses only): a merchant-keyword match pays the
   **oldest open cycle** whose due date is within
   [occurred − 62d, occurred + 7d]. Price may differ — merchant + cycle
   is enough. After linking, the next monthly cycle is generated
   immediately. A second same-merchant payment in the same cycle is an
   ordinary expense (`subscription_id` null).
3. Category: explicit id (or a new category created with the entry),
   else the subscription's category, else deterministic longest-keyword
   match, else Income/Cash-ATM by type, else Uncategorized.
4. Manual “mark paid” records a real expense transaction (money leaves
   the balance) and closes the oldest open cycle.

## SMS parser (`services/finances/sms_parser.py`)

Deterministic regex over the four ProCredit patterns (card expense,
ATM `ostvarena…`, income `ostvarili priliv`, plus OTP/3DS ignore).
Diacritic-insensitive matching. Foreign currency: BAM amount comes from
the balance delta vs the previous balance-bearing transaction (sign by
type); fallback static rates set `fx_estimated`.

`POST /api/webhooks/sms` requires `X-API-Key` (`SMS_WEBHOOK_KEY`),
dedupes by SHA256(sender + raw_text) in `external_hash`, and returns
`created|duplicate|ignored|unparsed`. Raw SMS is stored only in
`transactions.raw_sms`, never logged.

## Jobs (`services/finances/reviews.py`, generic runner)

- `finance_daily` — new transactions today/since last run.
- `finance_weekly` — Sundays, previous 7 days synthesis.
- `finance_monthly` — on the 1st, previous calendar month.
- `finance_opinion` — every pseudo-random 5–10 days (deterministic
  interval from the last run date): short opinion for Neuro.

All append to the living `finances` document and write `agent_reports`.
While suggestions are disabled they create **no proposals**.

## API (`/api/finances`, `/api/webhooks/sms`)

- `GET /summary?as_of=` — balance, month totals, group breakdown,
  upcoming/missed subscriptions.
- `GET /stats?start&end&group_by=day|group|category` — chart series.
- `GET/POST /categories`, `GET/POST/DELETE /subscriptions`,
  `POST /subscriptions/{id}/mark-paid`.
- `GET/POST/PATCH/DELETE /transactions` (server-paged like body history:
  25 desktop, 10-card load-more on phones).

## UI (`/finances`, below Body in the sidebar)

One add-card (“Manual transaction”, type chosen in the form), two live
charts (cash-flow trend with period pill 7d/30d/90d and a type legend;
spending by group), “Process now” under the charts (runs the daily
finance job), then the transactions table (Type column washed in the
type colour; numeric Amount column in the primary tint; row click
edits). Subscriptions have no UI until the recurring-detection event
lands.

Manual test without a phone: add a few expenses/income in the UI (or
`POST /api/finances/transactions`), then Forge → Run analysis is not
needed — use the Finances “Process now” button or
`python -m app.jobs_cli run --domain finances --cadence daily`.
