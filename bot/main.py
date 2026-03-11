"""Main entry point for Dobry Dom Telegram bot."""

import asyncio
import os
import sys
from pathlib import Path

from telegram.ext import Application

sys.path.insert(0, str(Path(__file__).parent.parent))

from bot.handlers import SettingsHandler, SetupHandler, TestHandler
from bot.handlers.dm_fallback import get_dm_fallback_handler
from bot.jobs.reminder_job import ReminderJob
from bot.repositories import AdminRepository, GroupRepository, ReminderRepository
from bot.services import GroupService
from config.settings import get_settings, load_settings
from database.db import close_db, init_db
from database.migrate import run_migrations
from utils.logging import get_logger, setup_logging

logger = get_logger(__name__)

PID_FILE = Path("data/bot.pid")


def write_pid():
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))


def remove_pid():
    PID_FILE.unlink(missing_ok=True)


async def setup_bot() -> Application:
    """Set up and configure the bot application."""
    settings = get_settings()

    db = await init_db(settings.database_path)
    await run_migrations(db)

    # Repositories
    admin_repo = AdminRepository(db)
    group_repo = GroupRepository(db)
    reminder_repo = ReminderRepository(db)

    # Services
    group_service = GroupService(group_repo=group_repo)

    # Build application
    app = Application.builder().token(settings.telegram_bot_token).build()

    # Handlers
    setup_handler = SetupHandler(
        group_service=group_service,
        admin_repo=admin_repo,
        group_repo=group_repo,
        reminder_repo=reminder_repo,
    )

    settings_handler = SettingsHandler(
        admin_repo=admin_repo,
        group_repo=group_repo,
        reminder_repo=reminder_repo,
    )

    test_handler = TestHandler(
        admin_repo=admin_repo,
        group_repo=group_repo,
        reminder_repo=reminder_repo,
    )

    # Register handlers (order matters: setup first, then settings, then test, then DM fallback last)
    for handler in setup_handler.get_handlers():
        app.add_handler(handler)

    for handler in settings_handler.get_handlers():
        app.add_handler(handler)

    for handler in test_handler.get_handlers():
        app.add_handler(handler)

    app.add_handler(get_dm_fallback_handler())

    # Job scheduling
    reminder_job = ReminderJob(
        bot=app.bot,
        group_repo=group_repo,
        reminder_repo=reminder_repo,
    )

    async def reminder_callback(context):
        try:
            await reminder_job.run()
        except Exception as e:
            logger.error("reminder_job_failed", error=str(e))

    app.job_queue.run_repeating(reminder_callback, interval=60, first=10)

    active_groups = await group_repo.get_all_active()
    logger.info(
        "bot_configured",
        active_groups=len(active_groups),
    )

    return app


async def shutdown(app: Application) -> None:
    """Clean up on shutdown."""
    logger.info("shutting_down")
    await close_db()


def main() -> None:
    """Main entry point."""
    settings = load_settings()

    setup_logging(
        log_level=settings.log_level,
        json_output=settings.json_log_output,
    )

    logger.info("starting_bot", version="3.0.0")

    write_pid()
    logger.info("pid_written", pid=os.getpid(), path=str(PID_FILE))

    app = None
    loop = asyncio.new_event_loop()
    try:
        app = loop.run_until_complete(setup_bot())
        app.run_polling(drop_pending_updates=True)
    except KeyboardInterrupt:
        logger.info("interrupted")
    except Exception as e:
        logger.error("startup_failed", error=str(e))
        raise
    finally:
        if app:
            loop.run_until_complete(shutdown(app))
        loop.close()
        remove_pid()


if __name__ == "__main__":
    main()
