# Car phone setup (MacroDroid) — how the trip GPS feed works

> Recorded 2026-12-22 from the phone setup made that day (work laptop).
> Read this before touching anything car-trip related on either laptop:
> the phone-side automation is not in this repo, so this file is the
> only record of it. The server side is unchanged and lives in
> `backend/app/services/car/trips.py` (endpoint
> `POST /api/webhooks/car-location` in `backend/app/api/webhooks.py`).

> **Secrets:** the HTTP actions carry the `X-API-Key` header whose value
> is the car webhook key from `backend/.env` (identical on both
> laptops). Never paste the key into this repo, and treat any exported
> MacroDroid backup containing these macros as secret material.

## Status at the time of recording

- Motion-based start/end is configured in the **existing** macros
  (edited in place, not cloned): the Bluetooth triggers are still
  present but **disabled** (greyed) in both macros.
- First real test drive (home from work) had **not happened yet** when
  this was written. Everything under "expected behaviour" is reasoned,
  not yet measured — update this file after the test.
- The previously working setup was pure Bluetooth: car FM receiver
  `BFT-470` connect/disconnect as start/end. Reverting is described at
  the bottom.

## Flow

```
Activity: In Vehicle >= 70%
  -> Car trip start: trip_active = True, cancel pending Car trip end,
     force location, HTTP ping (activity bt_start), enable Car trip pings
Every 30 s while enabled
  -> Car trip pings: force location, HTTP location ping
Activity: In Vehicle < 50%  (only while trip_active is true)
  -> Car trip end: trip_active = False, wait 10 min,
     if still false: force location, HTTP ping (activity bt_end),
     disable Car trip pings
```

## Global variable

- `trip_active` (Boolean, default **false**) — "a trip is in progress
  and has not been confirmed ended". Written only by the start macro
  (→ true) and the end macro (→ false). It is also the end macro's
  entry constraint and the recheck after the 10-minute wait.

## Macro: Car trip start

Triggers:

- **Activity – In Vehicle, Confidence >= 70%** (active)
- Device Connected `BFT-470` (**disabled** in this macro)

Constraints: none.

Actions, in order:

1. Set Global Variable `trip_active` = **True** (first, so a pending
   end-wait is invalidated as early as possible)
2. **Cancel Macro Actions** → `Car trip end` (kills any end instance
   sitting in its 10-minute wait; no-op when none is running)
3. Force Location Update
4. HTTP Request (POST) `https://api.mirzairis.dev/api/webhooks/car-location`
   — the existing body from the Bluetooth setup, with
   `activity = "bt_start"`. The string is what the server keys on; it
   is kept even though the trigger is now motion.
5. Enable macro `Car trip pings` (no-op if already enabled)

## Macro: Car trip pings

- Disabled at rest; enabled by the start macro, disabled by the end
  macro.
- Trigger: **Regular Interval 00:00:30** (reduced from 1 minute on
  2026-12-22).
- Actions: Force Location Update → HTTP Request (POST) to the same
  endpoint (regular location ping, body unchanged from the Bluetooth
  setup).
- **No constraint on `trip_active` — deliberate.** During the end
  macro's 10-minute wait the pings keep flowing: the server filters
  stationary points anyway, and if a <50% dip was a false alarm
  (smooth highway, crawling traffic) the track stays complete.
  Revisit after the test drive; adding the constraint would save
  ~20 requests per arrival but create 10-minute holes after false
  dips that don't re-trigger the start macro.
- Effective cadence may exceed 30 s (interval + action duration,
  including the force-location wait, when runs don't overlap — with
  a 1-minute interval the observed spacing was ~90 s). Verify from
  `car_location_pings.recorded_at` spacing in the database.

## Macro: Car trip end

Triggers:

- **Activity – In Vehicle, Confidence < 50%** (active, "less than"
  comparison mode: fires when vehicle confidence drops below 50%)
- Device Disconnected `BFT-470` (**disabled** in this macro)

Constraints:

- Variable `trip_active` **Is True**. Macro-level constraints are
  evaluated once, when the trigger fires — so this only gates entry
  (no trip in progress → macro doesn't start at all). The decision
  after the wait is the If clause below, evaluated when reached.

Actions, in order:

1. Set Global Variable `trip_active` = **False**
2. **Wait Before Next Action: 10 minutes** (pauses only this macro
   instance; all other macros keep running. The "Use alarm" option,
   if offered, keeps the delay accurate while the device sleeps.)
3. **If** `trip_active` **Is False:**
   - Force Location Update
   - HTTP Request (POST) to the same endpoint with
     `activity = "bt_end"` (existing body)
   - Disable macro `Car trip pings`
4. **End If** (the paired closing marker MacroDroid adds automatically)

### Resume-during-wait sequence (why the pieces are ordered this way)

Traffic-light dip → end macro passes the constraint (variable still
true at that instant), writes false, starts waiting. Driving resumes →
start macro fires (≥70%): writes true, **cancels the waiting end
instance outright**, sends a fresh `bt_start`, pings macro is already
enabled (enable is a no-op). The end If never even evaluates.

Note on the server side of a resume: the new `bt_start` makes
`detect_bt_sessions` close the previous session at the point just
before it, so a mid-trip resume can split one drive into two mileage
entries. Totals are preserved (each entry builds on the latest
mileage row) except per-trip rounding to whole km and the 300 m
minimum per fragment.

### Multiple end instances

MacroDroid allows several instances of one macro to run at once.
While `trip_active` is false the entry constraint blocks new end
instances. But after a resume (true again) a new dip can start a
second instance while the first is still waiting: the first timer
then measures from the *first* dip, and both instances may send
`bt_end`. The duplicate is harmless server-side (a `bt_end` without a
matching start is ignored; the trip-unique constraint prevents a
double entry; disabling an already-disabled macro is a no-op). The
`Cancel Macro Actions` in the start macro keeps this rare in
practice. If it shows up in tests, the refinement is a timestamp
variable ("false since …") checked in the If, not done today.

## Activity Recognition facts (why the thresholds are what they are)

- Google Play Services ML over accelerometer/gyroscope data plus
  location/WiFi/Bluetooth context. Bluetooth being *on* (even with
  the BT triggers disabled) helps vehicle detection.
- Confidence is the model's probability that "in vehicle" is the most
  probable activity — **not** a speed threshold and not a percentage
  of time moving. A 70% start / 50% end pair is a hysteresis band:
  starting tracks the ≥70% line, ending tracks <50%, so confidence
  wobbling in between can't flap the state.
- The phone cannot distinguish car from bus/train. Smooth, steady
  motion (highway, EV) can look like stillness and dip confidence
  mid-drive — that is exactly what the 10-minute wait absorbs.
- Detection latency is bounded by MacroDroid's Activity Recognition
  update rate (Settings; **default 120 s**). Lowering it (e.g. 60 s)
  makes start/end react sooner at some battery cost. Whether it was
  lowered on the phone is **not confirmed** — check on the device.
- Observed battery: MacroDroid at ~3% (user-reported at setup time).

## Server contract (unchanged, for reference)

Everything lives in `backend/app/services/car/trips.py`:

- `POST /api/webhooks/car-location` (`X-API-Key` required) →
  `ingest_ping`: resolves the vehicle (payload `vehicle_id` or the
  only vehicle), dedupes on (vehicle, recorded_at, lat, lon), stores
  the ping, then calls `finalize_vehicle_trips(now=recorded_at)`.
  `recorded_at` comes from the payload if sent; otherwise the server
  uses receipt time — so missed (offline) pings are **lost, not
  delayed**, and any future batch upload must carry phone-side
  timestamps or the outlier filter destroys it.
- Any ping with `activity` `bt_start`/`bt_end` in the pending stream
  switches detection to Bluetooth sessions (`detect_bt_sessions`):
  start→end defines the trip, distance is the sum of consecutive
  haversine segments over accepted points, recorded from 300 m, and
  an orphaned start closes at the last ping after 12 h (via the next
  ingest or the scheduler's `finalize_all_vehicle_trips`, which runs
  only when `SCHEDULER_ENABLED=true`, tick 60 s).
- Accepted points filter out accuracy > 65 m, movement < 25 m from
  the last accepted point (stationary jitter), and segments faster
  than 70 m/s (GPS jumps). Raw pings are pruned once a trip closes;
  the mileage entry text is `GPS trip X km (HH:MM–HH:MM)` with the
  distance rounded to the nearest whole km.
- Known weak point (accepted, not fixed): if `bt_start` itself is
  lost to an offline moment but the periodic pings and `bt_end`
  arrive, the lone `bt_end` has no session to close and the trip is
  lost. The 20–30 minute border/roaming gaps mid-trip are fine by
  contrast: the BT session doesn't split on gaps and the gap counts
  as one straight-line segment (a small underestimate on curvy
  roads, negligible on highways).

## Discussed and deliberately not done

- **Server-side grace timer / legacy `in_vehicle` mode** (start/stop
  pings only, server closes after 10 min without movement): works
  via the existing `detect_trips`, but it splits on >10 min gaps
  *without counting the gap segment* (bad for border gaps) and needs
  the `bt_start` string replaced everywhere. MacroDroid-side
  hysteresis was judged simpler; revisit only if the phone logic
  proves fragile.
- **Ping-macro constraint `trip_active = true`**: deferred until
  after the first test (see macro section).
- **Ping every 10 s**: possible (Regular Interval takes seconds) and
  would sharpen curves, but changes two variables at once during the
  motion test. Later, if measurements say 30 s loses too much.
- **Array/batch upload every 5 s**: MacroDroid arrays and loops make
  this writable but painful (hand-built JSON, cadence drift from
  location-fix time, phone timestamps required). Deferred to a
  possible future native collector (LifeOS as an APK: foreground
  location service + store-and-forward upload), where batching is
  natural. Building it in MacroDroid now would be throwaway work.
  Note a batch-only design also risks losing a whole trip if the
  final send fails offline; any future design should stay hybrid
  (live pings as the backbone, buffer as enhancement).
- **Waze as a data source**: no usable route/GPS API for
  individuals (official API only opens the client; MacroDroid can
  read notification text like ETA/street, not coordinates).

## After the first test drive, check and record here

- Start lag: entry start time vs actual departure (update-rate bound).
- Fragmentation: number of entries per drive, behaviour at long
  lights/congestion and at fuel stops (>10 min stationary ends the
  trip by design — on resume a new fragment starts).
- Total km vs the car's odometer / a known route distance (is the
  error within ~2%?).
- Arrival: `bt_end` closes ~10 min after the last movement, by design.
- Ping spacing in `car_location_pings` (effective cadence vs the 30 s
  setting).

## Reverting to Bluetooth

In `Car trip start`: re-enable **Device Connected `BFT-470`**,
disable the Activity trigger. In `Car trip end`: re-enable
**Device Disconnected `BFT-470`**, disable the Activity trigger.
No server change needed (HTTP bodies already send `bt_start` /
`bt_end`). One caveat: as long as the end macro keeps its
constraint + 10-minute wait + If, a Bluetooth disconnect would close
the trip 10 minutes late — remove the wait/If if reverting fully,
the location is stationary by then so km are unaffected either way.
