"""Database connection and management with SQLite and WAL mode."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator, Optional

import aiosqlite

from utils.logging import get_logger

logger = get_logger(__name__)

# Global database instance
_db: Optional["Database"] = None


class Database:
    """Async SQLite database wrapper with WAL mode and connection pooling."""

    def __init__(self, db_path: Path):
        """Initialize database wrapper.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self._connection: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        """Establish database connection with WAL mode enabled."""
        if self._connection is not None:
            return

        # Ensure directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        logger.info("connecting_to_database", path=str(self.db_path))

        self._connection = await aiosqlite.connect(
            self.db_path,
            isolation_level=None,  # Autocommit mode, we'll manage transactions manually
        )

        # Enable WAL mode and other pragmas
        await self._connection.execute("PRAGMA journal_mode=WAL")
        await self._connection.execute("PRAGMA foreign_keys=ON")
        await self._connection.execute("PRAGMA busy_timeout=5000")

        # Row factory for dict-like access
        self._connection.row_factory = aiosqlite.Row

        logger.info("database_connected", wal_mode=True)

    async def close(self) -> None:
        """Close database connection."""
        if self._connection is not None:
            await self._connection.close()
            self._connection = None
            logger.info("database_disconnected")

    @property
    def connection(self) -> aiosqlite.Connection:
        """Get the database connection, raising if not connected."""
        if self._connection is None:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self._connection

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """Context manager for database transactions.

        Usage:
            async with db.transaction() as conn:
                await conn.execute("INSERT ...")
                await conn.execute("UPDATE ...")
        """
        async with self._lock:
            conn = self.connection
            await conn.execute("BEGIN")
            try:
                yield conn
                await conn.execute("COMMIT")
            except Exception:
                await conn.execute("ROLLBACK")
                raise

    async def execute(
        self, sql: str, parameters: tuple = ()
    ) -> aiosqlite.Cursor:
        """Execute a SQL statement.

        Args:
            sql: SQL statement
            parameters: Query parameters

        Returns:
            Cursor with results
        """
        return await self.connection.execute(sql, parameters)

    async def executemany(
        self, sql: str, parameters: list[tuple]
    ) -> aiosqlite.Cursor:
        """Execute a SQL statement with multiple parameter sets.

        Args:
            sql: SQL statement
            parameters: List of parameter tuples

        Returns:
            Cursor with results
        """
        return await self.connection.executemany(sql, parameters)

    async def executescript(self, script: str) -> None:
        """Execute a SQL script.

        Args:
            script: Multi-statement SQL script
        """
        await self.connection.executescript(script)

    async def fetchone(
        self, sql: str, parameters: tuple = ()
    ) -> Optional[aiosqlite.Row]:
        """Execute query and fetch one row.

        Args:
            sql: SQL query
            parameters: Query parameters

        Returns:
            Single row or None
        """
        cursor = await self.execute(sql, parameters)
        return await cursor.fetchone()

    async def fetchall(
        self, sql: str, parameters: tuple = ()
    ) -> list[aiosqlite.Row]:
        """Execute query and fetch all rows.

        Args:
            sql: SQL query
            parameters: Query parameters

        Returns:
            List of rows
        """
        cursor = await self.execute(sql, parameters)
        return await cursor.fetchall()


async def get_db() -> Database:
    """Get the global database instance."""
    global _db
    if _db is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _db


async def init_db(db_path: Path) -> Database:
    """Initialize the global database instance.

    Args:
        db_path: Path to SQLite database file

    Returns:
        Initialized database instance
    """
    global _db
    _db = Database(db_path)
    await _db.connect()
    return _db


async def close_db() -> None:
    """Close the global database connection."""
    global _db
    if _db is not None:
        await _db.close()
        _db = None
