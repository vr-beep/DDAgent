"""Payment follow-up job - DMs tenants who haven't paid."""

from datetime import date
from typing import Any

from telegram import Bot
from telegram.error import Forbidden

from bot.services import PaymentService
from bot.repositories import ResidentRepository, SettingsRepository
from utils.logging import get_logger

logger = get_logger(__name__)


class PaymentFollowupJob:
    """Job for sending payment follow-up reminders via DM."""

    def __init__(
        self,
        bot: Bot,
        payment_service: PaymentService,
        resident_repo: ResidentRepository,
        settings_repo: SettingsRepository,
    ):
        """Initialize payment follow-up job.

        Args:
            bot: Telegram bot instance
            payment_service: Payment service
            resident_repo: Resident repository
            settings_repo: Settings repository
        """
        self.bot = bot
        self.payment_service = payment_service
        self.resident_repo = resident_repo
        self.settings_repo = settings_repo
        self._reminder_counts: dict[int, int] = {}  # room_id -> count

    async def run(self) -> None:
        """Execute payment follow-up job."""
        today = date.today()

        # Check if today is a configured follow-up day
        reminder_days = await self.settings_repo.get_reminder_days()
        if today.day not in reminder_days:
            logger.debug("not_followup_day", day=today.day, configured=reminder_days)
            return

        # Get max reminders
        max_reminders = await self.settings_repo.get_max_followup_reminders()

        # Get unpaid rooms
        unpaid_rooms = await self.payment_service.get_unpaid_rooms(
            today.year, today.month
        )

        if not unpaid_rooms:
            logger.info("no_unpaid_rooms")
            return

        logger.info("processing_followups", unpaid_count=len(unpaid_rooms))

        for room in unpaid_rooms:
            room_id = room["id"]

            # Check reminder count
            count = self._reminder_counts.get(room_id, 0)
            if count >= max_reminders:
                logger.info(
                    "max_reminders_reached",
                    room=room["room_name"],
                    count=count,
                )
                continue

            # Get tenants in this room
            await self._send_reminders_for_room(room, today)
            self._reminder_counts[room_id] = count + 1

    async def _send_reminders_for_room(
        self, room: dict[str, Any], today: date
    ) -> None:
        """Send reminders to tenants in a room.

        Args:
            room: Room payment info
            today: Current date
        """
        # Get tenants in this room who have started the bot
        tenants = await self.resident_repo.get_active_tenants()
        room_tenants = [
            t for t in tenants
            if t.get("room_id") == room["room_id"] and t.get("bot_started")
        ]

        if not room_tenants:
            logger.info(
                "no_reachable_tenants",
                room=room["room_name"],
            )
            return

        # Calculate remaining
        rent_remaining = max(0, room["rent_amount_due"] - room["rent_paid"])
        cleaning_remaining = max(0, room["cleaning_amount_due"] - room["cleaning_paid"])

        # Build message
        parts = []
        if rent_remaining > 0:
            parts.append(f"аренда: ${rent_remaining / 100:.0f}")
        if cleaning_remaining > 0:
            parts.append(f"уборка: ${cleaning_remaining / 100:.0f}")

        remaining_text = ", ".join(parts)
        message = f"Напоминаю об оплате) Осталось: {remaining_text}"

        # Send to each tenant
        for tenant in room_tenants:
            try:
                await self.bot.send_message(
                    chat_id=tenant["telegram_id"],
                    text=message,
                )
                logger.info(
                    "followup_sent",
                    tenant=tenant["first_name"],
                    room=room["room_name"],
                )
            except Forbidden:
                logger.warning(
                    "followup_blocked",
                    telegram_id=tenant["telegram_id"],
                )
            except Exception as e:
                logger.error(
                    "followup_failed",
                    telegram_id=tenant["telegram_id"],
                    error=str(e),
                )

    def reset_monthly_counts(self) -> None:
        """Reset reminder counts at start of month."""
        self._reminder_counts.clear()
        logger.info("reminder_counts_reset")
