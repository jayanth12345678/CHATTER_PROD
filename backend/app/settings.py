"""Environment-backed settings. One source of truth for every tunable value."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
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
    report_rate_limit: int = 5
    report_rate_window_seconds: int = 3600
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

    # Launch kill switches. Safety actions (end/report/block) are never gated;
    # only the surface named by the switch stops accepting new work.
    feature_chat_enabled: bool = True
    feature_matching_enabled: bool = True
    feature_connections_enabled: bool = True
    feature_games_enabled: bool = True

    # Turnstile is opt-in locally and mandatory in production. The site key is
    # public; the secret is only read from the environment.
    turnstile_enabled: bool = False
    turnstile_site_key: str = ""
    turnstile_secret_key: str = ""

    # Internal moderation dashboard. Basic-auth password only; an empty token
    # disables the route entirely instead of exposing an unauthenticated queue.
    moderation_admin_token: str = ""

    # Prometheus text metrics. When a token is set the endpoint requires
    # `Authorization: Bearer <token>`; otherwise it is local-only by deployment.
    metrics_enabled: bool = True
    metrics_token: str = ""

    # Optional Sentry. The SDK is imported lazily so local/test runs need no DSN.
    sentry_dsn: str = ""
    sentry_traces_sample_rate: float = Field(default=0.0, ge=0.0, le=1.0)

    # In-chat games. Every move is server-authoritative; the timers prevent an
    # abandoned board from blocking the chat forever.
    game_turn_seconds: int = 120
    game_invite_rate_limit: int = 6
    game_invite_rate_window_seconds: int = 60
    game_move_rate_limit: int = 60
    game_move_rate_window_seconds: int = 60

    # Truth or Dare. Six alternating rounds keeps both people active without
    # turning the chat into a second screen. The guest's accept opens a short
    # format vote; an expired round auto-passes so a game can never freeze the
    # chat. The sweep interval is configurable so tests can prove it.
    truth_or_dare_rounds: int = Field(default=6, ge=1, le=12)
    truth_or_dare_mode_vote_seconds: int = Field(default=5, ge=3, le=30)
    truth_or_dare_choose_seconds: int = Field(default=180, ge=30, le=900)
    truth_or_dare_answer_seconds: int = Field(default=300, ge=60, le=1800)
    truth_or_dare_custom_max_chars: int = Field(default=180, ge=40, le=300)
    truth_or_dare_answer_max_chars: int = Field(default=500, ge=80, le=800)
    truth_or_dare_nudge_cooldown_seconds: int = Field(default=30, ge=5, le=300)

    # Red Flag / Green Flag. Both people read the same curated statement for ten
    # seconds and lock a private choice. Six statements keeps the reveal quick;
    # the server advances as soon as both are in and records a missed statement
    # when the clock expires, so an idle partner can never freeze the game.
    red_green_flag_rounds: int = Field(default=6, ge=5, le=7)
    red_green_flag_round_seconds: int = Field(default=10, ge=5, le=30)

    # One Truth, Two Lies. Five rounds by default; each person writes one truth
    # and two lies, then guesses the partner's truth. Writing takes longer than
    # guessing, and the reveal is short because it is a scoreboard, not a prompt.
    two_lies_rounds: int = Field(default=5, ge=3, le=7)
    two_lies_write_seconds: int = Field(default=90, ge=30, le=180)
    two_lies_guess_seconds: int = Field(default=30, ge=10, le=60)
    two_lies_reveal_seconds: int = Field(default=7, ge=3, le=15)

    # Never Have I Ever. Eight curated prompts by default; both people answer
    # privately and the reveal is the shared moment. The answering clock is
    # shorter than a writing round and the reveal lingers long enough to react,
    # with either person able to advance it early.
    never_have_i_ever_rounds: int = Field(default=8, ge=3, le=10)
    never_have_i_ever_answer_seconds: int = Field(default=20, ge=10, le=60)
    never_have_i_ever_reveal_seconds: int = Field(default=12, ge=5, le=30)

    # Guess the Drawing. Four rounds keeps the drawing session short; the
    # secret word only goes to the artist, and live stroke chunks are relayed
    # without a database write. The separate high limit is for pointer chunks,
    # not for guesses or round actions.
    doodle_rounds: int = Field(default=4, ge=2, le=6)
    doodle_drawing_seconds: int = Field(default=60, ge=30, le=120)
    doodle_reveal_seconds: int = Field(default=6, ge=3, le=15)
    doodle_stroke_rate_limit: int = Field(default=1800, ge=120, le=6000)
    doodle_stroke_rate_window_seconds: int = Field(default=60, ge=10, le=300)

    # UNO. The guest's accept opens a short classic/stacking vote; a turn is
    # long enough to read a hand, and repeated timeouts close an abandoned
    # table instead of letting the sweep churn on it forever.
    uno_mode_vote_seconds: int = Field(default=10, ge=5, le=30)
    uno_turn_seconds: int = Field(default=60, ge=20, le=180)
    uno_timeouts_before_abandon: int = Field(default=4, ge=2, le=12)

    maintenance_interval_seconds: int = Field(default=60, ge=1, le=300)

    # Retention. The API runs the job once per UTC day at the configured hour;
    # the CLI remains available for manual runs and dry runs.
    retention_enabled: bool = True
    retention_sweep_hour_utc: int = Field(default=3, ge=0, le=23)
    match_retention_days: int = 30
    report_retention_days: int = 180
    session_retention_days: int = 30

    legal_required_slugs: str = "terms,privacy,guidelines"
    legal_seed_version: str = "1.1.0"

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
    def is_test(self) -> bool:
        return self.app_env == "test"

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

    @property
    def turnstile_required(self) -> bool:
        return self.turnstile_enabled

    def validate_production(self) -> None:
        """Fail closed on configurations that would quietly weaken the beta.

        These are deployment mistakes, not product choices: an insecure cookie or
        a localhost-only origin list in production would break the session or the
        CSRF guard in a way that is hard to notice from logs. A disabled bot
        check or missing moderation password would silently remove two launch
        safety surfaces, so both are hard failures too.
        """
        if not self.is_production:
            return
        problems: list[str] = []
        if not self.session_cookie_secure:
            problems.append("SESSION_COOKIE_SECURE must be true in production")
        if not self.app_base_url.startswith("https://"):
            problems.append("APP_BASE_URL must be an https:// URL in production")
        origins = self.cors_origin_list + self.ws_origin_list
        local_origins = [
            origin
            for origin in origins
            if "localhost" in origin or "127.0.0.1" in origin
        ]
        if local_origins:
            problems.append("CORS/WS origins must not contain localhost in production")
        non_https_origins = [
            origin for origin in origins if not origin.startswith("https://")
        ]
        if non_https_origins:
            problems.append("CORS/WS origins must use https:// in production")
        if not self.turnstile_enabled:
            problems.append("TURNSTILE_ENABLED must be true in production")
        if not self.turnstile_secret_key:
            problems.append("TURNSTILE_SECRET_KEY is required in production")
        if not self.turnstile_site_key:
            problems.append("TURNSTILE_SITE_KEY is required in production")
        if not self.moderation_admin_token:
            problems.append("MODERATION_ADMIN_TOKEN is required in production")
        if problems:
            raise RuntimeError("; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()


def clear_settings_cache() -> None:
    """Test helper; production never needs to reload settings."""
    get_settings.cache_clear()
