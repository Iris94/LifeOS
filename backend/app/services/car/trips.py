"""GPS trip detection for the car domain.

The phone (MacroDroid) sends location pings only while Android reports
"in vehicle"; this module turns that ping stream into trips and writes
mileage entries through the same odometer semantics as manual entries
(newest mileage row + trip distance). Detection is a small state
machine over accepted points:

- points with accuracy worse than 65 m are ignored, and a point only
  counts as movement once it is >= 25 m from the last accepted point,
  so stationary GPS jitter never accumulates distance;
- a trip only becomes "vehicle-like" after 150 m with either a fast
  segment (>= 8 m/s) or an explicit in-vehicle activity sample, which
  keeps walks and bike rides out even if a ping leaks through;
- a trip closes after 10 minutes without movement — traffic lights
  and congestion (90 s stops, crawling) therefore never split a trip,
  while a genuine stop of 10+ minutes ends it;
- closed trips under 1 km, or never vehicle-like, are recorded as
  discarded summaries and never touch the odometer.

Raw pings at or before a closed trip's end are pruned once the trip is
recorded/discarded; the trip summary is the durable record.

Preferred trigger (simpler, replaces Android activity detection):
MacroDroid sends a ``bt_start`` activity ping when the car Bluetooth
FM receiver connects, periodic location pings while connected, and a
``bt_end`` ping on disconnect. Explicit BT sessions
(``detect_bt_sessions``) then define trips directly — distance is the
sum of consecutive ping segments >= 300 m writes a mileage entry.
Streams without BT markers keep the legacy detection above unchanged,
so the phone setup can migrate by changing MacroDroid triggers only.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.car_entry import CarEntry
from app.models.car_trip import CarLocationPing, CarTrip
from app.models.car_vehicle import CarVehicle
from app.models.schemas import CarLocationPingRequest
from app.services.car.errors import CarNotFoundError, CarValidationError
from app.services.car.vehicles import get_vehicle, list_vehicles
from app.services.finances.dates import as_local

MIN_MOVE_M = 25.0
MAX_ACCURACY_M = 65.0
OUTLIER_SPEED_MPS = 70.0
CANDIDATE_MIN_M = 150.0
VEHICLE_MIN_SPEED_MPS = 8.0
STOP_FINALIZE_AFTER = timedelta(minutes=10)
MIN_TRIP_M = 1000.0

_EARTH_RADIUS_M = 6_371_000.0


@dataclass(frozen=True)
class DetectedTrip:
    started_at: datetime
    ended_at: datetime
    distance_m: float
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    ping_count: int
    vehicle_like: bool
    max_speed_mps: float


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(a))


def _accepted_points(
    pings: Sequence[CarLocationPing], *, keep_markers: bool = False
) -> list[CarLocationPing]:
    points: list[CarLocationPing] = []
    for ping in sorted(pings, key=lambda p: p.recorded_at):
        # BT markers describe moments, not movement: the connect event
        # happens while stationary (the common case!), so markers bypass
        # accuracy/movement filters and always enter the stream.
        if keep_markers and ping.activity in (BT_START_ACTIVITY, BT_END_ACTIVITY):
            points.append(ping)
            continue
        if ping.accuracy_m is not None and ping.accuracy_m > MAX_ACCURACY_M:
            continue
        if points:
            last = points[-1]
            dt = (ping.recorded_at - last.recorded_at).total_seconds()
            if dt <= 0:
                continue
            dist = haversine_m(last.lat, last.lon, ping.lat, ping.lon)
            if dist < MIN_MOVE_M:
                continue
            if dist / dt > OUTLIER_SPEED_MPS:
                continue
        points.append(ping)
    return points


def detect_trips(pings: Sequence[CarLocationPing], now: datetime) -> list[DetectedTrip]:
    """Closed trips in a ping stream, judged as of ``now``.

    A trailing trip only closes once ``now`` is at least
    STOP_FINALIZE_AFTER past its last movement, so callers can safely
    re-run detection as new pings arrive (the scheduler passes the real
    clock; ingestion passes the latest ping's timestamp).
    """
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    points = _accepted_points(pings)
    if len(points) < 2:
        return []

    trips: list[DetectedTrip] = []
    start_idx = 0
    distance_m = 0.0
    max_speed_mps = 0.0
    vehicle_seen = False
    activated = False

    def close(end_idx: int) -> None:
        start = points[start_idx]
        end = points[end_idx]
        trips.append(
            DetectedTrip(
                started_at=start.recorded_at,
                ended_at=end.recorded_at,
                distance_m=distance_m,
                start_lat=start.lat,
                start_lon=start.lon,
                end_lat=end.lat,
                end_lon=end.lon,
                ping_count=end_idx - start_idx + 1,
                vehicle_like=activated,
                max_speed_mps=max_speed_mps,
            )
        )

    for idx in range(1, len(points)):
        prev, cur = points[idx - 1], points[idx]
        dt = (cur.recorded_at - prev.recorded_at).total_seconds()
        if dt >= STOP_FINALIZE_AFTER.total_seconds():
            close(idx - 1)
            start_idx = idx
            distance_m = 0.0
            max_speed_mps = 0.0
            vehicle_seen = False
            activated = False
            continue

        seg_m = haversine_m(prev.lat, prev.lon, cur.lat, cur.lon)
        distance_m += seg_m
        seg_speed = seg_m / dt if dt > 0 else 0.0
        reported = cur.speed_mps or 0.0
        max_speed_mps = max(max_speed_mps, seg_speed, reported)
        if (cur.activity or "").strip().lower() == "in_vehicle":
            vehicle_seen = True

        if not activated and distance_m >= CANDIDATE_MIN_M:
            if max_speed_mps >= VEHICLE_MIN_SPEED_MPS or vehicle_seen:
                activated = True
            else:
                # Slow candidate (walking pace): drop it and restart the
                # candidate at the current point so a later fast segment
                # does not inherit this distance.
                start_idx = idx
                distance_m = 0.0
                max_speed_mps = 0.0
                vehicle_seen = (cur.activity or "").strip().lower() == "in_vehicle"

    if points and now - points[-1].recorded_at >= STOP_FINALIZE_AFTER:
        close(len(points) - 1)
    return trips


async def _resolve_vehicle(session: AsyncSession, vehicle_id: UUID | None) -> CarVehicle:
    if vehicle_id is not None:
        return await get_vehicle(session, vehicle_id)
    vehicles = await list_vehicles(session)
    if not vehicles:
        raise CarNotFoundError("No vehicle exists for GPS trips")
    if len(vehicles) > 1:
        raise CarValidationError("vehicle_id is required when several vehicles exist")
    return vehicles[0]


BT_START_ACTIVITY = "bt_start"
BT_END_ACTIVITY = "bt_end"
BT_MIN_TRIP_M = 300.0
BT_ORPHAN_AFTER = timedelta(hours=12)


def detect_bt_sessions(
    pings: Sequence[CarLocationPing], now: datetime
) -> list[DetectedTrip]:
    """Explicit Bluetooth sessions: connect marker → disconnect marker.

    MacroDroid sends a ping with activity ``bt_start`` when the car FM
    receiver connects and ``bt_end`` when it disconnects, plus periodic
    location pings in between. Distance is the sum of consecutive
    haversine segments (road-ish distance, not straight-line start→end).
    An orphaned start (end event lost) closes at the last ping once it
    is 12 h old. No speed/activity heuristics: the BT connection to the
    car IS the vehicle signal."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    points = _accepted_points(pings, keep_markers=True)
    sessions: list[DetectedTrip] = []
    start_idx: int | None = None

    def close(end_idx: int) -> None:
        nonlocal start_idx
        if start_idx is None:
            return
        segment = points[start_idx : end_idx + 1]
        if len(segment) >= 2:
            distance = sum(
                haversine_m(a.lat, a.lon, b.lat, b.lon)
                for a, b in zip(segment, segment[1:])
            )
            max_speed = 0.0
            for a, b in zip(segment, segment[1:]):
                dt = (b.recorded_at - a.recorded_at).total_seconds()
                if dt > 0:
                    max_speed = max(
                        max_speed, haversine_m(a.lat, a.lon, b.lat, b.lon) / dt
                    )
            sessions.append(
                DetectedTrip(
                    started_at=segment[0].recorded_at,
                    ended_at=segment[-1].recorded_at,
                    distance_m=distance,
                    start_lat=segment[0].lat,
                    start_lon=segment[0].lon,
                    end_lat=segment[-1].lat,
                    end_lon=segment[-1].lon,
                    ping_count=len(segment),
                    vehicle_like=True,
                    max_speed_mps=max_speed,
                )
            )
        start_idx = None

    for idx, ping in enumerate(points):
        if ping.activity == BT_START_ACTIVITY:
            if start_idx is not None:
                close(idx - 1 if idx > 0 else idx)
            start_idx = idx
        elif ping.activity == BT_END_ACTIVITY and start_idx is not None:
            close(idx)
    if start_idx is not None and points:
        if now - points[-1].recorded_at > BT_ORPHAN_AFTER:
            close(len(points) - 1)
    return sessions


async def _record_detected(
    session: AsyncSession,
    vehicle: CarVehicle,
    detected: DetectedTrip,
    *,
    recorded: bool,
    note: str,
) -> CarTrip | None:
    """Persist one detected trip and, when recorded, its mileage entry
    (latest odometer + trip distance). None when already stored."""
    dup_result = await session.execute(
        select(CarTrip).where(
            CarTrip.vehicle_id == vehicle.id,
            CarTrip.started_at == detected.started_at,
            CarTrip.ended_at == detected.ended_at,
        )
    )
    if dup_result.scalars().first() is not None:
        return None
    entry_id: UUID | None = None
    if recorded:
        latest_result = await session.execute(
            select(CarEntry)
            .where(CarEntry.vehicle_id == vehicle.id, CarEntry.kind == "mileage")
            .order_by(CarEntry.occurred_on.desc(), CarEntry.created_at.desc())
            .limit(1)
        )
        latest = latest_result.scalars().first()
        if latest is not None and latest.mileage_km is not None:
            base_km = latest.mileage_km
        else:
            base_km = vehicle.initial_mileage_km or 0
        add_km = int(math.floor(detected.distance_m / 1000 + 0.5))
        start_local = as_local(detected.started_at)
        end_local = as_local(detected.ended_at)
        entry = CarEntry(
            vehicle_id=vehicle.id,
            kind="mileage",
            mileage_km=base_km + add_km,
            text=(
                f"GPS trip {detected.distance_m / 1000:.1f} km "
                f"({start_local:%H:%M}–{end_local:%H:%M})"
            ),
            occurred_on=end_local.date(),
        )
        session.add(entry)
        await session.flush()
        entry_id = entry.id
    trip = CarTrip(
        vehicle_id=vehicle.id,
        status="recorded" if recorded else "discarded",
        started_at=detected.started_at,
        ended_at=detected.ended_at,
        distance_m=detected.distance_m,
        start_lat=detected.start_lat,
        start_lon=detected.start_lon,
        end_lat=detected.end_lat,
        end_lon=detected.end_lon,
        ping_count=detected.ping_count,
        entry_id=entry_id,
        note=note,
    )
    session.add(trip)
    return trip


async def ingest_ping(
    session: AsyncSession, payload: CarLocationPingRequest
) -> tuple[CarLocationPing, list[CarTrip]]:
    """Store one GPS sample (idempotent) and finalise any trips it closes."""
    vehicle = await _resolve_vehicle(session, payload.vehicle_id)
    recorded_at = (
        as_local(payload.recorded_at)
        if payload.recorded_at is not None
        else datetime.now(timezone.utc)
    )
    activity = (payload.activity or "").strip().lower()[:40]

    result = await session.execute(
        select(CarLocationPing).where(
            CarLocationPing.vehicle_id == vehicle.id,
            CarLocationPing.recorded_at == recorded_at,
            CarLocationPing.lat == payload.lat,
            CarLocationPing.lon == payload.lon,
        )
    )
    existing = result.scalars().first()
    if existing is not None:
        return existing, []

    ping = CarLocationPing(
        vehicle_id=vehicle.id,
        lat=payload.lat,
        lon=payload.lon,
        accuracy_m=payload.accuracy_m,
        speed_mps=payload.speed_mps,
        activity=activity,
        recorded_at=recorded_at,
    )
    vehicle_id = vehicle.id
    session.add(ping)
    try:
        await session.commit()
    except IntegrityError:
        # A concurrent duplicate (manual play + periodic trigger firing
        # the same sample) won the race; return the stored ping. Use the
        # captured id: rollback expires the vehicle instance, and lazy
        # attribute access on it fails in async context.
        await session.rollback()
        result = await session.execute(
            select(CarLocationPing).where(
                CarLocationPing.vehicle_id == vehicle_id,
                CarLocationPing.recorded_at == recorded_at,
                CarLocationPing.lat == payload.lat,
                CarLocationPing.lon == payload.lon,
            )
        )
        existing = result.scalars().first()
        if existing is None:
            raise
        return existing, []
    await session.refresh(ping)

    recorded = await finalize_vehicle_trips(session, vehicle, now=recorded_at)
    return ping, recorded


async def finalize_vehicle_trips(
    session: AsyncSession, vehicle: CarVehicle, *, now: datetime | None = None
) -> list[CarTrip]:
    """Close finished trips for one vehicle and write their entries.

    Returns the trips recorded by this call (discarded summaries are
    persisted too, but not returned). Safe to run repeatedly: trips are
    unique per (vehicle, start, end) and detection resumes after the
    last closed trip.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    last_result = await session.execute(
        select(CarTrip)
        .where(CarTrip.vehicle_id == vehicle.id)
        .order_by(CarTrip.ended_at.desc())
        .limit(1)
    )
    last_trip = last_result.scalars().first()

    ping_stmt = (
        select(CarLocationPing)
        .where(CarLocationPing.vehicle_id == vehicle.id)
        .order_by(CarLocationPing.recorded_at.asc())
    )
    if last_trip is not None:
        ping_stmt = ping_stmt.where(CarLocationPing.recorded_at > last_trip.ended_at)
    ping_result = await session.execute(ping_stmt)
    pings = list(ping_result.scalars().all())
    if not pings:
        return []

    created: list[CarTrip] = []
    # Bluetooth sessions take precedence: when the stream carries BT
    # markers, those sessions are the trips (the legacy activity/speed
    # state machine would double-count the same movement). Streams
    # without markers keep the legacy detection unchanged.
    has_bt_markers = any(
        ping.activity in (BT_START_ACTIVITY, BT_END_ACTIVITY) for ping in pings
    )
    candidates: list[tuple[DetectedTrip, bool, str]] = []
    if has_bt_markers:
        for detected in detect_bt_sessions(pings, now):
            candidates.append(
                (
                    detected,
                    detected.distance_m >= BT_MIN_TRIP_M,
                    f"BT trip {detected.distance_m / 1000:.1f} km, "
                    f"max {detected.max_speed_mps * 3.6:.0f} km/h",
                )
            )
    else:
        for detected in detect_trips(pings, now):
            candidates.append(
                (
                    detected,
                    detected.vehicle_like and detected.distance_m >= MIN_TRIP_M,
                    f"{detected.distance_m / 1000:.1f} km, "
                    f"max {detected.max_speed_mps * 3.6:.0f} km/h",
                )
            )
    for detected, recorded, note in candidates:
        trip = await _record_detected(
            session, vehicle, detected, recorded=recorded, note=note
        )
        if trip is not None:
            created.append(trip)

    if created:
        cutoff = max(trip.ended_at for trip in created)
        stale_result = await session.execute(
            select(CarLocationPing).where(
                CarLocationPing.vehicle_id == vehicle.id,
                CarLocationPing.recorded_at <= cutoff,
            )
        )
        for stale in stale_result.scalars().all():
            await session.delete(stale)
        await session.commit()

    return [trip for trip in created if trip.status == "recorded"]


async def finalize_all_vehicle_trips(
    session: AsyncSession, *, now: datetime | None = None
) -> list[CarTrip]:
    """Scheduler entry point: close stale trips for every vehicle."""
    recorded: list[CarTrip] = []
    for vehicle in await list_vehicles(session):
        recorded.extend(await finalize_vehicle_trips(session, vehicle, now=now))
    return recorded
