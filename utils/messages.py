"""Russian message templates for the bot."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass
class Messages:
    """Collection of Russian message templates."""

    # Onboarding
    WELCOME_DM = (
        "Привет! Я бот Dobry Dom 🏠\n\n"
        "Теперь я смогу отправлять тебе напоминания об оплате и мусоре.\n\n"
        "Чтобы отправить подтверждение оплаты — просто пришли мне скриншот."
    )

    WELCOME_NOT_RESIDENT = (
        "Привет! Я бот Dobry Dom 🏠\n\n"
        "Похоже ты ещё не в нашей группе. "
        "Когда вступишь — я смогу помочь с напоминаниями об оплате."
    )

    GROUP_INTRO = (
        "Привет! Я бот Dobry Dom 🏠\n\n"
        "Чтобы я мог отправлять личные напоминания, "
        "каждому нужно написать мне /start в личку."
    )

    # Payment flow
    PROCESSING_IMAGE = "Обрабатываю скриншот... ⏳"
    AMOUNT_NOT_RECOGNIZED = "Не смог распознать сумму. Напиши сумму платежа (например: 2200):"
    AMOUNT_INVALID = "Не понял сумму. Напиши число (например: 2200):"
    PAYMENT_TYPE_PROMPT = "Это оплата за:"
    PAYMENT_THANKS = "Спасибо! ✨"
    PAYMENT_CANCELLED = "Отменено"

    # Garbage
    GARBAGE_REMINDER_1 = "Сегодня баки твои 🗑️"
    GARBAGE_REMINDER_2 = "Напоминаю — баки сегодня) 🗑️"
    NO_DUTIES = "У тебя нет запланированных дежурств по бакам 🎉"

    # Errors
    NOT_RESIDENT = "Ты не в списке жильцов. Обратись к админу."
    NO_ROOM_ASSIGNED = "У тебя не назначена комната. Обратись к админу."
    UNAUTHORIZED = "⛔ Нет доступа"

    # Admin
    ALL_CLASSIFIED = "Все классифицированы ✓"
    ALL_PAID = "Все оплатили ✓"
    NO_ACTIVE_ROOMS = "Нет активных комнат"
    NO_PENDING = "Нет ожидающих подтверждения"

    @staticmethod
    def welcome_new_member(username: str | None) -> str:
        """Generate welcome message for new group member.

        Args:
            username: User's username or name

        Returns:
            Welcome message
        """
        name = f"@{username}" if username else "новый житель"
        return (
            f"Привет, {name}! 👋\n\n"
            f"Напиши мне в личку /start чтобы получать напоминания об оплате 😊"
        )

    @staticmethod
    def payment_reminder(date_str: str, admin_username: str) -> str:
        """Generate payment reminder message.

        Args:
            date_str: Formatted date string
            admin_username: Admin's username

        Returns:
            Reminder message
        """
        return (
            f"Ребята, напоминаю что сегодня {date_str}, "
            f"можно смело оплачивать аренду за следующий месяц. "
            f"И отправлять скриншоты оплаты @{admin_username}. Спасибо ✨"
        )

    @staticmethod
    def payment_partial(accepted: float, remaining: float) -> str:
        """Generate partial payment confirmation.

        Args:
            accepted: Accepted amount in dollars
            remaining: Remaining amount in dollars

        Returns:
            Confirmation message
        """
        return f"Принято ${accepted:.0f}. Остаток: ${remaining:.0f}"

    @staticmethod
    def payment_followup(rent_remaining: float, cleaning_remaining: float) -> str:
        """Generate payment follow-up message.

        Args:
            rent_remaining: Remaining rent in dollars
            cleaning_remaining: Remaining cleaning in dollars

        Returns:
            Follow-up message
        """
        parts = []
        if rent_remaining > 0:
            parts.append(f"аренда: ${rent_remaining:.0f}")
        if cleaning_remaining > 0:
            parts.append(f"уборка: ${cleaning_remaining:.0f}")

        remaining_text = ", ".join(parts)
        return f"Напоминаю об оплате) Осталось: {remaining_text}"

    @staticmethod
    def admin_payment_notification(
        transaction_id: int,
        name: str,
        username: str | None,
        amount: float,
        payment_type: str,
    ) -> str:
        """Generate admin notification for new payment.

        Args:
            transaction_id: Transaction ID
            name: Payer's name
            username: Payer's username
            amount: Amount in dollars
            payment_type: Type of payment

        Returns:
            Notification message
        """
        type_names = {
            "rent": "аренда",
            "cleaning": "уборка",
            "both": "аренда+уборка",
        }
        type_name = type_names.get(payment_type, payment_type)
        username_str = f"@{username}" if username else ""

        return (
            f"💰 Новый платёж #{transaction_id}\n\n"
            f"От: {name} {username_str}\n"
            f"Сумма: ${amount:.0f}\n"
            f"Тип: {type_name}\n\n"
            f"Подтвердить: /confirm {transaction_id}"
        )

    @staticmethod
    def job_failed_notification(job_name: str, error: str, max_retries: int) -> str:
        """Generate job failure notification.

        Args:
            job_name: Name of failed job
            error: Error message
            max_retries: Max retry count

        Returns:
            Notification message
        """
        return (
            f"⚠️ Job failed after {max_retries} attempts\n\n"
            f"Job: {job_name}\n"
            f"Error: {error}\n\n"
            f"Use /forceschedule {job_name} to retry manually"
        )


# Month names in Russian
MONTH_NAMES = {
    1: "январь", 2: "февраль", 3: "март", 4: "апрель",
    5: "май", 6: "июнь", 7: "июль", 8: "август",
    9: "сентябрь", 10: "октябрь", 11: "ноябрь", 12: "декабрь",
}

MONTH_NAMES_GENITIVE = {
    1: "января", 2: "февраля", 3: "марта", 4: "апреля",
    5: "мая", 6: "июня", 7: "июля", 8: "августа",
    9: "сентября", 10: "октября", 11: "ноября", 12: "декабря",
}

MONTH_NAMES_SHORT = {
    1: "янв", 2: "фев", 3: "мар", 4: "апр",
    5: "май", 6: "июн", 7: "июл", 8: "авг",
    9: "сен", 10: "окт", 11: "ноя", 12: "дек",
}


def format_date_russian(d: date) -> str:
    """Format date in Russian style.

    Args:
        d: Date to format

    Returns:
        Formatted date string (e.g., "2 января")
    """
    return f"{d.day} {MONTH_NAMES_GENITIVE.get(d.month, '')}"
