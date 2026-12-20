import asyncio
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.models.agent import Agent
from app.models.finance_transaction import FinanceTransaction
from app.models.goal import Goal
from app.models.schedule_event import ScheduleEvent
from app.models.workout_log import WorkoutLog
from app.services.body.errors import BodyValidationError
from app.services.body.progress import get_progress, set_progress_focus
from app.services.body.reviews import collect_body_facts


def _log(fake_session, performed_on, *, duration_sec=None, exercises=None):
    log = WorkoutLog(
        workout_name="Upper body",
        environment="home",
        is_timed=False,
        performed_on=performed_on,
        duration_sec=duration_sec,
        exercises=exercises or [],
        created_by="user",
    )
    fake_session.add(log)
    return log


def _reps_exercise(exercise_id, reps_values):
    return {
        "exercise_id": exercise_id,
        "name": exercise_id,
        "mode": "reps",
        "sets": [
            {"reps": value, "duration_sec": None, "weight_kg": None}
            for value in reps_values
        ],
    }


def test_week_starts_monday_and_year_boundary_buckets(fake_session):
    _log(fake_session, date(2026, 12, 28))  # Monday
    _log(fake_session, date(2027, 1, 3))  # Sunday of the same week
    _log(fake_session, date(2027, 1, 4))  # next Monday

    result = asyncio.run(
        get_progress(fake_session, "workouts", weeks=2, today=date(2027, 1, 6))
    )

    assert result["points"] == [
        {"week_start": date(2026, 12, 28), "value": 2},
        {"week_start": date(2027, 1, 4), "value": 1},
    ]
    # Only two weeks exist, so the previous-4 window is empty.
    assert result["comparison"] == {"current": 3, "previous": 0, "change_pct": None}


def test_minutes_count_missing_durations_separately(fake_session):
    _log(fake_session, date(2026, 12, 14), duration_sec=1800)
    _log(fake_session, date(2026, 12, 15), duration_sec=None)
    _log(fake_session, date(2026, 12, 16), duration_sec=3600)

    result = asyncio.run(
        get_progress(fake_session, "minutes", weeks=1, today=date(2026, 12, 16))
    )

    assert result["points"][0]["value"] == 90
    assert result["missing_duration"] == 1


def test_reps_sums_every_set(fake_session):
    _log(
        fake_session,
        date(2026, 12, 14),
        exercises=[_reps_exercise("Pushups", [10, 8]), _reps_exercise("Squats", [5])],
    )

    result = asyncio.run(
        get_progress(fake_session, "reps", weeks=1, today=date(2026, 12, 16))
    )

    assert result["points"][0]["value"] == 23


def test_best_set_keeps_empty_weeks_empty_and_compares_maxima(fake_session):
    today = date(2027, 1, 6)  # Wednesday; its Monday is 2027-01-04
    current_monday = date(2027, 1, 4)
    # Previous 4 weeks: best 10. Last 4 weeks: best 20, two weeks empty.
    _log(fake_session, current_monday - timedelta(weeks=7), exercises=[_reps_exercise("Pushups", [10])])
    _log(fake_session, current_monday - timedelta(weeks=1), exercises=[_reps_exercise("Pushups", [20, 12])])
    _log(fake_session, current_monday, exercises=[_reps_exercise("Squats", [99])])

    result = asyncio.run(
        get_progress(
            fake_session, "best_set", weeks=8, exercise_id="Pushups", today=today
        )
    )

    values = [point["value"] for point in result["points"]]
    assert values[0] == 10
    assert values[4] is None  # squats only — no Pushups this week
    assert values[6] == 20
    assert values[7] is None  # current week has only the squats log
    assert result["comparison"] == {"current": 20, "previous": 10, "change_pct": 100.0}


def test_best_set_without_exercise_is_rejected(client, fake_session):
    response = client.get("/api/body/progress?metric=best_set&weeks=8")
    assert response.status_code == 422

    with pytest.raises(BodyValidationError):
        asyncio.run(get_progress(fake_session, "best_set", exercise_id=None))


def test_set_progress_focus_writes_a_report_and_surfaces_as_focus(fake_session):
    agent = Agent(
        slug="body-coach",
        name="Body Coach",
        role="worker",
        domain="body",
        instructions="Coach.",
        allowed_tools=[],
        is_active=True,
    )
    fake_session.add(agent)

    report = asyncio.run(
        set_progress_focus(fake_session, agent, "reps", None, "Push volume is up.")
    )
    assert report.domain == "body"
    assert report.payload == {
        "kind": "progress_focus",
        "metric": "reps",
        "exercise_id": None,
    }

    result = asyncio.run(
        get_progress(fake_session, "workouts", weeks=1, today=date(2026, 12, 16))
    )
    assert result["focus"] == {"note": "Push volume is up.", "agent": "Body Coach"}


def test_body_facts_include_tagged_finances_goals_and_schedule(fake_session):
    fake_session.add(
        FinanceTransaction(
            type="expense",
            kind="subscription",
            status="completed",
            title="Gym membership",
            notes="",
            amount_bam=Decimal("50.00"),
            occurred_at=datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc),
            domain="body",
            source="manual",
        )
    )
    fake_session.add(
        FinanceTransaction(
            type="expense",
            status="completed",
            title="Groceries",
            notes="",
            amount_bam=Decimal("80.00"),
            occurred_at=datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc),
            domain=None,
            source="manual",
        )
    )
    fake_session.add(
        Goal(
            title="Gain 5kg muscle",
            text="By end of summer.",
            domain="body",
            target_date=date(2027, 8, 31),
            target_amount_bam=None,
            finance_note="",
            status="active",
        )
    )
    fake_session.add(
        ScheduleEvent(
            title="Physio check",
            event_date=date(2026, 12, 20),
            kind="appointment",
            yearly=False,
            remind_before_days=1,
            notes="",
            domain="body",
            amount_bam=None,
        )
    )

    facts = asyncio.run(
        collect_body_facts(
            fake_session,
            date(2026, 12, 14),
            date(2026, 12, 20),
            date(2026, 12, 7),
            date(2026, 12, 13),
        )
    )

    tagged = facts["finances_tagged_body"]
    assert tagged["spent_this_period_bam"] == 50.0
    assert [r["title"] for r in tagged["rows"]] == ["Gym membership"]
    assert [g["title"] for g in facts["active_goals"]] == ["Gain 5kg muscle"]
    assert facts["active_goals"][0]["target_date"] == "2027-08-31"
    assert facts["scheduled_body_events"] == [
        {"title": "Physio check", "next_date": "2026-12-20", "kind": "appointment"}
    ]


def test_progress_endpoint_shape(client):
    response = client.get("/api/body/progress?metric=workouts&weeks=8")

    assert response.status_code == 200
    body = response.json()
    assert body["metric"] == "workouts"
    assert body["unit"] == "workouts"
    assert len(body["points"]) == 8
    assert body["focus"] is None
