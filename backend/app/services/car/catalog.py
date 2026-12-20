"""NHTSA vPIC catalog client (free, no key): makes, models and one-off VIN
decoding. Called only while picking a vehicle in the form — the summary
fields are copied into the vehicle row and the catalog is not consulted
again. Anything unusable raises CarCatalogError (502)."""

from datetime import date
from urllib.parse import quote

import httpx

from app.services.car.errors import CarCatalogError

BASE_URL = "https://vpic.nhtsa.dot.gov/api/vehicles"
_TIMEOUT = 10.0


async def _get(path: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            response = await client.get(f"{BASE_URL}/{path}", params={"format": "json"})
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise CarCatalogError(f"Vehicle catalog unavailable: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("Results"), list):
        raise CarCatalogError("Vehicle catalog returned an unexpected response")
    return data


async def list_makes() -> list[str]:
    data = await _get("GetMakesForVehicleType/car")
    def display(name: str) -> str:
        return name if name.isupper() and len(name) <= 4 else name.title()

    names = sorted(
        {
            display(str(row["MakeName"]).strip())
            for row in data["Results"]
            if isinstance(row, dict) and row.get("MakeName")
        },
        key=str.lower,
    )
    return names


async def list_models(make: str) -> list[str]:
    data = await _get(f"GetModelsForMake/{quote(make, safe='')}")
    names = sorted(
        {
            str(row["Model_Name"])
            for row in data["Results"]
            if isinstance(row, dict) and row.get("Model_Name")
        }
    )
    return names


def _body_type(body_class: str | None) -> str | None:
    if not body_class:
        return None
    text = body_class.lower()
    if "sport utility" in text or "suv" in text:
        return "suv"
    if "hatchback" in text:
        return "hatchback"
    if "convertible" in text:
        return "convertible"
    if "pickup" in text:
        return "pickup"
    if "van" in text:
        return "van"
    if "wagon" in text:
        return "wagon"
    if "coupe" in text:
        return "coupe"
    if "sedan" in text or "saloon" in text:
        return "sedan"
    return body_class[:50]


def _engine(row: dict) -> str | None:
    parts: list[str] = []
    displacement = str(row.get("DisplacementL") or "").strip()
    if displacement:
        try:
            parts.append(f"{round(float(displacement), 1):g}L")
        except ValueError:
            parts.append(f"{displacement}L")
    if str(row.get("EngineConfiguration") or "").strip():
        parts.append(str(row["EngineConfiguration"]).strip())
    cylinders = str(row.get("EngineCylinders") or "").strip()
    if cylinders:
        parts.append(f"{cylinders}-cyl")
    if str(row.get("Turbo") or "").strip() in ("Yes", "Standard"):
        parts.append("Turbo")
    return " ".join(parts) or None


def _field(row: dict, *names: str) -> str | None:
    for name in names:
        value = str(row.get(name) or "").strip()
        if value:
            return value
    return None


# Common WMI -> make for markets vPIC does not cover (EU/JP cars sold
# outside North America). Structural fallback only: make and year can be
# read from the VIN itself; model/engine stay empty for the user to fill.
_WMI_MAKE = {
    "VSS": "Seat",
    "WVW": "Volkswagen",
    "WAU": "Audi",
    "WA1": "Audi",
    "WBA": "BMW",
    "WDB": "Mercedes-Benz",
    "WDD": "Mercedes-Benz",
    "TMB": "Skoda",
    "WF0": "Ford",
    "VF1": "Renault",
    "VF3": "Peugeot",
    "VF7": "Citroen",
    "ZFA": "Fiat",
    "ZAR": "Alfa Romeo",
    "JTD": "Toyota",
    "JTE": "Toyota",
    "JTN": "Toyota",
    "JHM": "Honda",
    "JN1": "Nissan",
    "JF1": "Subaru",
    "JM1": "Mazda",
    "JMZ": "Mazda",
    "JMB": "Mitsubishi",
    "JSA": "Suzuki",
    "KMH": "Hyundai",
    "KNA": "Kia",
}

# ISO model-year codes (position 10), cycling every 30 years from 2010.
_YEAR_CYCLE = "ABCDEFGHJKLMNPRSTVWXY123456789"


def _year_from_code(vin: str) -> int | None:
    if len(vin) < 10:
        return None
    index = _YEAR_CYCLE.find(vin[9].upper())
    if index < 0:
        return None
    base = 2010 + index
    candidates = [base - 30, base, base + 30]
    plausible = [y for y in candidates if y <= date.today().year + 1]
    return max(plausible) if plausible else candidates[0]


async def decode_vin(vin: str) -> dict:
    """Decode a VIN once and keep only the summary fields worth storing."""
    data = await _get(f"DecodeVinValues/{quote(vin, safe='')}")
    results = data["Results"]
    if not results or not isinstance(results[0], dict):
        raise CarCatalogError("VIN decode returned no vehicle")
    row = results[0]
    make = _field(row, "Make") or _WMI_MAKE.get(vin[:3].upper())
    if not make:
        # vPIC may still return partial rows with an error note; without a
        # make there is nothing worth storing. Surface its reason.
        detail = _field(row, "ErrorText") or "manufacturer not registered with NHTSA"
        raise CarCatalogError(f"VIN could not be decoded: {detail[:300]}")

    year_raw = _field(row, "ModelYear")
    try:
        year = int(year_raw) if year_raw else _year_from_code(vin)
    except ValueError:
        year = _year_from_code(vin)
    return {
        "vin": vin,
        "make": make,
        "model": _field(row, "Model"),
        "year": year,
        "body_type": _body_type(_field(row, "BodyClass", "VehicleType")),
        "engine": _engine(row),
        "fuel_type": _field(row, "FuelTypePrimary"),
        "transmission": _field(row, "TransmissionStyle"),
        "drivetrain": _field(row, "DriveType"),
    }
