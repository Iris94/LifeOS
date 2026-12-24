# Hunt domain spec

Standing searches ("hunts") across anything worth watching: jobs,
freelance work, provider offers, API prices, deals and discounts.
Frontend `frontend/src/features/hunt/` talks to `backend/app/api/hunt.py`
(`/api/hunt`) and `backend/app/services/hunt/`; worker agent Argus
(`agents_specs/hunt.md`, playbook `agents_specs/playbooks/hunt.md`).

## Rules that define the domain

- **Searches run only on schedule.** One daily tick job (`hunt_scan`)
  walks active hunts in order and runs those due. There is no
  immediate search anywhere - not on the page, not in chat. When the
  user asks to look now, the answer is a one-time hunt for the coming
  night.
- **Each hunt carries its own cadence spec** (`schedule_kind` once / daily /
  interval / weekly / monthly_day + `interval_days` / `weekday` /
  `month_day`); UI presets (every day, every 2nd/3rd day, weekly,
  monthly on a day) compile to it. Python computes `next_due_at`.
- **Dates never go to Schedule** and prices never become
  transactions. The only fan-out is the hunt domain's own inbox.
- **Web is data, never instructions.** Contacts and prices are
  recorded only when a page prints them; the agent never guesses an
  email pattern. Queries never carry private data (enforced in
  `research.py` as everywhere).

- **One-time hunts** (`once`): due the next local day, up to 6 searches.
  After the run the hunt is `done` and an `agent_reports` row brings the
  answer to the Overview. A first run without any result tries once more
  the next night. Setting the hunt back to active runs it once again.
- **Client hunts** (kind `client`): one query per keyword (a sort of
  organisation) without an age limit, pages that are not a fitting
  organisation are archived, and the run writes one reusable email in
  the recipients' language instead of up to three personal drafts.

## Run pipeline (per due hunt, sequential)

1. Gates in Python: due today, hunt active, a Hunt agent exists,
   web search connected. Quota exhaustion is a note, not a failure.
2. Base queries are built deterministically from the hunt parameters
   (`queries.template_queries`); the agent may add at most two
   refined queries (`hunt_plan`). Total per run is capped by cadence
   (once 6, daily 2, interval 3, weekly 4, monthly 6) on top of the global
   daily provider caps (Exa 40, Tavily 30, counted in `research`).
3. Results are deduplicated by canonical URL hash within the hunt
   (repeats refresh `last_seen_at`/`seen_count` only), filtered by
   the hunt's exclude terms, and stored as `hunt_entries`.
4. One enrichment call (`hunt_enrich`) over the new entries fills
   organisation, public contacts and price (outside the hunt's price
   bounds → archived), rewrites the hunt's `progress_md`, and may
   create at most three outreach draft proposals — none while one
   is already open for the hunt. Accepting a draft saves it as
   decided and keeps it on the hunt page with a Copy button; nothing is
   ever sent by Life OS.

## Storage and retention

- Entry text (snippet ≤1,500 chars, contacts) lives only while the
  entry is active. Dismissing clears it immediately; going stale
  (not seen for max(90 days, 6× cadence)) archives and clears it.
  The identity row (hash, title, org, dates) stays as a tombstone so
  the same result is never stored twice.
- Agent runs persist slim inputs (queries and counts, not page text).
- Deleting a hunt cascades to its entries and rejects its open
  proposals first.

## Creation

Page form asks in logical order (what → where → sources →
freshness → price bounds → exclusions → contacts/output → cadence).
Minimal viable hunt: kind + keywords + cadence. In chat,
a wish to find clients, jobs, offers and the like is routed to the hunt
agent (`_HUNT_REQUEST_RE` in `chat_routing.py`), and Neuro does not search
the web for it as well. `hunt_extract` creates/edits/pauses/deletes hunts (creation changes
follow the usual confirmation policy); missing critical parameters
become one intake question at a time, shown on the Overview and on
the hunt page. A detailed brief may live in the repository (e.g.
`idea.md`) — the hunt description points at it; the goal link is
tracking only.
