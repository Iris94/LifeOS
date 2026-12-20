import math
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.models.car_entry import CarEntry
from app.models.car_trip import CarLocationPing, CarTrip
from app.services.car.trips import detect_trips, haversine_m
from test_car import VEHICLE

BASE = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
LAT = 45.0


def _ping(offset_seconds: float, lon: float, **overrides):
    fields = {
        "recorded_at": BASE + timedelta(seconds=offset_seconds),
        "lat": LAT,
        "lon": lon,
        "accuracy_m": 10.0,
        "speed_mps": None,
        "activity": "in_vehicle",
    }
    fields.update(overrides)
    return SimpleNamespace(**fields)


def _drive_with_traffic_light_stop():
    """18 moving points (~79 m apart, 10 s apart) with a 90 s standstill
    in the middle, then 12 minutes parked at the destination."""
    pings = []
    for i in range(12):
        pings.append(_ping(i * 10, 18.0 + i * 0.001))
    stop_at = 12 * 10 + 90
    pings.append(_ping(stop_at, 18.011))
    for j in range(1, 7):
        pings.append(_ping(stop_at + j * 10, 18.011 + j * 0.001))
    end_moving = stop_at + 6 * 10
    for m in range(1, 13):
        pings.append(_ping(end_moving + m * 60, 18.017))
    return pings, BASE + timedelta(seconds=end_moving + 12 * 60)


def test_traffic_light_stop_does_not_split_trip():
    pings, now = _drive_with_traffic_light_stop()
    trips = detect_trips(pings, now)
    assert len(trips) == 1
    trip = trips[0]
    assert trip.vehicle_like is True
    expected_m = haversine_m(LAT, 18.0, LAT, 18.017)
    assert trip.distance_m == pytest_approx(expected_m)


def pytest_approx(value):
    import pytest

    return pytest.approx(value, rel=0.01)


def test_walking_pace_is_not_vehicle_like():
    pings = [
        _ping(i * 30, 18.0 + i * 0.0005, activity="")
        for i in range(20)
    ]
    now = pings[-1].recorded_at + timedelta(minutes=11)
    trips = detect_trips(pings, now)
    assert len(trips) == 1
    assert trips[0].vehicle_like is False


def test_stationary_jitter_never_becomes_a_trip():
    pings = [
        _ping(i * 60, 18.0, lat=LAT + (0.0001 if i % 2 else -0.0001))
        for i in range(15)
    ]
    now = pings[-1].recorded_at + timedelta(minutes=30)
    assert detect_trips(pings, now) == []


def _payload(ping) -> dict:
    return {
        "lat": ping.lat,
        "lon": ping.lon,
        "accuracy_m": ping.accuracy_m,
        "speed_mps": ping.speed_mps,
        "activity": ping.activity,
        "recorded_at": ping.recorded_at.isoformat(),
    }


def _post(client, payload, key="car-key"):
    return client.post(
        "/api/webhooks/car-location", json=payload, headers={"X-API-Key": key}
    )


def test_car_webhook_requires_its_own_key(client, monkeypatch):
    import app.api.webhooks as webhooks_module

    monkeypatch.setattr(
        webhooks_module,
        "get_settings",
        lambda: SimpleNamespace(car_webhook_key="car-key", sms_webhook_key="sms-key"),
    )
    client.post("/api/car/vehicles", json=VEHICLE)
    denied = _post(client, _payload(_ping(0, 18.0)), key="wrong")
    assert denied.status_code == 401
    assert denied.json()["detail"] == "Invalid API key"


def test_gps_trip_writes_mileage_entry(client, fake_session, monkeypatch):
    import app.api.webhooks as webhooks_module

    monkeypatch.setattr(
        webhooks_module,
        "get_settings",
        lambda: SimpleNamespace(car_webhook_key="car-key", sms_webhook_key="sms-key"),
    )
    vehicle = client.post("/api/car/vehicles", json=VEHICLE).json()

    pings, _now = _drive_with_traffic_light_stop()
    recorded_total = 0
    for ping in pings:
        response = _post(client, _payload(ping))
        assert response.status_code == 200, response.text
        recorded_total += response.json()["trips_recorded"]

    # The trip closes as soon as the stationary dwell crosses 10 minutes,
    # which is before the final parked ping of the sequence.
    assert recorded_total == 1
    entries = [e for e in fake_session.store[CarEntry] if e.kind == "mileage"]
    assert len(entries) == 2  # initial mileage + GPS trip
    gps_entry = entries[-1]
    expected_km = 120000 + int(
        math.floor(haversine_m(LAT, 18.0, LAT, 18.017) / 1000 + 0.5)
    )
    assert gps_entry.mileage_km == expected_km
    assert gps_entry.text.startswith("GPS trip")
    assert gps_entry.occurred_on.isoformat() == "2026-12-20"

    trips = fake_session.store[CarTrip]
    assert len(trips) == 1
    assert trips[0].status == "recorded"
    assert trips[0].entry_id == gps_entry.id
    assert trips[0].vehicle_id.hex == vehicle["id"].replace("-", "")


def test_duplicate_ping_is_stored_once(client, fake_session, monkeypatch):
    import app.api.webhooks as webhooks_module

    monkeypatch.setattr(
        webhooks_module,
        "get_settings",
        lambda: SimpleNamespace(car_webhook_key="car-key", sms_webhook_key="sms-key"),
    )
    client.post("/api/car/vehicles", json=VEHICLE)
    payload = _payload(_ping(0, 18.0))
    assert _post(client, payload).status_code == 200
    assert _post(client, payload).status_code == 200
    assert len(fake_session.store[CarLocationPing]) == 1
