"""Cadence maths for hunts (pure functions, no database).

A hunt carries its own schedule spec; the daily hunt tick asks here
whether it is due. Presets in the UI (every day / every 2nd day /
weekly / on the 15th...) all compile down to this one spec.
"""

from datetime import date, datetime, time, timedelta, timezone

from app.services.finances.dates import LOCAL_TZ

# Rough length of one cycle, for retention maths.
CYCLE_DAYS = {"once": 1, "daily": 1, "interval": None, "weekly": 7, "monthly_day": 30}


def cycle_days(schedule_kind: str, interval_days: int) -> int:
    if schedule_kind == "interval":
        return max(1, interval_days)
    return CYCLE_DAYS[schedule_kind]


def _monthly_on_or_after(month_day: int, base: date) -> date:
    if base.day <= month_day:
        return base.replace(day=month_day)
    year, month = (base.year + 1, 1) if base.month == 12 else (base.year, base.month + 1)
    return date(year, month, month_day)


def _weekly_on_or_after(weekday: int, base: date) -> date:
    delta = (weekday - base.weekday()) % 7
    return base + timedelta(days=delta)


def first_due_on_or_after(schedule_kind: str, interval_days: int, weekday: int | None, month_day: int, base: date) -> date:
    """The first due date at or after ``base`` (used when a hunt is
    created or its schedule changes). A one-time hunt always waits for the
    coming night, so the user can still correct it."""
    if schedule_kind == "once":
        return base + timedelta(days=1)
    if schedule_kind in ("daily", "interval"):
        return base
    if schedule_kind == "weekly":
        return _weekly_on_or_after(weekday or 0, base)
    return _monthly_on_or_after(month_day, base)


def next_due_after(schedule_kind: str, interval_days: int, weekday: int | None, month_day: int, ran_on: date) -> date:
    """The next due date strictly after a run on ``ran_on``. A one-time
    hunt has none: it is done after its run (see work._finish)."""
    if schedule_kind == "daily":
        return ran_on + timedelta(days=1)
    if schedule_kind == "interval":
        return ran_on + timedelta(days=max(1, interval_days))
    if schedule_kind == "weekly":
        return _weekly_on_or_after(weekday or 0, ran_on + timedelta(days=1))
    return _monthly_on_or_after(month_day, ran_on + timedelta(days=1))


def as_datetime(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=LOCAL_TZ).astimezone(timezone.utc)


def is_due(next_due_at: datetime | None, today: date) -> bool:
    if next_due_at is None:
        return True
    due = next_due_at.astimezone(LOCAL_TZ).date()
    return due <= today


def retention_days(schedule_kind: str, interval_days: int) -> int:
    """Entries not seen for this long go stale (snippet/contacts stripped)."""
    return max(90, 6 * cycle_days(schedule_kind, interval_days))


def run_cap(schedule_kind: str) -> int:
    """Searches one run may spend, by cadence (the daily provider caps in
    research still apply on top)."""
    return {"once": 6, "daily": 2, "interval": 3, "weekly": 4, "monthly_day": 6}[schedule_kind]
