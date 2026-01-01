"""Payment handler for processing payment confirmations."""

from datetime import date, datetime, timedelta
from enum import IntEnum, auto

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    CallbackQueryHandler,
    CommandHandler,
    filters,
)

from bot.services import PaymentService, OpenAIService
from bot.repositories import ResidentRepository, AdminRepository
from utils.logging import get_logger

logger = get_logger(__name__)


class PaymentState(IntEnum):
    """Conversation states for payment flow."""
    WAITING_AMOUNT = auto()
    WAITING_TYPE = auto()


class PaymentHandler:
    """Handler for payment confirmation flow."""

    def __init__(
        self,
        payment_service: PaymentService,
        openai_service: OpenAIService,
        resident_repo: ResidentRepository,
        admin_repo: AdminRepository,
        admin_ids: list[int],
        timeout_minutes: int = 30,
    ):
        """Initialize payment handler.

        Args:
            payment_service: Payment service
            openai_service: OpenAI service for vision
            resident_repo: Resident repository
            admin_repo: Admin repository
            admin_ids: List of admin Telegram IDs
            timeout_minutes: Conversation timeout
        """
        self.payment_service = payment_service
        self.openai_service = openai_service
        self.resident_repo = resident_repo
        self.admin_repo = admin_repo
        self.admin_ids = admin_ids
        self.timeout_minutes = timeout_minutes

    def get_handlers(self) -> list:
        """Get Telegram handlers for payments."""
        return [
            ConversationHandler(
                entry_points=[
                    MessageHandler(
                        filters.PHOTO & filters.ChatType.PRIVATE,
                        self.handle_image,
                    ),
                ],
                states={
                    PaymentState.WAITING_AMOUNT: [
                        MessageHandler(
                            filters.TEXT & ~filters.COMMAND,
                            self.handle_manual_amount,
                        ),
                    ],
                    PaymentState.WAITING_TYPE: [
                        CallbackQueryHandler(
                            self.handle_type_selection,
                            pattern=r"^pay_type:",
                        ),
                    ],
                },
                fallbacks=[
                    CommandHandler("cancel", self.handle_cancel),
                    MessageHandler(
                        filters.PHOTO,
                        self.handle_image,  # New image restarts flow
                    ),
                ],
                conversation_timeout=self.timeout_minutes * 60,
            ),
            CommandHandler("mystatus", self.handle_mystatus),
        ]

    async def handle_image(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Handle payment confirmation image.

        Args:
            update: Telegram update
            context: Callback context

        Returns:
            Next conversation state
        """
        user = update.effective_user
        if not user:
            return ConversationHandler.END

        # Check if user is a resident with a room
        resident = await self.resident_repo.get_by_telegram_id(user.id)
        if not resident:
            await update.message.reply_text(
                "Ты не зарегистрирован. Обратись к админу."
            )
            return ConversationHandler.END

        if not resident.get("room_id"):
            await update.message.reply_text(
                "У тебя не назначена комната. Обратись к админу."
            )
            return ConversationHandler.END

        # Get the photo
        photo = update.message.photo[-1]  # Highest resolution
        file = await photo.get_file()
        image_bytes = await file.download_as_bytearray()

        # Store image file_id for later
        context.user_data["payment_image_file_id"] = photo.file_id
        context.user_data["payment_resident_id"] = resident["id"]
        context.user_data["payment_started_at"] = datetime.now().isoformat()

        # Try to extract amount using vision
        await update.message.reply_text("Обрабатываю скриншот... ⏳")

        amount_cents = await self.openai_service.extract_amount_from_image(
            bytes(image_bytes)
        )

        if amount_cents:
            context.user_data["payment_amount"] = amount_cents
            logger.info(
                "amount_extracted",
                amount=amount_cents,
                telegram_id=user.id,
            )

            # Ask for payment type
            return await self._ask_payment_type(update, amount_cents)
        else:
            # Couldn't read amount, ask manually
            await update.message.reply_text(
                "Не смог распознать сумму. Напиши сумму платежа (например: 2200):"
            )
            return PaymentState.WAITING_AMOUNT

    async def handle_manual_amount(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Handle manually entered amount.

        Args:
            update: Telegram update
            context: Callback context

        Returns:
            Next conversation state
        """
        text = update.message.text.strip()

        # Try to parse amount
        try:
            # Remove currency symbols
            cleaned = text.replace("$", "").replace(",", "").strip()
            amount = float(cleaned)
            amount_cents = int(amount * 100)

            if amount_cents <= 0:
                raise ValueError("Amount must be positive")

            context.user_data["payment_amount"] = amount_cents

            return await self._ask_payment_type(update, amount_cents)

        except (ValueError, TypeError):
            await update.message.reply_text(
                "Не понял сумму. Напиши число (например: 2200):"
            )
            return PaymentState.WAITING_AMOUNT

    async def _ask_payment_type(self, update: Update, amount_cents: int) -> int:
        """Ask user to select payment type.

        Args:
            update: Telegram update
            amount_cents: Amount in cents

        Returns:
            Next conversation state
        """
        keyboard = [
            [
                InlineKeyboardButton("Аренда", callback_data="pay_type:rent"),
                InlineKeyboardButton("Уборка", callback_data="pay_type:cleaning"),
            ],
            [
                InlineKeyboardButton("Оба", callback_data="pay_type:both"),
            ],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            f"Сумма: ${amount_cents / 100:.0f}\n\nЭто оплата за:",
            reply_markup=reply_markup,
        )

        return PaymentState.WAITING_TYPE

    async def handle_type_selection(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Handle payment type button press.

        Args:
            update: Telegram update
            context: Callback context

        Returns:
            End conversation
        """
        query = update.callback_query
        await query.answer()

        user = update.effective_user
        if not user:
            return ConversationHandler.END

        # Parse type
        payment_type = query.data.split(":")[1]

        # Get stored data
        amount_cents = context.user_data.get("payment_amount")
        resident_id = context.user_data.get("payment_resident_id")
        image_file_id = context.user_data.get("payment_image_file_id")

        if not all([amount_cents, resident_id]):
            await query.edit_message_text("❌ Ошибка. Попробуй снова.")
            return ConversationHandler.END

        # Record payment
        today = date.today()
        try:
            result = await self.payment_service.record_payment(
                resident_id=resident_id,
                year=today.year,
                month=today.month,
                payment_type=payment_type,
                amount_cents=amount_cents,
                image_file_id=image_file_id,
            )

            # Build response
            if result["is_complete"]:
                response = "Спасибо! ✨"
            else:
                remaining = result["remaining"] / 100
                response = f"Принято ${amount_cents/100:.0f}. Остаток: ${remaining:.0f}"

            await query.edit_message_text(response)

            # Notify admins
            await self._notify_admins(
                context,
                user,
                amount_cents,
                payment_type,
                result["transaction_id"],
                image_file_id,
            )

            logger.info(
                "payment_submitted",
                telegram_id=user.id,
                amount=amount_cents,
                type=payment_type,
                transaction_id=result["transaction_id"],
            )

        except ValueError as e:
            await query.edit_message_text(f"❌ {e}")
            logger.error("payment_failed", error=str(e), telegram_id=user.id)

        # Clear user data
        context.user_data.clear()

        return ConversationHandler.END

    async def _notify_admins(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        user,
        amount_cents: int,
        payment_type: str,
        transaction_id: int,
        image_file_id: str,
    ) -> None:
        """Notify admins about new payment.

        Args:
            context: Callback context
            user: Telegram user
            amount_cents: Amount in cents
            payment_type: Payment type
            transaction_id: Transaction ID
            image_file_id: Image file ID to forward
        """
        type_names = {
            "rent": "аренда",
            "cleaning": "уборка",
            "both": "аренда+уборка",
        }
        type_name = type_names.get(payment_type, payment_type)

        name = user.first_name or user.username or str(user.id)
        username = f"@{user.username}" if user.username else ""

        message = (
            f"💰 Новый платёж #{transaction_id}\n\n"
            f"От: {name} {username}\n"
            f"Сумма: ${amount_cents / 100:.0f}\n"
            f"Тип: {type_name}\n\n"
            f"Подтвердить: /confirm {transaction_id}"
        )

        for admin_id in self.admin_ids:
            try:
                # Forward image
                if image_file_id:
                    await context.bot.send_photo(
                        chat_id=admin_id,
                        photo=image_file_id,
                        caption=message,
                    )
                else:
                    await context.bot.send_message(
                        chat_id=admin_id,
                        text=message,
                    )
            except Exception as e:
                logger.error(
                    "admin_notification_failed",
                    admin_id=admin_id,
                    error=str(e),
                )

    async def handle_cancel(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Handle /cancel command.

        Args:
            update: Telegram update
            context: Callback context

        Returns:
            End conversation
        """
        context.user_data.clear()
        await update.message.reply_text("Отменено")
        return ConversationHandler.END

    async def handle_mystatus(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /mystatus command - show user's payment status.

        Args:
            update: Telegram update
            context: Callback context
        """
        user = update.effective_user
        if not user:
            return

        resident = await self.resident_repo.get_by_telegram_id(user.id)
        if not resident:
            await update.message.reply_text("Ты не в списке жильцов")
            return

        if not resident.get("room_id"):
            await update.message.reply_text("У тебя не назначена комната")
            return

        # Get current month status
        today = date.today()
        from bot.repositories import PaymentRepository
        # We need to get period for this resident
        # This is a bit awkward, should refactor to use service

        status = await self.payment_service.get_room_status(
            resident.get("room_name", ""),
            today.year,
            today.month,
        )

        if not status:
            await update.message.reply_text("Нет данных за этот месяц")
            return

        rent_left = max(0, status["rent_amount_due"] - status["rent_paid"])
        clean_left = max(0, status["cleaning_amount_due"] - status["cleaning_paid"])

        status_icons = {
            "pending": "⏳",
            "partial": "📊",
            "sent": "📤",
            "confirmed": "✅",
        }

        rent_icon = status_icons.get(status["rent_status"], "?")
        clean_icon = status_icons.get(status["cleaning_status"], "?")

        message = (
            f"💳 Твой статус ({today.month}/{today.year}):\n\n"
            f"Аренда: {rent_icon} ${status['rent_paid']/100:.0f}/${status['rent_amount_due']/100:.0f}\n"
            f"Уборка: {clean_icon} ${status['cleaning_paid']/100:.0f}/${status['cleaning_amount_due']/100:.0f}\n"
        )

        if rent_left > 0 or clean_left > 0:
            parts = []
            if rent_left > 0:
                parts.append(f"аренда ${rent_left/100:.0f}")
            if clean_left > 0:
                parts.append(f"уборка ${clean_left/100:.0f}")
            message += f"\nОсталось: {', '.join(parts)}"

        await update.message.reply_text(message)
