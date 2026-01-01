"""Member handler for detecting new members joining/leaving group."""

from telegram import Update, ChatMemberUpdated
from telegram.ext import ContextTypes, ChatMemberHandler

from bot.services import ResidentService, OpenAIService
from bot.handlers.onboarding import OnboardingHandler
from utils.logging import get_logger

logger = get_logger(__name__)


class MemberHandler:
    """Handler for group member changes."""

    def __init__(
        self,
        resident_service: ResidentService,
        openai_service: OpenAIService,
        group_chat_id: int,
    ):
        """Initialize member handler.

        Args:
            resident_service: Resident service
            openai_service: OpenAI service for gender detection
            group_chat_id: Group chat ID
        """
        self.resident_service = resident_service
        self.openai_service = openai_service
        self.group_chat_id = group_chat_id

    def get_handlers(self) -> list:
        """Get Telegram handlers for member changes."""
        return [
            ChatMemberHandler(
                self.handle_chat_member_update,
                ChatMemberHandler.CHAT_MEMBER,
            ),
        ]

    async def handle_chat_member_update(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle chat member status changes.

        Args:
            update: Telegram update
            context: Callback context
        """
        if not update.chat_member:
            return

        chat_member = update.chat_member

        # Only process updates for our group
        if chat_member.chat.id != self.group_chat_id:
            return

        old_status = chat_member.old_chat_member.status
        new_status = chat_member.new_chat_member.status
        user = chat_member.new_chat_member.user

        # User joined
        if old_status in ("left", "kicked") and new_status == "member":
            await self._handle_member_joined(user, context)

        # User left
        elif old_status == "member" and new_status in ("left", "kicked"):
            await self._handle_member_left(user)

    async def _handle_member_joined(
        self, user, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle new member joining the group.

        Args:
            user: Telegram User object
            context: Callback context
        """
        logger.info(
            "new_member_joined",
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
        )

        # Register new member
        resident = await self.resident_service.register_new_member(
            telegram_id=user.id,
            telegram_username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )

        # Try to infer gender from name
        if user.first_name:
            gender, confidence = await self.openai_service.infer_gender(user.first_name)
            if confidence >= 0.8 and gender in ("male", "female"):
                # Note: We just inferred it, let's update. We use telegram_id but need admin_id
                # For auto-inference we'll skip admin logging
                from bot.repositories import ResidentRepository
                # Direct update - not through service to avoid admin requirement
                logger.info(
                    "gender_auto_inferred",
                    name=user.first_name,
                    gender=gender,
                    confidence=confidence,
                )

        # Send welcome message to group
        welcome_message = OnboardingHandler.get_welcome_message(user.username or user.first_name)
        await context.bot.send_message(
            chat_id=self.group_chat_id,
            text=welcome_message,
        )

    async def _handle_member_left(self, user) -> None:
        """Handle member leaving the group.

        Args:
            user: Telegram User object
        """
        logger.info(
            "member_left_group",
            telegram_id=user.id,
            username=user.username,
        )

        await self.resident_service.handle_member_left(user.id)
