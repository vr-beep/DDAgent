"""Group repository for multi-tenant Telegram bot groups table."""

from typing import Any, Optional

from .base import BaseRepository


class GroupRepository(BaseRepository):
    """Repository for group-related database operations."""

    async def get_by_chat_id(self, chat_id: int) -> Optional[dict[str, Any]]:
        """Get group by Telegram chat_id.

        Args:
            chat_id: Telegram chat ID

        Returns:
            Group row as dict or None
        """
        row = await self.db.fetchone(
            "SELECT * FROM groups WHERE chat_id = ?", (chat_id,)
        )
        return dict(row) if row else None

    async def get_by_id(self, group_id: int) -> Optional[dict[str, Any]]:
        """Get group by internal id.

        Args:
            group_id: Internal group ID

        Returns:
            Group row as dict or None
        """
        return await self._get_by_id("groups", "id", group_id)

    async def create(self, chat_id: int, name: Optional[str] = None) -> int:
        """Create a new group.

        Args:
            chat_id: Telegram chat ID
            name: Optional group name

        Returns:
            ID of created group
        """
        data: dict[str, Any] = {"chat_id": chat_id}
        if name is not None:
            data["name"] = name
        return await self._insert("groups", data)

    async def get_all_active(self) -> list[dict[str, Any]]:
        """Get all active groups with setup_complete=1.

        Returns:
            List of group rows
        """
        rows = await self.db.fetchall(
            """
            SELECT * FROM groups
            WHERE is_active = 1 AND setup_complete = 1
            ORDER BY id
            """
        )
        return [dict(row) for row in rows]

    async def mark_setup_complete(self, group_id: int) -> int:
        """Set setup_complete=1 for a group.

        Args:
            group_id: Internal group ID

        Returns:
            Number of affected rows
        """
        return await self._update("groups", "id", group_id, {
            "setup_complete": 1,
        })

    async def update_admin_username(self, group_id: int, username: str) -> int:
        """Update the admin_username for a group.

        Args:
            group_id: Internal group ID
            username: Telegram username or first name

        Returns:
            Number of affected rows
        """
        return await self._update("groups", "id", group_id, {"admin_username": username})

    async def deactivate(self, group_id: int) -> int:
        """Set is_active=0 for a group.

        Args:
            group_id: Internal group ID

        Returns:
            Number of affected rows
        """
        return await self._update("groups", "id", group_id, {
            "is_active": 0,
        })

    async def update_sheet_url(self, group_id: int, sheet_url: str) -> int:
        """Update the sheet_url for a group."""
        return await self._update("groups", "id", group_id, {"sheet_url": sheet_url})

    async def update_sheet_hash(self, group_id: int, sheet_hash: str) -> int:
        """Update the sheet_hash for a group."""
        return await self._update("groups", "id", group_id, {"sheet_hash": sheet_hash})

    async def delete(self, group_id: int) -> int:
        """Delete a group row. Cascades to reminders, admins, settings.

        Args:
            group_id: Internal group ID

        Returns:
            Number of affected rows
        """
        return await self._delete("groups", "id", group_id)
