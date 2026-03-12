"""Single reminder job — checks all active reminders every 60s."""

from datetime import datetime

from utils.logging import get_logger
from utils.next_fire import DEFAULT_TZ, get_next_fire_date

logger = get_logger(__name__)


class ReminderJob:
    """Checks reminders table, fires matching ones to group chat."""

    def __init__(self, bot, group_repo, reminder_repo):
        self.bot = bot
        self.group_repo = group_repo
        self.reminder_repo = reminder_repo

    async def run(self):
        now = datetime.now(DEFAULT_TZ)
        current_time = now.strftime("%H:%M")

        for group in await self.group_repo.get_all_active():
            for r in await self.reminder_repo.get_all_active(group["id"]):
                if r["schedule_time"] != current_time:
                    continue
                if not self._should_fire_today(r, now):
                    continue
                try:
                    await self.bot.send_message(
                        chat_id=group["chat_id"], text=r["text"]
                    )
                    await self.reminder_repo.update_last_fired_at(
                        r["id"], now.isoformat()
                    )
                    logger.info(
                        "reminder_fired",
                        reminder_id=r["id"],
                        group_id=group["id"],
                        name=r["name"],
                    )
                except Exception as e:
                    logger.error(
                        "reminder_send_failed",
                        reminder_id=r["id"],
                        group_id=group["id"],
                        error=str(e),
                    )

    def _should_fire_today(self, reminder, now):
        start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        next_fire = get_next_fire_date(reminder, start_of_day)
        return next_fire.date() == now.date()
