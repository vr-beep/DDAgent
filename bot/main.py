"""Main entry point for Dobry Dom Telegram bot."""

import os
import sys
from pathlib import Path

from telegram.ext import Application

sys.path.insert(0, str(Path(__file__).parent.parent))

from bot.handlers import SettingsHandler, SetupHandler, SyncHandler, TestHandler
from bot.handlers.dm_fallback import get_dm_fallback_handler
from bot.jobs.reminder_job import ReminderJob
from bot.repositories import AdminRepository, GroupRepository, ReminderRepository
from bot.services import GroupService
from bot.services.sheets_client import SheetsClient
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


async def post_init(app: Application) -> None:
    """Called by run_polling after the event loop is running."""
    settings = get_settings()

    db = await init_db(settings.database_path)
    await run_migrations(db)

    # Repositories
    admin_repo = AdminRepository(db)
    group_repo = GroupRepository(db)
    reminder_repo = ReminderRepository(db)

    # Services
    group_service = GroupService(group_repo=group_repo)

    # Google Sheets client (optional)
    sheets_client = None
    if settings.google_service_account_file and settings.google_service_account_file.exists():
        sheets_client = SheetsClient(settings.google_service_account_file)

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
        sheets_client=sheets_client,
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

    sync_handler = SyncHandler(
        admin_repo=admin_repo,
        group_repo=group_repo,
        reminder_repo=reminder_repo,
        sheets_client=sheets_client,
    )
    for handler in sync_handler.get_handlers():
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

    # Nightly sheet sync (3:00 AM)
    from datetime import time as dt_time
    from bot.services.sheets_sync import SheetsSyncService
    sync_service = SheetsSyncService(group_repo=group_repo, reminder_repo=reminder_repo)

    async def nightly_sync_callback(context):
        if not sheets_client:
            return
        import asyncio as _asyncio
        for group in await group_repo.get_all_active():
            if not group.get("sheet_url"):
                continue
            try:
                ws = await _asyncio.to_thread(sheets_client.open_by_url, group["sheet_url"])
                await sync_service.sync_from_worksheet(group["id"], ws)
            except Exception as e:
                logger.error("nightly_sync_failed", group_id=group["id"], error=str(e))

    app.job_queue.run_daily(nightly_sync_callback, time=dt_time(3, 0))

    active_groups = await group_repo.get_all_active()
    logger.info(
        "bot_configured",
        active_groups=len(active_groups),
    )


async def post_shutdown(app: Application) -> None:
    """Called by run_polling during shutdown."""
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

    try:
        app = (
            Application.builder()
            .token(settings.telegram_bot_token)
            .post_init(post_init)
            .post_shutdown(post_shutdown)
            .build()
        )
        app.run_polling(drop_pending_updates=True)
    except KeyboardInterrupt:
        logger.info("interrupted")
    except Exception as e:
        logger.error("startup_failed", error=str(e))
        raise
    finally:
        remove_pid()


if __name__ == "__main__":
    main()
