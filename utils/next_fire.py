"""Compute next fire date/time for reminders and format for display."""

from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

_MONTHS_GENITIVE_DISPLAY = {
    1: "января", 2: "февраля", 3: "марта", 4: "апреля",
    5: "мая", 6: "июня", 7: "июля", 8: "августа",
    9: "сентября", 10: "октября", 11: "ноября", 12: "декабря",
}

DEFAULT_TZ = ZoneInfo("America/Los_Angeles")

WEEKDAYS_RU = {
    0: "понедельник", 1: "вторник", 2: "среду",
    3: "четверг", 4: "пятницу", 5: "субботу", 6: "воскресенье",
}


def get_next_fire_date(
    reminder: dict[str, Any],
    now: datetime | None = None,
) -> datetime:
    """Compute the next fire datetime for a reminder.

    Args:
        reminder: dict with keys schedule_type, schedule_day,
                  schedule_time ("HH:MM"), reference_date (ISO str, for biweekly)
        now: current datetime (tz-aware); defaults to now in DEFAULT_TZ

    Returns:
        tz-aware datetime of next fire
    """
    if now is None:
        now = datetime.now(DEFAULT_TZ)

    h, m = (int(x) for x in reminder["schedule_time"].split(":"))
    fire_time = time(h, m)
    today = now.date()
    schedule_type = reminder["schedule_type"]
    schedule_day = reminder.get("schedule_day")

    if schedule_type == "daily":
        candidate = datetime.combine(today, fire_time, tzinfo=now.tzinfo)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate

    if schedule_type == "date":
        ref_str = reminder.get("reference_date")
        if not ref_str:
            return datetime.combine(today, fire_time, tzinfo=now.tzinfo)
        target_date = date.fromisoformat(ref_str)
        return datetime.combine(target_date, fire_time, tzinfo=now.tzinfo)

    if schedule_type == "weekly":
        interval_val = reminder.get("interval_val") or 1
        target_weekday = schedule_day  # 0=Mon … 6=Sun
        days_ahead = (target_weekday - today.weekday()) % 7
        candidate_date = today + timedelta(days=days_ahead)

        if interval_val > 1:
            ref_str = reminder.get("reference_date")
            if ref_str:
                ref_date = date.fromisoformat(ref_str)
                weeks_diff = (candidate_date - ref_date).days // 7
                remainder = weeks_diff % interval_val
                if remainder != 0:
                    candidate_date += timedelta(weeks=(interval_val - remainder))

        candidate = datetime.combine(candidate_date, fire_time, tzinfo=now.tzinfo)
        if candidate <= now:
            candidate += timedelta(weeks=interval_val)
        return candidate

    if schedule_type == "monthly":
        interval_val = reminder.get("interval_val") or 1
        target_day = schedule_day
        candidate_date = _next_monthly_date(today, target_day)
        candidate = datetime.combine(candidate_date, fire_time, tzinfo=now.tzinfo)
        if candidate <= now:
            candidate_date = _next_monthly_date(
                today + timedelta(days=1), target_day
            )
            candidate = datetime.combine(candidate_date, fire_time, tzinfo=now.tzinfo)

        if interval_val > 1:
            ref_str = reminder.get("reference_date")
            if ref_str:
                ref_date = date.fromisoformat(ref_str)
                # Compute months difference from reference
                months_diff = (candidate_date.year - ref_date.year) * 12 + (candidate_date.month - ref_date.month)
                remainder = months_diff % interval_val
                if remainder != 0:
                    # Advance to next aligned month
                    advance = interval_val - remainder
                    new_month = candidate_date.month + advance
                    new_year = candidate_date.year + (new_month - 1) // 12
                    new_month = (new_month - 1) % 12 + 1
                    last_day = calendar.monthrange(new_year, new_month)[1]
                    candidate_date = date(new_year, new_month, min(target_day, last_day))
                    candidate = datetime.combine(candidate_date, fire_time, tzinfo=now.tzinfo)

        return candidate

    if schedule_type == "biweekly":
        ref_str = reminder.get("reference_date")
        if not ref_str:
            return datetime.combine(today, fire_time, tzinfo=now.tzinfo)
        ref_date = date.fromisoformat(ref_str)
        target_weekday = ref_date.weekday()

        days_ahead = (target_weekday - today.weekday()) % 7
        candidate_date = today + timedelta(days=days_ahead)
        weeks_diff = (candidate_date - ref_date).days // 7
        if weeks_diff % 2 != 0:
            candidate_date += timedelta(weeks=1)

        candidate = datetime.combine(candidate_date, fire_time, tzinfo=now.tzinfo)
        if candidate <= now:
            candidate += timedelta(weeks=2)
        return candidate

    return datetime.combine(today, fire_time, tzinfo=now.tzinfo)


def _next_monthly_date(from_date: date, target_day: int) -> date:
    """Find the next date on or after from_date whose day == target_day.

    Clamps to last day of month for short months (e.g. day=31 in February → Feb 28/29).
    """
    year, month = from_date.year, from_date.month
    last_day = calendar.monthrange(year, month)[1]
    clamped = min(target_day, last_day)

    if clamped >= from_date.day:
        return date(year, month, clamped)

    month += 1
    if month > 12:
        month = 1
        year += 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(target_day, last_day))


def format_next_fire(dt: datetime) -> str:
    """Format a datetime for display: '15 марта, 09:00'."""
    month_name = _MONTHS_GENITIVE_DISPLAY[dt.month]
    return f"{dt.day} {month_name}, {dt.strftime('%H:%M')}"
