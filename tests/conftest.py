"""Shared test fixtures for Dobry Dom bot tests."""

import asyncio

# Add project root to path
import sys
from datetime import date
from pathlib import Path
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio

sys.path.insert(0, str(Path(__file__).parent.parent))

from database.db import Database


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


@pytest.fixture
def mock_telegram_bot() -> MagicMock:
    """Create mock Telegram bot."""
    bot = MagicMock()
    bot.send_message = AsyncMock()
    return bot


@pytest.fixture
def reference_date() -> date:
    """Reference date for cleaning schedule."""
    return date(2025, 1, 14)  # A Tuesday
