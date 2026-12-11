"""Integration test harness.

The suite starts the real API in a subprocess against a dedicated database and
Redis database, then talks to it over HTTP and WebSockets exactly like a browser.
That keeps the tests honest: no dependency overrides, no in-process shortcuts.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import asyncpg
import httpx
import pytest
import redis
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://chatter:chatter_local_dev_2026@localhost:5434/chatter2_test",
)
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6380/15")
API_PORT = int(os.environ.get("TEST_API_PORT", "8012"))
BASE_URL = f"http://127.0.0.1:{API_PORT}"
TEST_MODERATION_TOKEN = "moderator-test-token"
TEST_METRICS_TOKEN = "metrics-test-token"


def _server_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "APP_ENV": "test",
            "APP_BASE_URL": BASE_URL,
            "DATABASE_URL": TEST_DATABASE_URL,
            "REDIS_URL": TEST_REDIS_URL,
            "CORS_ORIGINS": "http://127.0.0.1:5173,http://127.0.0.1:8012",
            "WS_ALLOWED_ORIGINS": "http://127.0.0.1:5173,http://127.0.0.1:8012",
            "TRUST_PROXY_HEADERS": "true",
            "SESSION_COOKIE_SECURE": "false",
            "FRONTEND_DIST_DIR": str(BACKEND_DIR / "does-not-exist"),
            "LOG_LEVEL": "WARNING",
            # Keep the queue place through a fast refresh, but let tests cover
            # the closed-tab cleanup without a 15-second wait.
            "QUEUE_DISCONNECT_GRACE_SECONDS": "1",
            # Prove the Truth or Dare timeout path without a 60-second wait.
            "MAINTENANCE_INTERVAL_SECONDS": "1",
            # The real thresholds are covered by unit tests. Integration tests
            # need to end a chat and rate it without waiting three minutes.
            "VIBE_RATING_MIN_SECONDS": "0",
            "VIBE_RATING_MIN_MESSAGES": "1",
            "VIBE_RATING_MIN_SESSION_AGE_SECONDS": "0",
            "MODERATION_ADMIN_TOKEN": TEST_MODERATION_TOKEN,
            "METRICS_TOKEN": TEST_METRICS_TOKEN,
        }
    )
    return env


def _recreate_database() -> None:
    url = make_url(TEST_DATABASE_URL)

    async def recreate() -> None:
        connection = await asyncpg.connect(
            host=url.host,
            port=url.port,
            user=url.username,
            password=url.password,
            database="postgres",
        )
        try:
            await connection.execute(
                f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'
            )
            await connection.execute(f'CREATE DATABASE "{url.database}"')
        finally:
            await connection.close()

    asyncio.run(recreate())


def _run_module(module: str, *args: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=BACKEND_DIR,
        env=_server_env(),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"{module} failed ({result.returncode})\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )


def _port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.2)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _wait_for_api(
    proc: subprocess.Popen, log_path: Path, timeout: float = 30.0
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(
                f"API exited early.\n{log_path.read_text(encoding='utf-8')}"
            )
        try:
            response = httpx.get(f"{BASE_URL}/health/ready", timeout=1.0)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise RuntimeError(
        f"API did not become ready.\n{log_path.read_text(encoding='utf-8')}"
    )


@pytest.fixture(scope="session")
def api_env() -> dict[str, str]:
    return _server_env()


@pytest.fixture(scope="session")
def api(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    if _port_open(API_PORT):
        raise RuntimeError(f"Port {API_PORT} is already in use; set TEST_API_PORT.")
    _recreate_database()
    _run_module("alembic", "upgrade", "head")
    _run_module("scripts.seed_legal")

    redis_client = redis.Redis.from_url(TEST_REDIS_URL)
    redis_client.flushdb()
    redis_client.close()

    log_dir = tmp_path_factory.mktemp("api-logs")
    log_path = log_dir / "api.log"
    log_file = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(API_PORT),
            "--log-level",
            "warning",
        ],
        cwd=BACKEND_DIR,
        env=_server_env(),
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    try:
        _wait_for_api(proc, log_path)
        yield BASE_URL
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        log_file.close()


@pytest.fixture()
def client() -> Iterator[httpx.Client]:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as http:
        yield http


def legal_versions(base_url: str = BASE_URL) -> tuple[list[str], dict[str, str], dict]:
    with httpx.Client(base_url=base_url, timeout=10.0) as http:
        response = http.get("/v1/legal")
        response.raise_for_status()
        bundle = response.json()
    versions = {doc["slug"]: doc["version"] for doc in bundle["documents"]}
    return bundle["required"], versions, bundle


def make_session(
    name: str,
    *,
    required: list[str] | None = None,
    versions: dict[str, str] | None = None,
    identity: str | None = None,
    vibe: dict | None = None,
    preferences: dict | None = None,
) -> tuple[httpx.Client, dict]:
    if required is None or versions is None:
        required, versions, _ = legal_versions()
    http = httpx.Client(base_url=BASE_URL, timeout=10.0)
    headers = {"X-Forwarded-For": identity or f"10.0.0.{abs(hash(name)) % 250 + 1}"}
    body = {
        "display_name": name,
        "age_confirmed": True,
        "guidelines_accepted": True,
        "accepted": [
            {"slug": slug, "version": versions[slug]} for slug in (required or [])
        ],
    }
    if vibe:
        body.update(vibe)
    if preferences:
        body.update(preferences)
    response = http.post("/v1/sessions", headers=headers, json=body)
    if response.status_code != 201:
        http.close()
        raise AssertionError(
            f"session {name} failed: {response.status_code} {response.text}"
        )
    return http, response.json()


def session_cookie(http: httpx.Client) -> str:
    token = http.cookies.get("chatter_session")
    assert token, "server did not set the session cookie"
    return token


def ws_headers(http: httpx.Client) -> dict[str, str]:
    return {"Cookie": f"chatter_session={session_cookie(http)}"}


class Socket:
    def __init__(self, connection, name: str) -> None:
        self.ws = connection
        self.name = name
        self.seq = 0

    def send(self, event: str, payload: dict | None = None) -> int:
        self.seq += 1
        self.ws.send(
            json.dumps({"type": event, "seq": self.seq, "payload": payload or {}})
        )
        return self.seq

    def recv(self) -> dict:
        return json.loads(self.ws.recv(timeout=15))

    def until(self, event: str) -> dict:
        for _ in range(30):
            frame = self.recv()
            if frame["type"] == event:
                return frame
        raise AssertionError(f"{self.name} never received {event}")

    def expect_no(self, event: str, timeout: float = 1.0) -> None:
        """Fail if the event arrives before the short window closes."""
        while True:
            try:
                frame = json.loads(self.ws.recv(timeout=timeout))
            except TimeoutError:
                return
            if frame["type"] == event:
                raise AssertionError(f"{self.name} unexpectedly received {event}")

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass
