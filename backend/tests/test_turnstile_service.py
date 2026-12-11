"""Turnstile is optional locally and fails closed when enabled."""

from __future__ import annotations

import asyncio

import pytest

from app.core.errors import AppError
from app.services.turnstile_service import TurnstileService
from app.settings import Settings


def settings(**overrides) -> Settings:
    values = {
        "app_env": "test",
        "turnstile_enabled": True,
        "turnstile_site_key": "site-key",
        "turnstile_secret_key": "secret-key",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def verify(service: TurnstileService, token: str | None) -> None:
    asyncio.run(service.verify(token, client_ip="203.0.113.10"))


def test_disabled_check_is_a_noop():
    verify(TurnstileService(settings(turnstile_enabled=False)), None)


def test_missing_token_is_a_stable_client_error():
    with pytest.raises(AppError) as caught:
        verify(TurnstileService(settings()), None)
    assert caught.value.code == "TURNSTILE_REQUIRED"
    assert caught.value.status_code == 400


def test_successful_verification_passes(monkeypatch):
    service = TurnstileService(settings())
    called: list[bytes] = []

    def fake_post(payload: bytes) -> dict:
        called.append(payload)
        return {"success": True}

    monkeypatch.setattr(service, "_post", fake_post)
    verify(service, "single-use-token")
    assert called and b"single-use-token" in called[0]


def test_rejected_token_is_a_stable_client_error(monkeypatch):
    service = TurnstileService(settings())
    monkeypatch.setattr(
        service, "_post", lambda payload: {"success": False, "error-codes": ["invalid"]}
    )
    with pytest.raises(AppError) as caught:
        verify(service, "bad-token")
    assert caught.value.code == "TURNSTILE_FAILED"
    assert caught.value.status_code == 400


def test_network_failure_is_retryable(monkeypatch):
    service = TurnstileService(settings())

    def explode(payload: bytes) -> dict:
        raise OSError("network down")

    monkeypatch.setattr(service, "_post", explode)
    with pytest.raises(AppError) as caught:
        verify(service, "token")
    assert caught.value.code == "SERVICE_UNAVAILABLE"
    assert caught.value.retryable is True


def test_enabled_without_secret_fails_closed():
    service = TurnstileService(settings(turnstile_secret_key=""))
    with pytest.raises(AppError) as caught:
        verify(service, "token")
    assert caught.value.code == "SERVICE_UNAVAILABLE"
