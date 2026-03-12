"""Handler for /sync command — pulls Google Sheet into DB."""

from __future__ import annotations

import asyncio
from typing import Optional

from telegram import Update
from telegram.ext import CommandHandler, ContextTypes, filters

from bot.repositories.admin_repository import AdminRepository
from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from bot.services.sheets_client import SheetsClient
from bot.services.sheets_sync import SheetsSyncService
from utils.logging import get_logger

logger = get_logger(__name__)


class SyncHandler:
    """Handler for the /sync command."""

    def __init__(
        self,
        admin_repo: AdminRepository,
        group_repo: GroupRepository,
        reminder_repo: ReminderRepository,
        sheets_client: Optional[SheetsClient],
    ):
        self.admin_repo = admin_repo
        self.group_repo = group_repo
        self.reminder_repo = reminder_repo
        self.sheets_client = sheets_client
        self.sync_service = SheetsSyncService(
            group_repo=group_repo,
            reminder_repo=reminder_repo,
        )

    def get_handlers(self) -> list:
        return [
            CommandHandler("sync", self._handle_sync, filters=filters.ChatType.PRIVATE),
        ]

    async def _handle_sync(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        user = update.effective_user
        group_ids = await self.admin_repo.get_groups_for_admin(user.id)

        if not group_ids:
            await update.message.reply_text("Вы не администратор ни одной группы.")
            return

        group_id = group_ids[0]
        group = await self.group_repo.get_by_id(group_id)

        if not group or not group.get("sheet_url"):
            await update.message.reply_text(
                "Таблица не подключена. Используйте /settings → «Подключить таблицу»."
            )
            return

        if not self.sheets_client:
            await update.message.reply_text(
                "Google Sheets не настроен. Проверьте GOOGLE_SERVICE_ACCOUNT_FILE в .env."
            )
            return

        await update.message.reply_text("Синхронизирую... ⏳")

        try:
            worksheet = await asyncio.to_thread(self.sheets_client.open_by_url, group["sheet_url"])
            result = await self.sync_service.sync_from_worksheet(group_id, worksheet)
        except Exception as e:
            logger.error("sync_failed", group_id=group_id, error=str(e))
            await update.message.reply_text(
                f"Ошибка синхронизации: {e}\n\nПроверьте доступ к таблице."
            )
            return

        if result.skipped:
            await update.message.reply_text("Изменений нет — таблица не менялась.")
            return

        lines = [f"✅ Синхронизировано: {result.synced} напоминаний."]
        if result.errors:
            lines.append(f"\n⚠️ Ошибки ({len(result.errors)}):")
            for err in result.errors[:5]:
                lines.append(f"  • {err}")
            if len(result.errors) > 5:
                lines.append(f"  ...и ещё {len(result.errors) - 5}")

        await update.message.reply_text("\n".join(lines))
