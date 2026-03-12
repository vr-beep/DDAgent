"""Parse raw Google Sheets rows into reminder dicts for upsert_from_sheet."""

from typing import Any, Optional

# Sheet columns: ID, Message, Freq, Interval, Day, Start, Time, Active
COL_ID = 0
COL_MESSAGE = 1
COL_FREQ = 2
COL_INTERVAL = 3
COL_DAY = 4
COL_START = 5
COL_TIME = 6
COL_ACTIVE = 7

VALID_FREQS = {"daily", "weekly", "monthly", "weeks", "months", "date"}

DAY_NAMES = {
    "Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3,
    "Fri": 4, "Sat": 5, "Sun": 6,
}


class SheetParseError(Exception):
    """Raised when a sheet row cannot be parsed."""


def _cell(row: list[str], index: int) -> str:
    """Get a cell value, returning empty string if out of bounds."""
    if index < len(row):
        return row[index].strip()
    return ""


def parse_sheet_row(row: list[str], row_number: int) -> dict[str, Any]:
    """Parse a raw sheet row into a dict suitable for ReminderRepository.upsert_from_sheet.

    Args:
        row: List of string cell values.
        row_number: 1-based row number in the sheet (for error messages).

    Returns:
        Dict with keys: sheet_row_id, name, text, schedule_type, schedule_day,
        schedule_time, reference_date, and optionally active.

    Raises:
        SheetParseError: If the row is invalid.
    """
    raw_id = _cell(row, COL_ID)
    if not raw_id:
        raise SheetParseError(f"Строка {row_number}: отсутствует ID")

    try:
        sheet_row_id = int(raw_id)
    except ValueError:
        raise SheetParseError(f"Строка {row_number}: ID должен быть числом, получено '{raw_id}'")

    message = _cell(row, COL_MESSAGE)
    if not message:
        raise SheetParseError(f"Строка {row_number}: отсутствует сообщение")

    freq = _cell(row, COL_FREQ).lower()
    if freq not in VALID_FREQS:
        raise SheetParseError(f"Строка {row_number}: неизвестная частота '{freq}'")

    interval = _cell(row, COL_INTERVAL)
    day = _cell(row, COL_DAY)
    start = _cell(row, COL_START)
    time_val = _cell(row, COL_TIME) or "10:00"
    active_str = _cell(row, COL_ACTIVE).upper()

    result: dict[str, Any] = {
        "sheet_row_id": sheet_row_id,
        "name": message,
        "text": message,
        "schedule_type": None,
        "schedule_day": None,
        "schedule_time": time_val,
        "reference_date": None,
    }

    if active_str in ("FALSE", "NO", "НЕТ", "0"):
        result["active"] = False

    if freq == "daily":
        result["schedule_type"] = "daily"

    elif freq == "weekly":
        if day not in DAY_NAMES:
            raise SheetParseError(
                f"Строка {row_number}: неизвестный день недели '{day}'"
            )
        result["schedule_type"] = "weekly"
        result["schedule_day"] = DAY_NAMES[day]

    elif freq == "monthly":
        try:
            result["schedule_day"] = int(day)
        except (ValueError, TypeError):
            raise SheetParseError(
                f"Строка {row_number}: день месяца должен быть числом, получено '{day}'"
            )
        result["schedule_type"] = "monthly"

    elif freq == "weeks":
        interval_val = int(interval) if interval else 2
        if interval_val == 2:
            result["schedule_type"] = "biweekly"
        else:
            result["schedule_type"] = "weekly"
            result["interval_val"] = interval_val
        result["reference_date"] = start or None

    elif freq == "months":
        interval_val = int(interval) if interval else 1
        result["schedule_type"] = "monthly"
        result["interval_val"] = interval_val
        result["reference_date"] = start or None

    elif freq == "date":
        result["schedule_type"] = "date"
        result["reference_date"] = day or None

    return result
