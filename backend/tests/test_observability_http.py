"""Public config/status and token-protected Prometheus metrics."""

from __future__ import annotations

import re

import httpx
import pytest

from conftest import BASE_URL, TEST_METRICS_TOKEN

pytestmark = pytest.mark.usefixtures("api")


def test_public_config_exposes_only_flags_and_site_key():
    response = httpx.get(f"{BASE_URL}/v1/config", timeout=10)
    assert response.status_code == 200
    body = response.json()
    assert body["features"] == {
        "chat": True,
        "matching": True,
        "connections": True,
        "games": True,
    }
    assert body["turnstile_required"] is False
    assert body["turnstile_site_key"] is None
    assert body["legal_version"] == "1.1.0"
    assert body["server_time"]
    assert "secret" not in response.text.lower()


def test_status_reports_dependencies_without_operational_detail():
    response = httpx.get(f"{BASE_URL}/status", timeout=10)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "chatter-api"
    assert body["version"] == "1.1.0"
    assert body["uptime_seconds"] >= 0
    assert set(body["features"]) == {"chat", "matching", "connections", "games"}


def test_metrics_is_private_and_prometheus_shaped():
    assert httpx.get(f"{BASE_URL}/metrics", timeout=10).status_code == 404
    wrong = httpx.get(
        f"{BASE_URL}/metrics",
        headers={"Authorization": "Bearer wrong"},
        timeout=10,
    )
    assert wrong.status_code == 404

    # Generate at least one labelled request before scraping.
    httpx.get(f"{BASE_URL}/v1/config", timeout=10)
    response = httpx.get(
        f"{BASE_URL}/metrics",
        headers={"Authorization": f"Bearer {TEST_METRICS_TOKEN}"},
        timeout=10,
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    text = response.text
    assert "# TYPE chatter_http_requests_total counter" in text
    assert 'chatter_http_requests_total{method="GET",path="/v1/config",status="200"}' in text
    assert "# TYPE chatter_http_request_seconds histogram" in text
    assert "chatter_http_request_seconds_bucket{" in text
    assert 'le="+Inf"' in text
    assert "# TYPE chatter_ws_connections_local gauge" in text
    assert "# TYPE chatter_queue_depth gauge" in text
    assert "chatter_process_uptime_seconds" in text
    # Route templates, never a raw id, become labels.
    assert not re.search(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text
    )
