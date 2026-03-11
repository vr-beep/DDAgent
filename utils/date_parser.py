"""Russian date parser for natural language input."""

from __future__ import annotations

import re
from datetime import date

_MONTHS_GENITIVE = {
    "января": 1, "янв": 1,
    "февраля": 2, "фев": 2,
    "марта": 3, "мар": 3,
    "апреля": 4, "апр": 4,
    "мая": 5,
    "июня": 6, "июн": 6,
    "июля": 7, "июл": 7,
    "августа": 8, "авг": 8,
    "сентября": 9, "сен": 9, "сент": 9,
    "октября": 10, "окт": 10,
    "ноября": 11, "ноя": 11,
    "декабря": 12, "дек": 12,
}

_DOT_DATE_RE = re.compile(r"^(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?$")


def parse_russian_date(text: str) -> date | None:
    """Parse a Russian-language date string into a date object.

    Supported formats:
        - "15 марта" / "15 мар" — day + Russian month (genitive)
        - "15.03" / "15.03.2026" — dot-separated

    Bare numbers without a month are rejected (returns None).
    If the parsed date is in the past, it rolls forward to next year
    (only for formats without an explicit year).

    Returns None if the input cannot be parsed.
    """
    text = text.strip().lower()
    if not text:
        return None

    today = date.today()

    dot_match = _DOT_DATE_RE.match(text)
    if dot_match:
        day = int(dot_match.group(1))
        month = int(dot_match.group(2))
        year_str = dot_match.group(3)
        year = int(year_str) if year_str else today.year
        try:
            result = date(year, month, day)
        except ValueError:
            return None
        if not year_str and result < today:
            try:
                result = date(today.year + 1, month, day)
            except ValueError:
                return None
        return result

    parts = text.split()
    if len(parts) != 2:
        return None

    try:
        day = int(parts[0])
    except ValueError:
        return None

    month = _MONTHS_GENITIVE.get(parts[1])
    if month is None:
        return None

    year = today.year
    try:
        result = date(year, month, day)
    except ValueError:
        return None

    if result < today:
        try:
            result = date(year + 1, month, day)
        except ValueError:
            return None

    return result
