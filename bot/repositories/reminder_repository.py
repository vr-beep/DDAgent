"""Reminder repository for the unified reminders table."""

from datetime import date
from typing import Any, Optional

from .base import BaseRepository

_SYSTEM_DEFAULTS = [
    {
        "type": "system",
        "name": "Уборка",
        "text": "Сегодня уборка! 🧹",
        "schedule_type": "biweekly",
        "schedule_day": None,  # computed from reference_date
        "schedule_time": "09:00",
    },
    {
        "type": "system",
        "name": "Баки",
        "text": "Сегодня баки! 🗑",
        "schedule_type": "weekly",
        "schedule_day": 2,  # Wednesday
        "schedule_time": "08:00",
    },
    {
        "type": "system",
        "name": "Оплата 2-го",
        "text": "Напоминаю об оплате аренды 💰",
        "schedule_type": "monthly",
        "schedule_day": 2,
        "schedule_time": "10:00",
    },
    {
        "type": "system",
        "name": "Оплата 5-го",
        "text": "Напоминаю об оплате аренды 💰",
        "schedule_type": "monthly",
        "schedule_day": 5,
        "schedule_time": "10:00",
    },
]


class ReminderRepository(BaseRepository):
    """Repository for reminder CRUD operations."""

    async def create(
        self,
        group_id: int,
        name: str,
        text: str,
        schedule_type: str,
        schedule_day: Optional[int] = None,
        schedule_time: str = "10:00",
        reminder_type: str = "system",
        reference_date: Optional[str] = None,
    ) -> int:
        """Insert a single reminder row."""
        return await self._insert("reminders", {
            "group_id": group_id,
            "type": reminder_type,
            "name": name,
            "text": text,
            "schedule_type": schedule_type,
            "schedule_day": schedule_day,
            "schedule_time": schedule_time,
            "reference_date": reference_date,
        })

    async def create_defaults(self, group_id: int, reference_date: str) -> list[int]:
        """Insert the 4 system reminders in a single transaction.

        Args:
            group_id: Internal group ID
            reference_date: ISO date string for biweekly cleaning reference

        Returns:
            List of inserted reminder IDs
        """
        ref_weekday = date.fromisoformat(reference_date).weekday()
        ids = []
        async with self.db.transaction() as conn:
            for tmpl in _SYSTEM_DEFAULTS:
                ref = reference_date if tmpl["schedule_type"] == "biweekly" else None
                day = ref_weekday if tmpl["schedule_day"] is None else tmpl["schedule_day"]
                cursor = await conn.execute(
                    """
                    INSERT INTO reminders
                        (group_id, type, name, text, schedule_type,
                         schedule_day, schedule_time, reference_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        group_id, tmpl["type"], tmpl["name"], tmpl["text"],
                        tmpl["schedule_type"], day,
                        tmpl["schedule_time"], ref,
                    ),
                )
                ids.append(cursor.lastrowid or 0)
        return ids

    async def get_all_active(self, group_id: int) -> list[dict[str, Any]]:
        """Get all active reminders for a group."""
        rows = await self.db.fetchall(
            "SELECT * FROM reminders WHERE group_id = ? AND active = 1 ORDER BY id",
            (group_id,),
        )
        return [dict(r) for r in rows]

    async def get_by_id(self, reminder_id: int) -> Optional[dict[str, Any]]:
        """Get a single reminder by ID."""
        return await self._get_by_id("reminders", "id", reminder_id)

    async def update(self, reminder_id: int, **fields: Any) -> int:
        """Update arbitrary fields on a reminder by ID."""
        if not fields:
            return 0
        return await self._update("reminders", "id", reminder_id, fields)

    async def upsert_from_sheet(self, group_id: int, row: dict) -> None:
        """Insert or update a reminder from a parsed sheet row."""
        active_val = 0 if row.get("active") is False else 1
        interval_val = row.get("interval_val")
        existing = await self.db.fetchone(
            "SELECT id FROM reminders WHERE group_id = ? AND sheet_row_id = ?",
            (group_id, row["sheet_row_id"]),
        )
        if existing:
            await self.db.execute(
                """UPDATE reminders
                   SET name = ?, text = ?, schedule_type = ?, schedule_day = ?,
                       schedule_time = ?, reference_date = ?, active = ?,
                       interval_val = ?, updated_at = CURRENT_TIMESTAMP
                   WHERE group_id = ? AND sheet_row_id = ?""",
                (row["name"], row["text"], row["schedule_type"],
                 row["schedule_day"], row["schedule_time"], row["reference_date"],
                 active_val, interval_val, group_id, row["sheet_row_id"]),
            )
        else:
            await self.db.execute(
                """INSERT INTO reminders
                       (group_id, type, name, text, schedule_type, schedule_day,
                        schedule_time, reference_date, sheet_row_id, active, interval_val)
                   VALUES (?, 'custom', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (group_id, row["name"], row["text"], row["schedule_type"],
                 row["schedule_day"], row["schedule_time"], row["reference_date"],
                 row["sheet_row_id"], active_val, interval_val),
            )

    async def soft_delete_missing(self, group_id: int, keep_sheet_row_ids: list[int]) -> int:
        """Soft-delete reminders whose sheet_row_id is not in keep list."""
        if not keep_sheet_row_ids:
            cursor = await self.db.execute(
                "UPDATE reminders SET active = 0 WHERE group_id = ? AND sheet_row_id IS NOT NULL",
                (group_id,),
            )
            return cursor.rowcount
        placeholders = ",".join("?" * len(keep_sheet_row_ids))
        cursor = await self.db.execute(
            f"""UPDATE reminders SET active = 0
                WHERE group_id = ? AND sheet_row_id IS NOT NULL
                AND sheet_row_id NOT IN ({placeholders})""",
            (group_id, *keep_sheet_row_ids),
        )
        return cursor.rowcount

    async def deactivate_system_reminders(self, group_id: int) -> int:
        """Deactivate system reminders (no sheet_row_id) when sheet is the source of truth."""
        cursor = await self.db.execute(
            "UPDATE reminders SET active = 0 WHERE group_id = ? AND sheet_row_id IS NULL AND active = 1",
            (group_id,),
        )
        return cursor.rowcount

    async def update_last_fired_at(self, reminder_id: int, fired_at: str) -> int:
        """Update the last_fired_at timestamp for a reminder."""
        return await self._update("reminders", "id", reminder_id, {"last_fired_at": fired_at})

