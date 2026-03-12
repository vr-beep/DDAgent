"""Tests for sheet_parser — parse raw sheet rows into reminder dicts."""
import pytest
from bot.services.sheet_parser import parse_sheet_row, SheetParseError


class TestDaily:
    def test_daily_reminder(self):
        # ID, Message, Freq, Interval, Day, Start, Time, Active
        row = ["1", "Good morning!", "daily", "", "", "", "08:00", "TRUE"]
        result = parse_sheet_row(row, row_number=2)
        assert result["sheet_row_id"] == 1
        assert result["name"] == "Good morning!"
        assert result["text"] == "Good morning!"
        assert result["schedule_type"] == "daily"
        assert result["schedule_day"] is None
        assert result["schedule_time"] == "08:00"
        assert result["reference_date"] is None
        assert result.get("active") is not False


class TestWeekly:
    def test_weekly_monday(self):
        row = ["2", "Weekly sync", "weekly", "", "Mon", "", "10:00", "TRUE"]
        result = parse_sheet_row(row, row_number=3)
        assert result["schedule_type"] == "weekly"
        assert result["schedule_day"] == 0  # Mon

    def test_weekly_sunday(self):
        row = ["3", "Sunday rest", "weekly", "", "Sun", "", "18:00", "TRUE"]
        result = parse_sheet_row(row, row_number=4)
        assert result["schedule_day"] == 6

    def test_weekly_all_days(self):
        days = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
        for name, num in days.items():
            row = ["10", "Test", "weekly", "", name, "", "10:00", "TRUE"]
            assert parse_sheet_row(row, row_number=2)["schedule_day"] == num


class TestMonthly:
    def test_monthly_day_15(self):
        row = ["4", "Pay rent", "monthly", "", "15", "", "10:00", "TRUE"]
        result = parse_sheet_row(row, row_number=5)
        assert result["schedule_type"] == "monthly"
        assert result["schedule_day"] == 15


class TestEveryNWeeks:
    def test_biweekly(self):
        row = ["5", "Biweekly cleaning", "weeks", "2", "", "2026-03-01", "09:00", "TRUE"]
        result = parse_sheet_row(row, row_number=6)
        assert result["schedule_type"] == "biweekly"
        assert result["reference_date"] == "2026-03-01"


class TestEveryNMonths:
    def test_every_3_months(self):
        row = ["6", "Quarterly review", "months", "3", "", "2026-01-15", "10:00", "TRUE"]
        result = parse_sheet_row(row, row_number=7)
        assert result["schedule_type"] == "monthly"
        assert result["interval_val"] == 3
        assert result["schedule_day"] is None
        assert result["reference_date"] == "2026-01-15"


class TestOneShot:
    def test_date_type(self):
        row = ["7", "Move out", "date", "", "2026-06-01", "", "12:00", "TRUE"]
        result = parse_sheet_row(row, row_number=8)
        assert result["schedule_type"] == "date"
        assert result["schedule_day"] is None
        assert result["reference_date"] == "2026-06-01"


class TestInactive:
    def test_inactive_row(self):
        row = ["8", "Disabled reminder", "daily", "", "", "", "10:00", "FALSE"]
        result = parse_sheet_row(row, row_number=9)
        assert result["active"] is False

    def test_empty_active_treated_as_active(self):
        row = ["9", "No flag", "daily", "", "", "", "10:00", ""]
        result = parse_sheet_row(row, row_number=10)
        assert result.get("active") is not False


class TestErrors:
    def test_invalid_freq(self):
        row = ["10", "Bad freq", "hourly", "", "", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="Строка 2"):
            parse_sheet_row(row, row_number=2)

    def test_missing_message(self):
        row = ["11", "", "daily", "", "", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="Строка 3"):
            parse_sheet_row(row, row_number=3)

    def test_missing_id(self):
        row = ["", "No ID", "daily", "", "", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="Строка 4"):
            parse_sheet_row(row, row_number=4)

    def test_invalid_weekly_day(self):
        row = ["12", "Bad day", "weekly", "", "Xyz", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="Строка 5"):
            parse_sheet_row(row, row_number=5)
