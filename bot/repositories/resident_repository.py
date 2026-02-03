"""Resident repository for database operations."""

from datetime import datetime
from typing import Any, Optional

from .base import BaseRepository


class ResidentRepository(BaseRepository):
    """Repository for resident-related database operations."""

    async def create(
        self,
        telegram_id: int,
        telegram_username: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
    ) -> int:
        """Create a new resident.

        Args:
            telegram_id: Telegram user ID
            telegram_username: Telegram username (without @)
            first_name: First name
            last_name: Last name

        Returns:
            ID of created resident
        """
        return await self._insert("residents", {
            "telegram_id": telegram_id,
            "telegram_username": telegram_username,
            "first_name": first_name,
            "last_name": last_name,
            "joined_group_at": datetime.now().isoformat(),
        })

    async def get_by_id(self, resident_id: int) -> Optional[dict[str, Any]]:
        """Get resident by internal ID."""
        return await self._get_by_id("residents", "id", resident_id)

    async def get_by_telegram_id(self, telegram_id: int) -> Optional[dict[str, Any]]:
        """Get resident by Telegram ID."""
        row = await self.db.fetchone(
            "SELECT * FROM residents WHERE telegram_id = ?", (telegram_id,)
        )
        return dict(row) if row else None

    async def get_all_active(self) -> list[dict[str, Any]]:
        """Get all active residents."""
        rows = await self.db.fetchall(
            """
            SELECT r.*, rm.name as room_name
            FROM residents r
            LEFT JOIN rooms rm ON r.room_id = rm.id
            WHERE r.is_active = 1
            ORDER BY r.first_name
            """
        )
        return [dict(row) for row in rows]

    async def get_active_tenants(self) -> list[dict[str, Any]]:
        """Get all active tenants."""
        rows = await self.db.fetchall(
            """
            SELECT r.*, rm.name as room_name
            FROM residents r
            LEFT JOIN rooms rm ON r.room_id = rm.id
            WHERE r.is_active = 1 AND r.member_type = 'tenant'
            ORDER BY r.first_name
            """
        )
        return [dict(row) for row in rows]

    async def get_male_tenants(self) -> list[dict[str, Any]]:
        """Get all active male tenants for garbage rotation."""
        rows = await self.db.fetchall(
            """
            SELECT * FROM residents
            WHERE is_active = 1
                AND member_type = 'tenant'
                AND gender = 'male'
            ORDER BY id
            """
        )
        return [dict(row) for row in rows]

    async def get_tenants_by_room(self, room_id: int) -> list[dict[str, Any]]:
        """Get active tenants for a specific room.

        Args:
            room_id: Room ID

        Returns:
            List of tenants in the room
        """
        rows = await self.db.fetchall(
            """
            SELECT * FROM residents
            WHERE is_active = 1
                AND member_type = 'tenant'
                AND room_id = ?
            """,
            (room_id,),
        )
        return [dict(row) for row in rows]

    async def get_unclassified(self) -> list[dict[str, Any]]:
        """Get residents with unknown member type."""
        rows = await self.db.fetchall(
            """
            SELECT * FROM residents
            WHERE is_active = 1 AND member_type = 'unknown'
            ORDER BY joined_group_at DESC
            """
        )
        return [dict(row) for row in rows]

    async def update_member_type(
        self, telegram_id: int, member_type: str
    ) -> int:
        """Update resident's member type.

        Args:
            telegram_id: Telegram user ID
            member_type: 'tenant', 'friend', or 'landlord'

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            "UPDATE residents SET member_type = ? WHERE telegram_id = ?",
            (member_type, telegram_id),
        )
        return cursor.rowcount

    async def update_gender(self, telegram_id: int, gender: str) -> int:
        """Update resident's gender.

        Args:
            telegram_id: Telegram user ID
            gender: 'male', 'female', or 'unknown'

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            "UPDATE residents SET gender = ? WHERE telegram_id = ?",
            (gender, telegram_id),
        )
        return cursor.rowcount

    async def assign_room(self, telegram_id: int, room_id: int) -> int:
        """Assign resident to a room.

        Args:
            telegram_id: Telegram user ID
            room_id: Room ID

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            "UPDATE residents SET room_id = ? WHERE telegram_id = ?",
            (room_id, telegram_id),
        )
        return cursor.rowcount

    async def mark_bot_started(self, telegram_id: int) -> int:
        """Mark that resident has started the bot.

        Args:
            telegram_id: Telegram user ID

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            "UPDATE residents SET bot_started = 1 WHERE telegram_id = ?",
            (telegram_id,),
        )
        return cursor.rowcount

    async def mark_left_group(self, telegram_id: int) -> int:
        """Mark that resident has left the group.

        Args:
            telegram_id: Telegram user ID

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            """
            UPDATE residents
            SET is_active = 0, left_group_at = ?
            WHERE telegram_id = ?
            """,
            (datetime.now().isoformat(), telegram_id),
        )
        return cursor.rowcount

    async def deactivate(self, telegram_id: int) -> int:
        """Deactivate a resident.

        Args:
            telegram_id: Telegram user ID

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            "UPDATE residents SET is_active = 0 WHERE telegram_id = ?",
            (telegram_id,),
        )
        return cursor.rowcount

    async def get_tenants_without_bot(self) -> list[dict[str, Any]]:
        """Get active tenants who haven't started the bot."""
        rows = await self.db.fetchall(
            """
            SELECT * FROM residents
            WHERE is_active = 1
                AND member_type = 'tenant'
                AND bot_started = 0
            """
        )
        return [dict(row) for row in rows]

    async def update_info(
        self,
        telegram_id: int,
        telegram_username: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
    ) -> int:
        """Update resident info from Telegram.

        Args:
            telegram_id: Telegram user ID
            telegram_username: New username
            first_name: New first name
            last_name: New last name

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            """
            UPDATE residents
            SET telegram_username = ?,
                first_name = ?,
                last_name = ?
            WHERE telegram_id = ?
            """,
            (telegram_username, first_name, last_name, telegram_id),
        )
        return cursor.rowcount
