"""Test and reset handlers for development/debugging."""

from datetime import datetime

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    filters,
)

from bot.repositories.admin_repository import AdminRepository
from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from utils.logging import get_logger
from utils.next_fire import DEFAULT_TZ, format_next_fire, get_next_fire_date

logger = get_logger(__name__)

_ICONS = {"Уборка": "🧹", "Баки": "🗑", "Оплата 2-го": "💰", "Оплата 5-го": "💰"}


class TestHandler:
    """Handlers for /test (fire a reminder) and /reset (wipe group data)."""

    def __init__(
        self,
        admin_repo: AdminRepository,
        group_repo: GroupRepository,
        reminder_repo: ReminderRepository,
    ):
        self.admin_repo = admin_repo
        self.group_repo = group_repo
        self.reminder_repo = reminder_repo

    def get_handlers(self) -> list:
        return [
            CommandHandler("test", self._test_entry, filters=filters.ChatType.PRIVATE),
            CallbackQueryHandler(self._test_fire, pattern=r"^test_fire:"),
            CommandHandler("reset", self._reset, filters=filters.ChatType.PRIVATE),
        ]

    # ------------------------------------------------------------------
    # /test — list reminders as buttons
    # ------------------------------------------------------------------

    async def _test_entry(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        user = update.effective_user
        group_ids = await self.admin_repo.get_groups_for_admin(user.id)

        if not group_ids:
            await update.message.reply_text("Вы не администратор ни одной группы.")
            return

        group_id = group_ids[0]
        reminders = await self.reminder_repo.get_all_active(group_id)

        if not reminders:
            await update.message.reply_text("Нет активных напоминаний.")
            return

        now = datetime.now(DEFAULT_TZ)
        buttons = []
        for r in reminders:
            icon = _ICONS.get(r["name"], "🔔")
            next_dt = get_next_fire_date(r, now)
            next_str = format_next_fire(next_dt)
            label = f"{icon} {r['name']} (→ {next_str})"
            buttons.append([InlineKeyboardButton(label, callback_data=f"test_fire:{r['id']}:{group_id}")])

        keyboard = InlineKeyboardMarkup(buttons)
        await update.message.reply_text(
            "Выберите напоминание для тестовой отправки в группу:",
            reply_markup=keyboard,
        )

    async def _test_fire(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Fire a single reminder to the group immediately."""
        query = update.callback_query
        await query.answer()

        parts = query.data.split(":")
        if len(parts) != 3:
            return
        reminder_id = int(parts[1])
        group_id = int(parts[2])

        user = query.from_user
        if not await self.admin_repo.is_admin(user.id, group_id):
            await query.edit_message_text("Нет доступа.")
            return

        reminder = await self.reminder_repo.get_by_id(reminder_id)
        if not reminder:
            await query.edit_message_text("Напоминание не найдено.")
            return

        group = await self.group_repo.get_by_id(group_id)
        if not group:
            await query.edit_message_text("Группа не найдена.")
            return

        await context.bot.send_message(
            chat_id=group["chat_id"],
            text=reminder["text"],
        )

        icon = _ICONS.get(reminder["name"], "🔔")
        await query.edit_message_text(f"✅ {icon} «{reminder['name']}» отправлено в группу.")

        logger.info(
            "test_reminder_fired",
            reminder_id=reminder_id,
            group_id=group_id,
            by=user.id,
        )

    # ------------------------------------------------------------------
    # /reset — wipe all group data
    # ------------------------------------------------------------------

    async def _reset(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        user = update.effective_user
        group_ids = await self.admin_repo.get_groups_for_admin(user.id)

        if not group_ids:
            await update.message.reply_text("Вы не администратор ни одной группы.")
            return

        group_id = group_ids[0]

        await self.group_repo.delete(group_id)

        await update.message.reply_text(
            "Всё удалено. Добавьте бота в группу заново, чтобы начать с нуля."
        )

        logger.info("group_reset", group_id=group_id, by=user.id)
