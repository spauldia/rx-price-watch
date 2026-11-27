"""Pipeline settings."""

from functools import cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings read from RX_* environment variables."""

    model_config = SettingsConfigDict(env_prefix="RX_")

    lake_root: str = "lake"
    site_root: str = "site"
    distribution_id: str | None = None
    aws_region: str = "us-east-1"
    movers_window_weeks: int = Field(default=4, ge=1)
    movers_limit: int = Field(default=20, ge=1)
    movers_min_price: float = Field(default=0.05, ge=0)
    max_row_change: float = Field(default=0.2, gt=0)
    max_unmatched_ndc_share: float = Field(default=0.05, ge=0, le=1)


@cache
def get_settings() -> Settings:
    """Return the settings, read once per process."""
    return Settings()
