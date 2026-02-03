"""Calendar service for date calculations."""

from datetime import date, timedelta
from typing import Optional

from utils.logging import get_logger

logger = get_logger(__name__)


class CalendarService:
    """Service for cleaning and garbage schedule calculations."""

    def __init__(self, reference_date: date):
        """Initialize calendar service.

        Args:
            reference_date: Reference date for bi-weekly cleaning schedule
        """
        self.reference_date = reference_date
        logger.info("calendar_service_init", reference_date=reference_date.isoformat())

    def get_cleaning_tuesdays(self, year: int, month: int) -> list[date]:
        """Get cleaning Tuesdays for a given month.

        Cleaning happens every 2nd Tuesday starting from reference date.

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            List of cleaning dates in the month
        """
        # Get first and last day of month
        first_day = date(year, month, 1)
        if month == 12:
            last_day = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            last_day = date(year, month + 1, 1) - timedelta(days=1)

        # Calculate days since reference
        days_since_ref = (first_day - self.reference_date).days

        # Find the first cleaning Tuesday on or after first_day
        # Reference date should be a Tuesday
        ref_weekday = self.reference_date.weekday()  # 0=Monday, 1=Tuesday
        if ref_weekday != 1:  # Not Tuesday
            logger.warning(
                "reference_date_not_tuesday",
                reference_date=self.reference_date.isoformat(),
                weekday=ref_weekday,
            )

        # Find weeks since reference (in 2-week cycles)
        weeks_since_ref = days_since_ref // 7
        cycle_position = weeks_since_ref % 2  # 0 or 1

        # Find the first Tuesday of the month
        days_until_tuesday = (1 - first_day.weekday()) % 7
        first_tuesday = first_day + timedelta(days=days_until_tuesday)

        # Check if first_tuesday is in a cleaning week
        weeks_to_first_tuesday = (first_tuesday - self.reference_date).days // 7
        is_cleaning_week = (weeks_to_first_tuesday % 2) == 0

        # If not a cleaning week, move to next Tuesday
        if not is_cleaning_week:
            first_tuesday += timedelta(days=7)

        # Collect all cleaning Tuesdays in the month
        result = []
        current = first_tuesday
        while current <= last_day:
            result.append(current)
            current += timedelta(days=14)  # Every 2 weeks

        logger.debug(
            "cleaning_tuesdays_calculated",
            year=year,
            month=month,
            count=len(result),
            dates=[d.isoformat() for d in result],
        )

        return result

    def get_wednesdays(self, year: int, month: int) -> list[date]:
        """Get all Wednesdays in a month for garbage duty.

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            List of Wednesday dates
        """
        # Get first and last day of month
        first_day = date(year, month, 1)
        if month == 12:
            last_day = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            last_day = date(year, month + 1, 1) - timedelta(days=1)

        # Find first Wednesday (weekday 2)
        days_until_wednesday = (2 - first_day.weekday()) % 7
        first_wednesday = first_day + timedelta(days=days_until_wednesday)

        # Collect all Wednesdays
        result = []
        current = first_wednesday
        while current <= last_day:
            result.append(current)
            current += timedelta(days=7)

        return result

    def get_cleaning_count(self, year: int, month: int) -> int:
        """Get number of cleanings in a month.

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            Number of cleaning days
        """
        return len(self.get_cleaning_tuesdays(year, month))

    def calculate_cleaning_amount(
        self, year: int, month: int, cost_per_cleaning_cents: int
    ) -> int:
        """Calculate total cleaning amount for a room.

        Args:
            year: Year
            month: Month (1-12)
            cost_per_cleaning_cents: Cost per cleaning in cents

        Returns:
            Total amount in cents
        """
        count = self.get_cleaning_count(year, month)
        return count * cost_per_cleaning_cents

    def get_last_day_of_month(self, year: int, month: int) -> date:
        """Get last day of a month.

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            Last day of the month
        """
        if month == 12:
            return date(year + 1, 1, 1) - timedelta(days=1)
        return date(year, month + 1, 1) - timedelta(days=1)

    def get_next_month(self, year: int, month: int) -> tuple[int, int]:
        """Get next month's year and month.

        Args:
            year: Year
            month: Month (1-12)

        Returns:
            Tuple of (year, month) for next month
        """
        if month == 12:
            return year + 1, 1
        return year, month + 1

    def get_next_wednesday(self, from_date: date) -> date:
        """Get the next Wednesday on or after given date.

        Args:
            from_date: Starting date

        Returns:
            Next Wednesday date
        """
        days_until_wednesday = (2 - from_date.weekday()) % 7
        if days_until_wednesday == 0:
            # If today is Wednesday, return today
            return from_date
        return from_date + timedelta(days=days_until_wednesday)
