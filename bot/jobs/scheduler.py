"""Job scheduler with retry logic and error handling."""

from datetime import timedelta
from typing import Any, Callable, Coroutine

from telegram import Bot
from telegram.ext import Application

from utils.logging import get_logger

logger = get_logger(__name__)

# Type for async job functions
JobFunc = Callable[..., Coroutine[Any, Any, None]]


class JobScheduler:
    """Scheduler for background jobs with retry logic."""

    def __init__(
        self,
        app: Application,
        timezone: str,
        admin_ids: list[int],
        max_retries: int = 3,
        retry_delay_hours: float = 1.0,
    ):
        self.app = app
        self.admin_ids = admin_ids
        self.max_retries = max_retries
        self.retry_delay = timedelta(hours=retry_delay_hours)
        self._retry_counts: dict[str, int] = {}

    @property
    def bot(self) -> Bot:
        return self.app.bot

    async def run_job_now(self, name: str, job_func: JobFunc, *args: Any, **kwargs: Any) -> bool:
        """Run a job immediately (for manual triggers)."""
        try:
            logger.info("job_manual_trigger", name=name)
            await job_func(*args, **kwargs)
            logger.info("job_manual_completed", name=name)
            return True
        except Exception as e:
            logger.error("job_manual_failed", name=name, error=str(e))
            return False

    async def _notify_admins_failure(self, job_name: str, error: str) -> None:
        """Notify admins about job failure."""
        message = (
            f"⚠️ Job failed after {self.max_retries} attempts\n\n"
            f"Job: {job_name}\n"
            f"Error: {error}\n\n"
            f"Use /forceschedule {job_name} to retry manually"
        )

        for admin_id in self.admin_ids:
            try:
                await self.bot.send_message(chat_id=admin_id, text=message)
            except Exception as e:
                logger.error(
                    "admin_notification_failed",
                    admin_id=admin_id,
                    error=str(e),
                )
