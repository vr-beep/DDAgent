"""Tests for SheetsClient.build_seed_rows (static, no API)."""
import pytest

from bot.services.sheets_client import SheetsClient


class TestBuildSeedRowsBiweekly:
    def test_biweekly_reminder(self):
        reminders = [{
            "id": 1,
            "name": "Cleaning",
            "schedule_type": "biweekly",
            "schedule_day": 2,  # Wednesday
            "schedule_time": "09:00",
            "reference_date": "2026-03-01",
            "active": 1,
        }]
        rows = SheetsClient.build_seed_rows(reminders)
        assert len(rows) == 1
        row = rows[0]
        # ID, Message, Freq, Interval, Day, Start, Time, Active
        assert row[0] == 1        # ID
        assert row[1] == "Cleaning"  # Message
        assert row[2] == "weeks"  # Freq
        assert row[3] == 2       # Interval
        assert row[4] == "Wed"   # Day = weekday name from schedule_day
        assert row[5] == "2026-03-01"  # Start
        assert row[6] == "09:00"  # Time
        assert row[7] == "TRUE"   # Active


class TestBuildSeedRowsMonthly:
    def test_monthly_reminder(self):
        reminders = [{
            "id": 2,
            "name": "Pay rent",
            "schedule_type": "monthly",
            "schedule_day": 15,
            "schedule_time": "10:00",
            "reference_date": None,
            "active": 1,
        }]
        rows = SheetsClient.build_seed_rows(reminders)
        row = rows[0]
        assert row[0] == 2
        assert row[2] == "monthly"
        assert row[3] == ""       # Interval empty for monthly
        assert row[4] == 15       # Day = schedule_day number


class TestBuildSeedRowsWeekly:
    def test_weekly_reminder(self):
        reminders = [{
            "id": 3,
            "name": "Weekly sync",
            "schedule_type": "weekly",
            "schedule_day": 0,  # Monday
            "schedule_time": "10:00",
            "reference_date": None,
            "active": 1,
        }]
        rows = SheetsClient.build_seed_rows(reminders)
        row = rows[0]
        assert row[0] == 3
        assert row[2] == "weekly"
        assert row[3] == ""
        assert row[4] == "Mon"
        assert row[7] == "TRUE"


class TestBuildSeedRowsDate:
    def test_date_reminder(self):
        reminders = [{
            "id": 4,
            "name": "Move out",
            "schedule_type": "date",
            "schedule_day": None,
            "schedule_time": "12:00",
            "reference_date": "2026-06-01",
            "active": 0,
        }]
        rows = SheetsClient.build_seed_rows(reminders)
        row = rows[0]
        assert row[0] == 4
        assert row[2] == "date"
        assert row[4] == "2026-06-01"  # Day = target_date/reference_date
        assert row[7] == "FALSE"


class TestBuildSeedRowsDaily:
    def test_daily_reminder(self):
        reminders = [{
            "id": 5,
            "name": "Morning check",
            "schedule_type": "daily",
            "schedule_day": None,
            "schedule_time": "08:00",
            "reference_date": None,
            "active": 1,
        }]
        rows = SheetsClient.build_seed_rows(reminders)
        row = rows[0]
        assert row[2] == "daily"
        assert row[3] == ""
        assert row[4] == ""
