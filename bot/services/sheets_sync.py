"""Sync reminders from a Google Sheet worksheet into the database."""

import hashlib
from dataclasses import dataclass, field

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

        # Hash check
        content_hash = hashlib.sha256(str(content_rows).encode()).hexdigest()
        group = await self.group_repo.get_by_id(group_id)
        if group and group.get("sheet_hash") == content_hash:
            return SyncResult(skipped=True)

        result = SyncResult()
        synced_ids: list[int] = []

        for i, row in enumerate(content_rows):
            row_number = i + 2  # 1-based, header is row 1
            try:
                parsed = parse_sheet_row(row, row_number)
            except SheetParseError as exc:
                result.errors.append(str(exc))
                continue

            await self.reminder_repo.upsert_from_sheet(group_id, parsed)
            synced_ids.append(parsed["sheet_row_id"])
            result.synced += 1

        await self.reminder_repo.soft_delete_missing(group_id, synced_ids)
        await self.group_repo.update_sheet_hash(group_id, content_hash)

        return result
