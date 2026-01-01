"""Room repository for database operations."""

from typing import Any, Optional

from .base import BaseRepository


class RoomRepository(BaseRepository):
    """Repository for room-related database operations."""

    async def create(self, name: str, rent_amount: int) -> int:
        """Create a new room.

        Args:
            name: Room name
            rent_amount: Monthly rent in cents

        Returns:
            ID of created room
        """
        return await self._insert("rooms", {
            "name": name,
            "rent_amount": rent_amount,
        })

    async def get_by_id(self, room_id: int) -> Optional[dict[str, Any]]:
        """Get room by ID."""
        return await self._get_by_id("rooms", "id", room_id)

    async def get_by_name(self, name: str) -> Optional[dict[str, Any]]:
        """Get room by name."""
        row = await self.db.fetchone(
            "SELECT * FROM rooms WHERE name = ?", (name,)
        )
        return dict(row) if row else None

    async def get_all_active(self) -> list[dict[str, Any]]:
        """Get all active rooms."""
        rows = await self.db.fetchall(
            "SELECT * FROM rooms WHERE is_active = 1 ORDER BY name"
        )
        return [dict(row) for row in rows]

    async def update_rent(self, room_id: int, rent_amount: int) -> int:
        """Update room rent amount.

        Args:
            room_id: Room ID
            rent_amount: New rent amount in cents

        Returns:
            Number of affected rows
        """
        return await self._update("rooms", "id", room_id, {
            "rent_amount": rent_amount,
        })

    async def deactivate(self, room_id: int) -> int:
        """Mark room as inactive.

        Args:
            room_id: Room ID

        Returns:
            Number of affected rows
        """
        return await self._update("rooms", "id", room_id, {
            "is_active": False,
        })

    async def has_active_tenants(self, room_id: int) -> bool:
        """Check if room has active tenants.

        Args:
            room_id: Room ID

        Returns:
            True if room has active tenants
        """
        row = await self.db.fetchone(
            """
            SELECT COUNT(*) as count FROM residents
            WHERE room_id = ? AND is_active = 1 AND member_type = 'tenant'
            """,
            (room_id,),
        )
        return row["count"] > 0 if row else False

    async def get_with_tenants(self) -> list[dict[str, Any]]:
        """Get all active rooms with their tenant info."""
        rows = await self.db.fetchall(
            """
            SELECT
                r.id,
                r.name,
                r.rent_amount,
                GROUP_CONCAT(
                    CASE WHEN res.id IS NOT NULL
                    THEN res.first_name || COALESCE(' @' || res.telegram_username, '')
                    ELSE NULL END
                ) as tenants
            FROM rooms r
            LEFT JOIN residents res ON res.room_id = r.id
                AND res.is_active = 1 AND res.member_type = 'tenant'
            WHERE r.is_active = 1
            GROUP BY r.id
            ORDER BY r.name
            """
        )
        return [dict(row) for row in rows]
