"""Onboarding handler for /start command and welcome messages."""

from telegram import Update
from telegram.ext import ContextTypes, CommandHandler

from bot.services import ResidentService
from utils.logging import get_logger

logger = get_logger(__name__)


class OnboardingHandler:
    """Handler for user onboarding."""

    def __init__(self, resident_service: ResidentService):
        """Initialize onboarding handler.

        Args:
            resident_service: Resident service
        """
        self.resident_service = resident_service

    def get_handlers(self) -> list:
        """Get Telegram handlers for onboarding."""
        return [
            CommandHandler("start", self.handle_start),
        ]

    async def handle_start(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /start command.

        Args:
            update: Telegram update
            context: Callback context
        """
        user = update.effective_user
        if not user:
            return

        # Mark bot as started for this user
        await self.resident_service.mark_bot_started(user.id)

        # Check if user exists in residents
        resident = await self.resident_service.get_by_telegram_id(user.id)

        if resident:
            message = (
                "Привет! Я бот Dobry Dom 🏠\n\n"
                "Теперь я смогу отправлять тебе напоминания об оплате и мусоре.\n\n"
                "Чтобы отправить подтверждение оплаты — просто пришли мне скриншот."
            )
        else:
            message = (
                "Привет! Я бот Dobry Dom 🏠\n\n"
                "Похоже ты ещё не в нашей группе. "
                "Когда вступишь — я смогу помочь с напоминаниями об оплате."
            )

        await update.message.reply_text(message)

        logger.info(
            "user_started_bot",
            telegram_id=user.id,
            username=user.username,
            is_resident=resident is not None,
        )

    @staticmethod
    def get_welcome_message(username: str) -> str:
        """Get welcome message for new group member.

        Args:
            username: User's username or name

        Returns:
            Welcome message text
        """
        name = f"@{username}" if username else "новый житель"
        return (
            f"Привет, {name}! 👋\n\n"
            f"Напиши мне в личку /start чтобы получать напоминания об оплате 😊"
        )

    @staticmethod
    def get_group_intro_message() -> str:
        """Get intro message when bot is added to group.

        Returns:
            Introduction message text
        """
        return (
            "Привет! Я бот Dobry Dom 🏠\n\n"
            "Чтобы я мог отправлять личные напоминания, "
            "каждому нужно написать мне /start в личку."
        )
