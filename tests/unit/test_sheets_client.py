"""Tests for SheetsClient.build_seed_rows (static, no API)."""
from bot.services.sheets_client import SheetsClient


class TestBuildSeedRowsBiweekly:
    def test_biweekly_reminder(self):
        reminders = [{
            "id": 1,
            "name": "Cleaning",
            "text": "Сегодня уборка!",
            "schedule_type": "biweekly",
            "schedule_day": 2,  # Wednesday
            "schedule_time": "09:00",
            "reference_date": "2026-03-01",
            "active": 1,
        }]
        rows = SheetsClient.build_seed_rows(reminders)
        assert len(rows) == 1
        row = rows[0]
        # Тип, Сообщение, День, Дата, Время, Активно
        assert row[0] == "Раз в 2 недели"
        assert row[1] == "Сегодня уборка!"
        assert row[2] == "Wed"
        assert row[3] == "2026-03-01"
        assert row[4] == "09:00"
        assert row[5] == "TRUE"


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
        assert row[0] == "Ежемесячно"
        assert row[2] == "15"
        assert row[3] == ""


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
        assert row[0] == "Еженедельно"
        assert row[2] == "Mon"
        assert row[3] == ""
        assert row[5] == "TRUE"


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
        assert row[0] == "Разово"
        assert row[2] == ""
        assert row[3] == "2026-06-01"
        assert row[5] == "FALSE"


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
        assert row[0] == "Ежедневно"
        assert row[2] == ""
        assert row[3] == ""
