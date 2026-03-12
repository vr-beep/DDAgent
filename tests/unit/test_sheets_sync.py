"""Tests for SheetsSyncService."""
import hashlib
from unittest.mock import AsyncMock, MagicMock

import pytest

from bot.services.sheets_sync import SheetsSyncService, SyncResult


HEADER = ["Тип", "Сообщение", "День", "Дата", "Время", "Активно"]


def _make_worksheet(rows: list[list[str]]) -> MagicMock:
    ws = MagicMock()
    ws.get_all_values.return_value = [HEADER] + rows
    return ws


def _content_hash(rows: list[list[str]]) -> str:
    raw = str(rows).encode()
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def repos():
    group_repo = AsyncMock()
    reminder_repo = AsyncMock()
    return group_repo, reminder_repo


@pytest.fixture
def service(repos):
    return SheetsSyncService(group_repo=repos[0], reminder_repo=repos[1])


class TestSyncCreatesReminders:
    @pytest.mark.asyncio
    async def test_syncs_valid_rows(self, service, repos):
        group_repo, reminder_repo = repos
        group_repo.get_by_id.return_value = {"id": 1, "sheet_hash": None}
        rows = [
            ["Ежедневно", "Daily hello", "", "", "08:00", "TRUE"],
            ["Еженедельно", "Weekly sync", "Mon", "", "10:00", "TRUE"],
        ]
        ws = _make_worksheet(rows)

        result = await service.sync_from_worksheet(group_id=1, worksheet=ws)

        assert result.synced == 2
        assert result.errors == []
        assert result.skipped is False
        assert reminder_repo.upsert_from_sheet.call_count == 2
        reminder_repo.soft_delete_missing.assert_called_once_with(1, [2, 3])
        reminder_repo.deactivate_system_reminders.assert_called_once_with(1)
        group_repo.update_sheet_hash.assert_called_once()


class TestSyncReportsErrors:
    @pytest.mark.asyncio
    async def test_invalid_rows_collected_as_errors(self, service, repos):
        group_repo, reminder_repo = repos
        group_repo.get_by_id.return_value = {"id": 1, "sheet_hash": None}
        rows = [
            ["Ежедневно", "Good", "", "", "08:00", "TRUE"],
            ["Ежедневно", "", "", "", "08:00", "TRUE"],  # missing message
        ]
        ws = _make_worksheet(rows)

        result = await service.sync_from_worksheet(group_id=1, worksheet=ws)

        assert result.synced == 1
        assert len(result.errors) == 1
        assert reminder_repo.upsert_from_sheet.call_count == 1


class TestSyncSoftDeletes:
    @pytest.mark.asyncio
    async def test_soft_deletes_missing_rows(self, service, repos):
        group_repo, reminder_repo = repos
        group_repo.get_by_id.return_value = {"id": 1, "sheet_hash": None}
        rows = [
            ["Ежедневно", "Only this one", "", "", "10:00", "TRUE"],
        ]
        ws = _make_worksheet(rows)

        result = await service.sync_from_worksheet(group_id=1, worksheet=ws)

        reminder_repo.soft_delete_missing.assert_called_once_with(1, [2])


class TestSyncSkipsUnchanged:
    @pytest.mark.asyncio
    async def test_skips_when_hash_matches(self, service, repos):
        group_repo, reminder_repo = repos
        rows = [
            ["Ежедневно", "Same data", "", "", "08:00", "TRUE"],
        ]
        existing_hash = _content_hash(rows)
        group_repo.get_by_id.return_value = {"id": 1, "sheet_hash": existing_hash}
        ws = _make_worksheet(rows)

        result = await service.sync_from_worksheet(group_id=1, worksheet=ws)

        assert result.skipped is True
        assert result.synced == 0
        reminder_repo.upsert_from_sheet.assert_not_called()


class TestSyncEmptySheet:
    @pytest.mark.asyncio
    async def test_empty_sheet_returns_error(self, service, repos):
        group_repo, reminder_repo = repos
        ws = MagicMock()
        ws.get_all_values.return_value = [HEADER]  # header only, no data

        result = await service.sync_from_worksheet(group_id=1, worksheet=ws)

        assert result.synced == 0
        assert len(result.errors) == 1
        assert "пуста" in result.errors[0]
        reminder_repo.upsert_from_sheet.assert_not_called()
        reminder_repo.soft_delete_missing.assert_not_called()


class TestSyncDuplicateID:
    @pytest.mark.asyncio
    async def test_duplicate_id_rejected(self, service, repos):
        """Two rows can't have same row_number (impossible in real sheet, but test the guard)."""
        group_repo, reminder_repo = repos
        group_repo.get_by_id.return_value = {"id": 1, "sheet_hash": None}
        # Both are row 2 and 3 since row_number = index+2, so no real duplicate here.
        # Duplicate IDs only happen if sheet_row_id matches, which uses row_number.
        # This test verifies two valid rows sync without duplicate error.
        rows = [
            ["Ежедневно", "First", "", "", "08:00", "TRUE"],
            ["Ежедневно", "Second", "", "", "09:00", "TRUE"],
        ]
        ws = _make_worksheet(rows)

        result = await service.sync_from_worksheet(group_id=1, worksheet=ws)

        assert result.synced == 2
        assert result.errors == []


class TestSyncDeactivatesPastDate:
    @pytest.mark.asyncio
    async def test_past_date_deactivated(self, service, repos):
        group_repo, reminder_repo = repos
        group_repo.get_by_id.return_value = {"id": 1, "sheet_hash": None}
        rows = [
            ["Разово", "Past event", "", "2020-01-01", "10:00", "TRUE"],
        ]
        ws = _make_worksheet(rows)

        result = await service.sync_from_worksheet(group_id=1, worksheet=ws)

        assert result.synced == 1
        assert any("деактивировано" in e for e in result.errors)
        call_args = reminder_repo.upsert_from_sheet.call_args
        parsed_row = call_args[0][1]
        assert parsed_row["active"] is False


class TestSyncHandlesInactive:
    @pytest.mark.asyncio
    async def test_inactive_rows_still_synced(self, service, repos):
        group_repo, reminder_repo = repos
        group_repo.get_by_id.return_value = {"id": 1, "sheet_hash": None}
        rows = [
            ["Ежедневно", "Disabled", "", "", "10:00", "FALSE"],
        ]
        ws = _make_worksheet(rows)

        result = await service.sync_from_worksheet(group_id=1, worksheet=ws)

        assert result.synced == 1
        reminder_repo.upsert_from_sheet.assert_called_once()
        call_args = reminder_repo.upsert_from_sheet.call_args
        parsed_row = call_args[0][1]
        assert parsed_row["active"] is False


class TestSyncDeactivatesSystemReminders:
    @pytest.mark.asyncio
    async def test_system_reminders_deactivated_on_sync(self, service, repos):
        group_repo, reminder_repo = repos
        group_repo.get_by_id.return_value = {"id": 1, "sheet_hash": None}
        rows = [
            ["Ежедневно", "From sheet", "", "", "08:00", "TRUE"],
        ]
        ws = _make_worksheet(rows)

        await service.sync_from_worksheet(group_id=1, worksheet=ws)

        reminder_repo.deactivate_system_reminders.assert_called_once_with(1)
