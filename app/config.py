"""Application settings loaded from environment / .env."""
from functools import lru_cache

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str = (
        "postgresql+psycopg2://postgres:postgres@localhost:5432/option_chain"
    )

    # Stored as a raw comma-separated string so pydantic-settings doesn't try to
    # JSON-decode it from the environment; use `symbols` for the parsed list.
    nse_symbols: str = "NIFTY,BANKNIFTY"
    fetch_interval_minutes: int = 5
    enable_scheduler: bool = True

    nse_request_timeout: int = 15
    # How many of the nearest expiries to pull per symbol each poll.
    nse_max_expiries: int = 2
    log_level: str = "INFO"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def symbols(self) -> list[str]:
        """Configured symbols as an upper-cased list."""
        return [s.strip().upper() for s in self.nse_symbols.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
