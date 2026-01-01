"""Settings repository for key-value configuration storage."""

from typing import Optional

from .base import BaseRepository


class SettingsRepository(BaseRepository):
    """Repository for settings key-value storage."""

    async def get(self, key: str) -> Optional[str]:
        """Get a setting value.

        Args:
            key: Setting key

        Returns:
            Setting value or None
        """
        row = await self.db.fetchone(
            "SELECT value FROM settings WHERE key = ?", (key,)
        )
        return row["value"] if row else None

    async def get_int(self, key: str, default: int = 0) -> int:
        """Get a setting value as integer.

        Args:
            key: Setting key
            default: Default value if not found

        Returns:
            Setting value as int
        """
        value = await self.get(key)
        if value is None:
            return default
        try:
            return int(value)
        except ValueError:
            return default

    async def get_list(self, key: str) -> list[str]:
        """Get a comma-separated setting as list.

        Args:
            key: Setting key

        Returns:
            List of values
        """
        value = await self.get(key)
        if not value:
            return []
        return [v.strip() for v in value.split(",") if v.strip()]

    async def set(self, key: str, value: str) -> None:
        """Set a setting value (upsert).

        Args:
            key: Setting key
            value: Setting value
        """
        await self.db.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )

    async def set_int(self, key: str, value: int) -> None:
        """Set an integer setting value.

        Args:
            key: Setting key
            value: Integer value
        """
        await self.set(key, str(value))

    async def set_list(self, key: str, values: list[str]) -> None:
        """Set a list setting as comma-separated string.

        Args:
            key: Setting key
            values: List of values
        """
        await self.set(key, ",".join(values))

    async def get_last_garbage_resident_id(self) -> int:
        """Get the last assigned garbage resident ID for rotation."""
        return await self.get_int("last_garbage_resident_id", 0)

    async def set_last_garbage_resident_id(self, resident_id: int) -> None:
        """Set the last assigned garbage resident ID."""
        await self.set_int("last_garbage_resident_id", resident_id)

    async def get_reminder_days(self) -> list[int]:
        """Get follow-up reminder days after the 5th."""
        days = await self.get_list("reminder_days_after_5th")
        result = []
        for d in days:
            try:
                result.append(int(d))
            except ValueError:
                continue
        return result

    async def set_reminder_days(self, days: list[int]) -> None:
        """Set follow-up reminder days."""
        await self.set_list("reminder_days_after_5th", [str(d) for d in days])

    async def get_cleaning_cost_cents(self) -> int:
        """Get cleaning cost in cents."""
        return await self.get_int("cleaning_cost_cents", 5000)

    async def get_max_followup_reminders(self) -> int:
        """Get maximum follow-up reminders per tenant."""
        return await self.get_int("max_followup_reminders", 5)
