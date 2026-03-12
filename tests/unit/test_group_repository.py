"""Tests for GroupRepository sheet-related methods."""
import pytest
from bot.repositories.group_repository import GroupRepository


@pytest.mark.asyncio
async def test_update_sheet_url(db):
    repo = GroupRepository(db)
    group_id = await repo.create(chat_id=123456, name="Test Group")
    await repo.mark_setup_complete(group_id)
    await repo.update_sheet_url(group_id, "https://docs.google.com/spreadsheets/d/abc123")
    group = await repo.get_by_id(group_id)
    assert group["sheet_url"] == "https://docs.google.com/spreadsheets/d/abc123"


@pytest.mark.asyncio
async def test_update_sheet_hash(db):
    repo = GroupRepository(db)
    group_id = await repo.create(chat_id=789, name="Test Group 2")
    await repo.update_sheet_hash(group_id, "abc123hash")
    group = await repo.get_by_id(group_id)
    assert group["sheet_hash"] == "abc123hash"
