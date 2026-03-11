"""DM fallback handler for unrecognized private messages."""

from telegram import Update
from telegram.ext import ContextTypes, MessageHandler, filters

from utils.logging import get_logger

logger = get_logger(__name__)

COMMANDS_TEXT = (
    "Вот что я умею:\n\n"
    "/settings — изменить настройки\n"
    "/test — тестовая отправка напоминания\n"
    "/reset — удалить все данные и начать заново"
)


def get_dm_fallback_handler() -> MessageHandler:
    """Return a low-priority handler for unrecognized DM text.

    Must be registered AFTER all ConversationHandlers.
    """
    return MessageHandler(
        filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
        _handle_dm_fallback,
    )


async def _handle_dm_fallback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    await update.message.reply_text(COMMANDS_TEXT)
