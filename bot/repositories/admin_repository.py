"""Admin repository for database operations."""

from typing import Any, Optional

from .base import BaseRepository


class AdminRepository(BaseRepository):
    """Repository for admin-related database operations."""

    async def add(self, telegram_id: int, added_by: Optional[int] = None) -> int:
        """Add a new admin.

        Args:
            telegram_id: Telegram user ID
            added_by: Telegram ID of admin who added this one

        Returns:
            1 if inserted, 0 if already exists
        """
        try:
            await self.db.execute(
                """
                INSERT INTO admins (telegram_id, added_by)
                VALUES (?, ?)
                ON CONFLICT(telegram_id) DO NOTHING
                """,
                (telegram_id, added_by),
            )
            return 1
        except Exception:
            return 0

    async def is_admin(self, telegram_id: int) -> bool:
        """Check if user is an admin.

        Args:
            telegram_id: Telegram user ID

        Returns:
            True if user is admin
        """
        row = await self.db.fetchone(
            "SELECT 1 FROM admins WHERE telegram_id = ?", (telegram_id,)
        )
        return row is not None

    async def get_all(self) -> list[dict[str, Any]]:
        """Get all admins."""
        rows = await self.db.fetchall(
            "SELECT * FROM admins ORDER BY created_at"
        )
        return [dict(row) for row in rows]

    async def remove(self, telegram_id: int) -> int:
        """Remove an admin.

        Args:
            telegram_id: Telegram user ID

        Returns:
            Number of affected rows
        """
        return await self._delete("admins", "telegram_id", telegram_id)

    async def log_action(
        self,
        admin_id: int,
        action: str,
        entity_type: str,
        entity_id: Optional[int] = None,
        changes: Optional[str] = None,
    ) -> int:
        """Log an admin action.

        Args:
            admin_id: Admin's telegram_id
            action: Action name (e.g., 'room.create')
            entity_type: Type of entity (e.g., 'room')
            entity_id: Entity ID
            changes: JSON string of changes

        Returns:
            ID of created log entry
        """
        return await self._insert("audit_log", {
            "admin_id": admin_id,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "changes": changes,
        })
