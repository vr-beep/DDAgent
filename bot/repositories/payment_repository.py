"""Payment repository for database operations."""

from datetime import datetime
from typing import Any, Optional

from .base import BaseRepository


class PaymentRepository(BaseRepository):
    """Repository for payment-related database operations."""

    # Payment Period operations

    async def create_period(
        self,
        room_id: int,
        year: int,
        month: int,
        rent_amount_due: int,
        cleaning_amount_due: int,
    ) -> int:
        """Create a payment period for a room.

        Args:
            room_id: Room ID
            year: Year
            month: Month (1-12)
            rent_amount_due: Rent amount in cents
            cleaning_amount_due: Cleaning amount in cents

        Returns:
            ID of created period
        """
        return await self._insert("payment_periods", {
            "room_id": room_id,
            "year": year,
            "month": month,
            "rent_amount_due": rent_amount_due,
            "cleaning_amount_due": cleaning_amount_due,
        })

    async def get_period(
        self, room_id: int, year: int, month: int
    ) -> Optional[dict[str, Any]]:
        """Get payment period for a room and month."""
        row = await self.db.fetchone(
            """
            SELECT * FROM payment_periods
            WHERE room_id = ? AND year = ? AND month = ?
            """,
            (room_id, year, month),
        )
        return dict(row) if row else None

    async def get_period_by_id(self, period_id: int) -> Optional[dict[str, Any]]:
        """Get payment period by ID."""
        return await self._get_by_id("payment_periods", "id", period_id)

    async def get_or_create_period(
        self,
        room_id: int,
        year: int,
        month: int,
        rent_amount_due: int,
        cleaning_amount_due: int,
    ) -> dict[str, Any]:
        """Get existing period or create new one.

        Args:
            room_id: Room ID
            year: Year
            month: Month (1-12)
            rent_amount_due: Rent amount in cents
            cleaning_amount_due: Cleaning amount in cents

        Returns:
            Payment period dict
        """
        existing = await self.get_period(room_id, year, month)
        if existing:
            return existing

        period_id = await self.create_period(
            room_id, year, month, rent_amount_due, cleaning_amount_due
        )
        return await self.get_period_by_id(period_id)  # type: ignore

    async def update_period_status(
        self,
        period_id: int,
        rent_status: Optional[str] = None,
        cleaning_status: Optional[str] = None,
        rent_paid: Optional[int] = None,
        cleaning_paid: Optional[int] = None,
    ) -> int:
        """Update payment period status and amounts.

        Args:
            period_id: Period ID
            rent_status: New rent status
            cleaning_status: New cleaning status
            rent_paid: New rent paid amount
            cleaning_paid: New cleaning paid amount

        Returns:
            Number of affected rows
        """
        updates = {}
        if rent_status is not None:
            updates["rent_status"] = rent_status
        if cleaning_status is not None:
            updates["cleaning_status"] = cleaning_status
        if rent_paid is not None:
            updates["rent_paid"] = rent_paid
        if cleaning_paid is not None:
            updates["cleaning_paid"] = cleaning_paid

        if not updates:
            return 0

        return await self._update("payment_periods", "id", period_id, updates)

    async def get_unpaid_rooms(
        self, year: int, month: int
    ) -> list[dict[str, Any]]:
        """Get rooms with pending or partial payments for a month."""
        rows = await self.db.fetchall(
            """
            SELECT pp.*, r.name as room_name
            FROM payment_periods pp
            JOIN rooms r ON pp.room_id = r.id
            WHERE pp.year = ? AND pp.month = ?
                AND (pp.rent_status IN ('pending', 'partial')
                     OR pp.cleaning_status IN ('pending', 'partial'))
            ORDER BY r.name
            """,
            (year, month),
        )
        return [dict(row) for row in rows]

    async def get_all_periods_for_month(
        self, year: int, month: int
    ) -> list[dict[str, Any]]:
        """Get all payment periods for a month."""
        rows = await self.db.fetchall(
            """
            SELECT pp.*, r.name as room_name
            FROM payment_periods pp
            JOIN rooms r ON pp.room_id = r.id
            WHERE pp.year = ? AND pp.month = ?
            ORDER BY r.name
            """,
            (year, month),
        )
        return [dict(row) for row in rows]

    # Payment Transaction operations

    async def create_transaction(
        self,
        payment_period_id: int,
        paid_by_resident_id: Optional[int],
        payment_type: str,
        amount: int,
        image_file_id: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> int:
        """Create a payment transaction.

        Args:
            payment_period_id: Period ID
            paid_by_resident_id: Resident who paid
            payment_type: 'rent', 'cleaning', or 'both'
            amount: Amount in cents
            image_file_id: Telegram file ID of payment proof
            notes: Optional notes

        Returns:
            ID of created transaction
        """
        return await self._insert("payment_transactions", {
            "payment_period_id": payment_period_id,
            "paid_by_resident_id": paid_by_resident_id,
            "payment_type": payment_type,
            "amount": amount,
            "image_file_id": image_file_id,
            "notes": notes,
        })

    async def get_transaction_by_id(
        self, transaction_id: int
    ) -> Optional[dict[str, Any]]:
        """Get transaction by ID."""
        return await self._get_by_id("payment_transactions", "id", transaction_id)

    async def get_pending_transactions(self) -> list[dict[str, Any]]:
        """Get all pending (unconfirmed) transactions."""
        rows = await self.db.fetchall(
            """
            SELECT
                pt.*,
                pp.year,
                pp.month,
                r.name as room_name,
                res.first_name,
                res.telegram_username
            FROM payment_transactions pt
            JOIN payment_periods pp ON pt.payment_period_id = pp.id
            JOIN rooms r ON pp.room_id = r.id
            LEFT JOIN residents res ON pt.paid_by_resident_id = res.id
            WHERE pt.status = 'sent'
            ORDER BY pt.created_at DESC
            """
        )
        return [dict(row) for row in rows]

    async def confirm_transaction(
        self, transaction_id: int, admin_id: int
    ) -> int:
        """Confirm a transaction.

        Args:
            transaction_id: Transaction ID
            admin_id: Admin's telegram_id

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            """
            UPDATE payment_transactions
            SET status = 'confirmed',
                confirmed_by_admin_id = ?,
                confirmed_at = ?
            WHERE id = ?
            """,
            (admin_id, datetime.now().isoformat(), transaction_id),
        )
        return cursor.rowcount

    async def reject_transaction(
        self, transaction_id: int, admin_id: int, notes: Optional[str] = None
    ) -> int:
        """Reject a transaction.

        Args:
            transaction_id: Transaction ID
            admin_id: Admin's telegram_id
            notes: Rejection reason

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            """
            UPDATE payment_transactions
            SET status = 'rejected',
                confirmed_by_admin_id = ?,
                confirmed_at = ?,
                notes = COALESCE(notes || ' | ', '') || ?
            WHERE id = ?
            """,
            (admin_id, datetime.now().isoformat(), notes or "Rejected", transaction_id),
        )
        return cursor.rowcount

    async def get_transactions_for_period(
        self, period_id: int
    ) -> list[dict[str, Any]]:
        """Get all transactions for a payment period."""
        rows = await self.db.fetchall(
            """
            SELECT pt.*, res.first_name, res.telegram_username
            FROM payment_transactions pt
            LEFT JOIN residents res ON pt.paid_by_resident_id = res.id
            WHERE pt.payment_period_id = ?
            ORDER BY pt.created_at DESC
            """,
            (period_id,),
        )
        return [dict(row) for row in rows]

    async def get_room_history(
        self, room_id: int, limit: int = 12
    ) -> list[dict[str, Any]]:
        """Get payment history for a room.

        Args:
            room_id: Room ID
            limit: Number of months to retrieve

        Returns:
            List of payment periods with transactions
        """
        rows = await self.db.fetchall(
            """
            SELECT pp.*, r.name as room_name
            FROM payment_periods pp
            JOIN rooms r ON pp.room_id = r.id
            WHERE pp.room_id = ?
            ORDER BY pp.year DESC, pp.month DESC
            LIMIT ?
            """,
            (room_id, limit),
        )
        return [dict(row) for row in rows]

    async def get_period_by_resident(
        self, resident_id: int, year: int, month: int
    ) -> Optional[dict[str, Any]]:
        """Get payment period for a resident's room.

        Args:
            resident_id: Resident internal ID
            year: Year
            month: Month

        Returns:
            Payment period or None
        """
        row = await self.db.fetchone(
            """
            SELECT pp.*, r.name as room_name
            FROM payment_periods pp
            JOIN rooms r ON pp.room_id = r.id
            JOIN residents res ON res.room_id = r.id
            WHERE res.id = ? AND pp.year = ? AND pp.month = ?
            """,
            (resident_id, year, month),
        )
        return dict(row) if row else None
