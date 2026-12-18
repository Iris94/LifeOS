# CAR_SPEC.md — Car domain

> Status: implemented 2026-12-18 (DOMAINS_PLAN Korak 5).
> Code and comments are in English; the UI is in English.

## 1. Tables

- `car_vehicles` — the car (one for now; the table allows more later).
  Summary fields (`make`, `model`, `year`, `body_type`, `engine`,
  `fuel_type`, `transmission`, `drivetrain`) come from the NHTSA catalog
  search or a one-off VIN decode at entry time; `vin`, `plates`,
  `purchase_date`, `registration_expires` and `initial_mileage_km` are the
  user's own data.
- `car_entries` — the dated table everything reads from. `kind` is
  `mileage` (odometer reading, `mileage_km` required) or `note` (the
  user's opinion text, no mileage). Creating a vehicle with an initial
  mileage seeds the first `mileage` entry (on the purchase date).

## 2. Catalog (NHTSA vPIC)

- Free, no API key: `GET /api/car/catalog/makes`,
  `GET /api/car/catalog/models?make=…`, `GET /api/car/catalog/vin/{vin}`.
- The backend proxies `vpic.nhtsa.dot.gov`; failures are 502. The catalog
  is consulted only while picking a vehicle — support data is copied into
  the vehicle row and never fetched again. There are no images in the
  free catalog; the page shows a geometric silhouette per body type
  (`CarSilhouette`, gold accent) instead.
- VIN decode keeps only summary fields (make/model/year/body/engine/
  fuel/transmission/drivetrain). It never runs in the background.

## 3. Page

`/car`: one add/edit vehicle card-button on top; below it the vehicle
summary panel (4/12: silhouette + facts), the mileage chart (6/12, area
chart over mileage entries, with an add-reading form) and the "Your take"
note input (2/12); then the entries table (`DataTable`, mileage column
gold-tinted like other numeric columns).

## 4. Jobs and agent

- `car_weekly` (Fridays) and `car_monthly` (1st): `run_car_review` —
  Python computes kilometres driven vs the previous period, latest
  odometer, notes and registration-due-soon; the agent writes the living
  document section and a report.
- `car_opinion` (every pseudo-random 5–10 days): `run_car_opinion_review`
  — a short opinion/report only when there is something to say.
- Worker agent **Apex** (`agents_specs/car.md`, domain `car`): top-tier
  automotive expert personality, code-enforced format via `car_review` /
  `car_opinion` task contracts. No daily job.

## 5. Later

- GPS/automatic odometer entries (MacroDroid/APK collectors) write
  `mileage` rows through the same service.
- Finance linking (registration etc. as expenses) is DOMAINS_PLAN Korak 10.
