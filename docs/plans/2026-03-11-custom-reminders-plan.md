# Custom Reminders via Google Sheets — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Let landlords manage all reminders (including system defaults) via a Google Sheet, synced to SQLite on `/sync` command and nightly cron.

**Architecture:** Google Sheet is the config source of truth. Bot creates the sheet, seeds it with existing DB reminders, then only reads from it. SQLite stores the runtime copy (for fast 60s polling) plus `last_fired_at` state. One sync function, two callers (`/sync` handler + nightly job).

**Tech Stack:** `gspread` + Google service account for Sheets API. Existing stack: python-telegram-bot, aiosqlite, pydantic, structlog.

**Design doc:** `docs/plans/2026-03-11-custom-reminders-design.md`

---

### Task 1: Add `gspread` dependency

**Files:**
- Modify: `requirements.txt`
- Modify: `pyproject.toml`

**Step 1: Add gspread to requirements.txt**

Add after the `aiosqlite` line:

```
# Google Sheets
gspread==6.1.4
```

**Step 2: Add gspread to pyproject.toml dependencies**

Add `"gspread==6.1.4"` to the `dependencies` list.

**Step 3: Install**

Run: `pip install gspread==6.1.4`

**Step 4: Commit**

```bash
git add requirements.txt pyproject.toml
git commit -m "feat: add gspread dependency for Google Sheets integration"
```

---

### Task 2: Add `sheet_url` and `sheet_hash` columns to `groups` table

**Files:**
- Create: `database/migrations/005_sheets.sql`

**Step 1: Write the migration**

```sql
-- Add Google Sheets integration columns to groups
ALTER TABLE groups ADD COLUMN sheet_url TEXT;
ALTER TABLE groups ADD COLUMN sheet_hash TEXT;
```

**Step 2: Verify migration applies on fresh DB**

Run: `pytest tests/ -v` (the `conftest.py` db fixture auto-applies all migrations)
Expected: all existing tests still pass.

**Step 3: Commit**

```bash
git add database/migrations/005_sheets.sql
git commit -m "feat: add sheet_url and sheet_hash columns to groups table"
```

---

### Task 3: Add `last_fired_at` and `sheet_row_id` to `reminders` table

The existing `reminders` table needs two new columns:
- `last_fired_at` — tracks when a reminder last fired (DB-only state)
- `sheet_row_id` — maps a DB reminder to a sheet row ID for upsert matching

**Files:**
- Modify: `database/migrations/005_sheets.sql` (append to same migration)

**Step 1: Append to migration 005**

```sql
-- Add sheet sync and firing state to reminders
ALTER TABLE reminders ADD COLUMN sheet_row_id INTEGER;
ALTER TABLE reminders ADD COLUMN last_fired_at TEXT;
ALTER TABLE reminders ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;
```

**Step 2: Run tests**

Run: `pytest tests/ -v`
Expected: PASS

**Step 3: Commit**

```bash
git add database/migrations/005_sheets.sql
git commit -m "feat: add sheet_row_id, last_fired_at, updated_at to reminders"
```

---

### Task 4: Add `sheet_url` / `sheet_hash` to GroupRepository

**Files:**
- Modify: `bot/repositories/group_repository.py`
- Create: `tests/unit/test_group_repository.py`

**Step 1: Write the failing test**

```python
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
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_group_repository.py -v`
Expected: FAIL — `update_sheet_url` not found.

**Step 3: Write implementation**

Add two methods to `GroupRepository`:

```python
async def update_sheet_url(self, group_id: int, sheet_url: str) -> int:
    return await self._update("groups", "id", group_id, {"sheet_url": sheet_url})

async def update_sheet_hash(self, group_id: int, sheet_hash: str) -> int:
    return await self._update("groups", "id", group_id, {"sheet_hash": sheet_hash})
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/unit/test_group_repository.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add bot/repositories/group_repository.py tests/unit/test_group_repository.py
git commit -m "feat: add sheet_url and sheet_hash methods to GroupRepository"
```

---

### Task 5: Extend `ReminderRepository` for sheet sync

Need: `upsert_from_sheet`, `soft_delete_missing`, `get_by_sheet_row_id`, `update_last_fired_at`.

**Files:**
- Modify: `bot/repositories/reminder_repository.py`
- Create: `tests/unit/test_reminder_repository.py`

**Step 1: Write failing tests**

```python
"""Tests for ReminderRepository sheet sync methods."""

import pytest

from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository


@pytest.fixture
async def group_id(db):
    repo = GroupRepository(db)
    gid = await repo.create(chat_id=111, name="Sync Test")
    await repo.mark_setup_complete(gid)
    return gid


@pytest.mark.asyncio
async def test_upsert_from_sheet_inserts_new(db, group_id):
    repo = ReminderRepository(db)
    row = {
        "sheet_row_id": 1,
        "name": "Test",
        "text": "Test reminder",
        "schedule_type": "daily",
        "schedule_day": None,
        "schedule_time": "10:00",
        "reference_date": None,
    }
    await repo.upsert_from_sheet(group_id, row)
    reminders = await repo.get_all_active(group_id)
    assert len(reminders) == 1
    assert reminders[0]["sheet_row_id"] == 1


@pytest.mark.asyncio
async def test_upsert_from_sheet_updates_existing(db, group_id):
    repo = ReminderRepository(db)
    row = {
        "sheet_row_id": 2,
        "name": "Rent",
        "text": "Pay rent",
        "schedule_type": "monthly",
        "schedule_day": 1,
        "schedule_time": "10:00",
        "reference_date": None,
    }
    await repo.upsert_from_sheet(group_id, row)

    # Update text
    row["text"] = "Pay rent NOW"
    await repo.upsert_from_sheet(group_id, row)

    reminders = await repo.get_all_active(group_id)
    rent = [r for r in reminders if r["sheet_row_id"] == 2]
    assert len(rent) == 1
    assert rent[0]["text"] == "Pay rent NOW"


@pytest.mark.asyncio
async def test_soft_delete_missing(db, group_id):
    repo = ReminderRepository(db)
    row = {
        "sheet_row_id": 3,
        "name": "Gone",
        "text": "Will be removed",
        "schedule_type": "daily",
        "schedule_day": None,
        "schedule_time": "09:00",
        "reference_date": None,
    }
    await repo.upsert_from_sheet(group_id, row)

    # Now sync with empty list — row 3 should be soft-deleted
    await repo.soft_delete_missing(group_id, keep_sheet_row_ids=[])
    reminders = await repo.get_all_active(group_id)
    assert len(reminders) == 0


@pytest.mark.asyncio
async def test_update_last_fired_at(db, group_id):
    repo = ReminderRepository(db)
    rid = await repo.create(
        group_id, "Test", "text", "daily", schedule_time="10:00"
    )
    await repo.update_last_fired_at(rid, "2026-03-11T10:00:00")
    reminder = await repo.get_by_id(rid)
    assert reminder["last_fired_at"] == "2026-03-11T10:00:00"
```

**Step 2: Run tests to verify they fail**

Run: `pytest tests/unit/test_reminder_repository.py -v`
Expected: FAIL

**Step 3: Write implementation**

Add to `ReminderRepository`:

```python
async def upsert_from_sheet(self, group_id: int, row: dict) -> None:
    """Insert or update a reminder from a parsed sheet row."""
    existing = await self.db.fetchone(
        "SELECT id FROM reminders WHERE group_id = ? AND sheet_row_id = ?",
        (group_id, row["sheet_row_id"]),
    )
    if existing:
        await self.db.execute(
            """UPDATE reminders
               SET name = ?, text = ?, schedule_type = ?, schedule_day = ?,
                   schedule_time = ?, reference_date = ?, active = 1,
                   updated_at = CURRENT_TIMESTAMP
               WHERE group_id = ? AND sheet_row_id = ?""",
            (row["name"], row["text"], row["schedule_type"],
             row["schedule_day"], row["schedule_time"], row["reference_date"],
             group_id, row["sheet_row_id"]),
        )
    else:
        await self.db.execute(
            """INSERT INTO reminders
                   (group_id, type, name, text, schedule_type, schedule_day,
                    schedule_time, reference_date, sheet_row_id)
               VALUES (?, 'custom', ?, ?, ?, ?, ?, ?, ?)""",
            (group_id, row["name"], row["text"], row["schedule_type"],
             row["schedule_day"], row["schedule_time"], row["reference_date"],
             row["sheet_row_id"]),
        )

async def soft_delete_missing(self, group_id: int, keep_sheet_row_ids: list[int]) -> int:
    """Soft-delete reminders whose sheet_row_id is not in keep list."""
    if not keep_sheet_row_ids:
        cursor = await self.db.execute(
            "UPDATE reminders SET active = 0 WHERE group_id = ? AND sheet_row_id IS NOT NULL",
            (group_id,),
        )
        return cursor.rowcount
    placeholders = ",".join("?" * len(keep_sheet_row_ids))
    cursor = await self.db.execute(
        f"""UPDATE reminders SET active = 0
            WHERE group_id = ? AND sheet_row_id IS NOT NULL
            AND sheet_row_id NOT IN ({placeholders})""",
        (group_id, *keep_sheet_row_ids),
    )
    return cursor.rowcount

async def update_last_fired_at(self, reminder_id: int, fired_at: str) -> int:
    return await self._update("reminders", "id", reminder_id, {"last_fired_at": fired_at})
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_reminder_repository.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add bot/repositories/reminder_repository.py tests/unit/test_reminder_repository.py
git commit -m "feat: add sheet sync methods to ReminderRepository"
```

---

### Task 6: Sheet row parser and validator

Parses a raw sheet row (list of strings) into the structured dict that `upsert_from_sheet` expects. Validates required fields and schedule types.

**Files:**
- Create: `bot/services/sheet_parser.py`
- Create: `tests/unit/test_sheet_parser.py`

**Step 1: Write failing tests**

```python
"""Tests for sheet row parser."""

import pytest

from bot.services.sheet_parser import parse_sheet_row, SheetParseError

# Sheet columns: ID, Message, Freq, Interval, Day, Start, Time, Active
HEADER = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]


def test_parse_daily_reminder():
    row = ["1", "Wake up!", "daily", "", "", "", "07:00", "yes"]
    result = parse_sheet_row(row, row_number=2)
    assert result["sheet_row_id"] == 1
    assert result["text"] == "Wake up!"
    assert result["schedule_type"] == "daily"
    assert result["schedule_time"] == "07:00"
    assert result["active"] is True


def test_parse_weekly_reminder():
    row = ["2", "Trash day", "weekly", "", "Wed", "", "08:00", "yes"]
    result = parse_sheet_row(row, row_number=3)
    assert result["schedule_type"] == "weekly"
    assert result["schedule_day"] == 2  # Wednesday


def test_parse_monthly_reminder():
    row = ["3", "Pay rent", "monthly", "", "1", "", "10:00", "yes"]
    result = parse_sheet_row(row, row_number=4)
    assert result["schedule_type"] == "monthly"
    assert result["schedule_day"] == 1


def test_parse_every_n_weeks():
    row = ["4", "Cleaning", "weeks", "2", "", "2026-03-01", "09:00", "yes"]
    result = parse_sheet_row(row, row_number=5)
    assert result["schedule_type"] == "biweekly"  # mapped for 2-week interval
    assert result["reference_date"] == "2026-03-01"


def test_parse_every_n_months():
    row = ["5", "Filter", "months", "3", "", "2026-03-01", "09:00", "yes"]
    result = parse_sheet_row(row, row_number=6)
    assert result["schedule_type"] == "monthly"
    assert result["interval_val"] == 3
    assert result["reference_date"] == "2026-03-01"


def test_parse_one_shot_date():
    row = ["6", "Insurance", "date", "", "2026-06-15", "", "10:00", "yes"]
    result = parse_sheet_row(row, row_number=7)
    assert result["schedule_type"] == "date"
    assert result["target_date"] == "2026-06-15"


def test_parse_inactive():
    row = ["7", "Disabled", "daily", "", "", "", "10:00", "no"]
    result = parse_sheet_row(row, row_number=8)
    assert result["active"] is False


def test_invalid_freq_raises():
    row = ["8", "Bad", "biannual", "", "", "", "10:00", "yes"]
    with pytest.raises(SheetParseError, match="Строка 9"):
        parse_sheet_row(row, row_number=9)


def test_missing_message_raises():
    row = ["9", "", "daily", "", "", "", "10:00", "yes"]
    with pytest.raises(SheetParseError, match="Строка 10"):
        parse_sheet_row(row, row_number=10)


def test_missing_id_raises():
    row = ["", "Test", "daily", "", "", "", "10:00", "yes"]
    with pytest.raises(SheetParseError, match="Строка 11"):
        parse_sheet_row(row, row_number=11)


def test_weekly_day_names():
    for day_name, expected_num in [("Mon", 0), ("Tue", 1), ("Wed", 2),
                                    ("Thu", 3), ("Fri", 4), ("Sat", 5), ("Sun", 6)]:
        row = ["10", "Test", "weekly", "", day_name, "", "10:00", "yes"]
        result = parse_sheet_row(row, row_number=2)
        assert result["schedule_day"] == expected_num
```

**Step 2: Run tests to verify they fail**

Run: `pytest tests/unit/test_sheet_parser.py -v`
Expected: FAIL — module not found

**Step 3: Write implementation**

Create `bot/services/sheet_parser.py`:

```python
"""Parse and validate Google Sheet rows into reminder dicts."""

from datetime import date


class SheetParseError(Exception):
    """Raised when a sheet row cannot be parsed."""


_DAY_NAMES = {
    "mon": 0, "tue": 1, "wed": 2, "thu": 3,
    "fri": 4, "sat": 5, "sun": 6,
}

_VALID_FREQS = {"daily", "weekly", "monthly", "weeks", "months", "date"}


def parse_sheet_row(row: list[str], row_number: int) -> dict:
    """Parse a single sheet row into a reminder dict.

    Args:
        row: List of cell values [ID, Message, Freq, Interval, Day, Start, Time, Active]
        row_number: 1-based row number in sheet (for error messages)

    Returns:
        Dict ready for ReminderRepository.upsert_from_sheet

    Raises:
        SheetParseError: if row is invalid
    """
    if len(row) < 8:
        row = row + [""] * (8 - len(row))

    raw_id, message, freq, interval, day, start, time_str, active = [
        str(c).strip() for c in row[:8]
    ]

    # Validate required fields
    if not raw_id:
        raise SheetParseError(f"Строка {row_number}: отсутствует ID")
    try:
        sheet_row_id = int(raw_id)
    except ValueError:
        raise SheetParseError(f"Строка {row_number}: ID должен быть числом, получено '{raw_id}'")

    if not message:
        raise SheetParseError(f"Строка {row_number}: отсутствует текст сообщения")

    freq_lower = freq.lower()
    if freq_lower not in _VALID_FREQS:
        raise SheetParseError(
            f"Строка {row_number}: неизвестный тип расписания '{freq}'"
        )

    if not time_str:
        time_str = "10:00"

    is_active = active.lower() in ("yes", "да", "1", "true", "")

    # Build result
    result = {
        "sheet_row_id": sheet_row_id,
        "name": message[:50],  # short name for logging
        "text": message,
        "schedule_type": None,
        "schedule_day": None,
        "schedule_time": time_str,
        "reference_date": None,
        "target_date": None,
        "interval_val": None,
        "active": is_active,
    }

    if freq_lower == "daily":
        result["schedule_type"] = "daily"

    elif freq_lower == "weekly":
        day_lower = day.lower().strip()
        if day_lower in _DAY_NAMES:
            result["schedule_day"] = _DAY_NAMES[day_lower]
        elif day_lower:
            # Try comma-separated days — use first one
            first_day = day_lower.split(",")[0].strip()
            if first_day in _DAY_NAMES:
                result["schedule_day"] = _DAY_NAMES[first_day]
            else:
                raise SheetParseError(
                    f"Строка {row_number}: неизвестный день недели '{day}'"
                )
        else:
            result["schedule_day"] = 0  # default Monday
        result["schedule_type"] = "weekly"

    elif freq_lower == "monthly":
        if day:
            try:
                result["schedule_day"] = int(day)
            except ValueError:
                raise SheetParseError(
                    f"Строка {row_number}: день месяца должен быть числом, получено '{day}'"
                )
        else:
            result["schedule_day"] = 1
        result["schedule_type"] = "monthly"

    elif freq_lower == "weeks":
        interval_num = int(interval) if interval else 2
        if interval_num == 2:
            result["schedule_type"] = "biweekly"
        else:
            result["schedule_type"] = "weekly"
            result["interval_val"] = interval_num
        if start:
            result["reference_date"] = start

    elif freq_lower == "months":
        interval_num = int(interval) if interval else 1
        result["schedule_type"] = "monthly"
        result["interval_val"] = interval_num
        if start:
            result["reference_date"] = start

    elif freq_lower == "date":
        if not day:
            raise SheetParseError(
                f"Строка {row_number}: для одноразового напоминания нужна дата в колонке Day"
            )
        # Validate date format
        try:
            target = date.fromisoformat(day)
        except ValueError:
            raise SheetParseError(
                f"Строка {row_number}: неверный формат даты '{day}', нужен YYYY-MM-DD"
            )
        result["schedule_type"] = "date"
        result["target_date"] = day

    return result
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_sheet_parser.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add bot/services/sheet_parser.py tests/unit/test_sheet_parser.py
git commit -m "feat: add sheet row parser with validation"
```

---

### Task 7: Google Sheets service account config

**Files:**
- Modify: `config/settings.py`
- Create: `.env.example` entry (document only, don't overwrite)

**Step 1: Add settings fields**

Add to `Settings` class in `config/settings.py`:

```python
# Google Sheets (optional — only needed for custom reminders)
google_service_account_file: Optional[Path] = Field(
    default=None, description="Path to Google service account JSON key file"
)
```

**Step 2: Verify bot still starts without the field set**

Run: `pytest tests/ -v`
Expected: PASS (field is Optional with default None)

**Step 3: Commit**

```bash
git add config/settings.py
git commit -m "feat: add google_service_account_file to settings"
```

---

### Task 8: Sheets sync service

Core sync logic: fetch sheet → parse rows → upsert DB → soft-delete missing.

**Files:**
- Create: `bot/services/sheets_sync.py`
- Create: `tests/unit/test_sheets_sync.py`

**Step 1: Write failing tests**

Test the sync logic with a mocked gspread client:

```python
"""Tests for sheets_sync service."""

import hashlib

import pytest
from unittest.mock import MagicMock, patch

from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from bot.services.sheets_sync import SheetsSyncService, SyncResult


@pytest.fixture
async def group_id(db):
    repo = GroupRepository(db)
    gid = await repo.create(chat_id=555, name="Sync Group")
    await repo.mark_setup_complete(gid)
    return gid


@pytest.fixture
def sync_service(db):
    group_repo = GroupRepository(db)
    reminder_repo = ReminderRepository(db)
    return SheetsSyncService(
        group_repo=group_repo,
        reminder_repo=reminder_repo,
    )


def _mock_worksheet(rows):
    """Create a mock gspread worksheet with given rows (list of lists)."""
    ws = MagicMock()
    ws.get_all_values.return_value = rows
    return ws


@pytest.mark.asyncio
async def test_sync_creates_reminders(sync_service, group_id):
    header = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]
    rows = [
        header,
        ["1", "Clean up", "daily", "", "", "", "09:00", "yes"],
        ["2", "Pay rent", "monthly", "", "1", "", "10:00", "yes"],
    ]
    ws = _mock_worksheet(rows)

    result = await sync_service.sync_from_worksheet(group_id, ws)

    assert result.synced == 2
    assert result.errors == []
    reminders = await sync_service.reminder_repo.get_all_active(group_id)
    assert len(reminders) == 2


@pytest.mark.asyncio
async def test_sync_reports_invalid_rows(sync_service, group_id):
    header = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]
    rows = [
        header,
        ["1", "Good", "daily", "", "", "", "09:00", "yes"],
        ["2", "", "daily", "", "", "", "09:00", "yes"],  # missing message
    ]
    ws = _mock_worksheet(rows)

    result = await sync_service.sync_from_worksheet(group_id, ws)

    assert result.synced == 1
    assert len(result.errors) == 1
    assert "Строка 3" in result.errors[0]


@pytest.mark.asyncio
async def test_sync_soft_deletes_removed_rows(sync_service, group_id):
    header = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]

    # First sync: 2 reminders
    rows1 = [header, ["1", "A", "daily", "", "", "", "09:00", "yes"],
                      ["2", "B", "daily", "", "", "", "09:00", "yes"]]
    ws1 = _mock_worksheet(rows1)
    await sync_service.sync_from_worksheet(group_id, ws1)

    # Second sync: only reminder 1 remains
    rows2 = [header, ["1", "A", "daily", "", "", "", "09:00", "yes"]]
    ws2 = _mock_worksheet(rows2)
    await sync_service.sync_from_worksheet(group_id, ws2)

    reminders = await sync_service.reminder_repo.get_all_active(group_id)
    assert len(reminders) == 1
    assert reminders[0]["sheet_row_id"] == 1


@pytest.mark.asyncio
async def test_sync_skips_when_hash_unchanged(sync_service, group_id, db):
    header = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]
    rows = [header, ["1", "X", "daily", "", "", "", "09:00", "yes"]]
    ws = _mock_worksheet(rows)

    result1 = await sync_service.sync_from_worksheet(group_id, ws)
    assert result1.synced == 1

    result2 = await sync_service.sync_from_worksheet(group_id, ws)
    assert result2.skipped is True


@pytest.mark.asyncio
async def test_sync_inactive_rows(sync_service, group_id):
    header = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]
    rows = [header, ["1", "Off", "daily", "", "", "", "09:00", "no"]]
    ws = _mock_worksheet(rows)

    result = await sync_service.sync_from_worksheet(group_id, ws)
    assert result.synced == 1

    reminders = await sync_service.reminder_repo.get_all_active(group_id)
    assert len(reminders) == 0  # inactive
```

**Step 2: Run tests to verify they fail**

Run: `pytest tests/unit/test_sheets_sync.py -v`
Expected: FAIL — module not found

**Step 3: Write implementation**

Create `bot/services/sheets_sync.py`:

```python
"""Sync reminders from Google Sheet to SQLite."""

import hashlib
from dataclasses import dataclass, field

from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from bot.services.sheet_parser import SheetParseError, parse_sheet_row
from utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class SyncResult:
    synced: int = 0
    errors: list[str] = field(default_factory=list)
    skipped: bool = False


class SheetsSyncService:
    """Syncs a Google Sheet worksheet into the reminders table."""

    def __init__(self, group_repo: GroupRepository, reminder_repo: ReminderRepository):
        self.group_repo = group_repo
        self.reminder_repo = reminder_repo

    async def sync_from_worksheet(self, group_id: int, worksheet) -> SyncResult:
        """Parse worksheet rows, upsert into DB, soft-delete removed rows.

        Args:
            group_id: Internal group ID
            worksheet: gspread Worksheet object (or mock with get_all_values)

        Returns:
            SyncResult with counts and errors
        """
        all_rows = worksheet.get_all_values()

        if len(all_rows) <= 1:
            return SyncResult(errors=["Таблица пуста (нет данных после заголовка)"])

        # Hash check — skip if nothing changed
        content = str(all_rows[1:])  # exclude header
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]

        group = await self.group_repo.get_by_id(group_id)
        if group and group.get("sheet_hash") == content_hash:
            return SyncResult(skipped=True)

        result = SyncResult()
        synced_ids = []

        for i, row in enumerate(all_rows[1:], start=2):  # skip header, 1-based row numbers
            try:
                parsed = parse_sheet_row(row, row_number=i)
            except SheetParseError as e:
                result.errors.append(str(e))
                continue

            await self.reminder_repo.upsert_from_sheet(group_id, parsed)
            synced_ids.append(parsed["sheet_row_id"])
            result.synced += 1

        # Soft-delete rows removed from sheet
        await self.reminder_repo.soft_delete_missing(group_id, keep_sheet_row_ids=synced_ids)

        # Update hash
        await self.group_repo.update_sheet_hash(group_id, content_hash)

        logger.info(
            "sheet_synced",
            group_id=group_id,
            synced=result.synced,
            errors=len(result.errors),
        )

        return result
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_sheets_sync.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add bot/services/sheets_sync.py tests/unit/test_sheets_sync.py
git commit -m "feat: add SheetsSyncService for sheet-to-DB sync"
```

---

### Task 9: Sheet creation and seeding service

Creates a new Google Sheet for a group and seeds it with existing DB reminders.

**Files:**
- Create: `bot/services/sheets_client.py`
- Create: `tests/unit/test_sheets_client.py`

**Step 1: Write failing tests**

```python
"""Tests for sheets_client — sheet creation and seeding."""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock

from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from bot.services.sheets_client import SheetsClient


@pytest.fixture
async def group_with_reminders(db):
    group_repo = GroupRepository(db)
    gid = await group_repo.create(chat_id=999, name="Seed Test")
    await group_repo.mark_setup_complete(gid)

    reminder_repo = ReminderRepository(db)
    await reminder_repo.create_defaults(gid, "2026-03-10")

    return gid, group_repo, reminder_repo


def test_build_seed_rows(db):
    """Test that existing reminders are converted to sheet rows."""
    # This tests the static conversion method
    reminders = [
        {
            "id": 1, "name": "Уборка", "text": "Сегодня уборка! 🧹",
            "schedule_type": "biweekly", "schedule_day": 1,
            "schedule_time": "09:00", "reference_date": "2026-03-10",
        },
        {
            "id": 2, "name": "Оплата 2-го", "text": "Напоминаю об оплате аренды 💰",
            "schedule_type": "monthly", "schedule_day": 2,
            "schedule_time": "10:00", "reference_date": None,
        },
    ]
    rows = SheetsClient.build_seed_rows(reminders)
    assert len(rows) == 2
    # First row: biweekly → weeks/2
    assert rows[0][0] == 1  # ID
    assert rows[0][2] == "weeks"  # Freq
    assert rows[0][3] == 2  # Interval
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/unit/test_sheets_client.py -v`
Expected: FAIL

**Step 3: Write implementation**

Create `bot/services/sheets_client.py`:

```python
"""Google Sheets client for creating and seeding reminder sheets."""

from pathlib import Path
from typing import Optional

import gspread

from utils.logging import get_logger

logger = get_logger(__name__)

HEADER_ROW = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]

_WEEKDAY_NAMES = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}

# Data validation for Freq column
_FREQ_VALIDATION = {
    "type": "list",
    "values": ["daily", "weekly", "monthly", "weeks", "months", "date"],
}


class SheetsClient:
    """Manages Google Sheets for reminder configuration."""

    def __init__(self, service_account_file: Path):
        self.gc = gspread.service_account(filename=str(service_account_file))

    def create_sheet(self, title: str, seed_rows: Optional[list[list]] = None) -> str:
        """Create a new Google Sheet and return its URL.

        Args:
            title: Sheet title (e.g., "DDAgent — Group Name")
            seed_rows: Optional rows to populate after header

        Returns:
            URL of the created spreadsheet
        """
        spreadsheet = self.gc.create(title)
        worksheet = spreadsheet.sheet1
        worksheet.update_title("Reminders")

        # Write header
        worksheet.update([HEADER_ROW], "A1:H1")

        # Format header row bold
        worksheet.format("A1:H1", {"textFormat": {"bold": True}})

        # Add data validation for Freq column (C2:C100)
        worksheet.set_data_validation(
            "C2:C100",
            gspread.DataValidationRule(
                gspread.BooleanCondition("ONE_OF_LIST", _FREQ_VALIDATION["values"]),
                showCustomUi=True,
            ),
        )

        # Add data validation for Active column (H2:H100)
        worksheet.set_data_validation(
            "H2:H100",
            gspread.DataValidationRule(
                gspread.BooleanCondition("ONE_OF_LIST", ["yes", "no"]),
                showCustomUi=True,
            ),
        )

        # Seed with existing reminders
        if seed_rows:
            range_str = f"A2:H{1 + len(seed_rows)}"
            worksheet.update(seed_rows, range_str)

        url = spreadsheet.url
        logger.info("sheet_created", url=url, title=title, seed_rows=len(seed_rows or []))
        return url

    def open_by_url(self, url: str):
        """Open a spreadsheet by URL and return the first worksheet."""
        spreadsheet = self.gc.open_by_url(url)
        return spreadsheet.sheet1

    def share_with_anyone(self, url: str) -> None:
        """Make the sheet editable by anyone with the link."""
        spreadsheet = self.gc.open_by_url(url)
        spreadsheet.share("", perm_type="anyone", role="writer")

    @staticmethod
    def build_seed_rows(reminders: list[dict]) -> list[list]:
        """Convert DB reminders to sheet rows.

        Args:
            reminders: List of reminder dicts from DB

        Returns:
            List of rows (each a list of cell values)
        """
        rows = []
        for i, r in enumerate(reminders, start=1):
            freq = r["schedule_type"]
            interval = ""
            day = ""
            start = r.get("reference_date", "") or ""

            if freq == "biweekly":
                freq = "weeks"
                interval = 2
                day_num = r.get("schedule_day")
                day = _WEEKDAY_NAMES.get(day_num, "") if day_num is not None else ""
            elif freq == "weekly":
                day_num = r.get("schedule_day")
                day = _WEEKDAY_NAMES.get(day_num, "") if day_num is not None else ""
            elif freq == "monthly":
                day = r.get("schedule_day", "")
            elif freq == "date":
                day = r.get("target_date", "")

            rows.append([
                i,                          # ID
                r["text"],                  # Message
                freq,                       # Freq
                interval,                   # Interval
                day,                        # Day
                start,                      # Start
                r.get("schedule_time", "10:00"),  # Time
                "yes" if r.get("active", 1) else "no",  # Active
            ])

        return rows
```

**Step 4: Run tests**

Run: `pytest tests/unit/test_sheets_client.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add bot/services/sheets_client.py tests/unit/test_sheets_client.py
git commit -m "feat: add SheetsClient for creating and seeding Google Sheets"
```

---

### Task 10: `/sync` command handler

**Files:**
- Create: `bot/handlers/sync_handler.py`
- Modify: `bot/handlers/__init__.py`
- Modify: `bot/main.py`

**Step 1: Write the handler**

Create `bot/handlers/sync_handler.py`:

```python
"""Handler for /sync command — pulls Google Sheet into DB."""

from telegram import Update
from telegram.ext import CommandHandler, ContextTypes, filters

from bot.repositories.admin_repository import AdminRepository
from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from bot.services.sheets_client import SheetsClient
from bot.services.sheets_sync import SheetsSyncService
from utils.logging import get_logger

logger = get_logger(__name__)


class SyncHandler:
    """Handler for the /sync command."""

    def __init__(
        self,
        admin_repo: AdminRepository,
        group_repo: GroupRepository,
        reminder_repo: ReminderRepository,
        sheets_client: SheetsClient | None,
    ):
        self.admin_repo = admin_repo
        self.group_repo = group_repo
        self.reminder_repo = reminder_repo
        self.sheets_client = sheets_client
        self.sync_service = SheetsSyncService(
            group_repo=group_repo,
            reminder_repo=reminder_repo,
        )

    def get_handlers(self) -> list:
        return [
            CommandHandler("sync", self._handle_sync, filters=filters.ChatType.PRIVATE),
        ]

    async def _handle_sync(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        user = update.effective_user
        group_ids = await self.admin_repo.get_groups_for_admin(user.id)

        if not group_ids:
            await update.message.reply_text("Вы не администратор ни одной группы.")
            return

        group_id = group_ids[0]
        group = await self.group_repo.get_by_id(group_id)

        if not group or not group.get("sheet_url"):
            await update.message.reply_text(
                "Таблица не подключена. Используйте /settings → «Подключить таблицу»."
            )
            return

        if not self.sheets_client:
            await update.message.reply_text(
                "Google Sheets не настроен. Проверьте GOOGLE_SERVICE_ACCOUNT_FILE в .env."
            )
            return

        await update.message.reply_text("Синхронизирую... ⏳")

        try:
            worksheet = self.sheets_client.open_by_url(group["sheet_url"])
            result = await self.sync_service.sync_from_worksheet(group_id, worksheet)
        except Exception as e:
            logger.error("sync_failed", group_id=group_id, error=str(e))
            await update.message.reply_text(
                f"Ошибка синхронизации: {e}\n\nПроверьте доступ к таблице."
            )
            return

        if result.skipped:
            await update.message.reply_text("Изменений нет — таблица не менялась.")
            return

        lines = [f"✅ Синхронизировано: {result.synced} напоминаний."]
        if result.errors:
            lines.append(f"\n⚠️ Ошибки ({len(result.errors)}):")
            for err in result.errors[:5]:
                lines.append(f"  • {err}")
            if len(result.errors) > 5:
                lines.append(f"  ...и ещё {len(result.errors) - 5}")

        await update.message.reply_text("\n".join(lines))
```

**Step 2: Update `bot/handlers/__init__.py`**

Add `SyncHandler` to imports and `__all__`.

**Step 3: Update `bot/main.py`**

In `post_init`:
1. Import `SheetsClient` and `SyncHandler`
2. Create `SheetsClient` instance (only if `settings.google_service_account_file` is set)
3. Create `SyncHandler` and register its handlers

Add after the TestHandler registration block:

```python
# Google Sheets client (optional)
from bot.services.sheets_client import SheetsClient
sheets_client = None
if settings.google_service_account_file and settings.google_service_account_file.exists():
    sheets_client = SheetsClient(settings.google_service_account_file)

sync_handler = SyncHandler(
    admin_repo=admin_repo,
    group_repo=group_repo,
    reminder_repo=reminder_repo,
    sheets_client=sheets_client,
)
for handler in sync_handler.get_handlers():
    app.add_handler(handler)
```

**Step 4: Run all tests**

Run: `pytest tests/ -v`
Expected: PASS

**Step 5: Commit**

```bash
git add bot/handlers/sync_handler.py bot/handlers/__init__.py bot/main.py
git commit -m "feat: add /sync command handler"
```

---

### Task 11: Add "Link Sheet" button to `/settings`

**Files:**
- Modify: `bot/handlers/settings.py`

**Step 1: Add new state and button**

In `settings.py`:

1. Add `WAITING_SHEET_CONFIRM` to `_States` enum
2. Pass `sheets_client` to `SettingsHandler.__init__`
3. Add "Подключить таблицу" / "Открыть таблицу" button to the keyboard in `_entry`
4. Add handler for `settings:sheet` callback
5. When clicked:
   - If no sheet linked: create sheet via `SheetsClient`, seed with current reminders, save URL, share with anyone, reply with link
   - If sheet already linked: reply with existing link

**Step 2: Remove "Change cleaning date" when sheet is linked**

In `_entry`, check `group.get("sheet_url")`:
- If sheet linked: show "Открыть таблицу" button instead of "Изменить дату уборки"
- If no sheet: show both "Изменить дату уборки" and "Подключить таблицу"

**Step 3: Run all tests**

Run: `pytest tests/ -v`
Expected: PASS

**Step 4: Commit**

```bash
git add bot/handlers/settings.py
git commit -m "feat: add sheet linking to /settings menu"
```

---

### Task 12: Nightly sync cron job

**Files:**
- Modify: `bot/main.py`

**Step 1: Add nightly sync job**

In `post_init`, after the reminder job registration, add:

```python
# Nightly sheet sync (3:00 AM)
from bot.services.sheets_sync import SheetsSyncService
sync_service = SheetsSyncService(group_repo=group_repo, reminder_repo=reminder_repo)

async def nightly_sync_callback(context):
    if not sheets_client:
        return
    for group in await group_repo.get_all_active():
        if not group.get("sheet_url"):
            continue
        try:
            ws = sheets_client.open_by_url(group["sheet_url"])
            await sync_service.sync_from_worksheet(group["id"], ws)
        except Exception as e:
            logger.error("nightly_sync_failed", group_id=group["id"], error=str(e))

app.job_queue.run_daily(nightly_sync_callback, time=time(3, 0))
```

Add `from datetime import time` import at top.

**Step 2: Run all tests**

Run: `pytest tests/ -v`
Expected: PASS

**Step 3: Commit**

```bash
git add bot/main.py
git commit -m "feat: add nightly sheet sync cron job"
```

---

### Task 13: Update `ReminderJob` to track `last_fired_at`

**Files:**
- Modify: `bot/jobs/reminder_job.py`

**Step 1: After successful send, update `last_fired_at`**

In `ReminderJob.run()`, after the successful `send_message` call, add:

```python
await self.reminder_repo.update_last_fired_at(
    r["id"], now.isoformat()
)
```

**Step 2: Run all tests**

Run: `pytest tests/ -v`
Expected: PASS

**Step 3: Commit**

```bash
git add bot/jobs/reminder_job.py
git commit -m "feat: track last_fired_at in ReminderJob"
```

---

### Task 14: Update README and .env.example

**Files:**
- Modify: `README.md`
- Modify or create: `.env.example`

**Step 1: Add Google Sheets section to README**

Add under "Commands":

```markdown
### Custom Reminders via Google Sheet

1. `/settings` → "Подключить таблицу" — bot creates a Google Sheet with your current reminders
2. Edit the sheet: add/remove/modify rows
3. `/sync` to apply changes (also auto-syncs nightly at 3:00 AM)

Requires `GOOGLE_SERVICE_ACCOUNT_FILE` in `.env` pointing to a service account JSON key.
```

**Step 2: Update .env.example**

Add:
```
# Google Sheets (optional — for custom reminders)
# GOOGLE_SERVICE_ACCOUNT_FILE=./credentials/service-account.json
```

**Step 3: Commit**

```bash
git add README.md .env.example
git commit -m "docs: add Google Sheets custom reminders to README"
```

---

### Task 15: Integration smoke test

**Files:**
- Create: `tests/integration/test_sync_flow.py`

**Step 1: Write end-to-end sync test (mocked Sheets API)**

```python
"""Integration test: full sync flow from sheet rows to DB."""

import pytest
from unittest.mock import MagicMock

from bot.repositories.group_repository import GroupRepository
from bot.repositories.reminder_repository import ReminderRepository
from bot.services.sheets_sync import SheetsSyncService


HEADER = ["ID", "Message", "Freq", "Interval", "Day", "Start", "Time", "Active"]


@pytest.fixture
async def setup(db):
    group_repo = GroupRepository(db)
    reminder_repo = ReminderRepository(db)
    gid = await group_repo.create(chat_id=777, name="Integration")
    await group_repo.mark_setup_complete(gid)
    await reminder_repo.create_defaults(gid, "2026-03-10")
    sync = SheetsSyncService(group_repo=group_repo, reminder_repo=reminder_repo)
    return gid, group_repo, reminder_repo, sync


@pytest.mark.asyncio
async def test_full_sync_replaces_system_with_sheet(setup):
    gid, group_repo, reminder_repo, sync = await setup

    # System defaults exist
    before = await reminder_repo.get_all_active(gid)
    assert len(before) == 4

    # Sheet has 3 custom reminders
    ws = MagicMock()
    ws.get_all_values.return_value = [
        HEADER,
        ["1", "Уборка", "weeks", "2", "", "2026-03-10", "09:00", "yes"],
        ["2", "Аренда", "monthly", "", "2", "", "10:00", "yes"],
        ["3", "Фильтр", "months", "3", "", "2026-03-01", "09:00", "yes"],
    ]

    result = await sync.sync_from_worksheet(gid, ws)
    assert result.synced == 3
    assert result.errors == []

    # System reminders still exist (no sheet_row_id), custom ones added
    after = await reminder_repo.get_all_active(gid)
    sheet_reminders = [r for r in after if r.get("sheet_row_id")]
    assert len(sheet_reminders) == 3
```

**Step 2: Create `tests/integration/__init__.py`**

Empty file.

**Step 3: Run full test suite**

Run: `pytest tests/ -v`
Expected: PASS

**Step 4: Commit**

```bash
git add tests/integration/
git commit -m "test: add integration smoke test for sheet sync flow"
```

---

## Summary

| Task | What | Files |
|------|------|-------|
| 1 | Add gspread dependency | requirements.txt, pyproject.toml |
| 2 | Migration: sheet_url, sheet_hash on groups | 005_sheets.sql |
| 3 | Migration: sheet_row_id, last_fired_at on reminders | 005_sheets.sql |
| 4 | GroupRepository: sheet_url/hash methods | group_repository.py |
| 5 | ReminderRepository: upsert/soft-delete | reminder_repository.py |
| 6 | Sheet row parser + validator | sheet_parser.py |
| 7 | Settings: google_service_account_file | settings.py |
| 8 | SheetsSyncService: core sync logic | sheets_sync.py |
| 9 | SheetsClient: create + seed sheets | sheets_client.py |
| 10 | /sync command handler | sync_handler.py |
| 11 | /settings: link sheet button | settings.py |
| 12 | Nightly sync cron | main.py |
| 13 | ReminderJob: track last_fired_at | reminder_job.py |
| 14 | README + .env.example | docs |
| 15 | Integration smoke test | test_sync_flow.py |
