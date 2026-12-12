"""Start a disposable API for the Playwright two-browser test.

The browser test is only honest if it runs against the real product: real
Postgres, real Redis, real WebSocket upgrade, two isolated browser contexts.
This launcher creates a throwaway database on every run, migrates it, seeds the
legal documents, then serves the API. Playwright starts and stops it with the
test run, so a failed test can never leak state into the next one.

    python -m scripts.e2e_server

Environment (defaults are for the local compose stack):
    E2E_DATABASE_URL   postgresql+asyncpg://.../chatter2_e2e
    E2E_REDIS_URL      redis://localhost:6380/13
    E2E_API_PORT       8015
    E2E_WEB_PORT       5174
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import asyncpg
import redis
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_URL = (
    "postgresql+asyncpg://chatter:chatter_local_dev_2026@localhost:5434/chatter2_e2e"
)
DEFAULT_REDIS_URL = "redis://localhost:6380/13"


def _server_env() -> dict[str, str]:
    api_port = os.environ.get("E2E_API_PORT", "8015")
    web_port = os.environ.get("E2E_WEB_PORT", "5174")
    base_url = f"http://127.0.0.1:{api_port}"
    web_origin = f"http://127.0.0.1:{web_port}"
    env = os.environ.copy()
    env.update(
        {
            "APP_ENV": "test",
            "APP_BASE_URL": base_url,
            "DATABASE_URL": os.environ.get("E2E_DATABASE_URL", DEFAULT_DATABASE_URL),
            "REDIS_URL": os.environ.get("E2E_REDIS_URL", DEFAULT_REDIS_URL),
            # The browser talks to Vite, which proxies to this API. Both
            # origins must be accepted for the WebSocket upgrade.
            "CORS_ORIGINS": f"{web_origin},{base_url}",
            "WS_ALLOWED_ORIGINS": f"{web_origin},{base_url}",
            "TRUST_PROXY_HEADERS": "true",
            "SESSION_COOKIE_SECURE": "false",
            "FRONTEND_DIST_DIR": str(BACKEND_DIR / "does-not-exist"),
            "LOG_LEVEL": "WARNING",
            "TURNSTILE_ENABLED": "false",
            "RETENTION_ENABLED": "false",
            "METRICS_ENABLED": "true",
            # Fast feedback in the E2E flow; production keeps the real values.
            "QUEUE_DISCONNECT_GRACE_SECONDS": "2",
            # The real vote is five seconds. Two browser contexts can take a
            # moment to click, so the E2E build gets a wider window; the unit
            # and realtime suites prove the five-second deadline separately.
            "TRUTH_OR_DARE_MODE_VOTE_SECONDS": "15",
            # Three short Two Lies rounds keep the E2E flow honest without
            # turning a reveal into a multi-minute wait.
            "TWO_LIES_ROUNDS": "3",
            "TWO_LIES_WRITE_SECONDS": "120",
            "TWO_LIES_GUESS_SECONDS": "60",
            "TWO_LIES_REVEAL_SECONDS": "3",
            # Three Never Have I Ever prompts keep the E2E short. The reveal
            # clock is deliberately longer than the test's clicks so a manual
            # Next prompt is what advances the round, not a race with the timer.
            "NEVER_HAVE_I_EVER_ROUNDS": "3",
            "NEVER_HAVE_I_EVER_ANSWER_SECONDS": "60",
            "NEVER_HAVE_I_EVER_REVEAL_SECONDS": "20",
            "VIBE_RATING_MIN_SECONDS": "0",
            "VIBE_RATING_MIN_MESSAGES": "1",
            "VIBE_RATING_MIN_SESSION_AGE_SECONDS": "0",
            "LEGAL_SEED_VERSION": "1.1.0",
        }
    )
    return env


def _recreate_database(database_url: str) -> None:
    url = make_url(database_url)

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


def _run_module(module: str, *args: str, env: dict[str, str]) -> None:
    result = subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"{module} failed ({result.returncode})\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )


def main() -> None:
    env = _server_env()
    _recreate_database(env["DATABASE_URL"])
    _run_module("alembic", "upgrade", "head", env=env)
    _run_module("scripts.seed_legal", env=env)

    redis_client = redis.Redis.from_url(env["REDIS_URL"])
    redis_client.flushdb()
    redis_client.close()

    # Settings are read at import time, so the child environment must match
    # before uvicorn imports app.main.
    os.environ.update(env)
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=int(os.environ.get("E2E_API_PORT", "8015")),
        log_level="warning",
    )


if __name__ == "__main__":
    main()
