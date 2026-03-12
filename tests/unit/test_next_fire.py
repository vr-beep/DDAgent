"""Tests for utils.next_fire — next fire date computation."""

from datetime import date, datetime

from utils.next_fire import DEFAULT_TZ, get_next_fire_date

TZ = DEFAULT_TZ


def _dt(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=TZ)


def _reminder(schedule_type, schedule_day=None, schedule_time="10:00", reference_date=None):
    return {
        "schedule_type": schedule_type,
        "schedule_day": schedule_day,
        "schedule_time": schedule_time,
        "reference_date": reference_date,
    }


class TestWeekly:
    def test_fires_on_correct_weekday(self):
        # Wednesday = weekday 2; now is Monday 2026-03-09
        now = _dt(2026, 3, 9, 8, 0)
        r = _reminder("weekly", schedule_day=2)
        result = get_next_fire_date(r, now)
        assert result.weekday() == 2
        assert result.date() == date(2026, 3, 11)

    def test_past_time_today_skips_to_next_week(self):
        # Wednesday 2026-03-11 at 11:00 — past 10:00
        now = _dt(2026, 3, 11, 11, 0)
        r = _reminder("weekly", schedule_day=2, schedule_time="10:00")
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 3, 18)


class TestMonthly:
    def test_fires_on_correct_day(self):
        now = _dt(2026, 3, 1, 8, 0)
        r = _reminder("monthly", schedule_day=5)
        result = get_next_fire_date(r, now)
        assert result.day == 5
        assert result.month == 3

    def test_handles_short_months(self):
        # Feb doesn't have day 31
        now = _dt(2026, 2, 1, 8, 0)
        r = _reminder("monthly", schedule_day=31)
        result = get_next_fire_date(r, now)
        assert result.day == 28  # 2026 is not a leap year
        assert result.month == 2


class TestBiweekly:
    def test_fires_every_other_week(self):
        ref = "2026-03-03"  # Tuesday
        now = _dt(2026, 3, 3, 8, 0)
        r = _reminder("biweekly", reference_date=ref)
        fire1 = get_next_fire_date(r, now)
        assert fire1.date() == date(2026, 3, 3)

        # One week later — should skip to week after
        now2 = _dt(2026, 3, 10, 8, 0)
        fire2 = get_next_fire_date(r, now2)
        assert fire2.date() == date(2026, 3, 17)


class TestDate:
    def test_fires_on_future_date(self):
        now = _dt(2026, 3, 9, 8, 0)
        r = _reminder("date", reference_date="2026-04-15", schedule_time="10:00")
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 4, 15)
        assert result.hour == 10

    def test_fires_on_today(self):
        now = _dt(2026, 3, 9, 8, 0)
        r = _reminder("date", reference_date="2026-03-09", schedule_time="10:00")
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 3, 9)

    def test_past_date_returns_that_date(self):
        now = _dt(2026, 3, 9, 8, 0)
        r = _reminder("date", reference_date="2026-01-01", schedule_time="10:00")
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 1, 1)

    def test_no_reference_date_returns_today(self):
        now = _dt(2026, 3, 9, 8, 0)
        r = _reminder("date", schedule_time="10:00")
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 3, 9)


class TestIntervalWeekly:
    def test_every_3_weeks(self):
        # Reference: 2026-03-02 (Monday), now: 2026-03-09 (Monday, 1 week later)
        # 1 week diff, interval=3 => not aligned => next = 3-0=3 weeks from 3/2 => 2026-03-23
        now = _dt(2026, 3, 9, 8, 0)
        r = {
            "schedule_type": "weekly",
            "schedule_day": 0,  # Monday
            "schedule_time": "10:00",
            "reference_date": "2026-03-02",
            "interval_val": 3,
        }
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 3, 23)

    def test_every_3_weeks_on_aligned_week(self):
        # Reference: 2026-03-02 (Monday), now: 2026-03-23 (Monday, 3 weeks later)
        now = _dt(2026, 3, 23, 8, 0)
        r = {
            "schedule_type": "weekly",
            "schedule_day": 0,
            "schedule_time": "10:00",
            "reference_date": "2026-03-02",
            "interval_val": 3,
        }
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 3, 23)

    def test_interval_1_same_as_regular_weekly(self):
        now = _dt(2026, 3, 9, 8, 0)
        r = {
            "schedule_type": "weekly",
            "schedule_day": 2,  # Wednesday
            "schedule_time": "10:00",
            "reference_date": None,
            "interval_val": 1,
        }
        result = get_next_fire_date(r, now)
        assert result.weekday() == 2
        assert result.date() == date(2026, 3, 11)


class TestIntervalMonthly:
    def test_every_3_months(self):
        # Reference: 2026-01-05, now: 2026-02-01
        # Next monthly on day 5 is Feb 5. Months diff from Jan = 1. 1%3 != 0 => advance 2 months => April 5
        now = _dt(2026, 2, 1, 8, 0)
        r = {
            "schedule_type": "monthly",
            "schedule_day": 5,
            "schedule_time": "10:00",
            "reference_date": "2026-01-05",
            "interval_val": 3,
        }
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 4, 5)

    def test_every_2_months_aligned(self):
        # Reference: 2026-01-05, now: 2026-03-01
        # Next monthly day 5 is Mar 5. Months diff = 2. 2%2 == 0 => aligned
        now = _dt(2026, 3, 1, 8, 0)
        r = {
            "schedule_type": "monthly",
            "schedule_day": 5,
            "schedule_time": "10:00",
            "reference_date": "2026-01-05",
            "interval_val": 2,
        }
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 3, 5)

    def test_interval_1_same_as_regular_monthly(self):
        now = _dt(2026, 3, 1, 8, 0)
        r = {
            "schedule_type": "monthly",
            "schedule_day": 5,
            "schedule_time": "10:00",
            "reference_date": None,
            "interval_val": 1,
        }
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 3, 5)


class TestDaily:
    def test_fires_tomorrow_if_past_time(self):
        now = _dt(2026, 3, 9, 11, 0)
        r = _reminder("daily", schedule_time="10:00")
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 3, 10)

    def test_fires_today_if_before_time(self):
        now = _dt(2026, 3, 9, 8, 0)
        r = _reminder("daily", schedule_time="10:00")
        result = get_next_fire_date(r, now)
        assert result.date() == date(2026, 3, 9)
