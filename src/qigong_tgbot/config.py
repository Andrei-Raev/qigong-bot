"""Bot configuration loaded from environment variables."""

from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Telegram bot settings.

    Values are read from the process environment (and a local ``.env`` file).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str = ""
    bot_api_server_url: str | None = None
    backend_base_url: str = "http://localhost:8000"
    backend_bot_key: str = "CHANGE_ME_BOT_KEY"
    backend_admin_key: str = "CHANGE_ME_ADMIN_KEY"
    # NoDecode: skip pydantic-settings' JSON pre-parse so the raw env string
    # ("" or "1,2,3") reaches `_parse_admin_ids` instead of failing json.loads.
    admin_ids: Annotated[frozenset[int], NoDecode] = frozenset()
    notify_poll_interval_seconds: int = 30
    log_level: str = "INFO"
    log_json: bool = True

    @field_validator("admin_ids", mode="before")
    @classmethod
    def _parse_admin_ids(cls, value: object) -> object:
        """Parse a comma-separated ``ADMIN_IDS`` string into integer ids."""
        if isinstance(value, str):
            return [int(item) for item in value.replace(" ", "").split(",") if item]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached bot settings."""
    return Settings()
