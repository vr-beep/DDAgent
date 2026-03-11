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

