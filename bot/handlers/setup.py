"""Setup wizard handler for new group onboarding (UC-1)."""

from __future__ import annotations

from datetime import date, datetime
from enum import IntEnum, auto

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.handlers.dm_fallback import COMMANDS_TEXT
from bot.repositories.admin_repository import AdminRepository
from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from bot.services.group_service import GroupService
from utils.date_parser import parse_russian_date
from utils.logging import get_logger
from utils.next_fire import DEFAULT_TZ, WEEKDAYS_RU, format_next_fire, get_next_fire_date

logger = get_logger(__name__)


class _States(IntEnum):
    WAITING_DATE = auto()
    WAITING_CONFIRM = auto()


class SetupHandler:
    """Handler for the group setup wizard."""

    def __init__(
        self,
        group_service: GroupService,
        admin_repo: AdminRepository,
        group_repo: GroupRepository,
        reminder_repo: ReminderRepository,
    ):
        self.group_service = group_service
        self.admin_repo = admin_repo
        self.group_repo = group_repo
        self.reminder_repo = reminder_repo

    def get_handlers(self) -> list:
        """Return handlers. Order matters: ChatMemberHandler first, then conversation."""
        conversation = ConversationHandler(
            entry_points=[
                CommandHandler("start", self._handle_start, filters=filters.ChatType.PRIVATE),
            ],
            states={
                _States.WAITING_DATE: [
                    MessageHandler(
                        filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
                        self._handle_date,
                    ),
                ],
                _States.WAITING_CONFIRM: [
                    CallbackQueryHandler(self._handle_confirm, pattern=r"^setup_confirm:"),
                ],
            },
            fallbacks=[
                CommandHandler("cancel", self._handle_cancel),
            ],
            per_chat=True,
            per_user=True,
        )

        return [
            ChatMemberHandler(self._on_bot_added, ChatMemberHandler.MY_CHAT_MEMBER),
            conversation,
        ]

    # ------------------------------------------------------------------
    # ChatMemberHandler: bot added/removed from group
    # ------------------------------------------------------------------

    async def _on_bot_added(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle my_chat_member event when bot is added to a group."""
        member = update.my_chat_member
        if not member:
            return

        new_status = member.new_chat_member.status
        old_status = member.old_chat_member.status
        chat_id = member.chat.id

        if new_status in ("left", "kicked"):
            existing = await self.group_repo.get_by_chat_id(chat_id)
            if existing:
                await self.group_repo.deactivate(existing["id"])
                logger.info("bot_removed_from_group", chat_id=chat_id, group_id=existing["id"])
            return

        if new_status not in ("member", "administrator"):
            return
        if old_status in ("member", "administrator"):
            return

        chat_title = member.chat.title or "группа"
        user = member.from_user

        logger.info("bot_added_to_group", chat_id=chat_id, chat_title=chat_title, by=user.id)

        chat_member = await context.bot.get_chat_member(chat_id, user.id)
        if chat_member.status not in ("administrator", "creator"):
            await context.bot.send_message(
                chat_id=chat_id,
                text="Меня может настроить только админ группы — попросите его, пожалуйста 🙏",
            )
            return

        existing = await self.group_repo.get_by_chat_id(chat_id)

        if existing and existing.get("setup_complete"):
            await context.bot.send_message(
                chat_id=chat_id,
                text="Рада вас снова видеть! Я уже настроена для этой группы 😊",
            )
            return

        if existing:
            group = existing
        else:
            group = await self.group_service.get_or_create_group(chat_id, name=chat_title)

        group_id = group["id"]
        await self.admin_repo.add(user.id, group_id, added_by=user.id)

        logger.info("admin_registered", telegram_id=user.id, group_id=group_id)

        bot_info = await context.bot.get_me()
        deep_link_url = f"https://t.me/{bot_info.username}?start=setup_{group_id}"

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("Давайте начнём 👋", url=deep_link_url)],
        ])

        msg = await context.bot.send_message(
            chat_id=chat_id,
            text="Привет! Я ваш помощник по дому 🏠\n\nБуду напоминать про уборку, оплату и мусор — чтобы ничего не забылось. Давайте настроимся!",
            reply_markup=keyboard,
        )

        # Store message id so we can edit it after setup completes
        context.bot_data[f"setup_msg_{chat_id}"] = msg.message_id

    # ------------------------------------------------------------------
    # /start with deep link payload
    # ------------------------------------------------------------------

    async def _handle_start(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int | None:
        """Handle /start command. If payload is setup_<group_id>, begin wizard."""
        args = context.args
        if not args or not args[0].startswith("setup_"):
            await update.message.reply_text(
                "Привет! Я ваш помощник по дому 🏠\n\n" + COMMANDS_TEXT
            )
            return ConversationHandler.END

        try:
            group_id = int(args[0].removeprefix("setup_"))
        except ValueError:
            return ConversationHandler.END

        user = update.effective_user
        is_admin = await self.admin_repo.is_admin(user.id, group_id)
        if not is_admin:
            await update.message.reply_text("Только администратор может настроить бота.")
            return ConversationHandler.END

        group = await self.group_repo.get_by_id(group_id)
        if not group:
            await update.message.reply_text("Группа не найдена.")
            return ConversationHandler.END

        if group.get("setup_complete"):
            await update.message.reply_text(
                "Эта группа уже настроена. Используйте /settings для изменений."
            )
            return ConversationHandler.END

        context.user_data["setup_group_id"] = group_id
        context.user_data["setup_chat_id"] = group["chat_id"]

        await update.message.reply_text(
            "Отлично, давайте разберёмся! 🧹\n\n"
            "Когда ближайшая уборка? Напишите дату, например: 15 марта"
        )
        return _States.WAITING_DATE

    # ------------------------------------------------------------------
    # Date input
    # ------------------------------------------------------------------

    async def _handle_date(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Parse date input and ask for confirmation."""
        text = update.message.text.strip()
        parsed = parse_russian_date(text)

        if parsed is None:
            await update.message.reply_text(
                "Напишите день и месяц, например: 15 марта или 15.03"
            )
            return _States.WAITING_DATE

        context.user_data["setup_ref_date"] = parsed.isoformat()

        fake_reminder = {"schedule_type": "biweekly", "schedule_day": parsed.weekday(),
                         "schedule_time": "09:00", "reference_date": parsed.isoformat()}
        next_dt = get_next_fire_date(fake_reminder, datetime.now(DEFAULT_TZ))
        display_date = format_next_fire(next_dt).split(",")[0]
        weekday_name = WEEKDAYS_RU[parsed.weekday()]

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("Да", callback_data="setup_confirm:yes"),
                InlineKeyboardButton("Изменить дату", callback_data="setup_confirm:change"),
            ],
        ])

        await update.message.reply_text(
            f"Следующая уборка: {display_date}.\n"
            f"Каждый второй {weekday_name} я напомню в группу про уборку.\n\n"
            f"Всё верно?",
            reply_markup=keyboard,
        )
        return _States.WAITING_CONFIRM

    # ------------------------------------------------------------------
    # Confirmation
    # ------------------------------------------------------------------

    async def _handle_confirm(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Handle Yes / Change date buttons."""
        query = update.callback_query
        await query.answer()

        action = query.data.split(":")[1]

        if action == "change":
            await query.edit_message_text(
                "Когда следующая уборка? Напишите день и месяц, например: 15 марта"
            )
            return _States.WAITING_DATE

        group_id = context.user_data["setup_group_id"]
        chat_id = context.user_data["setup_chat_id"]
        ref_date = context.user_data["setup_ref_date"]

        await self.reminder_repo.create_defaults(group_id, ref_date)
        await self.group_repo.mark_setup_complete(group_id)

        admin_user = update.effective_user
        admin_username = admin_user.username or admin_user.first_name
        await self.group_repo.update_admin_username(group_id, admin_username)

        logger.info("setup_completed", group_id=group_id, ref_date=ref_date)

        reminders = await self.reminder_repo.get_all_active(group_id)
        now = datetime.now(DEFAULT_TZ)

        lines = ["Готово, я всё запомнила! 🎉\n\nВот что буду напоминать:\n"]
        icons = {"Уборка": "🧹", "Баки": "🗑", "Оплата 2-го": "💰", "Оплата 5-го": "💰"}

        for r in reminders:
            icon = icons.get(r["name"], "🔔")
            next_dt = get_next_fire_date(r, now)
            next_str = format_next_fire(next_dt)

            if r["schedule_type"] == "biweekly":
                ref = r.get("reference_date")
                if ref:
                    wd = date.fromisoformat(ref).weekday()
                    desc = f"каждый второй {WEEKDAYS_RU[wd]}"
                else:
                    desc = "каждые две недели"
            elif r["schedule_type"] == "weekly":
                wd_name = WEEKDAYS_RU.get(r.get("schedule_day", 2), "среду")
                desc = f"каждую {wd_name}"
            elif r["schedule_type"] == "monthly":
                desc = f"{r['schedule_day']}-го числа"
            else:
                desc = ""

            lines.append(f"{icon} {r['name']} — {desc}")
            lines.append(f"   ближайшее: {next_str}\n")

        confirmation_text = "\n".join(lines)

        await query.edit_message_text(confirmation_text)

        welcome_text = (
            "Привет всем! Я ваш помощник по дому 🏠\n\n"
            "Буду напоминать про уборку, оплату и мусор — "
            "чтобы в доме всегда был порядок 😊"
        )
        setup_msg_id = context.bot_data.pop(f"setup_msg_{chat_id}", None)
        if setup_msg_id:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=setup_msg_id,
                text=welcome_text,
            )
        else:
            await context.bot.send_message(chat_id=chat_id, text=welcome_text)

        context.user_data.pop("setup_group_id", None)
        context.user_data.pop("setup_chat_id", None)
        context.user_data.pop("setup_ref_date", None)

        return ConversationHandler.END

    # ------------------------------------------------------------------
    # Cancel
    # ------------------------------------------------------------------

    async def _handle_cancel(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Handle /cancel during setup wizard."""
        context.user_data.pop("setup_group_id", None)
        context.user_data.pop("setup_chat_id", None)
        context.user_data.pop("setup_ref_date", None)

        await update.message.reply_text("Хорошо, отменила. Если передумаете — напишите /start 😊")
        logger.info("setup_cancelled", telegram_id=update.effective_user.id)
        return ConversationHandler.END
