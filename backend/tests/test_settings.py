"""Production configuration fails closed before the API accepts traffic."""

from __future__ import annotations

import pytest

from app.settings import Settings


def production_settings(**overrides) -> Settings:
    values = {
        "app_env": "production",
        "app_base_url": "https://chat.example.com",
        "cors_origins": "https://chat.example.com",
        "ws_allowed_origins": "https://chat.example.com",
        "session_cookie_secure": True,
        "turnstile_enabled": True,
        "turnstile_site_key": "site",
        "turnstile_secret_key": "secret",
        "moderation_admin_token": "moderator-token",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_safe_production_configuration_passes():
    production_settings().validate_production()


def test_insecure_cookie_is_rejected():
    settings = production_settings(session_cookie_secure=False)
    with pytest.raises(RuntimeError, match="SESSION_COOKIE_SECURE"):
        settings.validate_production()


def test_http_base_url_is_rejected():
    settings = production_settings(app_base_url="http://chat.example.com")
    with pytest.raises(RuntimeError, match="APP_BASE_URL"):
        settings.validate_production()


def test_localhost_origin_is_rejected():
    settings = production_settings(
        cors_origins="https://chat.example.com,http://localhost:5173"
    )
    with pytest.raises(RuntimeError, match="localhost"):
        settings.validate_production()


def test_non_https_origin_is_rejected():
    settings = production_settings(cors_origins="http://chat.example.com")
    with pytest.raises(RuntimeError, match="https://"):
        settings.validate_production()


def test_turnstile_requires_both_keys_when_enabled():
    settings = production_settings(
        turnstile_enabled=True,
        turnstile_site_key="site",
        turnstile_secret_key="",
    )
    with pytest.raises(RuntimeError, match="TURNSTILE_SECRET_KEY"):
        settings.validate_production()


def test_turnstile_must_be_enabled_in_production():
    settings = production_settings(turnstile_enabled=False)
    with pytest.raises(RuntimeError, match="TURNSTILE_ENABLED"):
        settings.validate_production()


def test_moderation_dashboard_token_is_required_in_production():
    settings = production_settings(moderation_admin_token="")
    with pytest.raises(RuntimeError, match="MODERATION_ADMIN_TOKEN"):
        settings.validate_production()


def test_development_is_not_forced_into_production_settings():
    Settings(
        _env_file=None,
        app_env="development",
        app_base_url="http://localhost:8002",
        session_cookie_secure=False,
    ).validate_production()
