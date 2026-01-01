"""Admin handler for admin commands."""

import csv
import json
from datetime import date
from io import StringIO
from typing import Any

from telegram import Update
from telegram.ext import ContextTypes, CommandHandler

from bot.repositories import (
    AdminRepository,
    RoomRepository,
    ResidentRepository,
    PaymentRepository,
    GarbageRepository,
    SettingsRepository,
)
from bot.services import ResidentService, PaymentService, RotationService
from utils.logging import get_logger

logger = get_logger(__name__)


class AdminHandler:
    """Handler for admin commands."""

    def __init__(
        self,
        admin_repo: AdminRepository,
        room_repo: RoomRepository,
        resident_repo: ResidentRepository,
        payment_repo: PaymentRepository,
        garbage_repo: GarbageRepository,
        settings_repo: SettingsRepository,
        resident_service: ResidentService,
        payment_service: PaymentService,
        rotation_service: RotationService,
    ):
        """Initialize admin handler."""
        self.admin_repo = admin_repo
        self.room_repo = room_repo
        self.resident_repo = resident_repo
        self.payment_repo = payment_repo
        self.garbage_repo = garbage_repo
        self.settings_repo = settings_repo
        self.resident_service = resident_service
        self.payment_service = payment_service
        self.rotation_service = rotation_service

    def get_handlers(self) -> list:
        """Get Telegram handlers for admin commands."""
        return [
            # Room management
            CommandHandler("addroom", self.handle_addroom),
            CommandHandler("removeroom", self.handle_removeroom),
            CommandHandler("listrooms", self.handle_listrooms),
            CommandHandler("setrent", self.handle_setrent),
            # Tenant management
            CommandHandler("classify", self.handle_classify),
            CommandHandler("setgender", self.handle_setgender),
            CommandHandler("assignroom", self.handle_assignroom),
            CommandHandler("removetenant", self.handle_removetenant),
            CommandHandler("listtenants", self.handle_listtenants),
            CommandHandler("listunclassified", self.handle_listunclassified),
            # Payments
            CommandHandler("confirm", self.handle_confirm),
            CommandHandler("paid", self.handle_paid),
            CommandHandler("pending", self.handle_pending),
            CommandHandler("unpaid", self.handle_unpaid),
            CommandHandler("history", self.handle_history),
            # Schedule & System
            CommandHandler("garbagequeue", self.handle_garbagequeue),
            CommandHandler("addadmin", self.handle_addadmin),
            CommandHandler("setreminders", self.handle_setreminders),
            CommandHandler("status", self.handle_status),
            CommandHandler("import", self.handle_import),
        ]

    async def _check_admin(self, update: Update) -> bool:
        """Check if user is admin.

        Args:
            update: Telegram update

        Returns:
            True if user is admin
        """
        user = update.effective_user
        if not user:
            return False

        is_admin = await self.admin_repo.is_admin(user.id)
        if not is_admin:
            await update.message.reply_text("⛔ Нет доступа")
            logger.warning("unauthorized_admin_attempt", telegram_id=user.id)
        return is_admin

    # Room management

    async def handle_addroom(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /addroom <name> <rent> command."""
        if not await self._check_admin(update):
            return

        args = context.args
        if not args or len(args) < 2:
            await update.message.reply_text(
                "Использование: /addroom <имя> <аренда>\n"
                "Пример: /addroom \"Room A\" 2200"
            )
            return

        # Parse name (may be quoted)
        if args[0].startswith('"'):
            # Find closing quote
            name_parts = []
            for i, arg in enumerate(args):
                name_parts.append(arg)
                if arg.endswith('"'):
                    rent_str = args[i + 1] if i + 1 < len(args) else None
                    break
            name = " ".join(name_parts).strip('"')
        else:
            name = args[0]
            rent_str = args[1]

        try:
            rent = int(float(rent_str) * 100)  # Convert to cents
        except (ValueError, TypeError):
            await update.message.reply_text("Неверная сумма аренды")
            return

        # Check if exists
        existing = await self.room_repo.get_by_name(name)
        if existing:
            await update.message.reply_text(f"Комната '{name}' уже существует")
            return

        # Create room
        room_id = await self.room_repo.create(name, rent)
        await self.admin_repo.log_action(
            admin_id=update.effective_user.id,
            action="room.create",
            entity_type="room",
            entity_id=room_id,
            changes=json.dumps({"name": name, "rent": rent}),
        )

        await update.message.reply_text(f"✅ Комната '{name}' создана (${rent/100:.0f}/мес)")
        logger.info("room_created", name=name, rent=rent, by=update.effective_user.id)

    async def handle_removeroom(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /removeroom <name> command."""
        if not await self._check_admin(update):
            return

        if not context.args:
            await update.message.reply_text("Использование: /removeroom <имя>")
            return

        name = " ".join(context.args).strip('"')
        room = await self.room_repo.get_by_name(name)

        if not room:
            await update.message.reply_text(f"Комната '{name}' не найдена")
            return

        # Check for active tenants
        has_tenants = await self.room_repo.has_active_tenants(room["id"])
        if has_tenants:
            await update.message.reply_text(
                f"❌ Нельзя удалить комнату с активными жильцами"
            )
            return

        await self.room_repo.deactivate(room["id"])
        await self.admin_repo.log_action(
            admin_id=update.effective_user.id,
            action="room.remove",
            entity_type="room",
            entity_id=room["id"],
        )

        await update.message.reply_text(f"✅ Комната '{name}' удалена")

    async def handle_listrooms(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /listrooms command."""
        if not await self._check_admin(update):
            return

        rooms = await self.room_repo.get_with_tenants()
        if not rooms:
            await update.message.reply_text("Нет активных комнат")
            return

        lines = ["📋 Комнаты:\n"]
        for room in rooms:
            tenants = room["tenants"] or "—"
            lines.append(f"• {room['name']}: ${room['rent_amount']/100:.0f} [{tenants}]")

        await update.message.reply_text("\n".join(lines))

    async def handle_setrent(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /setrent <room> <amount> command."""
        if not await self._check_admin(update):
            return

        args = context.args
        if not args or len(args) < 2:
            await update.message.reply_text("Использование: /setrent <комната> <сумма>")
            return

        room_name = args[0]
        try:
            rent = int(float(args[1]) * 100)
        except ValueError:
            await update.message.reply_text("Неверная сумма")
            return

        room = await self.room_repo.get_by_name(room_name)
        if not room:
            await update.message.reply_text(f"Комната '{room_name}' не найдена")
            return

        old_rent = room["rent_amount"]
        await self.room_repo.update_rent(room["id"], rent)
        await self.admin_repo.log_action(
            admin_id=update.effective_user.id,
            action="room.setrent",
            entity_type="room",
            entity_id=room["id"],
            changes=json.dumps({"rent": {"old": old_rent, "new": rent}}),
        )

        await update.message.reply_text(
            f"✅ Аренда для '{room_name}': ${rent/100:.0f}"
        )

    # Tenant management

    async def handle_classify(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /classify <telegram_id> <type> command."""
        if not await self._check_admin(update):
            return

        args = context.args
        if not args or len(args) < 2:
            await update.message.reply_text(
                "Использование: /classify <telegram_id> tenant|friend|landlord"
            )
            return

        try:
            telegram_id = int(args[0])
        except ValueError:
            await update.message.reply_text("Неверный telegram_id")
            return

        member_type = args[1].lower()
        try:
            await self.resident_service.classify(
                telegram_id, member_type, update.effective_user.id
            )
            await update.message.reply_text(f"✅ Классифицирован как {member_type}")
        except ValueError as e:
            await update.message.reply_text(f"❌ {e}")

    async def handle_setgender(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /setgender <telegram_id> <gender> command."""
        if not await self._check_admin(update):
            return

        args = context.args
        if not args or len(args) < 2:
            await update.message.reply_text(
                "Использование: /setgender <telegram_id> male|female"
            )
            return

        try:
            telegram_id = int(args[0])
        except ValueError:
            await update.message.reply_text("Неверный telegram_id")
            return

        gender = args[1].lower()
        try:
            await self.resident_service.set_gender(
                telegram_id, gender, update.effective_user.id
            )
            await update.message.reply_text(f"✅ Пол установлен: {gender}")
        except ValueError as e:
            await update.message.reply_text(f"❌ {e}")

    async def handle_assignroom(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /assignroom <telegram_id> <room_name> command."""
        if not await self._check_admin(update):
            return

        args = context.args
        if not args or len(args) < 2:
            await update.message.reply_text(
                "Использование: /assignroom <telegram_id> <комната>"
            )
            return

        try:
            telegram_id = int(args[0])
        except ValueError:
            await update.message.reply_text("Неверный telegram_id")
            return

        room_name = " ".join(args[1:]).strip('"')
        try:
            await self.resident_service.assign_room(
                telegram_id, room_name, update.effective_user.id
            )
            await update.message.reply_text(f"✅ Назначен в комнату '{room_name}'")
        except ValueError as e:
            await update.message.reply_text(f"❌ {e}")

    async def handle_removetenant(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /removetenant <telegram_id> command."""
        if not await self._check_admin(update):
            return

        if not context.args:
            await update.message.reply_text("Использование: /removetenant <telegram_id>")
            return

        try:
            telegram_id = int(context.args[0])
        except ValueError:
            await update.message.reply_text("Неверный telegram_id")
            return

        resident = await self.resident_repo.get_by_telegram_id(telegram_id)
        if not resident:
            await update.message.reply_text("Жилец не найден")
            return

        await self.resident_repo.deactivate(telegram_id)
        await self.admin_repo.log_action(
            admin_id=update.effective_user.id,
            action="resident.remove",
            entity_type="resident",
            entity_id=resident["id"],
        )

        # Reassign garbage duties if male tenant
        if resident.get("gender") == "male" and resident.get("member_type") == "tenant":
            await self.rotation_service.reassign_remaining(resident["id"])

        await update.message.reply_text(f"✅ Жилец деактивирован")

    async def handle_listtenants(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /listtenants command."""
        if not await self._check_admin(update):
            return

        tenants = await self.resident_repo.get_active_tenants()
        if not tenants:
            await update.message.reply_text("Нет активных жильцов")
            return

        lines = ["👥 Жильцы:\n"]
        for t in tenants:
            name = t.get("first_name") or "—"
            username = f"@{t['telegram_username']}" if t.get("telegram_username") else ""
            room = t.get("room_name") or "—"
            gender = t.get("gender", "?")[0].upper() if t.get("gender") else "?"
            bot = "✓" if t.get("bot_started") else "✗"
            lines.append(
                f"• {t['telegram_id']}: {name} {username} [{room}] {gender} bot:{bot}"
            )

        await update.message.reply_text("\n".join(lines))

    async def handle_listunclassified(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /listunclassified command."""
        if not await self._check_admin(update):
            return

        unclassified = await self.resident_repo.get_unclassified()
        if not unclassified:
            await update.message.reply_text("Все классифицированы ✓")
            return

        lines = ["❓ Не классифицированы:\n"]
        for r in unclassified:
            name = r.get("first_name") or "—"
            username = f"@{r['telegram_username']}" if r.get("telegram_username") else ""
            lines.append(f"• {r['telegram_id']}: {name} {username}")

        await update.message.reply_text("\n".join(lines))

    # Payments

    async def handle_confirm(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /confirm <transaction_id> command."""
        if not await self._check_admin(update):
            return

        if not context.args:
            await update.message.reply_text("Использование: /confirm <id_транзакции>")
            return

        try:
            transaction_id = int(context.args[0])
        except ValueError:
            await update.message.reply_text("Неверный ID")
            return

        success = await self.payment_service.confirm_payment(
            transaction_id, update.effective_user.id
        )

        if success:
            await update.message.reply_text("✅ Платёж подтверждён")
        else:
            await update.message.reply_text("❌ Транзакция не найдена")

    async def handle_paid(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /paid <room> <type> command for manual payments."""
        if not await self._check_admin(update):
            return

        args = context.args
        if not args or len(args) < 2:
            await update.message.reply_text(
                "Использование: /paid <комната> rent|cleaning|both"
            )
            return

        room_name = args[0]
        payment_type = args[1].lower()

        if payment_type not in ("rent", "cleaning", "both"):
            await update.message.reply_text("Тип: rent, cleaning или both")
            return

        today = date.today()
        try:
            await self.payment_service.mark_paid_manually(
                room_name=room_name,
                year=today.year,
                month=today.month,
                payment_type=payment_type,
                admin_id=update.effective_user.id,
                notes="Manual via /paid",
            )
            await update.message.reply_text(f"✅ Платёж для '{room_name}' записан")
        except ValueError as e:
            await update.message.reply_text(f"❌ {e}")

    async def handle_pending(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /pending command - show unconfirmed transactions."""
        if not await self._check_admin(update):
            return

        pending = await self.payment_service.get_pending_transactions()
        if not pending:
            await update.message.reply_text("Нет ожидающих подтверждения")
            return

        lines = ["⏳ Ожидают подтверждения:\n"]
        for p in pending:
            name = p.get("first_name") or p.get("telegram_username") or "—"
            amount = p["amount"] / 100
            ptype = p["payment_type"]
            lines.append(f"• #{p['id']}: {name} — ${amount:.0f} ({ptype})")

        await update.message.reply_text("\n".join(lines))

    async def handle_unpaid(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /unpaid command - show rooms that haven't paid."""
        if not await self._check_admin(update):
            return

        today = date.today()
        unpaid = await self.payment_service.get_unpaid_rooms(today.year, today.month)

        if not unpaid:
            await update.message.reply_text("Все оплатили ✓")
            return

        lines = [f"💰 Неоплаченные ({today.month}/{today.year}):\n"]
        for room in unpaid:
            rent_left = max(0, room["rent_amount_due"] - room["rent_paid"])
            clean_left = max(0, room["cleaning_amount_due"] - room["cleaning_paid"])
            parts = []
            if rent_left > 0:
                parts.append(f"аренда: ${rent_left/100:.0f}")
            if clean_left > 0:
                parts.append(f"уборка: ${clean_left/100:.0f}")
            lines.append(f"• {room['room_name']}: {', '.join(parts)}")

        await update.message.reply_text("\n".join(lines))

    async def handle_history(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /history <room> command."""
        if not await self._check_admin(update):
            return

        if not context.args:
            await update.message.reply_text("Использование: /history <комната>")
            return

        room_name = context.args[0]
        room = await self.room_repo.get_by_name(room_name)
        if not room:
            await update.message.reply_text(f"Комната '{room_name}' не найдена")
            return

        history = await self.payment_repo.get_room_history(room["id"], limit=6)
        if not history:
            await update.message.reply_text("История пуста")
            return

        lines = [f"📊 История {room_name}:\n"]
        for p in history:
            rent_status = "✓" if p["rent_status"] == "confirmed" else "○"
            clean_status = "✓" if p["cleaning_status"] == "confirmed" else "○"
            lines.append(
                f"• {p['month']}/{p['year']}: "
                f"аренда {rent_status} (${p['rent_paid']/100:.0f}/${p['rent_amount_due']/100:.0f}) "
                f"уборка {clean_status} (${p['cleaning_paid']/100:.0f}/${p['cleaning_amount_due']/100:.0f})"
            )

        await update.message.reply_text("\n".join(lines))

    # Schedule & System

    async def handle_garbagequeue(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /garbagequeue command."""
        if not await self._check_admin(update):
            return

        queue = await self.rotation_service.get_rotation_queue()
        if not queue:
            await update.message.reply_text("Нет мужчин-жильцов для ротации")
            return

        last_id = await self.settings_repo.get_last_garbage_resident_id()

        lines = ["🗑 Очередь на баки:\n"]
        for i, r in enumerate(queue):
            marker = "→" if r["id"] == last_id else " "
            name = r.get("first_name") or r.get("telegram_username") or "—"
            lines.append(f"{marker} {i+1}. {name}")

        await update.message.reply_text("\n".join(lines))

    async def handle_addadmin(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /addadmin <telegram_id> command."""
        if not await self._check_admin(update):
            return

        if not context.args:
            await update.message.reply_text("Использование: /addadmin <telegram_id>")
            return

        try:
            new_admin_id = int(context.args[0])
        except ValueError:
            await update.message.reply_text("Неверный telegram_id")
            return

        await self.admin_repo.add(new_admin_id, update.effective_user.id)
        await update.message.reply_text(f"✅ Админ {new_admin_id} добавлен")

    async def handle_setreminders(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /setreminders <days> command."""
        if not await self._check_admin(update):
            return

        if not context.args:
            current = await self.settings_repo.get_reminder_days()
            await update.message.reply_text(
                f"Текущие дни напоминаний: {current}\n"
                f"Использование: /setreminders 7,10,15"
            )
            return

        days_str = context.args[0]
        try:
            days = [int(d.strip()) for d in days_str.split(",")]
        except ValueError:
            await update.message.reply_text("Неверный формат. Пример: 7,10,15")
            return

        await self.settings_repo.set_reminder_days(days)
        await update.message.reply_text(f"✅ Дни напоминаний: {days}")

    async def handle_status(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /status command - system health check."""
        if not await self._check_admin(update):
            return

        today = date.today()

        # Get stats
        rooms = await self.room_repo.get_all_active()
        tenants = await self.resident_repo.get_active_tenants()
        pending = await self.payment_service.get_pending_transactions()
        unpaid = await self.payment_service.get_unpaid_rooms(today.year, today.month)
        unclassified = await self.resident_repo.get_unclassified()

        message = (
            "🤖 Статус бота\n\n"
            f"📅 Дата: {today}\n"
            f"🏠 Комнат: {len(rooms)}\n"
            f"👥 Жильцов: {len(tenants)}\n"
            f"⏳ Ожидают подтверждения: {len(pending)}\n"
            f"💰 Не оплатили: {len(unpaid)}\n"
            f"❓ Не классифицированы: {len(unclassified)}"
        )

        await update.message.reply_text(message)

    async def handle_import(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /import command - import data from CSV."""
        if not await self._check_admin(update):
            return

        # Check if file was attached
        if not update.message.document:
            await update.message.reply_text(
                "Прикрепи CSV файл с данными.\n\n"
                "Формат:\n"
                "room_name,rent_amount,tenant_telegram_id,tenant_name,gender"
            )
            return

        # Download file
        file = await update.message.document.get_file()
        file_bytes = await file.download_as_bytearray()
        content = file_bytes.decode("utf-8")

        # Parse CSV
        reader = csv.DictReader(StringIO(content))
        imported_rooms = 0
        imported_tenants = 0
        errors = []

        for i, row in enumerate(reader, start=2):  # Line 2 after header
            try:
                # Create/update room
                room_name = row.get("room_name", "").strip()
                rent = int(float(row.get("rent_amount", 0)) * 100)

                if room_name and rent > 0:
                    existing = await self.room_repo.get_by_name(room_name)
                    if not existing:
                        await self.room_repo.create(room_name, rent)
                        imported_rooms += 1

                # Create/update tenant
                tenant_id = row.get("tenant_telegram_id", "").strip()
                if tenant_id:
                    telegram_id = int(tenant_id)
                    tenant_name = row.get("tenant_name", "").strip()
                    gender = row.get("gender", "").strip().lower()

                    existing = await self.resident_repo.get_by_telegram_id(telegram_id)
                    if not existing:
                        await self.resident_repo.create(
                            telegram_id=telegram_id,
                            first_name=tenant_name,
                        )
                        imported_tenants += 1

                        # Set gender if provided
                        if gender in ("male", "female"):
                            await self.resident_repo.update_gender(telegram_id, gender)

                        # Assign room
                        room = await self.room_repo.get_by_name(room_name)
                        if room:
                            await self.resident_repo.assign_room(telegram_id, room["id"])
                            await self.resident_repo.update_member_type(telegram_id, "tenant")

            except Exception as e:
                errors.append(f"Строка {i}: {e}")

        # Report
        result = f"✅ Импорт завершён\nКомнат: {imported_rooms}\nЖильцов: {imported_tenants}"
        if errors:
            result += f"\n\n⚠️ Ошибки:\n" + "\n".join(errors[:5])
            if len(errors) > 5:
                result += f"\n...и ещё {len(errors) - 5}"

        await update.message.reply_text(result)
