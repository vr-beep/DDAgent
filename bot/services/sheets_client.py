"""Google Sheets client for creating, reading, and sharing spreadsheets."""

from pathlib import Path
from typing import Optional

import gspread

HEADER_ROW = ["Тип", "Сообщение", "День", "Дата", "Время", "Активно"]

WEEKDAY_NAMES = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}

# Internal schedule_type -> Russian display name
TYPE_DISPLAY = {
    "daily": "Ежедневно",
    "weekly": "Еженедельно",
    "biweekly": "Раз в 2 недели",
    "monthly": "Ежемесячно",
    "date": "Разово",
}


class SheetsClient:
    """Wrapper around gspread for DDAgent sheet operations."""

    def __init__(self, service_account_file: Path):
        self.gc = gspread.service_account(filename=str(service_account_file))
        self._service_account_file = service_account_file

    def get_service_account_email(self) -> str:
        """Return the service account email for sharing instructions."""
        import json
        with open(self._service_account_file) as f:
            return json.load(f).get("client_email", "")

    def open_by_url(self, url: str):
        """Open a spreadsheet by URL and return the first worksheet."""
        spreadsheet = self.gc.open_by_url(url)
        return spreadsheet.sheet1

    @staticmethod
    def build_seed_rows(reminders: list) -> list:
        """Convert DB reminder dicts to sheet row format.

        Each row: [Тип, Сообщение, День, Дата, Время, Активно]
        """
        rows = []
        for r in reminders:
            stype = r["schedule_type"]
            active_str = "TRUE" if r.get("active", 1) else "FALSE"
            message = r.get("text") or r["name"]
            time_val = r.get("schedule_time", "10:00")
            ref_date = r.get("reference_date") or ""
            day = r.get("schedule_day")

            type_display = TYPE_DISPLAY.get(stype, stype or "")

            if stype in ("biweekly", "weekly"):
                day_str = WEEKDAY_NAMES.get(day, "") if day is not None else ""
            elif stype == "monthly":
                day_str = str(day) if day is not None else ""
            else:
                day_str = ""

            date_str = ref_date

            rows.append([type_display, message, day_str, date_str, time_val, active_str])
        return rows
