"""Garbage reminder job - DMs assigned person on Wednesdays."""

from datetime import date

from telegram import Bot
from telegram.error import Forbidden

from bot.services import RotationService
from bot.repositories import GarbageRepository
from utils.logging import get_logger

logger = get_logger(__name__)


class GarbageReminderJob:
    """Job for sending garbage duty reminder via DM."""

    def __init__(
        self,
        bot: Bot,
        rotation_service: RotationService,
        garbage_repo: GarbageRepository,
    ):
        """Initialize garbage reminder job.

        Args:
            bot: Telegram bot instance
            rotation_service: Rotation service
            garbage_repo: Garbage repository
        """
        self.bot = bot
        self.rotation_service = rotation_service
        self.garbage_repo = garbage_repo

    async def run(self) -> None:
        """Execute garbage reminder job."""
        today = date.today()

        # Get today's assignment
        assignment = await self.garbage_repo.get_assignment_by_date(today)

        if not assignment:
            logger.info("no_garbage_assignment_today", date=today.isoformat())
            return

        # Check if already notified
        if assignment["status"] == "notified":
            logger.info("garbage_already_notified", date=today.isoformat())
            return

        # Send DM
        telegram_id = assignment["telegram_id"]
        name = assignment.get("first_name", "")

        # Alternate between messages for variety
        messages = [
            "Сегодня баки твои 🗑️",
            "Напоминаю — баки сегодня) 🗑️",
        ]
        message = messages[today.day % len(messages)]

        try:
            await self.bot.send_message(
                chat_id=telegram_id,
                text=message,
            )

            # Mark as notified
            await self.garbage_repo.mark_notified(assignment["id"])

            logger.info(
                "garbage_reminder_sent",
                telegram_id=telegram_id,
                name=name,
                date=today.isoformat(),
            )

        except Forbidden:
            # User hasn't started bot
            logger.warning(
                "garbage_reminder_blocked",
                telegram_id=telegram_id,
                name=name,
                reason="Bot blocked or not started",
            )
        except Exception as e:
            logger.error(
                "garbage_reminder_failed",
                telegram_id=telegram_id,
                error=str(e),
            )
            raise
