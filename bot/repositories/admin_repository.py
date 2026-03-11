"""Admin repository for database operations."""

from typing import Optional

from .base import BaseRepository


class AdminRepository(BaseRepository):
    """Repository for admin-related database operations."""

    async def add(
        self, telegram_id: int, group_id: int, added_by: Optional[int] = None
    ) -> int:
        """Add a new admin. Returns 1 if inserted, 0 if already exists."""
        cursor = await self.db.execute(
            """
            INSERT INTO admins (telegram_id, group_id, added_by)
            VALUES (?, ?, ?)
            ON CONFLICT(telegram_id, group_id) DO NOTHING
            """,
            (telegram_id, group_id, added_by),
        )
        return cursor.rowcount

    async def is_admin(self, telegram_id: int, group_id: int) -> bool:
        """Check if user is an admin."""
        row = await self.db.fetchone(
            "SELECT 1 FROM admins WHERE telegram_id = ? AND group_id = ?",
            (telegram_id, group_id),
        )
        return row is not None

    async def get_groups_for_admin(self, telegram_id: int) -> list[int]:
        """Get all group IDs where user is admin."""
        rows = await self.db.fetchall(
            "SELECT group_id FROM admins WHERE telegram_id = ?",
            (telegram_id,),
        )
        return [row["group_id"] for row in rows]
