"""Sync reminders from a Google Sheet worksheet into the database."""

import hashlib
from dataclasses import dataclass, field
from datetime import date

from bot.services.sheet_parser import parse_sheet_row, SheetParseError


@dataclass
class SyncResult:
    synced: int = 0
    errors: list[str] = field(default_factory=list)
    skipped: bool = False


class SheetsSyncService:
    """Synchronise reminders from a Google Sheets worksheet."""

    def __init__(self, group_repo, reminder_repo):
        self.group_repo = group_repo
        self.reminder_repo = reminder_repo

    async def sync_from_worksheet(self, group_id: int, worksheet) -> SyncResult:
        """Pull all rows from worksheet, diff against stored hash, upsert changes.

        Args:
            group_id: Internal group ID.
            worksheet: gspread Worksheet (or mock with get_all_values).

        Returns:
            SyncResult with counts and any parse errors.
        """
        all_values = worksheet.get_all_values()
        # First row is header, rest is content
        content_rows = all_values[1:]

        if not content_rows:
            return SyncResult(errors=["Таблица пуста (нет данных после заголовка)"])

        # Hash check
        content_hash = hashlib.sha256(str(content_rows).encode()).hexdigest()
        group = await self.group_repo.get_by_id(group_id)
        if group and group.get("sheet_hash") == content_hash:
            return SyncResult(skipped=True)

        result = SyncResult()
        synced_ids: list[int] = []
        seen_ids: set[int] = set()
        today = date.today()

        for i, row in enumerate(content_rows):
            row_number = i + 2  # 1-based, header is row 1
            try:
                parsed = parse_sheet_row(row, row_number)
            except SheetParseError as exc:
                result.errors.append(str(exc))
                continue

            if parsed["sheet_row_id"] in seen_ids:
                result.errors.append(f"Строка {row_number}: дублирующийся ID {parsed['sheet_row_id']}")
                continue
            seen_ids.add(parsed["sheet_row_id"])

            # Auto-deactivate one-shot date reminders with past dates
            if parsed["schedule_type"] == "date" and parsed.get("reference_date"):
                try:
                    target = date.fromisoformat(parsed["reference_date"])
                    if target < today:
                        parsed["active"] = False
                        result.errors.append(
                            f"Строка {row_number}: дата {parsed['reference_date']} в прошлом — деактивировано"
                        )
                except ValueError:
                    pass

            await self.reminder_repo.upsert_from_sheet(group_id, parsed)
            synced_ids.append(parsed["sheet_row_id"])
            result.synced += 1

        await self.reminder_repo.soft_delete_missing(group_id, synced_ids)
        await self.reminder_repo.deactivate_system_reminders(group_id)
        await self.group_repo.update_sheet_hash(group_id, content_hash)

        return result
