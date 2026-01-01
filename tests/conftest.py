"""Shared test fixtures for Dobry Dom bot tests."""

import asyncio
from datetime import date
from pathlib import Path
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
import aiosqlite

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from database.db import Database
from database.migrate import run_migrations


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def db() -> AsyncGenerator[Database, None]:
    """Create in-memory SQLite database for testing."""
    database = Database(Path(":memory:"))
    await database.connect()

    # Run migrations
    migrations_dir = Path(__file__).parent.parent / "database" / "migrations"
    if migrations_dir.exists():
        for migration_file in sorted(migrations_dir.glob("*.sql")):
            sql = migration_file.read_text()
            await database.executescript(sql)

    yield database

    await database.close()


@pytest_asyncio.fixture
async def sample_rooms(db: Database) -> list[dict]:
    """Create sample rooms for testing."""
    rooms = [
        {"name": "Room A", "rent_amount": 220000},  # $2200
        {"name": "Room B", "rent_amount": 180000},  # $1800
        {"name": "Room C", "rent_amount": 200000},  # $2000
    ]

    created = []
    for room in rooms:
        cursor = await db.execute(
            "INSERT INTO rooms (name, rent_amount) VALUES (?, ?)",
            (room["name"], room["rent_amount"]),
        )
        created.append({**room, "id": cursor.lastrowid})

    return created


@pytest_asyncio.fixture
async def sample_residents(db: Database, sample_rooms: list[dict]) -> list[dict]:
    """Create sample residents for testing."""
    residents = [
        {
            "telegram_id": 100001,
            "telegram_username": "ivan",
            "first_name": "Ivan",
            "gender": "male",
            "member_type": "tenant",
            "room_id": sample_rooms[0]["id"],
        },
        {
            "telegram_id": 100002,
            "telegram_username": "petro",
            "first_name": "Petro",
            "gender": "male",
            "member_type": "tenant",
            "room_id": sample_rooms[1]["id"],
        },
        {
            "telegram_id": 100003,
            "telegram_username": "oksana",
            "first_name": "Oksana",
            "gender": "female",
            "member_type": "tenant",
            "room_id": sample_rooms[2]["id"],
        },
    ]

    created = []
    for resident in residents:
        cursor = await db.execute(
            """
            INSERT INTO residents
            (telegram_id, telegram_username, first_name, gender, member_type, room_id, bot_started)
            VALUES (?, ?, ?, ?, ?, ?, 1)
            """,
            (
                resident["telegram_id"],
                resident["telegram_username"],
                resident["first_name"],
                resident["gender"],
                resident["member_type"],
                resident["room_id"],
            ),
        )
        created.append({**resident, "id": cursor.lastrowid})

    return created


@pytest_asyncio.fixture
async def sample_admin(db: Database) -> dict:
    """Create sample admin for testing."""
    admin = {"telegram_id": 999999}
    await db.execute(
        "INSERT INTO admins (telegram_id) VALUES (?)",
        (admin["telegram_id"],),
    )
    return admin


@pytest.fixture
def mock_openai() -> MagicMock:
    """Create mock OpenAI client."""
    mock = MagicMock()
    mock.chat = MagicMock()
    mock.chat.completions = MagicMock()
    mock.chat.completions.create = AsyncMock()
    return mock


@pytest.fixture
def mock_telegram_bot() -> MagicMock:
    """Create mock Telegram bot."""
    bot = MagicMock()
    bot.send_message = AsyncMock()
    bot.send_photo = AsyncMock()
    return bot


@pytest.fixture
def reference_date() -> date:
    """Reference date for cleaning schedule."""
    return date(2025, 1, 14)  # A Tuesday
