"""Every confirmed chat action must reach its service."""

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from app.models.car_entry import CarEntry
from app.models.car_vehicle import CarVehicle
from app.services.finances import dates
from app.services.orchestrator.actions import apply_items


def test_mileage_from_chat_is_saved(fake_session):
    """Regression: a local import in another branch hid the schema, so this
    action always raised UnboundLocalError."""
    vehicle = CarVehicle(id=uuid4(), make="Audi", model="A4", year=2018)
    fake_session.add(vehicle)
    item = {
        "kind": "create_mileage_entry",
        "payload": {"vehicle_id": str(vehicle.id), "mileage_km": 120_500, "occurred_on": "2026-12-01"},
    }
    applied, ids = asyncio.run(apply_items(fake_session, [item]))
    (entry,) = fake_session.store[CarEntry]
    assert (applied, ids, entry.mileage_km) == (1, [str(entry.id)], 120_500)


def test_today_is_the_day_in_sarajevo(monkeypatch):
    """The server runs in UTC, where it is still yesterday after midnight."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 1, 14, 23, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(dates, "datetime", Clock)
    assert dates.local_today().isoformat() == "2027-01-15"
