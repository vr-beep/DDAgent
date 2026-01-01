"""Resident service for managing residents."""

from typing import Any, Optional

from bot.repositories import ResidentRepository, RoomRepository, AdminRepository
from utils.logging import get_logger

logger = get_logger(__name__)


class ResidentService:
    """Service for resident management operations."""

    def __init__(
        self,
        resident_repo: ResidentRepository,
        room_repo: RoomRepository,
        admin_repo: AdminRepository,
    ):
        """Initialize resident service.

        Args:
            resident_repo: Resident repository
            room_repo: Room repository
            admin_repo: Admin repository
        """
        self.resident_repo = resident_repo
        self.room_repo = room_repo
        self.admin_repo = admin_repo

    async def register_new_member(
        self,
        telegram_id: int,
        telegram_username: Optional[str],
        first_name: Optional[str],
        last_name: Optional[str],
    ) -> dict[str, Any]:
        """Register a new group member.

        Args:
            telegram_id: Telegram user ID
            telegram_username: Username without @
            first_name: First name
            last_name: Last name

        Returns:
            Created resident dict
        """
        # Check if already exists
        existing = await self.resident_repo.get_by_telegram_id(telegram_id)
        if existing:
            # Update info and reactivate if needed
            await self.resident_repo.update_info(
                telegram_id, telegram_username, first_name, last_name
            )
            if not existing["is_active"]:
                await self.resident_repo.deactivate(telegram_id)  # Will reactivate
                logger.info(
                    "reactivated_resident",
                    telegram_id=telegram_id,
                    name=first_name,
                )
            return await self.resident_repo.get_by_telegram_id(telegram_id)  # type: ignore

        # Create new
        resident_id = await self.resident_repo.create(
            telegram_id=telegram_id,
            telegram_username=telegram_username,
            first_name=first_name,
            last_name=last_name,
        )

        logger.info(
            "new_resident_registered",
            resident_id=resident_id,
            telegram_id=telegram_id,
            name=first_name,
        )

        return await self.resident_repo.get_by_id(resident_id)  # type: ignore

    async def handle_member_left(self, telegram_id: int) -> bool:
        """Handle member leaving the group.

        Args:
            telegram_id: Telegram user ID

        Returns:
            True if resident was found and updated
        """
        result = await self.resident_repo.mark_left_group(telegram_id)
        if result:
            logger.info("member_left_group", telegram_id=telegram_id)
        return result > 0

    async def classify(
        self, telegram_id: int, member_type: str, admin_id: int
    ) -> bool:
        """Classify a resident's member type.

        Args:
            telegram_id: Resident's Telegram ID
            member_type: 'tenant', 'friend', or 'landlord'
            admin_id: Admin's Telegram ID

        Returns:
            True if updated successfully
        """
        valid_types = {"tenant", "friend", "landlord"}
        if member_type not in valid_types:
            raise ValueError(f"Invalid member_type. Must be one of: {valid_types}")

        result = await self.resident_repo.update_member_type(telegram_id, member_type)

        if result:
            # Log the action
            resident = await self.resident_repo.get_by_telegram_id(telegram_id)
            if resident:
                await self.admin_repo.log_action(
                    admin_id=admin_id,
                    action="resident.classify",
                    entity_type="resident",
                    entity_id=resident["id"],
                    changes=f'{{"member_type": "{member_type}"}}',
                )
            logger.info(
                "resident_classified",
                telegram_id=telegram_id,
                member_type=member_type,
                by_admin=admin_id,
            )

        return result > 0

    async def set_gender(
        self, telegram_id: int, gender: str, admin_id: int
    ) -> bool:
        """Set a resident's gender.

        Args:
            telegram_id: Resident's Telegram ID
            gender: 'male', 'female', or 'unknown'
            admin_id: Admin's Telegram ID

        Returns:
            True if updated successfully
        """
        valid_genders = {"male", "female", "unknown"}
        if gender not in valid_genders:
            raise ValueError(f"Invalid gender. Must be one of: {valid_genders}")

        result = await self.resident_repo.update_gender(telegram_id, gender)

        if result:
            resident = await self.resident_repo.get_by_telegram_id(telegram_id)
            if resident:
                await self.admin_repo.log_action(
                    admin_id=admin_id,
                    action="resident.setgender",
                    entity_type="resident",
                    entity_id=resident["id"],
                    changes=f'{{"gender": "{gender}"}}',
                )
            logger.info(
                "resident_gender_set",
                telegram_id=telegram_id,
                gender=gender,
                by_admin=admin_id,
            )

        return result > 0

    async def assign_room(
        self, telegram_id: int, room_name: str, admin_id: int
    ) -> bool:
        """Assign a resident to a room.

        Args:
            telegram_id: Resident's Telegram ID
            room_name: Room name
            admin_id: Admin's Telegram ID

        Returns:
            True if assigned successfully

        Raises:
            ValueError: If room not found
        """
        room = await self.room_repo.get_by_name(room_name)
        if not room:
            raise ValueError(f"Room '{room_name}' not found")

        result = await self.resident_repo.assign_room(telegram_id, room["id"])

        if result:
            resident = await self.resident_repo.get_by_telegram_id(telegram_id)
            if resident:
                await self.admin_repo.log_action(
                    admin_id=admin_id,
                    action="resident.assignroom",
                    entity_type="resident",
                    entity_id=resident["id"],
                    changes=f'{{"room_id": {room["id"]}, "room_name": "{room_name}"}}',
                )
            logger.info(
                "resident_assigned_room",
                telegram_id=telegram_id,
                room=room_name,
                by_admin=admin_id,
            )

        return result > 0

    async def mark_bot_started(self, telegram_id: int) -> bool:
        """Mark that a resident has started the bot.

        Args:
            telegram_id: Telegram user ID

        Returns:
            True if updated
        """
        result = await self.resident_repo.mark_bot_started(telegram_id)
        if result:
            logger.info("resident_started_bot", telegram_id=telegram_id)
        return result > 0

    async def get_by_telegram_id(self, telegram_id: int) -> Optional[dict[str, Any]]:
        """Get resident by Telegram ID.

        Args:
            telegram_id: Telegram user ID

        Returns:
            Resident dict or None
        """
        return await self.resident_repo.get_by_telegram_id(telegram_id)

    async def get_tenants(self) -> list[dict[str, Any]]:
        """Get all active tenants."""
        return await self.resident_repo.get_active_tenants()

    async def get_unclassified(self) -> list[dict[str, Any]]:
        """Get residents needing classification."""
        return await self.resident_repo.get_unclassified()
