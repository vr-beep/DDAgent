"""Payment service for managing payments and billing."""

from datetime import date
from typing import Any, Optional

from bot.repositories import PaymentRepository, RoomRepository, SettingsRepository, AdminRepository
from bot.services.calendar_service import CalendarService
from utils.logging import get_logger

logger = get_logger(__name__)


class PaymentService:
    """Service for payment management operations."""

    def __init__(
        self,
        payment_repo: PaymentRepository,
        room_repo: RoomRepository,
        settings_repo: SettingsRepository,
        admin_repo: AdminRepository,
        calendar_service: CalendarService,
    ):
        """Initialize payment service.

        Args:
            payment_repo: Payment repository
            room_repo: Room repository
            settings_repo: Settings repository
            admin_repo: Admin repository
            calendar_service: Calendar service
        """
        self.payment_repo = payment_repo
        self.room_repo = room_repo
        self.settings_repo = settings_repo
        self.admin_repo = admin_repo
        self.calendar_service = calendar_service

    async def create_monthly_periods(self, year: int, month: int) -> int:
        """Create payment periods for all active rooms.

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            Number of periods created
        """
        rooms = await self.room_repo.get_all_active()
        if not rooms:
            logger.warning("no_active_rooms_for_billing")
            return 0

        # Calculate cleaning amount per room
        cleaning_cost = await self.settings_repo.get_cleaning_cost_cents()
        cleaning_amount = self.calendar_service.calculate_cleaning_amount(
            year, month, cleaning_cost
        )

        created = 0
        for room in rooms:
            period = await self.payment_repo.get_or_create_period(
                room_id=room["id"],
                year=year,
                month=month,
                rent_amount_due=room["rent_amount"],
                cleaning_amount_due=cleaning_amount,
            )
            if period:
                created += 1

        logger.info(
            "payment_periods_created",
            year=year,
            month=month,
            count=created,
            cleaning_per_room=cleaning_amount,
        )

        return created

    async def record_payment(
        self,
        resident_id: int,
        year: int,
        month: int,
        payment_type: str,
        amount_cents: int,
        image_file_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Record a payment from a tenant.

        Args:
            resident_id: Resident internal ID
            year: Year
            month: Month
            payment_type: 'rent', 'cleaning', or 'both'
            amount_cents: Payment amount in cents
            image_file_id: Telegram file ID of payment proof

        Returns:
            Dict with transaction info and remaining balance

        Raises:
            ValueError: If amount <= 0 or room not found
        """
        if amount_cents <= 0:
            raise ValueError("Payment amount must be positive")

        # Get payment period for resident's room
        period = await self.payment_repo.get_period_by_resident(
            resident_id, year, month
        )

        if not period:
            raise ValueError("No payment period found for this room")

        # Create transaction
        transaction_id = await self.payment_repo.create_transaction(
            payment_period_id=period["id"],
            paid_by_resident_id=resident_id,
            payment_type=payment_type,
            amount=amount_cents,
            image_file_id=image_file_id,
        )

        # Update period totals
        await self._update_period_totals(period["id"], payment_type, amount_cents)

        # Reload period to get updated values
        updated_period = await self.payment_repo.get_period_by_id(period["id"])

        remaining = self._calculate_remaining(updated_period, payment_type)

        logger.info(
            "payment_recorded",
            transaction_id=transaction_id,
            resident_id=resident_id,
            payment_type=payment_type,
            amount=amount_cents,
            remaining=remaining,
        )

        return {
            "transaction_id": transaction_id,
            "period": updated_period,
            "remaining": remaining,
            "is_complete": remaining <= 0,
        }

    async def _update_period_totals(
        self, period_id: int, payment_type: str, amount: int
    ) -> None:
        """Update payment period totals after a payment.

        Args:
            period_id: Period ID
            payment_type: 'rent', 'cleaning', or 'both'
            amount: Amount in cents
        """
        period = await self.payment_repo.get_period_by_id(period_id)
        if not period:
            return

        if payment_type in ("rent", "both"):
            new_rent_paid = period["rent_paid"] + amount
            rent_status = self._get_status(
                new_rent_paid, period["rent_amount_due"]
            )
            await self.payment_repo.update_period_status(
                period_id, rent_status=rent_status, rent_paid=new_rent_paid
            )

        if payment_type in ("cleaning", "both"):
            new_cleaning_paid = period["cleaning_paid"] + amount
            cleaning_status = self._get_status(
                new_cleaning_paid, period["cleaning_amount_due"]
            )
            await self.payment_repo.update_period_status(
                period_id,
                cleaning_status=cleaning_status,
                cleaning_paid=new_cleaning_paid,
            )

    def _get_status(self, paid: int, due: int) -> str:
        """Determine payment status based on amounts.

        Args:
            paid: Amount paid
            due: Amount due

        Returns:
            Status string
        """
        if paid >= due:
            return "sent"  # Paid but not confirmed
        if paid > 0:
            return "partial"
        return "pending"

    def _calculate_remaining(
        self, period: dict[str, Any], payment_type: str
    ) -> int:
        """Calculate remaining amount to pay.

        Args:
            period: Payment period dict
            payment_type: 'rent', 'cleaning', or 'both'

        Returns:
            Remaining amount in cents
        """
        remaining = 0
        if payment_type in ("rent", "both"):
            remaining += max(0, period["rent_amount_due"] - period["rent_paid"])
        if payment_type in ("cleaning", "both"):
            remaining += max(0, period["cleaning_amount_due"] - period["cleaning_paid"])
        return remaining

    async def confirm_payment(
        self, transaction_id: int, admin_id: int
    ) -> bool:
        """Confirm a payment transaction.

        Args:
            transaction_id: Transaction ID
            admin_id: Admin's telegram_id

        Returns:
            True if confirmed
        """
        result = await self.payment_repo.confirm_transaction(transaction_id, admin_id)

        if result:
            # Update period status to confirmed if fully paid
            transaction = await self.payment_repo.get_transaction_by_id(transaction_id)
            if transaction:
                period = await self.payment_repo.get_period_by_id(
                    transaction["payment_period_id"]
                )
                if period:
                    await self._check_and_confirm_period(period, admin_id)

            logger.info(
                "payment_confirmed",
                transaction_id=transaction_id,
                by_admin=admin_id,
            )

        return result > 0

    async def _check_and_confirm_period(
        self, period: dict[str, Any], admin_id: int
    ) -> None:
        """Check if period is fully paid and confirmed.

        Args:
            period: Payment period dict
            admin_id: Admin's telegram_id
        """
        # Check rent
        if (
            period["rent_paid"] >= period["rent_amount_due"]
            and period["rent_status"] == "sent"
        ):
            await self.payment_repo.update_period_status(
                period["id"], rent_status="confirmed"
            )

        # Check cleaning
        if (
            period["cleaning_paid"] >= period["cleaning_amount_due"]
            and period["cleaning_status"] == "sent"
        ):
            await self.payment_repo.update_period_status(
                period["id"], cleaning_status="confirmed"
            )

    async def mark_paid_manually(
        self,
        room_name: str,
        year: int,
        month: int,
        payment_type: str,
        admin_id: int,
        notes: Optional[str] = None,
    ) -> bool:
        """Mark a room's payment as paid manually (e.g., cash).

        Args:
            room_name: Room name
            year: Year
            month: Month
            payment_type: 'rent', 'cleaning', or 'both'
            admin_id: Admin's telegram_id
            notes: Optional notes

        Returns:
            True if updated
        """
        room = await self.room_repo.get_by_name(room_name)
        if not room:
            raise ValueError(f"Room '{room_name}' not found")

        period = await self.payment_repo.get_period(room["id"], year, month)
        if not period:
            raise ValueError(f"No payment period for {room_name} in {year}-{month:02d}")

        # Determine amount
        if payment_type == "rent":
            amount = period["rent_amount_due"] - period["rent_paid"]
        elif payment_type == "cleaning":
            amount = period["cleaning_amount_due"] - period["cleaning_paid"]
        else:  # both
            amount = (
                period["rent_amount_due"] - period["rent_paid"] +
                period["cleaning_amount_due"] - period["cleaning_paid"]
            )

        if amount <= 0:
            return True  # Already fully paid

        # Create transaction
        await self.payment_repo.create_transaction(
            payment_period_id=period["id"],
            paid_by_resident_id=None,  # Manual
            payment_type=payment_type,
            amount=amount,
            notes=notes or "Manual payment",
        )

        # Update totals and confirm
        await self._update_period_totals(period["id"], payment_type, amount)

        # Mark as confirmed
        if payment_type in ("rent", "both"):
            await self.payment_repo.update_period_status(
                period["id"], rent_status="confirmed"
            )
        if payment_type in ("cleaning", "both"):
            await self.payment_repo.update_period_status(
                period["id"], cleaning_status="confirmed"
            )

        await self.admin_repo.log_action(
            admin_id=admin_id,
            action="payment.manual",
            entity_type="payment_period",
            entity_id=period["id"],
            changes=f'{{"payment_type": "{payment_type}", "amount": {amount}}}',
        )

        logger.info(
            "manual_payment_recorded",
            room=room_name,
            payment_type=payment_type,
            amount=amount,
            by_admin=admin_id,
        )

        return True

    async def get_unpaid_rooms(self, year: int, month: int) -> list[dict[str, Any]]:
        """Get rooms with pending payments.

        Args:
            year: Year
            month: Month

        Returns:
            List of unpaid rooms with balances
        """
        return await self.payment_repo.get_unpaid_rooms(year, month)

    async def get_pending_transactions(self) -> list[dict[str, Any]]:
        """Get transactions awaiting confirmation."""
        return await self.payment_repo.get_pending_transactions()

    async def get_room_status(
        self, room_name: str, year: int, month: int
    ) -> Optional[dict[str, Any]]:
        """Get payment status for a room.

        Args:
            room_name: Room name
            year: Year
            month: Month

        Returns:
            Payment period dict or None
        """
        room = await self.room_repo.get_by_name(room_name)
        if not room:
            return None
        return await self.payment_repo.get_period(room["id"], year, month)

    async def get_cleaning_info(self, year: int, month: int) -> dict[str, Any]:
        """Get cleaning information for a month.

        Args:
            year: Year
            month: Month

        Returns:
            Dict with cleaning count and amount
        """
        cleaning_cost = await self.settings_repo.get_cleaning_cost_cents()
        count = self.calendar_service.get_cleaning_count(year, month)
        amount = count * cleaning_cost

        return {
            "count": count,
            "amount_cents": amount,
            "amount_dollars": amount / 100,
            "dates": [
                d.isoformat()
                for d in self.calendar_service.get_cleaning_tuesdays(year, month)
            ],
        }
