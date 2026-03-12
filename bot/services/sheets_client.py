"""Google Sheets client for creating, reading, and sharing spreadsheets."""

from pathlib import Path
from typing import Optional

import gspread

HEADER_ROW = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]

WEEKDAY_NAMES = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}


class SheetsClient:
    """Wrapper around gspread for DDAgent sheet operations."""

    def __init__(self, service_account_file: Path):
        self.gc = gspread.service_account(filename=str(service_account_file))

    def create_sheet(self, title: str, seed_rows: Optional[list[list]] = None) -> str:
        """Create a new spreadsheet with header row, validation, and optional seed data.

        Returns:
            The spreadsheet URL.
        """
        spreadsheet = self.gc.create(title)
        worksheet = spreadsheet.sheet1

        # Write header
        worksheet.update([HEADER_ROW], "A1")

        # Data validation for Freq column (C2:C1000)
        freq_rule = gspread.utils.ValueRenderOption  # placeholder — real validation below
        worksheet.add_validation(
            "C2:C1000",
            gspread.worksheet.ValueInputOption.raw,
            condition_type="ONE_OF_LIST",
            values=["daily", "weekly", "monthly", "weeks", "months", "date"],
            strict=True,
            show_custom_ui=True,
        )

        # Data validation for Active column (H2:H1000)
        worksheet.add_validation(
            "H2:H1000",
            gspread.worksheet.ValueInputOption.raw,
            condition_type="ONE_OF_LIST",
            values=["TRUE", "FALSE"],
            strict=True,
            show_custom_ui=True,
        )

        if seed_rows:
            start_row = 2
            end_row = start_row + len(seed_rows) - 1
            cell_range = f"A{start_row}:H{end_row}"
            worksheet.update(seed_rows, cell_range)

        return spreadsheet.url

    def open_by_url(self, url: str):
        """Open a spreadsheet by URL and return the first worksheet."""
        spreadsheet = self.gc.open_by_url(url)
        return spreadsheet.sheet1

    def share_with_anyone(self, url: str) -> None:
        """Make the spreadsheet editable by anyone with the link."""
        spreadsheet = self.gc.open_by_url(url)
        spreadsheet.share("", perm_type="anyone", role="writer")

    @staticmethod
    def build_seed_rows(reminders: list[dict]) -> list[list]:
        """Convert DB reminder dicts to sheet row format.

        Each row: [ID, Message, Freq, Interval, Day, Start, Time, Active]
        """
        rows = []
        for r in reminders:
            stype = r["schedule_type"]
            active_str = "TRUE" if r.get("active", 1) else "FALSE"
            row_id = r["id"]
            name = r["name"]
            time_val = r.get("schedule_time", "10:00")
            ref_date = r.get("reference_date") or ""
            day = r.get("schedule_day")

            if stype == "biweekly":
                freq = "weeks"
                interval = 2
                day_str = WEEKDAY_NAMES.get(day, "") if day is not None else ""
                start = ref_date
            elif stype == "weekly":
                freq = "weekly"
                interval = ""
                day_str = WEEKDAY_NAMES.get(day, "") if day is not None else ""
                start = ""
            elif stype == "monthly":
                freq = "monthly"
                interval = ""
                day_str = day if day is not None else ""
                start = ""
            elif stype == "date":
                freq = "date"
                interval = ""
                # Day column holds the target/reference date
                day_str = ref_date or ""
                start = ""
            elif stype == "daily":
                freq = "daily"
                interval = ""
                day_str = ""
                start = ""
            else:
                freq = stype or ""
                interval = ""
                day_str = ""
                start = ""

            rows.append([row_id, name, freq, interval, day_str, start, time_val, active_str])
        return rows
