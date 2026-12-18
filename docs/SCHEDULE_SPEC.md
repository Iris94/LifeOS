# SCHEDULE_SPEC.md — Schedule domain

> Status: implemented 2026-12-18 (DOMAINS_PLAN Korak 6, revised scope).
> Code and comments are in English; the UI is in English.

## 1. What this domain is (and is not)

Schedule is the user's calendar and running notes — dates, deadlines,
birthdays and short notes — maintained by its agent from conversation.
It is **not** Lifestyle: no personality/fashion cards (preferences live
in Neuro's memory, purchases in Finances). The user does not type notes
in; Herald adds, completes and deletes them.

## 2. Tables

- `schedule_events`: title, `event_date`, kind (`event`, `birthday`,
  `deadline`, `appointment`, `reminder`), `yearly` recurrence (same
  month/day every year), `remind_before_days`, notes, optional linked
  domain, optional `amount_bam` (a date that also means money; Finance
  linking lands in DOMAINS_PLAN Korak 10). Creation is idempotent on
  (title, date).
- `schedule_notes`: text, optional `on_date`, `done`. Open notes show
  under the calendar.

## 3. One edit method

`services/schedule/schedule.py::apply_actions` is the only edit path for
conversation-driven changes: chat with Herald returns structured actions
(`schedule_extract` contract), Python validates them through the same
schemas as the REST API and applies them. The agent never writes rows
directly. REST CRUD exists for the page's delete/complete actions and
tests.

## 4. Daily watch (gated)

`schedule_daily` runs every day, but Python gates the LLM call: facts are
computed first (upcoming events inside their reminder window incl.
yearly rollover, overdue events/notes, Neuro memory dates expiring soon,
goal deadlines ≤30d, registration ≤60d, unpaid monthly items ≤14d). With
an empty window the job ends `no_data` with zero LLM calls; otherwise
Herald writes a report that Neuro surfaces in the daily briefing.

## 5. Page

`/schedule`: month calendar directly on the container (no card), day
detail under it, notes list below. No create forms — Herald fills it
from chat; the user can complete/delete notes and delete events.

## 6. Agent

**Herald** (`agents_specs/schedule.md`, domain `schedule`).
