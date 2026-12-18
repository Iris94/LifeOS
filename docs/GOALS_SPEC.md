# GOALS_SPEC.md — Goals domain

> Status: implemented 2026-12-18 (DOMAINS_PLAN Korak 13).
> Code and comments are in English; the UI is in English.

## 1. Table

`goals` is the single source: `title`, `text` (why it matters), optional
linked `domain` (a fixed domain key), `target_date`, optional
`target_amount_bam`, the finance estimate (`monthly_saving_bam`,
`finance_note`, written by Python only) and `status`
(`active` / `extended` open; `completed` / `failed` terminal until
reopened). Extending sets a later `target_date` and status `extended`.

## 2. Finance connection (Python, no tokens)

- The finance daily job calls `refresh_goal_estimates`: for every open
  money goal, `monthly_needed = target ÷ months remaining` (calendar
  months, computed in `services/goals/goals.py`) plus a one-line note on
  the card. Overdue goals get an extend-or-close note instead.
- The same daily job looks for completed expenses that might fulfil a
  money goal (amount ≥ half the target, occurred after the goal was
  created, sharing a word with the goal title) and turns each into a
  `finance_question` proposal (`topic: goal_spend`). The user answers
  "completed / not yet" in Briefing; only then does the goal close.
  Python never completes a goal on a guess.
- Finance review facts include open goals with their monthly estimates,
  so the finance agent can judge priority/waiting in prose. It never
  computes the amounts.

## 3. Page and chat

`/goals`: add-goal card-button, then goal cards (status chip, deadline,
domain, target amount, monthly estimate, finance note) with Complete /
Extend / Failed / Reopen actions and edit/delete. Add/edit/extend happen
in the one `Modal` (`GoalModal`).

Chat with the goals agent (**Summit**, `agents_specs/goals.md`) runs the
`goal_extract` contract: a message that states a new goal is saved
through the same `create_goal` service (relative dates resolved by the
agent against the current date); anything else is a normal reply.

## 4. Jobs

`goals_weekly` (Fridays), `goals_monthly` (1st) and `goals_opinion`
(5–10 days): facts are computed in `services/goals/reviews.py` (open
goals, days left, overdue/due-soon, estimates, recently decided); the
agent writes the living document/report.
