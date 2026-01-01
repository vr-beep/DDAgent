"""Garbage assignment repository for database operations."""

from datetime import date, datetime
from typing import Any, Optional

from .base import BaseRepository


class GarbageRepository(BaseRepository):
    """Repository for garbage assignment database operations."""

    async def create_assignment(
        self, resident_id: int, assigned_date: date
    ) -> int:
        """Create a garbage assignment.

        Args:
            resident_id: Resident ID
            assigned_date: Date of garbage duty

        Returns:
            ID of created assignment
        """
        return await self._insert("garbage_assignments", {
            "resident_id": resident_id,
            "assigned_date": assigned_date.isoformat(),
        })

    async def create_assignments_bulk(
        self, assignments: list[tuple[int, date]]
    ) -> int:
        """Create multiple garbage assignments.

        Args:
            assignments: List of (resident_id, date) tuples

        Returns:
            Number of rows inserted
        """
        cursor = await self.db.executemany(
            "INSERT INTO garbage_assignments (resident_id, assigned_date) VALUES (?, ?)",
            [(r_id, d.isoformat()) for r_id, d in assignments],
        )
        return cursor.rowcount

    async def get_assignment_by_date(
        self, assigned_date: date
    ) -> Optional[dict[str, Any]]:
        """Get assignment for a specific date."""
        row = await self.db.fetchone(
            """
            SELECT ga.*, r.first_name, r.telegram_username, r.telegram_id
            FROM garbage_assignments ga
            JOIN residents r ON ga.resident_id = r.id
            WHERE ga.assigned_date = ?
            """,
            (assigned_date.isoformat(),),
        )
        return dict(row) if row else None

    async def get_assignments_for_month(
        self, year: int, month: int
    ) -> list[dict[str, Any]]:
        """Get all assignments for a month.

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            List of assignments with resident info
        """
        # Build date range
        start_date = date(year, month, 1)
        if month == 12:
            end_date = date(year + 1, 1, 1)
        else:
            end_date = date(year, month + 1, 1)

        rows = await self.db.fetchall(
            """
            SELECT ga.*, r.first_name, r.telegram_username, r.telegram_id
            FROM garbage_assignments ga
            JOIN residents r ON ga.resident_id = r.id
            WHERE ga.assigned_date >= ? AND ga.assigned_date < ?
            ORDER BY ga.assigned_date
            """,
            (start_date.isoformat(), end_date.isoformat()),
        )
        return [dict(row) for row in rows]

    async def get_upcoming_for_resident(
        self, resident_id: int
    ) -> list[dict[str, Any]]:
        """Get upcoming assignments for a resident.

        Args:
            resident_id: Resident ID

        Returns:
            List of future assignments
        """
        today = date.today().isoformat()
        rows = await self.db.fetchall(
            """
            SELECT * FROM garbage_assignments
            WHERE resident_id = ? AND assigned_date >= ?
            ORDER BY assigned_date
            """,
            (resident_id, today),
        )
        return [dict(row) for row in rows]

    async def mark_notified(self, assignment_id: int) -> int:
        """Mark assignment as notified.

        Args:
            assignment_id: Assignment ID

        Returns:
            Number of affected rows
        """
        cursor = await self.db.execute(
            """
            UPDATE garbage_assignments
            SET status = 'notified', notified_at = ?
            WHERE id = ?
            """,
            (datetime.now().isoformat(), assignment_id),
        )
        return cursor.rowcount

    async def mark_completed(self, assignment_id: int) -> int:
        """Mark assignment as completed.

        Args:
            assignment_id: Assignment ID

        Returns:
            Number of affected rows
        """
        return await self._update(
            "garbage_assignments", "id", assignment_id, {"status": "completed"}
        )

    async def delete_for_month(self, year: int, month: int) -> int:
        """Delete all assignments for a month (for regeneration).

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            Number of deleted rows
        """
        start_date = date(year, month, 1)
        if month == 12:
            end_date = date(year + 1, 1, 1)
        else:
            end_date = date(year, month + 1, 1)

        cursor = await self.db.execute(
            """
            DELETE FROM garbage_assignments
            WHERE assigned_date >= ? AND assigned_date < ?
            """,
            (start_date.isoformat(), end_date.isoformat()),
        )
        return cursor.rowcount

    async def reassign(
        self, assignment_id: int, new_resident_id: int
    ) -> int:
        """Reassign garbage duty to another resident.

        Args:
            assignment_id: Assignment ID
            new_resident_id: New resident ID

        Returns:
            Number of affected rows
        """
        return await self._update(
            "garbage_assignments", "id", assignment_id,
            {"resident_id": new_resident_id, "status": "pending"}
        )
