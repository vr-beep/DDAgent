"""Parse raw Google Sheets rows into reminder dicts for upsert_from_sheet."""

from typing import Any

# Sheet columns: Тип, Сообщение, День, Дата, Время, Активно
COL_TYPE = 0
COL_MESSAGE = 1
COL_DAY = 2
COL_DATE = 3
COL_TIME = 4
COL_ACTIVE = 5

# Mapping from Russian type names to internal schedule types
TYPE_MAP = {
    "ежедневно": "daily",
    "еженедельно": "weekly",
    "раз в 2 недели": "biweekly",
    "ежемесячно": "monthly",
    "разово": "date",
}

DAY_NAMES = {
    "Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3,
    "Fri": 4, "Sat": 5, "Sun": 6,
}


class SheetParseError(Exception):
    """Raised when a sheet row cannot be parsed."""


def _cell(row: list, index: int) -> str:
    """Get a cell value, returning empty string if out of bounds."""
    if index < len(row):
        return row[index].strip()
    return ""


def parse_sheet_row(row: list, row_number: int) -> dict:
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
    type_str = _cell(row, COL_TYPE).lower()
    if not type_str:
        raise SheetParseError(f"Строка {row_number}: отсутствует тип")

    if type_str not in TYPE_MAP:
        valid = ", ".join(TYPE_MAP.keys())
        raise SheetParseError(
            f"Строка {row_number}: неизвестный тип '{type_str}'. "
            f"Допустимые: {valid}"
        )

    message = _cell(row, COL_MESSAGE)
    if not message:
        raise SheetParseError(f"Строка {row_number}: отсутствует сообщение")

    day = _cell(row, COL_DAY)
    date_val = _cell(row, COL_DATE)
    time_val = _cell(row, COL_TIME) or "10:00"
    active_str = _cell(row, COL_ACTIVE).upper()

    schedule_type = TYPE_MAP[type_str]

    # Use row number as sheet_row_id (no ID column)
    result: dict[str, Any] = {
        "sheet_row_id": row_number,
        "name": message,
        "text": message,
        "schedule_type": schedule_type,
        "schedule_day": None,
        "schedule_time": time_val,
        "reference_date": None,
    }

    if active_str in ("FALSE", "NO", "НЕТ", "0"):
        result["active"] = False

    if schedule_type == "daily":
        pass

    elif schedule_type == "weekly":
        if day not in DAY_NAMES:
            raise SheetParseError(
                f"Строка {row_number}: для еженедельного нужен день недели "
                f"(Mon-Sun), получено '{day}'"
            )
        result["schedule_day"] = DAY_NAMES[day]

    elif schedule_type == "biweekly":
        if day not in DAY_NAMES:
            raise SheetParseError(
                f"Строка {row_number}: для раз в 2 недели нужен день недели "
                f"(Mon-Sun), получено '{day}'"
            )
        result["schedule_day"] = DAY_NAMES[day]

    elif schedule_type == "monthly":
        try:
            result["schedule_day"] = int(day)
        except (ValueError, TypeError):
            raise SheetParseError(
                f"Строка {row_number}: для ежемесячного нужно число (1-31), "
                f"получено '{day}'"
            )

    elif schedule_type == "date":
        if not date_val:
            raise SheetParseError(
                f"Строка {row_number}: для разового нужна дата (YYYY-MM-DD)"
            )

    # Дата column → reference_date for all types
    # For "Разово": обязательная дата события
    # For repeating: опциональная дата старта
    if date_val:
        result["reference_date"] = date_val

    return result
