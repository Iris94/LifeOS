import asyncio
from datetime import date

from app.models.car_entry import CarEntry
from app.models.car_vehicle import CarVehicle
from app.services import car as car_catalog_module
from app.services.car import catalog
from app.services.car.reviews import collect_car_facts, run_car_review

VEHICLE = {
    "make": "Volkswagen",
    "model": "Golf",
    "year": 2019,
    "body_type": "hatchback",
    "engine": "1.6L 4-cyl",
    "fuel_type": "Diesel",
    "vin": "WVWZZZAUZKW000001",
    "plates": "A12-345",
    "purchase_date": "2024-03-01",
    "registration_expires": "2026-09-01",
    "initial_mileage_km": 120000,
}


def test_create_vehicle_seeds_initial_mileage_entry(client, fake_session):
    response = client.post("/api/car/vehicles", json=VEHICLE)
    assert response.status_code == 201
    body = response.json()
    assert body["make"] == "Volkswagen"
    assert body["vin"] == VEHICLE["vin"]

    entries = fake_session.store[CarEntry]
    assert len(entries) == 1
    assert entries[0].kind == "mileage"
    assert entries[0].mileage_km == 120000
    assert entries[0].occurred_on.isoformat() == "2024-03-01"


def test_vehicle_vin_is_validated(client):
    response = client.post("/api/car/vehicles", json={**VEHICLE, "vin": "SHORT"})
    assert response.status_code == 422


def test_entry_kind_rules(client):
    vehicle = client.post("/api/car/vehicles", json=VEHICLE).json()

    note = client.post(
        f"/api/car/vehicles/{vehicle['id']}/entries",
        json={"kind": "note", "text": "Changed oil.", "occurred_on": "2026-01-10"},
    )
    assert note.status_code == 201

    bad_note = client.post(
        f"/api/car/vehicles/{vehicle['id']}/entries",
        json={"kind": "note", "text": "x", "mileage_km": 5, "occurred_on": "2026-01-10"},
    )
    assert bad_note.status_code == 422

    bad_mileage = client.post(
        f"/api/car/vehicles/{vehicle['id']}/entries",
        json={"kind": "mileage", "occurred_on": "2026-01-10"},
    )
    assert bad_mileage.status_code == 422

    listed = client.get(f"/api/car/vehicles/{vehicle['id']}/entries")
    assert listed.status_code == 200
    assert len(listed.json()) == 2  # initial mileage + the note


def test_catalog_endpoints_delegate(monkeypatch):
    from app.main import app
    from fastapi.testclient import TestClient

    async def fake_makes():
        return ["Audi", "Volkswagen"]

    async def fake_models(make):
        return ["Golf"] if make == "Volkswagen" else []

    async def fake_decode(vin):
        return {
            "vin": vin,
            "make": "Volkswagen",
            "model": "Golf",
            "year": 2019,
            "body_type": "hatchback",
            "engine": "1.6L 4-cyl",
            "fuel_type": "Diesel",
            "transmission": None,
            "drivetrain": None,
        }

    monkeypatch.setattr(catalog, "list_makes", fake_makes)
    monkeypatch.setattr(catalog, "list_models", fake_models)
    monkeypatch.setattr(catalog, "decode_vin", fake_decode)

    with TestClient(app) as client:
        assert client.get("/api/car/catalog/makes").json() == ["Audi", "Volkswagen"]
        assert client.get("/api/car/catalog/models?make=Volkswagen").json() == ["Golf"]
        decoded = client.get("/api/car/catalog/vin/WVWZZZAUZKW000001")
        assert decoded.status_code == 200
        assert decoded.json()["engine"] == "1.6L 4-cyl"


def test_decode_vin_falls_back_to_wmi_make_and_year_code(monkeypatch):
    async def fake_get(path):
        return {
            "Results": [
                {
                    "Make": "",
                    "Model": "",
                    "ModelYear": "",
                    "ErrorText": "7 - Manufacturer is not registered with NHTSA",
                }
            ]
        }

    monkeypatch.setattr(catalog, "_get", fake_get)
    decoded = asyncio.run(catalog.decode_vin("VSSZZZ6JZDR019510"))
    assert decoded["make"] == "Seat"
    assert decoded["year"] == 2013
    assert decoded["model"] is None


def test_car_review_without_entries_is_no_data(fake_session):
    result = asyncio.run(
        run_car_review(
            fake_session,
            cadence="weekly",
            period_start=date(2026, 12, 7),
            period_end=date(2026, 12, 13),
        )
    )
    assert result["outcome"] == "no_data"


def test_car_review_with_entries_but_no_agent(fake_session):
    vehicle = CarVehicle(make="Volkswagen", model="Golf")
    fake_session.add(vehicle)
    fake_session.add(
        CarEntry(
            vehicle_id=vehicle.id,
            kind="mileage",
            mileage_km=121000,
            occurred_on=date(2026, 12, 10),
        )
    )
    result = asyncio.run(
        run_car_review(
            fake_session,
            cadence="weekly",
            period_start=date(2026, 12, 7),
            period_end=date(2026, 12, 13),
        )
    )
    assert result["outcome"] == "no_agent"


def test_next_big_service_anchors_at_initial_mileage_then_last_big_service(fake_session):
    vehicle = CarVehicle(
        make="Seat", model="Ibiza", year=2013, body_type="hatchback",
        initial_mileage_km=195000,
    )
    fake_session.add(vehicle)
    fake_session.add(
        CarEntry(
            vehicle_id=vehicle.id,
            kind="mileage",
            mileage_km=195000,
            occurred_on=date(2026, 12, 20),
        )
    )

    facts = asyncio.run(
        collect_car_facts(
            fake_session,
            date(2026, 12, 14),
            date(2026, 12, 20),
            date(2026, 12, 7),
            date(2026, 12, 13),
        )
    )
    assert facts["vehicles"][0]["next_big_service_km"] == 255000

    fake_session.add(
        CarEntry(
            vehicle_id=vehicle.id,
            kind="service",
            mileage_km=200000,
            text="Big service",
            occurred_on=date(2026, 12, 21),
        )
    )
    facts = asyncio.run(
        collect_car_facts(
            fake_session,
            date(2026, 12, 21),
            date(2026, 12, 27),
            date(2026, 12, 14),
            date(2026, 12, 20),
        )
    )
    assert facts["vehicles"][0]["next_big_service_km"] == 260000
