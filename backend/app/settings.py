"""Environment-backed settings. One source of truth for every tunable value."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Loaded from environment variables first, then an optional .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "Chatter"
    app_base_url: str = "http://localhost:8002"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://chatter:chatter@localhost:5434/chatter2"
    redis_url: str = "redis://localhost:6380/0"
    db_pool_size: int = 10
    db_max_overflow: int = 20

    cors_origins: str = "http://localhost:5173,http://localhost:8002"
    ws_allowed_origins: str = "http://localhost:5173,http://localhost:8002"
    trust_proxy_headers: bool = False

    session_cookie_name: str = "chatter_session"
    session_cookie_secure: bool = False
    session_ttl_days: int = 30
    session_touch_interval_seconds: int = 300

    max_message_chars: int = 800
    message_rate_limit: int = 20
    message_rate_window_seconds: int = 10
    queue_join_rate_limit: int = 10
    queue_join_rate_window_seconds: int = 60
    match_disconnect_grace_seconds: int = 25
    queue_disconnect_grace_seconds: int = 15
    max_ws_frame_bytes: int = 16_384

    # Mutual match preferences. Fallback only relaxes the side that opted in.
    preference_fallback_seconds: int = 45
    safe_lane_priority_seconds: int = 60
    safe_lane_report_window_days: int = 30
    safe_lane_block_window_days: int = 90
    safe_lane_block_threshold: int = 3

    # Post-chat notes. Thresholds are server-owned so a client cannot unlock a
    # rating for a one-line chat by hiding the card or editing local state.
    vibe_rating_min_seconds: int = 180
    vibe_rating_min_messages: int = 5
    vibe_rating_min_session_age_seconds: int = 3600
    vibe_rating_min_completed_matches: int = 3
    vibe_rating_daily_limit: int = 20
    vibe_stamp_half_life_days: int = 90
    vibe_stamp_window_days: int = 180
    spark_ttl_days: int = 7

    # Saved connections. Three is the free-tier promise; no connection can be
    # created without two private keeps, and ringing requires both people online.
    connection_limit: int = 3
    connection_ring_rate_limit: int = 10
    connection_ring_rate_window_seconds: int = 60

    legal_required_slugs: str = "terms,privacy,guidelines"
    legal_seed_version: str = "1.0.0"

    frontend_dist_dir: str = "../frontend/dist"

    @field_validator("app_env")
    @classmethod
    def _known_env(cls, value: str) -> str:
        allowed = {"development", "test", "production"}
        normalized = value.strip().lower()
        if normalized not in allowed:
            raise ValueError(f"APP_ENV must be one of {sorted(allowed)}")
        return normalized

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]

    @property
    def ws_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.ws_allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def required_legal_slugs(self) -> tuple[str, ...]:
        return tuple(
            slug.strip()
            for slug in self.legal_required_slugs.split(",")
            if slug.strip()
        )

    @property
    def frontend_dist_path(self) -> Path:
        return Path(self.frontend_dist_dir).expanduser().resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()


def clear_settings_cache() -> None:
    """Test helper; production never needs to reload settings."""
    get_settings.cache_clear()
