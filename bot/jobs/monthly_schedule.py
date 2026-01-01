"""Monthly schedule job - posts garbage duty and cleaning info."""

from datetime import date
from typing import Any

from telegram import Bot

from bot.services import CalendarService, PaymentService, RotationService, OpenAIService
from utils.logging import get_logger
from utils.messages import Messages

logger = get_logger(__name__)


class MonthlyScheduleJob:
    """Job for posting monthly schedule to group."""

    def __init__(
        self,
        bot: Bot,
        group_chat_id: int,
        rotation_service: RotationService,
        payment_service: PaymentService,
        calendar_service: CalendarService,
        openai_service: OpenAIService,
    ):
        """Initialize monthly schedule job.

        Args:
            bot: Telegram bot instance
            group_chat_id: Group chat ID
            rotation_service: Rotation service
            payment_service: Payment service
            calendar_service: Calendar service
            openai_service: OpenAI service
        """
        self.bot = bot
        self.group_chat_id = group_chat_id
        self.rotation_service = rotation_service
        self.payment_service = payment_service
        self.calendar_service = calendar_service
        self.openai_service = openai_service

    async def run(self) -> None:
        """Execute monthly schedule job."""
        # Calculate next month
        today = date.today()
        next_year, next_month = self.calendar_service.get_next_month(
            today.year, today.month
        )

        logger.info(
            "generating_monthly_schedule",
            year=next_year,
            month=next_month,
        )

        # Generate garbage schedule
        garbage_schedule = await self.rotation_service.generate_month_schedule(
            next_year, next_month
        )
        await self.rotation_service.save_schedule(garbage_schedule)

        # Create payment periods for all rooms
        await self.payment_service.create_monthly_periods(next_year, next_month)

        # Get cleaning info
        cleaning_info = await self.payment_service.get_cleaning_info(
            next_year, next_month
        )

        # Generate greeting
        greeting = await self.openai_service.generate_monthly_greeting(next_month)

        # Build message
        message = self._build_message(
            greeting=greeting,
            garbage_schedule=garbage_schedule,
            cleaning_count=cleaning_info["count"],
            cleaning_amount=cleaning_info["amount_dollars"],
            month=next_month,
        )

        # Send to group
        await self.bot.send_message(
            chat_id=self.group_chat_id,
            text=message,
        )

        logger.info(
            "monthly_schedule_posted",
            year=next_year,
            month=next_month,
            garbage_assignments=len(garbage_schedule),
            cleaning_count=cleaning_info["count"],
        )

    def _build_message(
        self,
        greeting: str,
        garbage_schedule: list[tuple[date, dict[str, Any]]],
        cleaning_count: int,
        cleaning_amount: float,
        month: int,
    ) -> str:
        """Build monthly schedule message.

        Args:
            greeting: Opening greeting
            garbage_schedule: List of (date, resident) tuples
            cleaning_count: Number of cleanings
            cleaning_amount: Cleaning amount per room in dollars
            month: Month number

        Returns:
            Formatted message
        """
        month_names = {
            1: "январь", 2: "февраль", 3: "март", 4: "апрель",
            5: "май", 6: "июнь", 7: "июль", 8: "август",
            9: "сентябрь", 10: "октябрь", 11: "ноябрь", 12: "декабрь",
        }

        month_name = month_names.get(month, str(month))

        # Build garbage schedule lines
        garbage_lines = []
        for assigned_date, resident in garbage_schedule:
            name = resident.get("telegram_username") or resident.get("first_name", "???")
            if resident.get("telegram_username"):
                name = f"@{name}"
            date_str = assigned_date.strftime("%-d %b")  # e.g., "8 янв"
            garbage_lines.append(f"• {date_str} - {name}")

        garbage_text = "\n".join(garbage_lines)

        # Build full message
        message = f"""{greeting}

Прикрепляю расписание закатывания баков на {month_name}:
{garbage_text}

По уборкам в {month_name} будет {cleaning_count}, за уборку ${cleaning_amount:.0f} 💸"""

        return message
