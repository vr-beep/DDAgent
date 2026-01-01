"""Payment reminder job - posts rent reminder to group."""

from datetime import date

from telegram import Bot

from utils.logging import get_logger

logger = get_logger(__name__)


class PaymentReminderJob:
    """Job for posting payment reminder to group on 2nd of month."""

    def __init__(
        self,
        bot: Bot,
        group_chat_id: int,
        admin_username: str,
    ):
        """Initialize payment reminder job.

        Args:
            bot: Telegram bot instance
            group_chat_id: Group chat ID
            admin_username: Admin's username for mentions
        """
        self.bot = bot
        self.group_chat_id = group_chat_id
        self.admin_username = admin_username

    async def run(self) -> None:
        """Execute payment reminder job."""
        today = date.today()

        # Format date
        day = today.day
        month_names = {
            1: "января", 2: "февраля", 3: "марта", 4: "апреля",
            5: "мая", 6: "июня", 7: "июля", 8: "августа",
            9: "сентября", 10: "октября", 11: "ноября", 12: "декабря",
        }
        date_str = f"{day} {month_names.get(today.month, '')}"

        message = (
            f"Ребята, напоминаю что сегодня {date_str}, "
            f"можно смело оплачивать аренду за следующий месяц. "
            f"И отправлять скриншоты оплаты @{self.admin_username}. Спасибо ✨"
        )

        await self.bot.send_message(
            chat_id=self.group_chat_id,
            text=message,
        )

        logger.info("payment_reminder_posted", date=date_str)
