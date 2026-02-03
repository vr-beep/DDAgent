"""Rotation service for garbage duty assignments."""

from __future__ import annotations

from datetime import date
from typing import Any

from bot.repositories import GarbageRepository, ResidentRepository, SettingsRepository
from bot.services.calendar_service import CalendarService
from utils.logging import get_logger

logger = get_logger(__name__)


class RotationService:
    """Service for managing garbage duty rotation."""

    def __init__(
        self,
        garbage_repo: GarbageRepository,
        resident_repo: ResidentRepository,
        settings_repo: SettingsRepository,
        calendar_service: CalendarService,
    ):
        """Initialize rotation service.

        Args:
            garbage_repo: Garbage assignments repository
            resident_repo: Resident repository
            settings_repo: Settings repository
            calendar_service: Calendar service for date calculations
        """
        self.garbage_repo = garbage_repo
        self.resident_repo = resident_repo
        self.settings_repo = settings_repo
        self.calendar_service = calendar_service

    async def get_rotation_queue(self) -> list[dict[str, Any]]:
        """Get ordered list of male tenants for rotation.

        Returns:
            List of male tenants ordered by ID
        """
        return await self.resident_repo.get_male_tenants()

    async def get_next_in_rotation(
        self, current_residents: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Get next person in rotation.

        Args:
            current_residents: List of available male tenants

        Returns:
            Next resident in rotation

        Raises:
            ValueError: If no male tenants available
        """
        if not current_residents:
            raise ValueError("No male tenants available for garbage duty")

        last_id = await self.settings_repo.get_last_garbage_resident_id()

        # Find index of last assigned person
        last_index = -1
        for i, resident in enumerate(current_residents):
            if resident["id"] == last_id:
                last_index = i
                break

        # Get next person (wrap around)
        next_index = (last_index + 1) % len(current_residents)
        return current_residents[next_index]

    async def generate_month_schedule(
        self, year: int, month: int
    ) -> list[tuple[date, dict[str, Any]]]:
        """Generate garbage duty schedule for a month.

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            List of (date, resident) tuples
        """
        # Get Wednesdays in the month
        wednesdays = self.calendar_service.get_wednesdays(year, month)
        if not wednesdays:
            logger.warning("no_wednesdays_in_month", year=year, month=month)
            return []

        # Get male tenants
        male_tenants = await self.get_rotation_queue()
        if not male_tenants:
            logger.error("no_male_tenants_for_rotation")
            raise ValueError("No male tenants available for garbage duty")

        logger.info(
            "generating_garbage_schedule",
            year=year,
            month=month,
            wednesdays=len(wednesdays),
            male_tenants=len(male_tenants),
        )

        # Assign each Wednesday
        schedule = []
        last_id = await self.settings_repo.get_last_garbage_resident_id()

        for wednesday in wednesdays:
            # Find next person
            next_resident = await self._get_next_after(male_tenants, last_id)
            schedule.append((wednesday, next_resident))
            last_id = next_resident["id"]

        # Update last assigned ID
        if schedule:
            await self.settings_repo.set_last_garbage_resident_id(last_id)

        return schedule

    async def _get_next_after(
        self, residents: list[dict[str, Any]], last_id: int
    ) -> dict[str, Any]:
        """Get next resident after the given ID in rotation.

        Args:
            residents: List of residents
            last_id: Last assigned resident ID

        Returns:
            Next resident
        """
        # Find index of last person
        last_index = -1
        for i, r in enumerate(residents):
            if r["id"] == last_id:
                last_index = i
                break

        # Get next (wrap around)
        next_index = (last_index + 1) % len(residents)
        return residents[next_index]

    async def save_schedule(
        self, schedule: list[tuple[date, dict[str, Any]]]
    ) -> int:
        """Save generated schedule to database.

        Args:
            schedule: List of (date, resident) tuples

        Returns:
            Number of assignments created
        """
        if not schedule:
            return 0

        assignments = [(r["id"], d) for d, r in schedule]
        return await self.garbage_repo.create_assignments_bulk(assignments)

    async def regenerate_month(
        self, year: int, month: int
    ) -> list[tuple[date, dict[str, Any]]]:
        """Delete and regenerate schedule for a month.

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            New schedule
        """
        # Delete existing
        deleted = await self.garbage_repo.delete_for_month(year, month)
        logger.info("deleted_old_assignments", year=year, month=month, count=deleted)

        # Generate new
        schedule = await self.generate_month_schedule(year, month)
        await self.save_schedule(schedule)

        return schedule

    async def get_todays_assignment(self) -> dict[str, Any] | None:
        """Get today's garbage assignment.

        Returns:
            Assignment with resident info or None
        """
        return await self.garbage_repo.get_assignment_by_date(date.today())

    async def get_current_week_duty(self) -> dict[str, Any] | None:
        """Get current week's garbage duty assignment.

        Returns:
            Assignment info with resident, or None
        """
        today = date.today()
        # Get assignment for this week's Wednesday
        wednesday = self.calendar_service.get_next_wednesday(today)

        assignment = await self.garbage_repo.get_assignment_by_date(wednesday)
        if not assignment:
            return None

        # Get resident details
        resident = await self.resident_repo.get_by_id(assignment["resident_id"])
        return {
            "assignment": assignment,
            "resident": resident,
            "week_date": wednesday,
        }

    async def assign_weekly_duty(self) -> dict[str, Any] | None:
        """Assign garbage duty for the current week.

        Returns:
            Assigned resident, or None if no males available
        """
        today = date.today()
        wednesday = self.calendar_service.get_next_wednesday(today)

        # Check if already assigned
        existing = await self.garbage_repo.get_assignment_by_date(wednesday)
        if existing:
            resident = await self.resident_repo.get_by_id(existing["resident_id"])
            logger.info("garbage_duty_already_assigned", date=wednesday, resident_id=existing["resident_id"])
            return resident

        # Get male tenants
        male_tenants = await self.get_rotation_queue()
        if not male_tenants:
            logger.warning("no_male_tenants_for_garbage_duty")
            return None

        # Get next in rotation
        next_resident = await self.get_next_in_rotation(male_tenants)

        # Create assignment
        await self.garbage_repo.create_assignment(next_resident["id"], wednesday)
        await self.settings_repo.set_last_garbage_resident_id(next_resident["id"])

        logger.info(
            "garbage_duty_assigned",
            date=wednesday,
            resident_id=next_resident["id"],
            resident_name=next_resident.get("first_name"),
        )

        return next_resident

    async def generate_monthly_schedule(self) -> list[dict[str, Any]]:
        """Generate garbage schedule for next month.

        Returns:
            List of weekly assignments with resident info
        """
        from datetime import timedelta
        import calendar

        today = date.today()
        # Get next month
        if today.month == 12:
            next_year = today.year + 1
            next_month = 1
        else:
            next_year = today.year
            next_month = today.month + 1

        # Generate schedule
        schedule = await self.generate_month_schedule(next_year, next_month)

        # Format for display
        result = []
        for week_date, resident in schedule:
            result.append({
                "week_start": week_date.strftime("%d.%m"),
                "first_name": resident.get("first_name"),
                "telegram_username": resident.get("telegram_username"),
                "resident_id": resident["id"],
            })

        return result

    async def reassign_remaining(self, removed_resident_id: int) -> int:
        """Reassign remaining duties when a resident is removed.

        Args:
            removed_resident_id: ID of removed resident

        Returns:
            Number of reassigned duties
        """
        # Get all future assignments for this person
        future_assignments = await self.garbage_repo.get_upcoming_for_resident(
            removed_resident_id
        )

        if not future_assignments:
            return 0

        # Get available male tenants (excluding removed one)
        male_tenants = await self.get_rotation_queue()
        male_tenants = [r for r in male_tenants if r["id"] != removed_resident_id]

        if not male_tenants:
            logger.error("no_replacement_for_garbage_duty")
            return 0

        # Reassign each future duty
        reassigned = 0
        for assignment in future_assignments:
            # Simple: assign to first available
            new_resident = male_tenants[reassigned % len(male_tenants)]
            await self.garbage_repo.reassign(assignment["id"], new_resident["id"])
            reassigned += 1

        logger.info(
            "reassigned_garbage_duties",
            removed_resident_id=removed_resident_id,
            count=reassigned,
        )

        return reassigned
