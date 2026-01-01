"""Unit tests for calendar service."""

from datetime import date

import pytest

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from bot.services.calendar_service import CalendarService


class TestCleaningTuesdays:
    """Tests for cleaning Tuesday calculations."""

    @pytest.fixture
    def calendar(self) -> CalendarService:
        """Create calendar service with reference date 2025-01-14."""
        return CalendarService(reference_date=date(2025, 1, 14))

    def test_cleaning_tuesdays_jan_2025(self, calendar: CalendarService):
        """Test cleaning Tuesdays for January 2025."""
        result = calendar.get_cleaning_tuesdays(2025, 1)

        # Reference is Jan 14, so Jan has: 14, 28
        expected = [date(2025, 1, 14), date(2025, 1, 28)]
        assert result == expected

    def test_cleaning_tuesdays_feb_2025(self, calendar: CalendarService):
        """Test cleaning Tuesdays for February 2025."""
        result = calendar.get_cleaning_tuesdays(2025, 2)

        # Continuing from Jan 28: Feb 11, 25
        expected = [date(2025, 2, 11), date(2025, 2, 25)]
        assert result == expected

    def test_cleaning_count_matches_dates(self, calendar: CalendarService):
        """Test that count matches number of dates."""
        for month in range(1, 13):
            dates = calendar.get_cleaning_tuesdays(2025, month)
            count = calendar.get_cleaning_count(2025, month)
            assert count == len(dates)

    def test_reference_date_far_past(self):
        """Test that old reference date still works."""
        # Reference from 100 weeks ago
        old_ref = date(2023, 1, 10)  # A Tuesday
        calendar = CalendarService(reference_date=old_ref)

        # Should still calculate correctly
        result = calendar.get_cleaning_tuesdays(2025, 1)
        assert len(result) >= 1
        assert all(d.weekday() == 1 for d in result)  # All Tuesdays


class TestWednesdays:
    """Tests for Wednesday calculations (garbage duty)."""

    @pytest.fixture
    def calendar(self) -> CalendarService:
        """Create calendar service."""
        return CalendarService(reference_date=date(2025, 1, 14))

    def test_wednesdays_jan_2025(self, calendar: CalendarService):
        """Test Wednesdays in January 2025."""
        result = calendar.get_wednesdays(2025, 1)

        # Jan 2025 Wednesdays: 1, 8, 15, 22, 29
        expected = [
            date(2025, 1, 1),
            date(2025, 1, 8),
            date(2025, 1, 15),
            date(2025, 1, 22),
            date(2025, 1, 29),
        ]
        assert result == expected

    def test_wednesdays_feb_2025(self, calendar: CalendarService):
        """Test Wednesdays in February 2025."""
        result = calendar.get_wednesdays(2025, 2)

        # Feb 2025 Wednesdays: 5, 12, 19, 26
        expected = [
            date(2025, 2, 5),
            date(2025, 2, 12),
            date(2025, 2, 19),
            date(2025, 2, 26),
        ]
        assert result == expected

    def test_all_wednesdays(self, calendar: CalendarService):
        """Test that all returned dates are Wednesdays."""
        for month in range(1, 13):
            wednesdays = calendar.get_wednesdays(2025, month)
            assert all(d.weekday() == 2 for d in wednesdays)


class TestCleaningAmount:
    """Tests for cleaning amount calculations."""

    def test_calculate_cleaning_amount(self):
        """Test cleaning amount calculation."""
        calendar = CalendarService(reference_date=date(2025, 1, 14))

        # 2 cleanings × $50 = $100 = 10000 cents
        amount = calendar.calculate_cleaning_amount(2025, 1, 5000)
        count = calendar.get_cleaning_count(2025, 1)

        assert amount == count * 5000


class TestDateHelpers:
    """Tests for date helper methods."""

    @pytest.fixture
    def calendar(self) -> CalendarService:
        """Create calendar service."""
        return CalendarService(reference_date=date(2025, 1, 14))

    def test_last_day_of_month(self, calendar: CalendarService):
        """Test last day of month calculation."""
        assert calendar.get_last_day_of_month(2025, 1) == date(2025, 1, 31)
        assert calendar.get_last_day_of_month(2025, 2) == date(2025, 2, 28)
        assert calendar.get_last_day_of_month(2024, 2) == date(2024, 2, 29)  # Leap year
        assert calendar.get_last_day_of_month(2025, 12) == date(2025, 12, 31)

    def test_next_month(self, calendar: CalendarService):
        """Test next month calculation."""
        assert calendar.get_next_month(2025, 1) == (2025, 2)
        assert calendar.get_next_month(2025, 12) == (2026, 1)
        assert calendar.get_next_month(2025, 6) == (2025, 7)
