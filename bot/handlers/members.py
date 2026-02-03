"""Member handler for detecting new members joining/leaving group."""

from telegram import Update, ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ChatMemberHandler, MessageHandler, CallbackQueryHandler, filters

from bot.services import ResidentService, OpenAIService
from bot.repositories import RoomRepository, ResidentRepository
from bot.handlers.onboarding import OnboardingHandler
from utils.logging import get_logger

logger = get_logger(__name__)


class MemberHandler:
    """Handler for group member changes."""

    def __init__(
        self,
        resident_service: ResidentService,
        openai_service: OpenAIService,
        room_repo: RoomRepository,
        resident_repo: ResidentRepository,
        group_chat_id: int,
        admin_ids: list[int],
    ):
        """Initialize member handler.

        Args:
            resident_service: Resident service
            openai_service: OpenAI service for gender detection
            room_repo: Room repository for getting available rooms
            resident_repo: Resident repository for gender updates
            group_chat_id: Group chat ID
            admin_ids: List of admin telegram IDs for notifications
        """
        self.resident_service = resident_service
        self.openai_service = openai_service
        self.room_repo = room_repo
        self.resident_repo = resident_repo
        self.group_chat_id = group_chat_id
        self.admin_ids = admin_ids

    def get_handlers(self) -> list:
        """Get Telegram handlers for member changes."""
        return [
            # Detect when bot itself is added/removed from groups
            ChatMemberHandler(
                self.handle_my_chat_member,
                ChatMemberHandler.MY_CHAT_MEMBER,
            ),
            ChatMemberHandler(
                self.handle_chat_member_update,
                ChatMemberHandler.CHAT_MEMBER,
            ),
            # Track any message in groups to auto-register members
            MessageHandler(
                filters.ChatType.GROUPS & ~filters.COMMAND & ~filters.StatusUpdate.ALL,
                self.handle_group_message,
            ),
            # Handle role assignment button clicks
            CallbackQueryHandler(
                self.handle_role_callback,
                pattern=r"^role:",
            ),
        ]

    async def handle_my_chat_member(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle when bot is added/removed from a group.

        Args:
            update: Telegram update
            context: Callback context
        """
        if not update.my_chat_member:
            return

        my_chat_member = update.my_chat_member
        old_status = my_chat_member.old_chat_member.status
        new_status = my_chat_member.new_chat_member.status
        chat = my_chat_member.chat

        # Bot was added to a group
        if old_status in ("left", "kicked") and new_status in ("member", "administrator"):
            logger.info(
                "bot_added_to_group",
                chat_id=chat.id,
                chat_title=chat.title,
            )

            # Send greeting to group
            await context.bot.send_message(
                chat_id=chat.id,
                text="Привет! Я бот Dobry Dom 🏠\nЯ помогу с расписанием уборки, вывозом мусора и оплатой.",
            )

            # Notify admins
            for admin_id in self.admin_ids:
                try:
                    await context.bot.send_message(
                        chat_id=admin_id,
                        text=f"🏠 Bot added to group: {chat.title}\n\n"
                             f"Send me a Google Sheet URL with rooms/rents to set up:\n"
                             f"/importsheet <url>",
                    )
                except Exception as e:
                    logger.warning(
                        "failed_to_notify_admin_bot_added",
                        admin_id=admin_id,
                        error=str(e),
                    )

        # Bot was removed from a group
        elif old_status in ("member", "administrator") and new_status in ("left", "kicked"):
            logger.info(
                "bot_removed_from_group",
                chat_id=chat.id,
                chat_title=chat.title,
            )

    async def handle_chat_member_update(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle chat member status changes.

        Args:
            update: Telegram update
            context: Callback context
        """
        if not update.chat_member:
            return

        chat_member = update.chat_member

        # Only process updates for our group
        if chat_member.chat.id != self.group_chat_id:
            return

        old_status = chat_member.old_chat_member.status
        new_status = chat_member.new_chat_member.status
        user = chat_member.new_chat_member.user

        # User joined
        if old_status in ("left", "kicked") and new_status == "member":
            await self._handle_member_joined(user, context)

        # User left
        elif old_status == "member" and new_status in ("left", "kicked"):
            await self._handle_member_left(user)

    async def _handle_member_joined(
        self, user, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle new member joining the group.

        Args:
            user: Telegram User object
            context: Callback context
        """
        logger.info(
            "new_member_joined",
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
        )

        # Register new member
        resident = await self.resident_service.register_new_member(
            telegram_id=user.id,
            telegram_username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )

        # Try to infer gender from name
        if user.first_name:
            gender, confidence = await self.openai_service.infer_gender(user.first_name)
            if confidence >= 0.8 and gender in ("male", "female"):
                # Note: We just inferred it, let's update. We use telegram_id but need admin_id
                # For auto-inference we'll skip admin logging
                from bot.repositories import ResidentRepository
                # Direct update - not through service to avoid admin requirement
                logger.info(
                    "gender_auto_inferred",
                    name=user.first_name,
                    gender=gender,
                    confidence=confidence,
                )

        # Send welcome message to group
        welcome_message = OnboardingHandler.get_welcome_message(user.username or user.first_name)
        await context.bot.send_message(
            chat_id=self.group_chat_id,
            text=welcome_message,
        )

    async def _handle_member_left(self, user) -> None:
        """Handle member leaving the group.

        Args:
            user: Telegram User object
        """
        logger.info(
            "member_left_group",
            telegram_id=user.id,
            username=user.username,
        )

        await self.resident_service.handle_member_left(user.id)

    async def handle_group_message(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle any message in group to track members.

        Auto-registers members when they send a message and notifies
        admins about new unclassified members.

        Args:
            update: Telegram update
            context: Callback context
        """
        if not update.effective_user or not update.effective_chat:
            return

        user = update.effective_user
        chat_id = update.effective_chat.id

        # Skip bots
        if user.is_bot:
            return

        # Only track messages in our group
        if chat_id != self.group_chat_id:
            return

        # Check if user already exists
        existing = await self.resident_service.get_by_telegram_id(user.id)

        if not existing:
            # Register new member
            logger.info(
                "new_member_from_message",
                telegram_id=user.id,
                username=user.username,
                first_name=user.first_name,
            )

            await self.resident_service.register_new_member(
                telegram_id=user.id,
                telegram_username=user.username,
                first_name=user.first_name,
                last_name=user.last_name,
            )

            # Prompt user to /start bot in group
            if user.username:
                bot_info = await context.bot.get_me()
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=f"@{user.username}, напиши мне /start в личку (@{bot_info.username}), "
                         f"чтобы получать напоминания 📩",
                )

            # Notify admin(s) with role selection buttons
            name = user.first_name or user.username or str(user.id)
            username_str = f" (@{user.username})" if user.username else ""

            # Get available rooms
            rooms = await self.room_repo.get_all_active()

            # Build keyboard with room buttons
            keyboard = []
            row = []
            for room in rooms:
                # Shorten room name for button
                short_name = room["name"].replace(" Room", "").replace(" Suite", "")
                callback_data = f"role:{user.id}:tenant:{room['id']}"
                row.append(InlineKeyboardButton(short_name, callback_data=callback_data))
                if len(row) == 3:  # 3 buttons per row
                    keyboard.append(row)
                    row = []
            if row:
                keyboard.append(row)

            # Add Friend and Landlord buttons
            keyboard.append([
                InlineKeyboardButton("Friend", callback_data=f"role:{user.id}:friend:0"),
                InlineKeyboardButton("Landlord", callback_data=f"role:{user.id}:landlord:0"),
            ])

            reply_markup = InlineKeyboardMarkup(keyboard)

            for admin_id in self.admin_ids:
                try:
                    await context.bot.send_message(
                        chat_id=admin_id,
                        text=f"👤 New member: {name}{username_str}\nChoose role:",
                        reply_markup=reply_markup,
                    )
                except Exception as e:
                    logger.warning(
                        "failed_to_notify_admin",
                        admin_id=admin_id,
                        error=str(e),
                    )

    async def handle_role_callback(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Handle role assignment button clicks.

        Callback data format: role:{telegram_id}:{role}:{room_id}
        """
        query = update.callback_query
        await query.answer()

        # Parse callback data
        parts = query.data.split(":")
        if len(parts) != 4:
            return

        _, telegram_id_str, role, room_id_str = parts
        telegram_id = int(telegram_id_str)
        room_id = int(room_id_str) if room_id_str != "0" else None

        admin_id = update.effective_user.id

        try:
            # Classify member
            await self.resident_service.classify(telegram_id, role, admin_id)

            # Assign room and infer gender if tenant
            if role == "tenant" and room_id:
                room = await self.room_repo.get_by_id(room_id)
                if room:
                    await self.resident_service.assign_room(
                        telegram_id, room["name"], admin_id
                    )
                    result_text = f"✅ Assigned to {room['name']} (tenant)"
                else:
                    result_text = f"✅ Classified as tenant (room not found)"

                # Infer gender for tenant
                resident = await self.resident_repo.get_by_telegram_id(telegram_id)
                if resident and resident.get("first_name"):
                    gender, confidence = await self.openai_service.infer_gender(resident["first_name"])
                    if confidence >= 0.8 and gender in ("male", "female"):
                        await self.resident_repo.update_gender(telegram_id, gender)
                        result_text += f" [{gender}]"
                        logger.info(
                            "gender_auto_inferred",
                            name=resident["first_name"],
                            gender=gender,
                            confidence=confidence,
                        )
            else:
                result_text = f"✅ Classified as {role}"

            # Update message to show result
            await query.edit_message_text(
                text=f"{query.message.text.split(chr(10))[0]}\n{result_text}"
            )

            logger.info(
                "member_role_assigned",
                telegram_id=telegram_id,
                role=role,
                room_id=room_id,
                by=admin_id,
            )

        except Exception as e:
            logger.error(
                "role_assignment_failed",
                telegram_id=telegram_id,
                error=str(e),
            )
            await query.edit_message_text(
                text=f"{query.message.text.split(chr(10))[0]}\n❌ Error: {e}"
            )
