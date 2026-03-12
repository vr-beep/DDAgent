"""Application configuration with validation.

Only infrastructure-level settings live here. Per-group settings
(cleaning date, cost, timezone, admin_username) are stored in the
database ``groups`` table and managed via Telegram setup wizard.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated application settings from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Telegram
    telegram_bot_token: str = Field(..., description="Telegram bot token from @BotFather")

    # Database
    database_path: Path = Field(default=Path("./data/dobrydom.db"), description="SQLite database path")

    # Logging
    log_level: str = Field(default="INFO", description="Logging level")
    json_log_output: bool = Field(default=False, description="Output JSON logs (for production)")

    # Conversation
    conversation_timeout_minutes: int = Field(default=30, ge=1, description="Conversation timeout in minutes")

    # Google Sheets (optional — only needed for custom reminders)
    google_service_account_file: Optional[Path] = Field(
        default=None, description="Path to Google service account JSON key file"
    )

    @field_validator("database_path", mode="before")
    @classmethod
    def parse_path(cls, v: str | Path) -> Path:
        """Parse path from string if needed."""
        if isinstance(v, Path):
            return v
        return Path(v)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Validate log level is valid."""
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        v_upper = v.upper()
        if v_upper not in valid_levels:
            raise ValueError(f"log_level must be one of {valid_levels}")
        return v_upper


# Singleton instance - will be loaded on import
settings: Optional[Settings] = None


def load_settings() -> Settings:
    """Load and validate settings from environment."""
    global settings
    settings = Settings()
    return settings


def get_settings() -> Settings:
    """Get settings, loading if needed."""
    global settings
    if settings is None:
        return load_settings()
    return settings
