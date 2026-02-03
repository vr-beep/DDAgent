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
from bot.services import (
    ResidentService,
    PaymentService,
    RotationService,
    OpenAIService,
    GoogleSheetsService,
)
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
        openai_service: OpenAIService,
        sheets_service: GoogleSheetsService,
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
        self.openai_service = openai_service
        self.sheets_service = sheets_service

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
            CommandHandler("importsheet", self.handle_importsheet),
            CommandHandler("confirmimport", self.handle_confirmimport),
            # Onboarding
            CommandHandler("onboard", self.handle_onboard),
            CommandHandler("assign", self.handle_assign),
            # Force test commands
            CommandHandler("forcegarbageduty", self.handle_forcegarbageduty),
            CommandHandler("forcegarbagedm", self.handle_forcegarbagedm),
            CommandHandler("forcepaymentdm", self.handle_forcepaymentdm),
            CommandHandler("forcemonthly", self.handle_forcemonthly),
            # Bot start reminders
            CommandHandler("notstarted", self.handle_notstarted),
            CommandHandler("remind", self.handle_remind),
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

    async def _reply_dm(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
    ) -> None:
        """Send reply to admin's DM instead of group.

        Args:
            update: Telegram update
            context: Callback context
            text: Message text
        """
        await context.bot.send_message(
            chat_id=update.effective_user.id,
            text=text,
        )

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

    async def handle_importsheet(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /importsheet <url> command - import rooms from Google Sheets."""
        if not await self._check_admin(update):
            return

        if not context.args:
            await update.message.reply_text(
                "📊 Импорт из Google Sheets\n\n"
                "Использование: /importsheet <url>\n\n"
                "Пример:\n"
                "/importsheet https://docs.google.com/spreadsheets/d/xxx/edit\n\n"
                "⚠️ Таблица должна быть публичной "
                "(\"Все у кого есть ссылка\" → \"Читатель\")"
            )
            return

        url = context.args[0]
        await update.message.reply_text("⏳ Загружаю таблицу...")

        # Fetch sheet data
        try:
            sheet_text = await self.sheets_service.fetch_sheet_as_text(url)
        except ValueError as e:
            await update.message.reply_text(f"❌ {e}")
            return

        if not sheet_text.strip():
            await update.message.reply_text("❌ Таблица пуста")
            return

        # Parse with OpenAI
        await update.message.reply_text("🤖 Анализирую данные...")

        rooms = await self.openai_service.extract_rooms_from_text(sheet_text)

        if not rooms:
            await update.message.reply_text(
                "❌ Не удалось найти комнаты в таблице.\n\n"
                "Убедитесь, что в таблице есть колонки с названиями комнат "
                "и суммами аренды."
            )
            return

        # Show preview
        lines = ["📋 Найдены комнаты:\n"]
        for room in rooms:
            rent_dollars = room["rent_amount"] / 100
            lines.append(f"• {room['room_name']}: ${rent_dollars:,.0f}/мес")

        lines.append("\nИмпортировать? Отправьте /confirmimport")

        # Store rooms in context for confirmation
        context.user_data["pending_import"] = rooms

        await update.message.reply_text("\n".join(lines))

    async def handle_confirmimport(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /confirmimport command - confirm room import."""
        if not await self._check_admin(update):
            return

        rooms = context.user_data.get("pending_import")
        if not rooms:
            await update.message.reply_text(
                "❌ Нет данных для импорта. Сначала используйте /importsheet"
            )
            return

        created = 0
        updated = 0
        errors = []

        for room in rooms:
            try:
                existing = await self.room_repo.get_by_name(room["room_name"])
                if existing:
                    # Update rent if changed
                    if existing["rent_amount"] != room["rent_amount"]:
                        await self.room_repo.update_rent(
                            existing["id"], room["rent_amount"]
                        )
                        updated += 1
                else:
                    # Create new room
                    await self.room_repo.create(
                        room["room_name"], room["rent_amount"]
                    )
                    created += 1

                # Log action
                await self.admin_repo.log_action(
                    admin_id=update.effective_user.id,
                    action="room.import",
                    entity_type="room",
                    entity_id=None,
                    changes=json.dumps(room),
                )

            except Exception as e:
                errors.append(f"{room['room_name']}: {e}")

        # Clear pending import
        context.user_data.pop("pending_import", None)

        result = f"✅ Импорт завершён\nСоздано: {created}\nОбновлено: {updated}"
        if errors:
            result += f"\n\n⚠️ Ошибки:\n" + "\n".join(errors[:3])

        await update.message.reply_text(result)
        logger.info(
            "sheet_import_completed",
            created=created,
            updated=updated,
            by=update.effective_user.id,
        )

    async def handle_onboard(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /onboard command - interactive member assignment.

        Shows unclassified members and rooms, waits for assignment text.
        """
        if not await self._check_admin(update):
            return

        # Check if this is a reply with assignments
        if context.args:
            # User sent assignments inline: /onboard Slava - Believe
            input_text = " ".join(context.args)
            await self._process_onboard_assignments(update, context, input_text)
            return

        # Check if user_data has pending assignments (reply to previous /onboard)
        if update.message.reply_to_message and context.user_data.get("onboard_message_id"):
            if update.message.reply_to_message.message_id == context.user_data["onboard_message_id"]:
                input_text = update.message.text
                await self._process_onboard_assignments(update, context, input_text)
                return

        # Get unclassified members
        unclassified = await self.resident_repo.get_unclassified()

        if not unclassified:
            await update.message.reply_text(
                "✅ Все участники классифицированы!\n\n"
                "Используйте /listtenants для просмотра."
            )
            return

        # Get available rooms
        rooms = await self.room_repo.get_all_active()

        # Format members list
        lines = ["👥 Не классифицированы:\n"]
        for m in unclassified:
            name = m.get("first_name") or "—"
            username = f" (@{m['telegram_username']})" if m.get("telegram_username") else ""
            lines.append(f"• {name}{username}")

        # Format rooms list
        lines.append("\n🏠 Комнаты:")
        for r in rooms:
            rent = r["rent_amount"] / 100
            lines.append(f"• {r['name']} (${rent:,.0f})")

        lines.append("\n📝 Ответьте списком назначений:")
        lines.append("Имя - Комната")
        lines.append("Имя - Landlord")
        lines.append("Имя - Friend")
        lines.append("\nПример:")
        lines.append("Slava - Believe")
        lines.append("Andrew - Landlord")

        # Store data for processing reply
        context.user_data["onboard_members"] = unclassified
        context.user_data["onboard_rooms"] = rooms

        msg = await update.message.reply_text("\n".join(lines))
        context.user_data["onboard_message_id"] = msg.message_id

    async def _process_onboard_assignments(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE, input_text: str
    ) -> None:
        """Process onboard assignment text."""
        members = context.user_data.get("onboard_members", [])
        rooms = context.user_data.get("onboard_rooms", [])

        if not members:
            # Fetch fresh data
            members = await self.resident_repo.get_unclassified()
            rooms = await self.room_repo.get_all_active()

        if not members:
            await update.message.reply_text("Нет участников для назначения")
            return

        await update.message.reply_text("🤖 Обрабатываю назначения...")

        # Parse with OpenAI
        assignments = await self.openai_service.parse_member_assignments(
            input_text=input_text,
            members=members,
            rooms=rooms,
        )

        if not assignments:
            await update.message.reply_text(
                "❌ Не удалось распознать назначения.\n\n"
                "Попробуйте формат:\n"
                "Имя - Комната\n"
                "Имя - Landlord/Friend"
            )
            return

        # Apply assignments
        results = []
        for a in assignments:
            telegram_id = a["telegram_id"]
            member_type = a["member_type"]
            room_name = a.get("room_name")

            try:
                # Get member name for result message
                member = next(
                    (m for m in members if m["telegram_id"] == telegram_id),
                    None
                )
                member_name = member.get("first_name") if member else str(telegram_id)

                # Classify member
                await self.resident_service.classify(
                    telegram_id, member_type, update.effective_user.id
                )

                # Assign room if tenant
                if member_type == "tenant" and room_name:
                    await self.resident_service.assign_room(
                        telegram_id, room_name, update.effective_user.id
                    )
                    results.append(f"✓ {member_name} → {room_name} (tenant)")
                else:
                    results.append(f"✓ {member_name} → {member_type}")

            except Exception as e:
                results.append(f"✗ {telegram_id}: {e}")

        # Clear state
        context.user_data.pop("onboard_members", None)
        context.user_data.pop("onboard_rooms", None)
        context.user_data.pop("onboard_message_id", None)

        await update.message.reply_text(
            "✅ Назначения применены:\n\n" + "\n".join(results)
        )

        logger.info(
            "onboard_completed",
            assignments=len(assignments),
            by=update.effective_user.id,
        )

    async def handle_assign(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /assign command - process assignment text.

        Usage:
            /assign Slava - Believe
            Andrew - Landlord
            Anton - Friend
        """
        if not await self._check_admin(update):
            return

        if not context.args:
            await update.message.reply_text(
                "📝 Использование:\n"
                "/assign Имя - Комната\n"
                "Имя - Landlord\n"
                "Имя - Friend\n\n"
                "Пример:\n"
                "/assign Slava - Believe\n"
                "Andrew - Landlord"
            )
            return

        # Get the full message text after /assign
        input_text = update.message.text.replace("/assign", "").strip()

        await self._process_onboard_assignments(update, context, input_text)

    # Force test commands

    async def handle_forcegarbageduty(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /forcegarbageduty - manually assign garbage duty for current week."""
        if not await self._check_admin(update):
            return

        try:
            # Get current week's duty assignment
            assigned = await self.rotation_service.assign_weekly_duty()

            if assigned:
                name = assigned.get("first_name") or assigned.get("telegram_username") or "—"
                await self._reply_dm(update, context,
                    f"🗑 Garbage duty assigned:\n"
                    f"• {name} (@{assigned.get('telegram_username', '—')})"
                )
                logger.info(
                    "force_garbage_duty_assigned",
                    resident_id=assigned["id"],
                    by=update.effective_user.id,
                )
            else:
                await self._reply_dm(update, context, "❌ No male tenants available for garbage duty")

        except Exception as e:
            await self._reply_dm(update, context, f"❌ Error: {e}")
            logger.error("force_garbage_duty_failed", error=str(e))

    async def handle_forcegarbagedm(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /forcegarbagedm - send garbage reminder DM to current duty person."""
        if not await self._check_admin(update):
            return

        try:
            # Get current week's duty person
            duty_info = await self.rotation_service.get_current_week_duty()

            if not duty_info:
                await self._reply_dm(update, context,
                    "❌ No garbage duty assigned for this week.\n"
                    "Use /forcegarbageduty first."
                )
                return

            resident = duty_info.get("resident")
            if not resident:
                await self._reply_dm(update, context, "❌ Resident not found")
                return

            telegram_id = resident.get("telegram_id")
            name = resident.get("first_name") or "there"

            # Send DM
            try:
                await context.bot.send_message(
                    chat_id=telegram_id,
                    text=f"🗑 Привет, {name}! Напоминание: сегодня твоя очередь выносить мусор.\n\n"
                         f"Не забудь вывезти баки до вечера!",
                )
                await self._reply_dm(update, context,
                    f"✅ Garbage reminder sent to {name} ({telegram_id})"
                )
                logger.info("force_garbage_dm_sent", telegram_id=telegram_id)
            except Exception as e:
                await self._reply_dm(update, context, f"❌ Failed to send DM: {e}")

        except Exception as e:
            await self._reply_dm(update, context, f"❌ Error: {e}")
            logger.error("force_garbage_dm_failed", error=str(e))

    async def handle_forcepaymentdm(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /forcepaymentdm - send payment reminder DMs to all unpaid tenants."""
        if not await self._check_admin(update):
            return

        today = date.today()

        try:
            unpaid = await self.payment_service.get_unpaid_rooms(today.year, today.month)

            if not unpaid:
                await self._reply_dm(update, context, "✅ All rooms have paid for this month!")
                return

            sent = 0
            failed = 0

            for room in unpaid:
                # Get tenants for this room
                tenants = await self.resident_repo.get_tenants_by_room(room["room_id"])

                rent_due = max(0, room["rent_amount_due"] - room["rent_paid"])
                cleaning_due = max(0, room["cleaning_amount_due"] - room["cleaning_paid"])
                total_due = rent_due + cleaning_due

                for tenant in tenants:
                    telegram_id = tenant.get("telegram_id")
                    name = tenant.get("first_name") or "there"

                    if not telegram_id:
                        continue

                    try:
                        parts = []
                        if rent_due > 0:
                            parts.append(f"• Rent: ${rent_due/100:.0f}")
                        if cleaning_due > 0:
                            parts.append(f"• Cleaning: ${cleaning_due/100:.0f}")

                        await context.bot.send_message(
                            chat_id=telegram_id,
                            text=f"💰 Привет, {name}! Напоминание об оплате за {today.month}/{today.year}:\n\n"
                                 f"{chr(10).join(parts)}\n\n"
                                 f"Total: ${total_due/100:.0f}\n\n"
                                 f"Отправь скриншот оплаты в этот чат.",
                        )
                        sent += 1
                    except Exception as e:
                        logger.warning("payment_dm_failed", telegram_id=telegram_id, error=str(e))
                        failed += 1

            await self._reply_dm(update, context,
                f"✅ Payment reminders sent\n"
                f"• Sent: {sent}\n"
                f"• Failed: {failed}"
            )
            logger.info("force_payment_dm_completed", sent=sent, failed=failed)

        except Exception as e:
            await self._reply_dm(update, context, f"❌ Error: {e}")
            logger.error("force_payment_dm_failed", error=str(e))

    async def handle_forcemonthly(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /forcemonthly - trigger the monthly schedule job."""
        if not await self._check_admin(update):
            return

        try:
            from config.settings import get_settings
            settings = get_settings()

            today = date.today()
            # Get next month
            if today.month == 12:
                next_year, next_month = today.year + 1, 1
            else:
                next_year, next_month = today.year, today.month + 1

            month_names = ["", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
                          "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]

            lines = [f"📅 Расписание на {month_names[next_month]} {next_year}\n"]

            # 1. Garbage schedule
            garbage_schedule = await self.rotation_service.generate_monthly_schedule()
            if garbage_schedule:
                lines.append("🗑 Вывоз мусора (среда):")
                for week in garbage_schedule:
                    name = week.get("first_name") or week.get("telegram_username") or "—"
                    week_date = week.get("week_start", "")
                    lines.append(f"  • {week_date}: {name}")
            else:
                lines.append("🗑 Нет мужчин-жильцов для ротации мусора")

            # 2. Cleaning schedule
            calendar_service = self.rotation_service.calendar_service
            cleaning_tuesdays = calendar_service.get_cleaning_tuesdays(next_year, next_month)
            if cleaning_tuesdays:
                total_cleaning = len(cleaning_tuesdays) * settings.cleaning_cost_usd
                lines.append(f"\n🧹 Уборка ({len(cleaning_tuesdays)}x вторник):")
                for tuesday in cleaning_tuesdays:
                    lines.append(f"  • {tuesday.strftime('%d.%m')}")
                lines.append(f"  Итого: ${total_cleaning} (${settings.cleaning_cost_usd} x {len(cleaning_tuesdays)})")

            # 3. Payment summary (current month)
            # Get all rooms and check payment status
            all_rooms = await self.room_repo.get_all_active()
            unpaid_rooms = []

            for room in all_rooms:
                period = await self.payment_repo.get_or_create_period(
                    room["id"], today.year, today.month,
                    room["rent_amount"],
                    calendar_service.calculate_cleaning_amount(today.year, today.month, settings.cleaning_cost_cents)
                )
                rent_left = max(0, period["rent_amount_due"] - period["rent_paid"])
                cleaning_left = max(0, period["cleaning_amount_due"] - period["cleaning_paid"])
                if rent_left > 0 or cleaning_left > 0:
                    unpaid_rooms.append({
                        "name": room["name"],
                        "rent_left": rent_left,
                        "cleaning_left": cleaning_left,
                    })

            if unpaid_rooms:
                lines.append(f"\n💰 Неоплачено ({today.month}/{today.year}):")
                for room in unpaid_rooms:
                    total = room["rent_left"] + room["cleaning_left"]
                    lines.append(f"  • {room['name']}: ${total/100:.0f}")
            elif all_rooms:
                lines.append("\n✅ Все комнаты оплачены!")
            else:
                lines.append("\n⚠️ Нет комнат в системе")

            full_message = "\n".join(lines)

            # Send ONE message to group
            await context.bot.send_message(
                chat_id=settings.group_chat_id,
                text=full_message,
            )

            # Send confirmation to admin DM (not group)
            await context.bot.send_message(
                chat_id=update.effective_user.id,
                text="✅ Расписание отправлено в группу",
            )
            logger.info("force_monthly_completed", by=update.effective_user.id)

        except Exception as e:
            await context.bot.send_message(
                chat_id=update.effective_user.id,
                text=f"❌ Error: {e}",
            )
            logger.error("force_monthly_failed", error=str(e))

    # Bot start reminder commands

    async def handle_notstarted(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /notstarted - list tenants who haven't started the bot."""
        if not await self._check_admin(update):
            return

        not_started = await self.resident_repo.get_tenants_without_bot()

        if not not_started:
            await self._reply_dm(update, context, "✅ Все жильцы запустили бота!")
            return

        lines = ["❌ Не запустили бота:\n"]
        for t in not_started:
            name = t.get("first_name") or "—"
            username = f" (@{t['telegram_username']})" if t.get("telegram_username") else ""
            lines.append(f"• {name}{username}")

        await self._reply_dm(update, context, "\n".join(lines))

    async def handle_remind(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle /remind - send group message reminding users to /start bot."""
        if not await self._check_admin(update):
            return

        not_started = await self.resident_repo.get_tenants_without_bot()

        if not not_started:
            await self._reply_dm(update, context, "✅ Все жильцы запустили бота!")
            return

        # Build mentions list
        mentions = []
        for t in not_started:
            if t.get("telegram_username"):
                mentions.append(f"@{t['telegram_username']}")

        if not mentions:
            await self._reply_dm(update, context,
                "❌ Нет пользователей с username для упоминания"
            )
            return

        from config.settings import get_settings
        settings = get_settings()

        bot_info = await context.bot.get_me()
        await context.bot.send_message(
            chat_id=settings.group_chat_id,
            text=f"📩 Напишите боту /start в личку (@{bot_info.username}):\n"
                 f"{', '.join(mentions)}",
        )

        await self._reply_dm(update, context,
            f"✅ Напоминание отправлено в группу ({len(mentions)} чел.)"
        )
        logger.info("remind_sent", count=len(mentions), by=update.effective_user.id)
