"""Group service for managing multi-tenant bot groups."""

from typing import Any, Optional

from bot.repositories.group_repository import GroupRepository
from utils.logging import get_logger

logger = get_logger(__name__)


class GroupService:
    """Service for group lifecycle and configuration."""

    def __init__(self, group_repo: GroupRepository):
        self.group_repo = group_repo

    async def get_or_create_group(
        self, chat_id: int, name: Optional[str] = None
    ) -> dict[str, Any]:
        """Get existing group or create a new one."""
        existing = await self.group_repo.get_by_chat_id(chat_id)
        if existing:
            return existing

        group_id = await self.group_repo.create(chat_id, name)
        logger.info("group_created", group_id=group_id, chat_id=chat_id, name=name)
        group = await self.group_repo.get_by_id(group_id)
        if group is None:
            raise RuntimeError(f"Failed to fetch newly created group {group_id}")
        return group

    async def get_group_by_chat_id(self, chat_id: int) -> Optional[dict[str, Any]]:
        """Get group by Telegram chat ID."""
        return await self.group_repo.get_by_chat_id(chat_id)

    async def get_all_active_groups(self) -> list[dict[str, Any]]:
        """Get all active groups with completed setup."""
        return await self.group_repo.get_all_active()
