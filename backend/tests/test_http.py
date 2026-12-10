"""HTTP contract, consent versioning, and session lifecycle."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import (
    API_PORT,
    BACKEND_DIR,
    legal_versions,
    make_session,
)

pytestmark = pytest.mark.usefixtures("api")


def test_health_and_legal_bundle(client):
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == "ok"
    assert ready.json()["redis"] == "ok"
    assert ready.headers["cache-control"] == "no-store"

    legal = client.get("/v1/legal")
    assert legal.status_code == 200
    assert legal.headers["cache-control"] == "no-store"
    bundle = legal.json()
    assert set(bundle["required"]) == {"terms", "privacy", "guidelines"}
    slugs = {doc["slug"] for doc in bundle["documents"]}
    assert {"terms", "privacy", "guidelines", "safety"}.issubset(slugs)
    terms = next(doc for doc in bundle["documents"] if doc["slug"] == "terms")
    assert terms["version"]
    assert terms["sections"]
    assert terms["highlights"][0]["title"]

    missing = client.get("/v1/legal/nope")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


def test_session_requires_current_consent_versions(client):
    _, versions, bundle = legal_versions()
    required = bundle["required"]

    empty = client.post(
        "/v1/sessions",
        json={
            "display_name": "ConsentTester",
            "age_confirmed": True,
            "guidelines_accepted": True,
            "accepted": [],
        },
    )
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "VALIDATION_ERROR"

    stale = client.post(
        "/v1/sessions",
        json={
            "display_name": "ConsentTester",
            "age_confirmed": True,
            "guidelines_accepted": True,
            "accepted": [{"slug": slug, "version": "0.0.1"} for slug in required],
        },
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "CONSENT_REQUIRED"
    assert set(stale.json()["error"]["details"]["missing"]) == set(required)

    underage = client.post(
        "/v1/sessions",
        json={
            "display_name": "ConsentTester",
            "age_confirmed": False,
            "guidelines_accepted": True,
            "accepted": [
                {"slug": slug, "version": versions[slug]} for slug in required
            ],
        },
    )
    assert underage.status_code == 422
    assert "18" in underage.text

    bad_name = client.post(
        "/v1/sessions",
        json={
            "display_name": "a",
            "age_confirmed": True,
            "guidelines_accepted": True,
            "accepted": [
                {"slug": slug, "version": versions[slug]} for slug in required
            ],
        },
    )
    assert bad_name.status_code == 422
    assert bad_name.json()["error"]["code"] == "VALIDATION_ERROR"


def test_session_lifecycle_and_cookie_contract(api):
    http, created = make_session("LifecycleTester")
    try:
        assert created["session"]["display_name"] == "LifecycleTester"
        assert created["session"]["consent_current"] is True
        assert created["active_match"] is None
        cookie = http.cookies.get("chatter_session")
        assert cookie and len(cookie) > 30

        me = http.get("/v1/sessions/me")
        assert me.status_code == 200
        assert me.json()["session"]["display_name"] == "LifecycleTester"

        renamed = http.patch("/v1/sessions/me", json={"display_name": "RenamedTester"})
        assert renamed.status_code == 200
        assert renamed.json()["session"]["display_name"] == "RenamedTester"

        logout = http.delete("/v1/sessions/me")
        assert logout.status_code == 204

        after = http.get("/v1/sessions/me")
        assert after.status_code == 401
        assert after.json()["error"]["code"] == "UNAUTHORIZED"
    finally:
        http.close()

    import httpx

    resp = httpx.get(f"http://127.0.0.1:{API_PORT}/v1/sessions/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["retryable"] is False


def test_publishing_a_new_version_forces_reacceptance(api, api_env, tmp_path: Path):
    required, versions_before, _ = legal_versions()
    http, _ = make_session("VersionTester")
    try:
        new_version = "1.0.1"
        new_terms = {
            "slug": "terms",
            "title": "Terms of Use",
            "summary": "Updated terms used by the integration test.",
            "version": new_version,
            "requires_consent": True,
            "effective_at": "2026-12-10T00:00:00+00:00",
            "highlights": [
                {
                    "icon": "calendar",
                    "title": "Adults only",
                    "body": "You must be 18 or older.",
                }
            ],
            "sections": [
                {
                    "heading": "1. Test update",
                    "paragraphs": ["This version exists to prove DB-driven consent."],
                    "bullets": [],
                }
            ],
        }
        payload_path = tmp_path / "terms.json"
        payload_path.write_text(json.dumps(new_terms), encoding="utf-8")

        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.publish_legal",
                "--file",
                str(payload_path),
            ],
            cwd=BACKEND_DIR,
            env=api_env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr

        _, versions_after, _ = legal_versions()
        assert versions_after["terms"] == new_version
        assert versions_after["privacy"] == versions_before["privacy"]

        me = http.get("/v1/sessions/me")
        assert me.status_code == 200
        body = me.json()
        assert body["session"]["consent_current"] is False
        assert body["session"]["missing_consents"] == ["terms"]

        stale_session = http.post(
            "/v1/sessions",
            headers={"X-Forwarded-For": "10.9.9.9"},
            json={
                "display_name": "StaleTester",
                "age_confirmed": True,
                "guidelines_accepted": True,
                "accepted": [
                    {"slug": slug, "version": versions_before[slug]}
                    for slug in required
                ],
            },
        )
        assert stale_session.status_code == 409
        assert stale_session.json()["error"]["details"]["missing"] == ["terms"]

        accepted = [
            {"slug": slug, "version": versions_after[slug]} for slug in required
        ]
        reaccepted = http.post("/v1/sessions/consent", json={"accepted": accepted})
        assert reaccepted.status_code == 200
        assert reaccepted.json()["session"]["consent_current"] is True
        assert reaccepted.json()["session"]["missing_consents"] == []

        me_after = http.get("/v1/sessions/me")
        assert me_after.json()["session"]["consent_current"] is True
    finally:
        http.close()
