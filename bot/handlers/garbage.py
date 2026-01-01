"""Garbage handler for garbage duty commands."""

from datetime import date

from telegram import Update
from telegram.ext import ContextTypes, CommandHandler

from bot.repositories import GarbageRepository, ResidentRepository
from utils.logging import get_logger

logger = get_logger(__name__)


class GarbageHandler:
    """Handler for garbage duty commands."""

    def __init__(
        self,
        garbage_repo: GarbageRepository,
        resident_repo: ResidentRepository,
    ):
        """Initialize garbage handler.

        Args:
            garbage_repo: Garbage repository
            resident_repo: Resident repository
        """
        self.garbage_repo = garbage_repo
        self.resident_repo = resident_repo

    def get_handlers(self) -> list:
        """Get Telegram handlers for garbage commands."""
        return [
            CommandHandler("myduty", self.handle_myduty),
        ]

    async def handle_myduty(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /myduty command - show user's scheduled duties.

        Args:
            update: Telegram update
            context: Callback context
        """
        user = update.effective_user
        if not user:
            return

        # Get resident
        resident = await self.resident_repo.get_by_telegram_id(user.id)
        if not resident:
            await update.message.reply_text(
                "Ты не в списке жителей. Обратись к админу."
            )
            return

        # Get upcoming duties
        duties = await self.garbage_repo.get_upcoming_for_resident(resident["id"])

        if not duties:
            await update.message.reply_text(
                "У тебя нет запланированных дежурств по бакам 🎉"
            )
            return

        # Format duties
        month_names = {
            1: "янв", 2: "фев", 3: "мар", 4: "апр",
            5: "май", 6: "июн", 7: "июл", 8: "авг",
            9: "сен", 10: "окт", 11: "ноя", 12: "дек",
        }

        duty_lines = []
        for duty in duties:
            duty_date = date.fromisoformat(duty["assigned_date"])
            month = month_names.get(duty_date.month, str(duty_date.month))
            duty_lines.append(f"• {duty_date.day} {month}")

        duties_text = "\n".join(duty_lines)
        message = f"Твои дежурства по бакам:\n{duties_text}"

        await update.message.reply_text(message)

        logger.info(
            "myduty_checked",
            telegram_id=user.id,
            upcoming_count=len(duties),
        )
