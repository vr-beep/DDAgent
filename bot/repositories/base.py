"""Base repository class with common database operations."""

from typing import Any, Optional

from database.db import Database


class BaseRepository:
    """Base class for all repositories."""

    def __init__(self, db: Database):
        """Initialize repository with database connection.

        Args:
            db: Database instance
        """
        self.db = db

    async def _insert(
        self, table: str, data: dict[str, Any]
    ) -> int:
        """Insert a row and return the new ID.

        Args:
            table: Table name
            data: Column-value pairs

        Returns:
            ID of inserted row
        """
        columns = ", ".join(data.keys())
        placeholders = ", ".join("?" * len(data))
        sql = f"INSERT INTO {table} ({columns}) VALUES ({placeholders})"

        cursor = await self.db.execute(sql, tuple(data.values()))
        return cursor.lastrowid or 0

    async def _update(
        self, table: str, id_column: str, id_value: Any, data: dict[str, Any]
    ) -> int:
        """Update a row and return affected count.

        Args:
            table: Table name
            id_column: Primary key column name
            id_value: Primary key value
            data: Column-value pairs to update

        Returns:
            Number of affected rows
        """
        set_clause = ", ".join(f"{k} = ?" for k in data.keys())
        sql = f"UPDATE {table} SET {set_clause} WHERE {id_column} = ?"

        cursor = await self.db.execute(sql, (*data.values(), id_value))
        return cursor.rowcount

    async def _delete(
        self, table: str, id_column: str, id_value: Any
    ) -> int:
        """Delete a row and return affected count.

        Args:
            table: Table name
            id_column: Primary key column name
            id_value: Primary key value

        Returns:
            Number of affected rows
        """
        sql = f"DELETE FROM {table} WHERE {id_column} = ?"
        cursor = await self.db.execute(sql, (id_value,))
        return cursor.rowcount

    async def _get_by_id(
        self, table: str, id_column: str, id_value: Any
    ) -> Optional[dict[str, Any]]:
        """Get a single row by ID.

        Args:
            table: Table name
            id_column: Primary key column name
            id_value: Primary key value

        Returns:
            Row as dict or None
        """
        sql = f"SELECT * FROM {table} WHERE {id_column} = ?"
        row = await self.db.fetchone(sql, (id_value,))
        return dict(row) if row else None
