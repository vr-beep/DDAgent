"""Database migration runner."""

from pathlib import Path

from utils.logging import get_logger

from .db import Database

logger = get_logger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


async def get_applied_migrations(db: Database) -> set[int]:
    """Get set of already applied migration versions.

    Args:
        db: Database instance

    Returns:
        Set of applied migration version numbers
    """
    # Check if migrations table exists
    result = await db.fetchone(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
    )

    if result is None:
        return set()

    rows = await db.fetchall("SELECT version FROM schema_migrations")
    return {row["version"] for row in rows}


async def apply_migration(db: Database, version: int, name: str, sql: str) -> None:
    """Apply a single migration.

    Args:
        db: Database instance
        version: Migration version number
        name: Migration name
        sql: Migration SQL to execute
    """
    logger.info("applying_migration", version=version, name=name)

    async with db.transaction() as conn:
        # Execute migration SQL
        await conn.executescript(sql)

        # Record migration
        await conn.execute(
            "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
            (version, name),
        )

    logger.info("migration_applied", version=version, name=name)


async def run_migrations(db: Database) -> int:
    """Run all pending migrations.

    Args:
        db: Database instance

    Returns:
        Number of migrations applied
    """
    # Ensure migrations directory exists
    if not MIGRATIONS_DIR.exists():
        logger.warning("migrations_dir_not_found", path=str(MIGRATIONS_DIR))
        return 0

    # Get list of migration files
    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))

    if not migration_files:
        logger.info("no_migrations_found")
        return 0

    # Parse migration files (format: 001_name.sql)
    migrations = []
    for f in migration_files:
        parts = f.stem.split("_", 1)
        if len(parts) != 2:
            logger.warning("invalid_migration_filename", file=f.name)
            continue

        try:
            version = int(parts[0])
            name = parts[1]
            migrations.append((version, name, f))
        except ValueError:
            logger.warning("invalid_migration_version", file=f.name)
            continue

    # Get already applied migrations
    applied = await get_applied_migrations(db)
    logger.info("migrations_status", total=len(migrations), applied=len(applied))

    # Apply pending migrations
    applied_count = 0
    for version, name, path in sorted(migrations):
        if version in applied:
            continue

        sql = path.read_text()
        await apply_migration(db, version, name, sql)
        applied_count += 1

    if applied_count > 0:
        logger.info("migrations_complete", applied_count=applied_count)
    else:
        logger.info("no_pending_migrations")

    return applied_count
