"""Main entry point for Dobry Dom Telegram bot."""

import asyncio
import sys
from datetime import time
from pathlib import Path

from telegram.ext import Application

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import load_settings, get_settings
from database.db import init_db, close_db
from database.migrate import run_migrations
from utils.logging import setup_logging, get_logger

from bot.repositories import (
    AdminRepository,
    RoomRepository,
    ResidentRepository,
    PaymentRepository,
    GarbageRepository,
    SettingsRepository,
)
from bot.services import (
    CalendarService,
    ResidentService,
    RotationService,
    PaymentService,
    OpenAIService,
    GoogleSheetsService,
)
from bot.handlers import (
    AdminHandler,
    MemberHandler,
    PaymentHandler,
    OnboardingHandler,
    GarbageHandler,
)
from bot.jobs import (
    JobScheduler,
    MonthlyScheduleJob,
    PaymentReminderJob,
    GarbageReminderJob,
    PaymentFollowupJob,
)

logger = get_logger(__name__)


async def setup_bot() -> Application:
    """Set up and configure the bot application.

    Returns:
        Configured Application instance
    """
    settings = get_settings()

    # Initialize database
    db = await init_db(settings.database_path)
    await run_migrations(db)

    # Initialize repositories
    admin_repo = AdminRepository(db)
    room_repo = RoomRepository(db)
    resident_repo = ResidentRepository(db)
    payment_repo = PaymentRepository(db)
    garbage_repo = GarbageRepository(db)
    settings_repo = SettingsRepository(db)

    # Add initial admin
    await admin_repo.add(settings.initial_admin_id)

    # Initialize services
    calendar_service = CalendarService(settings.cleaning_reference_date)

    openai_service = OpenAIService(
        api_key=settings.openai_api_key,
        model=settings.openai_model,
    )

    resident_service = ResidentService(
        resident_repo=resident_repo,
        room_repo=room_repo,
        admin_repo=admin_repo,
    )

    rotation_service = RotationService(
        garbage_repo=garbage_repo,
        resident_repo=resident_repo,
        settings_repo=settings_repo,
        calendar_service=calendar_service,
    )

    payment_service = PaymentService(
        payment_repo=payment_repo,
        room_repo=room_repo,
        settings_repo=settings_repo,
        admin_repo=admin_repo,
        calendar_service=calendar_service,
    )

    # Build application
    app = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .build()
    )

    # Get admin IDs for notifications
    admins = await admin_repo.get_all()
    admin_ids = [a["telegram_id"] for a in admins]

    # Initialize handlers
    onboarding_handler = OnboardingHandler(resident_service)
    member_handler = MemberHandler(
        resident_service=resident_service,
        openai_service=openai_service,
        room_repo=room_repo,
        resident_repo=resident_repo,
        group_chat_id=settings.group_chat_id,
        admin_ids=admin_ids,
    )
    garbage_handler = GarbageHandler(
        garbage_repo=garbage_repo,
        resident_repo=resident_repo,
    )
    payment_handler = PaymentHandler(
        payment_service=payment_service,
        openai_service=openai_service,
        resident_repo=resident_repo,
        admin_repo=admin_repo,
        admin_ids=admin_ids,
        timeout_minutes=settings.conversation_timeout_minutes,
    )
    # Initialize sheets service
    sheets_service = GoogleSheetsService()

    admin_handler = AdminHandler(
        admin_repo=admin_repo,
        room_repo=room_repo,
        resident_repo=resident_repo,
        payment_repo=payment_repo,
        garbage_repo=garbage_repo,
        settings_repo=settings_repo,
        resident_service=resident_service,
        payment_service=payment_service,
        rotation_service=rotation_service,
        openai_service=openai_service,
        sheets_service=sheets_service,
    )

    # Register handlers
    for handler in onboarding_handler.get_handlers():
        app.add_handler(handler)

    for handler in member_handler.get_handlers():
        app.add_handler(handler)

    for handler in garbage_handler.get_handlers():
        app.add_handler(handler)

    for handler in payment_handler.get_handlers():
        app.add_handler(handler)

    for handler in admin_handler.get_handlers():
        app.add_handler(handler)

    # Initialize job scheduler
    scheduler = JobScheduler(
        app=app,
        timezone=settings.timezone,
        admin_ids=admin_ids,
    )

    # Initialize jobs
    monthly_job = MonthlyScheduleJob(
        bot=app.bot,
        group_chat_id=settings.group_chat_id,
        rotation_service=rotation_service,
        payment_service=payment_service,
        calendar_service=calendar_service,
        openai_service=openai_service,
    )

    payment_reminder_job = PaymentReminderJob(
        bot=app.bot,
        group_chat_id=settings.group_chat_id,
        admin_username=settings.admin_username,
    )

    garbage_reminder_job = GarbageReminderJob(
        bot=app.bot,
        rotation_service=rotation_service,
        garbage_repo=garbage_repo,
    )

    payment_followup_job = PaymentFollowupJob(
        bot=app.bot,
        payment_service=payment_service,
        resident_repo=resident_repo,
        settings_repo=settings_repo,
    )

    # Schedule jobs
    # Monthly schedule - last day of month at 18:00
    scheduler.schedule_monthly(
        name="monthly_schedule",
        job_func=monthly_job.run,
        day=-1,  # Last day
        run_time=time(18, 0),
    )

    # Payment reminder - 2nd of month at 10:00
    scheduler.schedule_monthly(
        name="payment_reminder",
        job_func=payment_reminder_job.run,
        day=2,
        run_time=time(10, 0),
    )

    # Garbage reminder - Every Wednesday at 11:00
    scheduler.schedule_weekly(
        name="garbage_reminder",
        job_func=garbage_reminder_job.run,
        weekday=2,  # Wednesday
        run_time=time(11, 0),
    )

    # Payment follow-up - Daily at 10:00 (checks if it's a configured day)
    scheduler.schedule_daily(
        name="payment_followup",
        job_func=payment_followup_job.run,
        run_time=time(10, 0),
    )

    logger.info(
        "bot_configured",
        group_chat_id=settings.group_chat_id,
        timezone=settings.timezone,
        admin_count=len(admin_ids),
    )

    return app


async def shutdown(app: Application) -> None:
    """Clean up on shutdown.

    Args:
        app: Application instance
    """
    logger.info("shutting_down")
    await close_db()


def main() -> None:
    """Main entry point."""
    # Load settings
    settings = load_settings()

    # Setup logging
    setup_logging(
        log_level=settings.log_level,
        json_output=False,  # Console output for now
    )

    logger.info("starting_bot", version="1.0.0")

    app = None
    # Run bot
    try:
        app = asyncio.get_event_loop().run_until_complete(setup_bot())
        app.run_polling(drop_pending_updates=True)
    except KeyboardInterrupt:
        logger.info("interrupted")
    except Exception as e:
        logger.error("startup_failed", error=str(e))
        raise
    finally:
        if app:
            asyncio.get_event_loop().run_until_complete(shutdown(app))


if __name__ == "__main__":
    main()
