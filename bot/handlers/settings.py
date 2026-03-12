"""Settings handler for changing bot configuration (UC-2)."""

import asyncio
from datetime import datetime
from enum import IntEnum, auto
from typing import Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.repositories.admin_repository import AdminRepository
from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from bot.services.sheets_client import SheetsClient
from utils.date_parser import parse_russian_date
from utils.logging import get_logger
from utils.next_fire import DEFAULT_TZ, format_next_fire, get_next_fire_date

logger = get_logger(__name__)


class _States(IntEnum):
    CHOOSING = auto()
    WAITING_NEW_DATE = auto()
    WAITING_ADMIN_INPUT = auto()
    WAITING_SHEET_URL = auto()


class SettingsHandler:
    """Handler for the /settings conversation."""

    def __init__(
        self,
        admin_repo: AdminRepository,
        group_repo: GroupRepository,
        reminder_repo: ReminderRepository,
        sheets_client: Optional[SheetsClient] = None,
    ):
        self.admin_repo = admin_repo
        self.group_repo = group_repo
        self.reminder_repo = reminder_repo
        self.sheets_client = sheets_client

    def get_handlers(self) -> list:
        conversation = ConversationHandler(
            entry_points=[
                CommandHandler("settings", self._entry, filters=filters.ChatType.PRIVATE),
            ],
            states={
                _States.CHOOSING: [
                    CallbackQueryHandler(self._on_choice, pattern=r"^settings:"),
                ],
                _States.WAITING_NEW_DATE: [
                    MessageHandler(
                        filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
                        self._handle_new_date,
                    ),
                ],
                _States.WAITING_ADMIN_INPUT: [
                    MessageHandler(
                        filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
                        self._handle_admin_input,
                    ),
                    MessageHandler(
                        filters.FORWARDED & filters.ChatType.PRIVATE,
                        self._handle_admin_forward,
                    ),
                ],
                _States.WAITING_SHEET_URL: [
                    MessageHandler(
                        filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
                        self._handle_sheet_url_input,
                    ),
                ],
            },
            fallbacks=[
                CommandHandler("cancel", self._handle_cancel),
                CallbackQueryHandler(self._handle_cancel_button, pattern=r"^settings:cancel$"),
            ],
            per_chat=True,
            per_user=True,
        )
        return [conversation]

    # ------------------------------------------------------------------
    # Entry: /settings
    # ------------------------------------------------------------------

    async def _entry(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        user = update.effective_user
        group_ids = await self.admin_repo.get_groups_for_admin(user.id)

        if not group_ids:
            await update.message.reply_text("Вы не являетесь администратором ни одной группы.")
            return ConversationHandler.END

        group_id = group_ids[0]
        group = await self.group_repo.get_by_id(group_id)
        if not group or not group.get("setup_complete"):
            await update.message.reply_text("Сначала завершите настройку группы.")
            return ConversationHandler.END

        context.user_data["settings_group_id"] = group_id

        reminders = await self.reminder_repo.get_all_active(group_id)
        now = datetime.now(DEFAULT_TZ)

        cleaning = next((r for r in reminders if r["schedule_type"] == "biweekly"), None)
        if cleaning:
            next_dt = get_next_fire_date(cleaning, now)
            next_str = format_next_fire(next_dt)
            status_line = f"Следующая уборка: {next_str}"
            context.user_data["settings_cleaning_id"] = cleaning["id"]
        else:
            status_line = "Уборка не настроена"

        buttons = []
        if group.get("sheet_url"):
            buttons.append([InlineKeyboardButton("Открыть таблицу", callback_data="settings:sheet_open")])
        else:
            buttons.append([InlineKeyboardButton("Изменить дату уборки", callback_data="settings:date")])
            buttons.append([InlineKeyboardButton("Подключить таблицу", callback_data="settings:sheet")])
        buttons.append([InlineKeyboardButton("Добавить администратора", callback_data="settings:admin")])
        buttons.append([InlineKeyboardButton("Отмена", callback_data="settings:cancel")])
        keyboard = InlineKeyboardMarkup(buttons)

        await update.message.reply_text(
            f"Вот текущие настройки 📋\n{status_line}",
            reply_markup=keyboard,
        )
        return _States.CHOOSING

    # ------------------------------------------------------------------
    # Button choice
    # ------------------------------------------------------------------

    async def _on_choice(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        await query.answer()
        choice = query.data.split(":")[1]

        if choice == "date":
            await query.edit_message_text(
                "Введите новую дату следующей уборки, например: 15 марта"
            )
            return _States.WAITING_NEW_DATE

        if choice == "admin":
            await query.edit_message_text(
                "Перешлите сообщение от нового администратора или введите username."
            )
            return _States.WAITING_ADMIN_INPUT

        if choice == "sheet":
            return await self._handle_sheet_create(query, context)

        if choice == "sheet_open":
            return await self._handle_sheet_open(query, context)

        return await self._cancel(query, context)

    # ------------------------------------------------------------------
    # Change cleaning date
    # ------------------------------------------------------------------

    async def _handle_new_date(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        text = update.message.text.strip()
        parsed = parse_russian_date(text)

        if parsed is None:
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton("Отмена", callback_data="settings:cancel")],
            ])
            await update.message.reply_text(
                "Напишите день и месяц, например: 15 марта или 15.03",
                reply_markup=keyboard,
            )
            return _States.WAITING_NEW_DATE

        cleaning_id = context.user_data.get("settings_cleaning_id")
        if cleaning_id:
            await self.reminder_repo.update(cleaning_id, reference_date=parsed.isoformat())

        now = datetime.now(DEFAULT_TZ)
        reminder = await self.reminder_repo.get_by_id(cleaning_id) if cleaning_id else None
        if reminder:
            next_dt = get_next_fire_date(reminder, now)
            next_str = format_next_fire(next_dt)
        else:
            next_str = parsed.isoformat()

        await update.message.reply_text(f"Дата уборки обновлена. Следующая: {next_str}.")

        logger.info("cleaning_date_updated", reminder_id=cleaning_id, new_date=parsed.isoformat())
        self._clear_user_data(context)
        return ConversationHandler.END

    # ------------------------------------------------------------------
    # Add admin
    # ------------------------------------------------------------------

    async def _handle_admin_input(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Handle username input for adding admin."""
        text = update.message.text.strip().lstrip("@")
        if not text:
            await update.message.reply_text("Введите username или перешлите сообщение.")
            return _States.WAITING_ADMIN_INPUT

        # We can't resolve username → telegram_id without the user interacting with bot.
        # Store the username for record-keeping; actual admin linking happens
        # when that user sends /start to the bot.
        group_id = context.user_data["settings_group_id"]
        await update.message.reply_text(
            f"Попросите @{text} написать /start боту в ЛС. "
            f"После этого он будет добавлен как администратор."
        )

        logger.info("admin_invite_sent", username=text, group_id=group_id)
        self._clear_user_data(context)
        return ConversationHandler.END

    async def _handle_admin_forward(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Handle forwarded message to extract user ID for new admin."""
        fwd = update.message.forward_origin
        if not fwd or not hasattr(fwd, "sender_user") or not fwd.sender_user:
            await update.message.reply_text(
                "Не удалось определить пользователя. Попробуйте ввести username."
            )
            return _States.WAITING_ADMIN_INPUT

        new_admin = fwd.sender_user
        group_id = context.user_data["settings_group_id"]
        await self.admin_repo.add(new_admin.id, group_id, added_by=update.effective_user.id)

        await update.message.reply_text(
            f"Администратор {new_admin.first_name} добавлен."
        )

        logger.info("admin_added", telegram_id=new_admin.id, group_id=group_id)
        self._clear_user_data(context)
        return ConversationHandler.END

    # ------------------------------------------------------------------
    # Sheet linking
    # ------------------------------------------------------------------

    async def _handle_sheet_create(
        self, query, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Ask the user to paste a Google Sheets URL."""
        if not self.sheets_client:
            await query.edit_message_text(
                "Google Sheets не настроен. Проверьте GOOGLE_SERVICE_ACCOUNT_FILE в .env."
            )
            self._clear_user_data(context)
            return ConversationHandler.END

        sa_email = self.sheets_client.get_service_account_email()
        template_url = (
            "https://docs.google.com/spreadsheets/d/"
            "1LoPdTgx3Ka2qieEdiAADXnfuncZRMhEufrUBz2XgM6E/edit?usp=sharing"
        )

        await query.edit_message_text(
            "Чтобы подключить таблицу:\n\n"
            f"1. Откройте шаблон:\n{template_url}\n\n"
            "2. Файл → Создать копию\n\n"
            "3. В копии откройте доступ для:\n"
            f"   {sa_email}\n"
            "   (роль: Редактор)\n\n"
            "4. Скопируйте ссылку на вашу копию и отправьте сюда."
        )
        return _States.WAITING_SHEET_URL

    async def _handle_sheet_url_input(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Handle pasted Google Sheets URL."""
        url = update.message.text.strip()

        if "docs.google.com/spreadsheets" not in url:
            await update.message.reply_text(
                "Это не похоже на ссылку Google-таблицы.\n"
                "Пример: https://docs.google.com/spreadsheets/d/..."
            )
            return _States.WAITING_SHEET_URL

        group_id = context.user_data["settings_group_id"]

        await update.message.reply_text("Проверяю доступ... ⏳")

        try:
            worksheet = await asyncio.to_thread(self.sheets_client.open_by_url, url)
            all_values = await asyncio.to_thread(worksheet.get_all_values)
        except Exception as e:
            logger.error("sheet_access_failed", group_id=group_id, url=url, error=str(e))
            sa_email = self.sheets_client.get_service_account_email()
            await update.message.reply_text(
                f"Не удалось открыть таблицу: {e}\n\n"
                f"Убедитесь, что доступ открыт для:\n{sa_email}"
            )
            return _States.WAITING_SHEET_URL

        # Seed existing reminders into empty sheet
        content_rows = all_values[1:] if len(all_values) > 1 else []
        non_empty = [r for r in content_rows if any(cell.strip() for cell in r)]
        if not non_empty:
            reminders = await self.reminder_repo.get_all_active(group_id)
            if reminders:
                seed_rows = SheetsClient.build_seed_rows(reminders)
                start_row = 2
                end_row = start_row + len(seed_rows) - 1
                cell_range = f"A{start_row}:F{end_row}"
                await asyncio.to_thread(worksheet.update, seed_rows, cell_range)
                logger.info("sheet_seeded", group_id=group_id, rows=len(seed_rows))

        await self.group_repo.update_sheet_url(group_id, url)

        await update.message.reply_text(
            "Таблица подключена!\n\n"
            "Используйте /sync для синхронизации."
        )
        logger.info("sheet_linked", group_id=group_id, url=url)

        self._clear_user_data(context)
        return ConversationHandler.END

    async def _handle_sheet_open(
        self, query, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Return the stored sheet URL."""
        group_id = context.user_data["settings_group_id"]
        group = await self.group_repo.get_by_id(group_id)
        sheet_url = group.get("sheet_url", "") if group else ""

        if sheet_url:
            await query.edit_message_text(
                f"Ваша таблица:\n{sheet_url}\n\nИспользуйте /sync для синхронизации."
            )
        else:
            await query.edit_message_text("Таблица не подключена.")

        self._clear_user_data(context)
        return ConversationHandler.END

    # ------------------------------------------------------------------
    # Cancel
    # ------------------------------------------------------------------

    async def _handle_cancel(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        self._clear_user_data(context)
        await update.message.reply_text("Хорошо, отменила 👌")
        return ConversationHandler.END

    async def _handle_cancel_button(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        query = update.callback_query
        await query.answer()
        return await self._cancel(query, context)

    async def _cancel(self, query, context: ContextTypes.DEFAULT_TYPE) -> int:
        self._clear_user_data(context)
        await query.edit_message_text("Хорошо, отменила 👌")
        return ConversationHandler.END

    @staticmethod
    def _clear_user_data(context: ContextTypes.DEFAULT_TYPE) -> None:
        context.user_data.pop("settings_group_id", None)
        context.user_data.pop("settings_cleaning_id", None)
