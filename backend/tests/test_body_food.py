ENTRY_PAYLOAD = {
    "eaten_from": "2026-12-14",
    "eaten_to": "2026-12-16",
    "raw_text": "Eggs and oats for breakfast, chicken and rice for lunch.",
}


def test_create_food_entry_without_analysis(client):
    response = client.post("/api/body/food", json=ENTRY_PAYLOAD)

    assert response.status_code == 201
    body = response.json()
    assert body["analysis_status"] == "none"
    assert body["analysis"] is None
    assert body["raw_text"].startswith("Eggs and oats")


def test_food_period_validation(client):
    backwards = client.post(
        "/api/body/food",
        json={**ENTRY_PAYLOAD, "eaten_to": "2026-12-13"},
    )
    assert backwards.status_code == 422

    too_long = client.post(
        "/api/body/food",
        json={**ENTRY_PAYLOAD, "eaten_from": "2026-11-01", "eaten_to": "2026-12-16"},
    )
    assert too_long.status_code == 422


def test_update_delete_and_pagination(client):
    first = client.post("/api/body/food", json=ENTRY_PAYLOAD).json()
    client.post(
        "/api/body/food",
        json={**ENTRY_PAYLOAD, "eaten_from": "2026-12-10", "eaten_to": "2026-12-10"},
    )

    patched = client.patch(
        f"/api/body/food/{first['id']}", json={"raw_text": "Something else."}
    )
    assert patched.status_code == 200
    assert patched.json()["raw_text"] == "Something else."

    listing = client.get("/api/body/food?limit=1&offset=0").json()
    assert listing["total"] == 2
    assert listing["items"][0]["id"] == first["id"]  # newest period first

    deleted = client.delete(f"/api/body/food/{first['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/body/food/{first['id']}").status_code == 404
