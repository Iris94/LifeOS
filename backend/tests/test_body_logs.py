TEMPLATE_PAYLOAD = {
    "name": "Upper body",
    "environment": "home",
    "is_timed": False,
    "exercises": [
        {"exercise_id": "Pushups", "mode": "reps", "sets": 3, "reps": 12},
        {
            "exercise_id": "Incline_Inner_Biceps_Curl",
            "mode": "reps",
            "sets": 2,
            "reps": 10,
            "weight_kg": 8,
        },
    ],
}

LOG_PAYLOAD = {
    "performed_on": "2026-12-14",
    "duration_sec": 2400,
    "notes": "Felt strong",
    "exercises": [
        {
            "exercise_id": "Pushups",
            "sets": [{"reps": 15}, {"reps": 12}, {"reps": 0}],
        },
        {
            "exercise_id": "Incline_Inner_Biceps_Curl",
            "sets": [{"reps": 10, "weight_kg": 9}, {"reps": 8, "weight_kg": 9}],
        },
    ],
}


def _make_template(client) -> dict:
    return client.post("/api/body/workouts", json=TEMPLATE_PAYLOAD).json()


def test_log_workout_copies_template_and_stores_real_sets(client):
    template = _make_template(client)

    response = client.post(f"/api/body/workouts/{template['id']}/logs", json=LOG_PAYLOAD)

    assert response.status_code == 201
    body = response.json()
    assert body["workout_name"] == "Upper body"
    assert body["template_id"] == template["id"]
    assert body["exercises"][0]["sets"] == [
        {"reps": 15, "duration_sec": None, "weight_kg": None},
        {"reps": 12, "duration_sec": None, "weight_kg": None},
        {"reps": 0, "duration_sec": None, "weight_kg": None},
    ]
    assert body["exercises"][1]["sets"][0]["weight_kg"] == 9


def test_log_snapshots_color_and_icon_from_the_template(client):
    template = client.post(
        "/api/body/workouts",
        json={**TEMPLATE_PAYLOAD, "color_key": "blue", "icon_key": "zap"},
    ).json()
    log = client.post(
        f"/api/body/workouts/{template['id']}/logs", json=LOG_PAYLOAD
    ).json()
    assert log["color_key"] == "blue"
    assert log["icon_key"] == "zap"

    # Recolouring the template afterwards does not rewrite history.
    client.put(
        f"/api/body/workouts/{template['id']}",
        json={**TEMPLATE_PAYLOAD, "color_key": "red", "icon_key": "flame"},
    )
    listing = client.get("/api/body/workout-logs").json()
    assert listing["items"][0]["color_key"] == "blue"
    assert listing["items"][0]["icon_key"] == "zap"


def test_changed_exercise_list_is_422(client):
    template = _make_template(client)
    swapped = {
        **LOG_PAYLOAD,
        "exercises": list(reversed(LOG_PAYLOAD["exercises"])),
    }

    response = client.post(f"/api/body/workouts/{template['id']}/logs", json=swapped)

    assert response.status_code == 422


def test_timed_log_without_duration_is_422(client):
    template = client.post(
        "/api/body/workouts",
        json={
            "name": "Cardio",
            "environment": "calisthenics",
            "is_timed": True,
            "duration_sec": 1800,
            "exercises": [{"exercise_id": "Rope_Jumping", "mode": "reps"}],
        },
    ).json()

    response = client.post(
        f"/api/body/workouts/{template['id']}/logs",
        json={
            "performed_on": "2026-12-14",
            "exercises": [{"exercise_id": "Rope_Jumping", "sets": [{"reps": 100}]}],
        },
    )

    assert response.status_code == 422


def test_update_and_delete_log(client):
    template = _make_template(client)
    log = client.post(
        f"/api/body/workouts/{template['id']}/logs", json=LOG_PAYLOAD
    ).json()

    changed = {
        **LOG_PAYLOAD,
        "notes": "Updated",
        "exercises": [
            {"exercise_id": "Pushups", "sets": [{"reps": 20}]},
            LOG_PAYLOAD["exercises"][1],
        ],
    }
    updated = client.put(f"/api/body/workout-logs/{log['id']}", json=changed)
    assert updated.status_code == 200
    assert updated.json()["notes"] == "Updated"
    assert updated.json()["exercises"][0]["sets"] == [
        {"reps": 20, "duration_sec": None, "weight_kg": None}
    ]

    deleted = client.delete(f"/api/body/workout-logs/{log['id']}")
    assert deleted.status_code == 204
    assert client.get("/api/body/workout-logs").json()["total"] == 0


def test_deleting_template_keeps_history(client):
    template = _make_template(client)
    client.post(f"/api/body/workouts/{template['id']}/logs", json=LOG_PAYLOAD)

    client.delete(f"/api/body/workouts/{template['id']}")

    listing = client.get("/api/body/workout-logs").json()
    assert listing["total"] == 1
    assert listing["items"][0]["workout_name"] == "Upper body"
    assert listing["items"][0]["template_id"] is None


def test_logs_are_paginated_newest_first(client):
    template = _make_template(client)
    for day in ("2026-12-10", "2026-12-12", "2026-12-11"):
        client.post(
            f"/api/body/workouts/{template['id']}/logs",
            json={**LOG_PAYLOAD, "performed_on": day},
        )

    first_page = client.get("/api/body/workout-logs?limit=2&offset=0").json()
    assert first_page["total"] == 3
    assert [row["performed_on"] for row in first_page["items"]] == [
        "2026-12-12",
        "2026-12-11",
    ]

    second_page = client.get("/api/body/workout-logs?limit=2&offset=2").json()
    assert [row["performed_on"] for row in second_page["items"]] == ["2026-12-10"]
