"""Concurrent WebSocket load test for the real API.

One pair is two anonymous sessions, two sockets, one queue match, and a few
messages. Pairs are set up quickly but matched one pair at a time under a lock
so the result cannot lie about who is talking to whom. Message traffic then runs
for every pair at once.

    python -m scripts.load_ws --pairs 25 --messages 3 --base-url http://127.0.0.1:8015

Use a disposable API/database, never production. The API must trust
`X-Forwarded-For` (`TRUST_PROXY_HEADERS=true`) so each simulated person has a
distinct session-create identity; otherwise the 10/hour/IP limit stops the test.

Escalate pairs until the first failure or until p95 message delivery passes your
budget (for a single local API, 5 s match / 250 ms message is a reasonable
starting line). Record the number and the machine; that is the breaking point.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx
import websockets

CLIENT_VERSION = "1.0"
DEFAULT_TIMEOUT = 30.0


def percentile(values: list[float], share: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round((len(ordered) - 1) * share)))
    return ordered[index]


def summary(values: list[float]) -> str:
    """Values are already milliseconds."""
    if not values:
        return "n/a"
    return (
        f"p50 {percentile(values, 0.50):.0f} ms · "
        f"p95 {percentile(values, 0.95):.0f} ms · "
        f"max {max(values):.0f} ms"
    )


def fake_ip(index: int) -> str:
    return f"10.{(index >> 16) & 255}.{(index >> 8) & 255}.{index & 255}"


@dataclass
class Client:
    name: str
    http: httpx.AsyncClient
    cookie: str
    ws_url: str
    ws: websockets.WebSocketClientProtocol | None = None
    inbox: asyncio.Queue[dict[str, Any]] = field(default_factory=asyncio.Queue)
    reader: asyncio.Task[None] | None = None
    error: BaseException | None = None
    seq: int = 0

    async def connect(self, origin: str | None) -> None:
        self.ws = await websockets.connect(
            self.ws_url,
            additional_headers={"Cookie": f"chatter_session={self.cookie}"},
            origin=origin,
            max_size=64 * 1024,
            open_timeout=DEFAULT_TIMEOUT,
        )
        self.reader = asyncio.create_task(self._read())
        await self.send("hello", {"client_version": CLIENT_VERSION})
        await self.until("hello.ack")

    async def _read(self) -> None:
        assert self.ws is not None
        try:
            async for raw in self.ws:
                await self.inbox.put(json.loads(raw))
        except asyncio.CancelledError:
            raise
        except BaseException as exc:  # keep the failure visible to the test
            self.error = exc

    async def send(self, event: str, payload: dict[str, Any] | None = None) -> None:
        assert self.ws is not None
        self.seq += 1
        await self.ws.send(
            json.dumps({"type": event, "seq": self.seq, "payload": payload or {}})
        )

    async def until(
        self, event: str, timeout: float = DEFAULT_TIMEOUT
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"{self.name} never received {event}")
            frame = await asyncio.wait_for(self.inbox.get(), timeout=remaining)
            if frame.get("type") == event:
                return frame

    async def close(self) -> None:
        if self.reader is not None:
            self.reader.cancel()
            try:
                await self.reader
            except asyncio.CancelledError:
                pass
        if self.ws is not None:
            await self.ws.close()
        await self.http.aclose()


@dataclass
class Pair:
    index: int
    a: Client
    b: Client
    match_ms: float


async def create_client(
    *, base_url: str, ws_url: str, name: str, index: int, legal: dict
) -> Client:
    headers = {"X-Forwarded-For": fake_ip(index)}
    http = httpx.AsyncClient(base_url=base_url, headers=headers, timeout=30.0)
    required = legal["required"]
    versions = {doc["slug"]: doc["version"] for doc in legal["documents"]}
    response = await http.post(
        "/v1/sessions",
        json={
            "display_name": name,
            "age_confirmed": True,
            "guidelines_accepted": True,
            "accepted": [
                {"slug": slug, "version": versions[slug]} for slug in required
            ],
        },
    )
    if response.status_code != 201:
        await http.aclose()
        raise RuntimeError(
            f"session {name} returned {response.status_code}: {response.text[:300]}"
        )
    cookie = http.cookies.get("chatter_session")
    if not cookie:
        await http.aclose()
        raise RuntimeError(f"session {name} did not set a cookie")
    return Client(name=name, http=http, cookie=cookie, ws_url=ws_url)


async def setup_pair(
    index: int,
    *,
    base_url: str,
    ws_url: str,
    origin: str | None,
    legal: dict,
    match_lock: asyncio.Lock,
) -> Pair:
    a = await create_client(
        base_url=base_url,
        ws_url=ws_url,
        name=f"LoadA{index}",
        index=index * 2,
        legal=legal,
    )
    b = await create_client(
        base_url=base_url,
        ws_url=ws_url,
        name=f"LoadB{index}",
        index=index * 2 + 1,
        legal=legal,
    )
    await a.connect(origin)
    await b.connect(origin)
    try:
        async with match_lock:
            await a.send("queue.join")
            await a.until("queue.joined")
            started = time.perf_counter()
            await b.send("queue.join")
            matched_a, matched_b = await asyncio.gather(
                a.until("queue.matched"), b.until("queue.matched")
            )
            match_ms = (time.perf_counter() - started) * 1000
        if matched_a["payload"]["match_id"] != matched_b["payload"]["match_id"]:
            raise AssertionError("pair was split across two matches")
        return Pair(index=index, a=a, b=b, match_ms=match_ms)
    except BaseException:
        await a.close()
        await b.close()
        raise


async def chat_pair(
    pair: Pair, *, messages: int, latencies: list[float], errors: list[str]
) -> None:
    for number in range(messages):
        body = f"load-{pair.index}-{number}-{uuid.uuid4().hex[:8]}"
        started = time.perf_counter()
        await pair.a.send(
            "chat.message", {"client_msg_id": str(uuid.uuid4()), "body": body}
        )
        received = await pair.b.until("chat.message")
        latencies.append((time.perf_counter() - started) * 1000)
        if received["payload"].get("body") != body:
            errors.append(f"pair {pair.index} message body changed")
        echo = await pair.a.until("chat.message")
        if echo["payload"].get("body") != body:
            errors.append(f"pair {pair.index} sender echo changed")


async def run(args: argparse.Namespace) -> int:
    base_url = args.base_url.rstrip("/")
    ws_url = base_url.replace("https://", "wss://").replace("http://", "ws://")
    ws_url = f"{ws_url}/ws"

    started = time.perf_counter()
    async with httpx.AsyncClient(base_url=base_url, timeout=30.0) as api:
        response = await api.get("/v1/legal")
        response.raise_for_status()
        legal = response.json()

    match_lock = asyncio.Lock()
    pairs: list[Pair] = []
    errors: list[str] = []

    async def guarded_setup(index: int) -> Pair | None:
        try:
            return await setup_pair(
                index,
                base_url=base_url,
                ws_url=ws_url,
                origin=args.origin,
                legal=legal,
                match_lock=match_lock,
            )
        except BaseException as exc:
            errors.append(f"pair {index} setup: {type(exc).__name__}: {exc}")
            return None

    results = await asyncio.gather(
        *(guarded_setup(index) for index in range(args.pairs))
    )
    pairs = [pair for pair in results if pair is not None]

    latencies: list[float] = []
    if pairs:
        await asyncio.gather(
            *(
                chat_pair(
                    pair, messages=args.messages, latencies=latencies, errors=errors
                )
                for pair in pairs
            ),
            return_exceptions=True,
        )

    for pair in pairs:
        await pair.a.close()
        await pair.b.close()

    elapsed = time.perf_counter() - started
    match_latencies = [pair.match_ms for pair in pairs]
    sockets = len(pairs) * 2
    messages = len(latencies)
    expected_messages = len(pairs) * args.messages

    print(f"Load test: {args.pairs} pairs ({args.pairs * 2} sockets) -> {base_url}")
    print(f"  connected: {sockets} sockets")
    print(f"  matches:   {len(pairs)}/{args.pairs} · {summary(match_latencies)}")
    print(f"  messages:  {messages}/{expected_messages} · {summary(latencies)}")
    print(f"  elapsed:   {elapsed:.1f} s")
    if errors:
        print(f"  failures:  {len(errors)}", file=sys.stderr)
        for error in errors[:10]:
            print(f"    - {error}", file=sys.stderr)
    if args.json:
        print(
            json.dumps(
                {
                    "pairs": args.pairs,
                    "sockets": sockets,
                    "matched": len(pairs),
                    "messages": messages,
                    "expected_messages": expected_messages,
                    "match_p50_ms": statistics.median(match_latencies)
                    if match_latencies
                    else None,
                    "match_p95_ms": percentile(match_latencies, 0.95)
                    if match_latencies
                    else None,
                    "message_p50_ms": statistics.median(latencies)
                    if latencies
                    else None,
                    "message_p95_ms": percentile(latencies, 0.95)
                    if latencies
                    else None,
                    "elapsed_seconds": round(elapsed, 2),
                    "errors": errors,
                },
                indent=2,
            )
        )

    if errors or len(pairs) != args.pairs or messages != expected_messages:
        print("LOAD FAILED", file=sys.stderr)
        return 1
    print("LOAD PASSED")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Concurrent WebSocket load test.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8015")
    parser.add_argument("--pairs", type=int, default=10)
    parser.add_argument("--messages", type=int, default=3)
    parser.add_argument(
        "--origin",
        default=None,
        help="Optional browser Origin header; omit for a direct API target.",
    )
    parser.add_argument("--json", action="store_true", help="Print machine-readable totals.")
    args = parser.parse_args()
    if args.pairs < 1 or args.messages < 1:
        parser.error("--pairs and --messages must be at least 1")
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
