"""Tests for utils.date_parser — Russian date parsing."""

from datetime import date
from unittest.mock import patch

from utils.date_parser import parse_russian_date

# Pin "today" so tests are deterministic
FIXED_TODAY = date(2026, 3, 11)


def _parse(text):
    with patch("utils.date_parser.date") as mock_date:
        mock_date.today.return_value = FIXED_TODAY
        mock_date.side_effect = lambda *a, **kw: date(*a, **kw)
        return parse_russian_date(text)


class TestRussianMonthNames:
    def test_full_month(self):
        assert _parse("15 марта") == date(2026, 3, 15)

    def test_abbreviated_month(self):
        assert _parse("1 янв") == date(2027, 1, 1)  # past → rolls to next year

    def test_various_months(self):
        assert _parse("20 августа") == date(2026, 8, 20)
        assert _parse("5 декабря") == date(2026, 12, 5)


class TestDotFormat:
    def test_day_month(self):
        assert _parse("15.03") == date(2026, 3, 15)

    def test_day_month_year(self):
        assert _parse("15.03.2026") == date(2026, 3, 15)

    def test_past_date_without_year_rolls_forward(self):
        assert _parse("01.01") == date(2027, 1, 1)


class TestPastDateRollover:
    def test_past_russian_date_rolls_to_next_year(self):
        # March 1 is before March 11
        assert _parse("1 марта") == date(2027, 3, 1)


class TestInvalidInput:
    def test_empty_string(self):
        assert _parse("") is None

    def test_bare_number(self):
        assert _parse("15") is None

    def test_unknown_word(self):
        assert _parse("15 foobar") is None

    def test_invalid_day(self):
        assert _parse("32.01") is None
