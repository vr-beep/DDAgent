"""Job scheduler with retry logic and error handling."""

import asyncio
from datetime import datetime, time, timedelta
from typing import Any, Callable, Coroutine, Optional
from zoneinfo import ZoneInfo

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
        """Initialize job scheduler.

        Args:
            app: Telegram Application
            timezone: Timezone string (e.g., "America/Los_Angeles")
            admin_ids: List of admin Telegram IDs for notifications
            max_retries: Maximum retry attempts
            retry_delay_hours: Hours between retries
        """
        self.app = app
        self.tz = ZoneInfo(timezone)
        self.admin_ids = admin_ids
        self.max_retries = max_retries
        self.retry_delay = timedelta(hours=retry_delay_hours)
        self._retry_counts: dict[str, int] = {}

    @property
    def bot(self) -> Bot:
        """Get bot instance."""
        return self.app.bot

    def schedule_daily(
        self,
        name: str,
        job_func: JobFunc,
        run_time: time,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        """Schedule a job to run daily at a specific time.

        Args:
            name: Job name for logging
            job_func: Async function to run
            run_time: Time of day to run
            *args: Arguments to pass to job_func
            **kwargs: Keyword arguments to pass to job_func
        """
        async def wrapped_callback(context: Any) -> None:
            await self._run_with_retry(name, job_func, *args, **kwargs)

        self.app.job_queue.run_daily(
            wrapped_callback,
            time=run_time,
            name=name,
        )

        logger.info(
            "job_scheduled_daily",
            name=name,
            time=run_time.isoformat(),
            timezone=str(self.tz),
        )

    def schedule_monthly(
        self,
        name: str,
        job_func: JobFunc,
        day: int,
        run_time: time,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        """Schedule a job to run on specific day of month.

        Args:
            name: Job name for logging
            job_func: Async function to run
            day: Day of month (1-31, -1 for last day)
            run_time: Time of day to run
            *args: Arguments to pass to job_func
            **kwargs: Keyword arguments to pass to job_func
        """
        async def wrapped_callback(context: Any) -> None:
            now = datetime.now(self.tz)

            # Check if it's the right day
            if day == -1:
                # Last day of month
                next_month = (now.replace(day=28) + timedelta(days=4)).replace(day=1)
                last_day = next_month - timedelta(days=1)
                if now.day != last_day.day:
                    return
            elif now.day != day:
                return

            await self._run_with_retry(name, job_func, *args, **kwargs)

        # Run daily but check day in callback
        self.app.job_queue.run_daily(
            wrapped_callback,
            time=run_time,
            name=name,
        )

        day_str = "last" if day == -1 else str(day)
        logger.info(
            "job_scheduled_monthly",
            name=name,
            day=day_str,
            time=run_time.isoformat(),
        )

    def schedule_weekly(
        self,
        name: str,
        job_func: JobFunc,
        weekday: int,
        run_time: time,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        """Schedule a job to run on specific weekday.

        Args:
            name: Job name for logging
            job_func: Async function to run
            weekday: Day of week (0=Monday, 2=Wednesday, etc.)
            run_time: Time of day to run
            *args: Arguments to pass to job_func
            **kwargs: Keyword arguments to pass to job_func
        """
        async def wrapped_callback(context: Any) -> None:
            await self._run_with_retry(name, job_func, *args, **kwargs)

        self.app.job_queue.run_daily(
            wrapped_callback,
            time=run_time,
            days=(weekday,),
            name=name,
        )

        weekday_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        logger.info(
            "job_scheduled_weekly",
            name=name,
            weekday=weekday_names[weekday],
            time=run_time.isoformat(),
        )

    async def _run_with_retry(
        self,
        name: str,
        job_func: JobFunc,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        """Run job with retry logic.

        Args:
            name: Job name
            job_func: Job function
            *args: Arguments
            **kwargs: Keyword arguments
        """
        retry_key = name
        retry_count = self._retry_counts.get(retry_key, 0)

        try:
            logger.info("job_starting", name=name, attempt=retry_count + 1)
            await job_func(*args, **kwargs)
            logger.info("job_completed", name=name)

            # Reset retry count on success
            self._retry_counts[retry_key] = 0

        except Exception as e:
            retry_count += 1
            self._retry_counts[retry_key] = retry_count

            logger.error(
                "job_failed",
                name=name,
                error=str(e),
                attempt=retry_count,
                max_retries=self.max_retries,
            )

            if retry_count < self.max_retries:
                # Schedule retry
                self.app.job_queue.run_once(
                    lambda ctx: asyncio.create_task(
                        self._run_with_retry(name, job_func, *args, **kwargs)
                    ),
                    when=self.retry_delay,
                    name=f"{name}_retry_{retry_count}",
                )
                logger.info(
                    "job_retry_scheduled",
                    name=name,
                    retry_in_hours=self.retry_delay.total_seconds() / 3600,
                )
            else:
                # Max retries reached, notify admins
                await self._notify_admins_failure(name, str(e))
                self._retry_counts[retry_key] = 0  # Reset for next scheduled run

    async def _notify_admins_failure(self, job_name: str, error: str) -> None:
        """Notify admins about job failure.

        Args:
            job_name: Name of failed job
            error: Error message
        """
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

    async def run_job_now(self, name: str, job_func: JobFunc, *args: Any, **kwargs: Any) -> bool:
        """Run a job immediately (for manual triggers).

        Args:
            name: Job name
            job_func: Job function
            *args: Arguments
            **kwargs: Keyword arguments

        Returns:
            True if job completed successfully
        """
        try:
            logger.info("job_manual_trigger", name=name)
            await job_func(*args, **kwargs)
            logger.info("job_manual_completed", name=name)
            return True
        except Exception as e:
            logger.error("job_manual_failed", name=name, error=str(e))
            return False
