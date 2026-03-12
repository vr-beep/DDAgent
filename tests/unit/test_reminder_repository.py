"""Tests for ReminderRepository sheet sync methods."""
import pytest
from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository


async def _make_group(db, chat_id=100):
    repo = GroupRepository(db)
    return await repo.create(chat_id=chat_id, name="Test")


@pytest.mark.asyncio
async def test_upsert_from_sheet_insert(db):
    """Insert a new reminder from a sheet row."""
    group_id = await _make_group(db)
    repo = ReminderRepository(db)
    row = {
        "sheet_row_id": 1,
        "name": "Daily standup",
        "text": "Time for standup!",
        "schedule_type": "daily",
        "schedule_day": None,
        "schedule_time": "09:00",
        "reference_date": None,
    }
    await repo.upsert_from_sheet(group_id, row)
    reminders = await repo.get_all_active(group_id)
    assert len(reminders) == 1
    assert reminders[0]["name"] == "Daily standup"
    assert reminders[0]["sheet_row_id"] == 1
    assert reminders[0]["type"] == "custom"


@pytest.mark.asyncio
async def test_upsert_from_sheet_update(db):
    """Update an existing reminder when sheet_row_id matches."""
    group_id = await _make_group(db, chat_id=101)
    repo = ReminderRepository(db)
    row = {
        "sheet_row_id": 2,
        "name": "Old name",
        "text": "Old text",
        "schedule_type": "daily",
        "schedule_day": None,
        "schedule_time": "09:00",
        "reference_date": None,
    }
    await repo.upsert_from_sheet(group_id, row)

    row["name"] = "New name"
    row["text"] = "New text"
    await repo.upsert_from_sheet(group_id, row)

    reminders = await repo.get_all_active(group_id)
    assert len(reminders) == 1
    assert reminders[0]["name"] == "New name"
    assert reminders[0]["text"] == "New text"


@pytest.mark.asyncio
async def test_upsert_from_sheet_inactive(db):
    """Row with active=False sets active=0."""
    group_id = await _make_group(db, chat_id=102)
    repo = ReminderRepository(db)
    row = {
        "sheet_row_id": 3,
        "name": "Disabled",
        "text": "Should be off",
        "schedule_type": "daily",
        "schedule_day": None,
        "schedule_time": "10:00",
        "reference_date": None,
        "active": False,
    }
    await repo.upsert_from_sheet(group_id, row)
    # Should not appear in active list
    active = await repo.get_all_active(group_id)
    assert len(active) == 0

    # But should exist in DB
    all_rows = await db.fetchall(
        "SELECT * FROM reminders WHERE group_id = ?", (group_id,)
    )
    assert len(all_rows) == 1
    assert dict(all_rows[0])["active"] == 0


@pytest.mark.asyncio
async def test_soft_delete_missing(db):
    """Soft-delete reminders not in the keep list."""
    group_id = await _make_group(db, chat_id=200)
    repo = ReminderRepository(db)
    for i in range(1, 4):
        await repo.upsert_from_sheet(group_id, {
            "sheet_row_id": i,
            "name": f"R{i}",
            "text": f"Text {i}",
            "schedule_type": "daily",
            "schedule_day": None,
            "schedule_time": "10:00",
            "reference_date": None,
        })

    deleted = await repo.soft_delete_missing(group_id, [1, 3])
    assert deleted == 1  # row_id=2 deactivated

    active = await repo.get_all_active(group_id)
    assert len(active) == 2
    assert {r["sheet_row_id"] for r in active} == {1, 3}


@pytest.mark.asyncio
async def test_soft_delete_missing_empty_keep(db):
    """Empty keep list deactivates all sheet-sourced reminders."""
    group_id = await _make_group(db, chat_id=201)
    repo = ReminderRepository(db)
    await repo.upsert_from_sheet(group_id, {
        "sheet_row_id": 10,
        "name": "R10",
        "text": "Text",
        "schedule_type": "daily",
        "schedule_day": None,
        "schedule_time": "10:00",
        "reference_date": None,
    })
    deleted = await repo.soft_delete_missing(group_id, [])
    assert deleted == 1
    assert len(await repo.get_all_active(group_id)) == 0


@pytest.mark.asyncio
async def test_update_last_fired_at(db):
    """update_last_fired_at sets the last_fired_at field."""
    group_id = await _make_group(db, chat_id=300)
    repo = ReminderRepository(db)
    rid = await repo.create(
        group_id=group_id,
        name="Test",
        text="Hello",
        schedule_type="daily",
    )
    affected = await repo.update_last_fired_at(rid, "2026-03-11T10:00:00")
    assert affected == 1
    r = await repo.get_by_id(rid)
    assert r["last_fired_at"] == "2026-03-11T10:00:00"
