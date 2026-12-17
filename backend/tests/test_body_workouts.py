from app.services.body.exercises import search_exercises

TEMPLATE_PAYLOAD = {
    "name": "Upper body",
    "environment": "home",
    "is_timed": False,
    "exercises": [
        {
            "exercise_id": "Pushups",
            "mode": "reps",
            "sets": 3,
            "reps": 12,
            "duration_sec": None,
            "weight_kg": 10,
        }
    ],
}


def test_calisthenics_has_no_dumbbells_but_has_the_rope():
    result = search_exercises(environment="calisthenics", query="rope jumping")
    ids = [item["id"] for item in result["items"]]
    assert "Rope_Jumping" in ids

    curls = search_exercises(environment="calisthenics", query="biceps curl")
    assert all(item["equipment"] != "dumbbell" for item in curls["items"])


def test_home_includes_dumbbell_exercises():
    result = search_exercises(environment="home", query="biceps curl")
    assert any(item["equipment"] == "dumbbell" for item in result["items"])


def test_search_by_muscle_and_image_url(client):
    response = client.get("/api/body/exercises?environment=gym&q=Pushups&muscle=chest")

    assert response.status_code == 200
    body = response.json()
    pushups = next(item for item in body["items"] if item["id"] == "Pushups")
    assert pushups["muscle"] == "chest"
    assert pushups["image_url"].startswith("https://cdn.jsdelivr.net/gh/yuhonas/free-exercise-db@")
    assert "chest" in body["muscles"]


def test_create_list_update_and_delete_template(client, fake_session):
    created = client.post("/api/body/workouts", json=TEMPLATE_PAYLOAD)
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Upper body"
    # The server writes the exercise name from the catalogue.
    assert body["exercises"][0]["name"] == "Pushups"
    assert body["last_performed_on"] is None

    listing = client.get("/api/body/workouts").json()
    assert [row["id"] for row in listing] == [body["id"]]

    updated = client.put(
        f"/api/body/workouts/{body['id']}",
        json={**TEMPLATE_PAYLOAD, "name": "Upper body B"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Upper body B"

    deleted = client.delete(f"/api/body/workouts/{body['id']}")
    assert deleted.status_code == 204
    assert client.get("/api/body/workouts").json() == []


def test_unknown_exercise_is_422_and_timed_template_nulls_series(client):
    bad = client.post(
        "/api/body/workouts",
        json={
            **TEMPLATE_PAYLOAD,
            "exercises": [{"exercise_id": "Nope_Not_Real", "mode": "reps", "sets": 3, "reps": 5}],
        },
    )
    assert bad.status_code == 422

    timed = client.post(
        "/api/body/workouts",
        json={
            "name": "Cardio",
            "environment": "calisthenics",
            "is_timed": True,
            "duration_sec": 1800,
            "exercises": [
                {
                    "exercise_id": "Rope_Jumping",
                    "mode": "reps",
                    "sets": 3,
                    "reps": 100,
                    "duration_sec": None,
                    "weight_kg": 5,
                }
            ],
        },
    )
    assert timed.status_code == 201
    stored = timed.json()["exercises"][0]
    assert stored["sets"] is None
    assert stored["reps"] is None
    assert stored["duration_sec"] is None
    assert stored["weight_kg"] is None


def test_timed_template_without_duration_is_422(client):
    response = client.post(
        "/api/body/workouts",
        json={
            "name": "Cardio",
            "environment": "gym",
            "is_timed": True,
            "exercises": [{"exercise_id": "Pushups", "mode": "reps"}],
        },
    )
    assert response.status_code == 422


def test_template_color_and_icon_round_trip_and_invalid_keys_are_422(client):
    created = client.post(
        "/api/body/workouts",
        json={**TEMPLATE_PAYLOAD, "color_key": "blue", "icon_key": "zap"},
    )
    assert created.status_code == 201
    assert created.json()["color_key"] == "blue"
    assert created.json()["icon_key"] == "zap"

    bad_color = client.post(
        "/api/body/workouts", json={**TEMPLATE_PAYLOAD, "color_key": "pink"}
    )
    assert bad_color.status_code == 422

    bad_icon = client.post(
        "/api/body/workouts", json={**TEMPLATE_PAYLOAD, "icon_key": "rocket"}
    )
    assert bad_icon.status_code == 422

    # Without a choice the keys stay null (no tint, no icon).
    plain = client.post("/api/body/workouts", json=TEMPLATE_PAYLOAD)
    assert plain.json()["color_key"] is None
    assert plain.json()["icon_key"] is None


def test_missing_template_is_404(client):
    from uuid import uuid4

    response = client.put(
        f"/api/body/workouts/{uuid4()}",
        json=TEMPLATE_PAYLOAD,
    )
    assert response.status_code == 404
