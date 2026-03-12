"""Integration test: full sync flow from sheet rows to DB."""

import pytest
import pytest_asyncio
from unittest.mock import MagicMock

from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from bot.services.sheets_sync import SheetsSyncService

HEADER = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]


@pytest_asyncio.fixture
async def setup(db):
    group_repo = GroupRepository(db)
    reminder_repo = ReminderRepository(db)
    gid = await group_repo.create(chat_id=777, name="Integration")
    await group_repo.mark_setup_complete(gid)
    await reminder_repo.create_defaults(gid, "2026-03-10")
    sync = SheetsSyncService(group_repo=group_repo, reminder_repo=reminder_repo)
    return gid, group_repo, reminder_repo, sync


def _mock_ws(rows):
    ws = MagicMock()
    ws.get_all_values.return_value = rows
    return ws


@pytest.mark.asyncio
async def test_full_sync_adds_custom_reminders(setup):
    gid, group_repo, reminder_repo, sync = setup

    # System defaults exist
    before = await reminder_repo.get_all_active(gid)
    assert len(before) == 4

    # Sheet has 3 custom reminders
    ws = _mock_ws([
        HEADER,
        ["1", "Уборка", "weeks", "2", "", "2026-03-10", "09:00", "TRUE"],
        ["2", "Аренда", "monthly", "", "2", "", "10:00", "TRUE"],
        ["3", "Фильтр", "months", "3", "", "2026-03-01", "09:00", "TRUE"],
    ])

    result = await sync.sync_from_worksheet(gid, ws)
    assert result.synced == 3
    assert result.errors == []

    # System reminders still exist (no sheet_row_id), custom ones added
    after = await reminder_repo.get_all_active(gid)
    sheet_reminders = [r for r in after if r.get("sheet_row_id")]
    assert len(sheet_reminders) == 3


@pytest.mark.asyncio
async def test_sync_then_remove_row(setup):
    gid, group_repo, reminder_repo, sync = setup

    # First sync: 2 custom reminders
    ws1 = _mock_ws([
        HEADER,
        ["1", "A", "daily", "", "", "", "09:00", "TRUE"],
        ["2", "B", "daily", "", "", "", "09:00", "TRUE"],
    ])
    result1 = await sync.sync_from_worksheet(gid, ws1)
    assert result1.synced == 2

    # Second sync: remove row 2
    ws2 = _mock_ws([
        HEADER,
        ["1", "A", "daily", "", "", "", "09:00", "TRUE"],
    ])
    result2 = await sync.sync_from_worksheet(gid, ws2)
    assert result2.synced == 1

    # Only row 1 should be active among sheet reminders
    after = await reminder_repo.get_all_active(gid)
    sheet_active = [r for r in after if r.get("sheet_row_id")]
    assert len(sheet_active) == 1
    assert sheet_active[0]["sheet_row_id"] == 1


@pytest.mark.asyncio
async def test_sync_with_errors_still_syncs_valid(setup):
    gid, group_repo, reminder_repo, sync = setup

    ws = _mock_ws([
        HEADER,
        ["1", "Good", "daily", "", "", "", "09:00", "TRUE"],
        ["2", "", "daily", "", "", "", "09:00", "TRUE"],  # missing message
        ["3", "Also good", "weekly", "", "Mon", "", "10:00", "TRUE"],
    ])

    result = await sync.sync_from_worksheet(gid, ws)
    assert result.synced == 2
    assert len(result.errors) == 1
