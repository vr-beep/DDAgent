"""Application configuration with validation."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Optional, Union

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
    group_chat_id: int = Field(..., description="Telegram group chat ID")

    # OpenAI
    openai_api_key: str = Field(..., description="OpenAI API key")
    openai_model: str = Field(default="gpt-4o-mini", description="OpenAI model for vision and text")

    # Cleaning Configuration
    cleaning_reference_date: date = Field(..., description="Reference date for cleaning schedule (YYYY-MM-DD)")
    cleaning_cost_usd: int = Field(default=50, ge=1, description="Cost per cleaning in USD")

    # Timezone
    timezone: str = Field(default="America/Los_Angeles", description="Timezone for scheduling")

    # Admin
    initial_admin_id: int = Field(..., description="Initial admin telegram_id")

    # Database
    database_path: Path = Field(default=Path("./data/dobrydom.db"), description="SQLite database path")

    # Logging
    log_level: str = Field(default="INFO", description="Logging level")

    # Conversation
    conversation_timeout_minutes: int = Field(default=30, ge=1, description="Conversation timeout in minutes")

    # Admin
    admin_username: str = Field(default="admin", description="Admin username for payment reminder mentions")

    @field_validator("cleaning_reference_date", mode="before")
    @classmethod
    def parse_date(cls, v: str | date) -> date:
        """Parse date from string if needed."""
        if isinstance(v, date):
            return v
        return date.fromisoformat(v)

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

    @property
    def cleaning_cost_cents(self) -> int:
        """Get cleaning cost in cents."""
        return self.cleaning_cost_usd * 100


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
