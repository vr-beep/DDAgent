"""Tests for sheet_parser — parse raw sheet rows into reminder dicts."""
import pytest
from bot.services.sheet_parser import parse_sheet_row, SheetParseError


class TestDaily:
    def test_daily_reminder(self):
        # Тип, Сообщение, День, Дата, Время, Активно
        row = ["Ежедневно", "Good morning!", "", "", "08:00", "TRUE"]
        result = parse_sheet_row(row, row_number=2)
        assert result["sheet_row_id"] == 2
        assert result["name"] == "Good morning!"
        assert result["text"] == "Good morning!"
        assert result["schedule_type"] == "daily"
        assert result["schedule_day"] is None
        assert result["schedule_time"] == "08:00"
        assert result["reference_date"] is None
        assert result.get("active") is not False


class TestWeekly:
    def test_weekly_monday(self):
        row = ["Еженедельно", "Weekly sync", "Mon", "", "10:00", "TRUE"]
        result = parse_sheet_row(row, row_number=3)
        assert result["schedule_type"] == "weekly"
        assert result["schedule_day"] == 0  # Mon

    def test_weekly_sunday(self):
        row = ["Еженедельно", "Sunday rest", "Sun", "", "18:00", "TRUE"]
        result = parse_sheet_row(row, row_number=4)
        assert result["schedule_day"] == 6

    def test_weekly_all_days(self):
        days = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
        for name, num in days.items():
            row = ["Еженедельно", "Test", name, "", "10:00", "TRUE"]
            assert parse_sheet_row(row, row_number=2)["schedule_day"] == num


class TestMonthly:
    def test_monthly_day_15(self):
        row = ["Ежемесячно", "Pay rent", "15", "", "10:00", "TRUE"]
        result = parse_sheet_row(row, row_number=5)
        assert result["schedule_type"] == "monthly"
        assert result["schedule_day"] == 15


class TestBiweekly:
    def test_biweekly(self):
        row = ["Раз в 2 недели", "Biweekly cleaning", "Tue", "", "09:00", "TRUE"]
        result = parse_sheet_row(row, row_number=6)
        assert result["schedule_type"] == "biweekly"
        assert result["schedule_day"] == 1  # Tue

    def test_biweekly_with_start_date(self):
        row = ["Раз в 2 недели", "Cleaning", "Tue", "2026-03-10", "09:00", "TRUE"]
        result = parse_sheet_row(row, row_number=6)
        assert result["schedule_type"] == "biweekly"
        assert result["schedule_day"] == 1
        assert result["reference_date"] == "2026-03-10"


class TestOneShot:
    def test_date_type(self):
        row = ["Разово", "Move out", "", "2026-06-01", "12:00", "TRUE"]
        result = parse_sheet_row(row, row_number=8)
        assert result["schedule_type"] == "date"
        assert result["schedule_day"] is None
        assert result["reference_date"] == "2026-06-01"


class TestInactive:
    def test_inactive_row(self):
        row = ["Ежедневно", "Disabled reminder", "", "", "10:00", "FALSE"]
        result = parse_sheet_row(row, row_number=9)
        assert result["active"] is False

    def test_empty_active_treated_as_active(self):
        row = ["Ежедневно", "No flag", "", "", "10:00", ""]
        result = parse_sheet_row(row, row_number=10)
        assert result.get("active") is not False


class TestErrors:
    def test_invalid_type(self):
        row = ["Почасово", "Bad type", "", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="неизвестный тип"):
            parse_sheet_row(row, row_number=2)

    def test_missing_message(self):
        row = ["Ежедневно", "", "", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="сообщение"):
            parse_sheet_row(row, row_number=3)

    def test_missing_type(self):
        row = ["", "No type", "", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="тип"):
            parse_sheet_row(row, row_number=4)

    def test_invalid_weekly_day(self):
        row = ["Еженедельно", "Bad day", "Xyz", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="день недели"):
            parse_sheet_row(row, row_number=5)

    def test_monthly_bad_day(self):
        row = ["Ежемесячно", "Bad day", "abc", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="число"):
            parse_sheet_row(row, row_number=6)

    def test_date_missing_day(self):
        row = ["Разово", "No date", "", "", "10:00", "TRUE"]
        with pytest.raises(SheetParseError, match="дата"):
            parse_sheet_row(row, row_number=7)
