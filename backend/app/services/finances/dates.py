"""Finance days and months follow the local calendar, never UTC: a payment
at 00:30 on the 1st belongs to the new month."""

import calendar
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Europe/Sarajevo")


def local_today() -> date:
    return datetime.now(LOCAL_TZ).date()


def as_local(value: datetime) -> datetime:
    """A value without an offset already is local time."""
    return value.replace(tzinfo=LOCAL_TZ) if value.tzinfo is None else value.astimezone(LOCAL_TZ)


def day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=LOCAL_TZ)


def month_of(value: date | datetime) -> str:
    if isinstance(value, datetime):
        value = as_local(value)
    return f"{value.year:04d}-{value.month:02d}"


def first_day(month: str) -> date:
    return date.fromisoformat(f"{month}-01")


def shift_month(month: str, by: int) -> str:
    index = int(month[:4]) * 12 + int(month[5:7]) - 1 + by
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def last_day(month: str) -> date:
    return first_day(shift_month(month, 1)) - timedelta(days=1)


def day_in_month(month: str, day: int) -> date:
    """That day of the month, or the last one when the month is shorter."""
    start = first_day(month)
    return start.replace(day=min(day, calendar.monthrange(start.year, start.month)[1]))


def month_label(month: str) -> str:
    return f"{calendar.month_name[int(month[5:7])]} {month[:4]}"
