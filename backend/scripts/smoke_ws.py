"""End-to-end smoke test against a running API.

    python -m scripts.smoke_ws
    python -m scripts.smoke_ws --base-url http://localhost:8002

Creates two real anonymous sessions over HTTP, connects two real WebSockets,
matches them, sends a message, ends the chat, and checks both sides saw it. This
is the command that proves the vertical slice works outside pytest.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from typing import Any

import httpx
import websockets

TIMEOUT = 15.0


class Client:
    def __init__(self, name: str) -> None:
        self.name = name
        self.seq = 0
        self.ws = None

    def next_seq(self) -> int:
        self.seq += 1
        return self.seq

    async def send(self, event: str, payload: dict[str, Any] | None = None) -> int:
        seq = self.next_seq()
        assert self.ws is not None
        frame = {"type": event, "seq": seq, "payload": payload or {}}
        await self.ws.send(json.dumps(frame))
        print(f"[{self.name}] -> {event} seq={seq}")
        return seq

    async def recv(self) -> dict[str, Any]:
        assert self.ws is not None
        raw = await asyncio.wait_for(self.ws.recv(), timeout=TIMEOUT)
        frame = json.loads(raw)
        print(f"[{self.name}] <- {frame.get('type')} seq={frame.get('seq')}")
        return frame

    async def recv_until(self, event: str) -> dict[str, Any]:
        for _ in range(20):
            frame = await self.recv()
            if frame.get("type") == event:
                return frame
        raise AssertionError(f"[{self.name}] never received {event}")


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


async def main_async(base_url: str) -> None:
    http = base_url.rstrip("/")
    ws_base = http.replace("https://", "wss://").replace("http://", "ws://")

    async with httpx.AsyncClient(base_url=http, timeout=TIMEOUT) as api:
        legal = (await api.get("/v1/legal")).json()
        versions = {doc["slug"]: doc["version"] for doc in legal["documents"]}
        required = legal["required"]
        print(f"Policies: {', '.join(f'{slug}@{versions[slug]}' for slug in required)}")

        tokens: dict[str, str] = {}
        for name in ("A", "B"):
            response = await api.post(
                "/v1/sessions",
                json={
                    "display_name": f"Smoke{name}",
                    "age_confirmed": True,
                    "guidelines_accepted": True,
                    "accepted": [
                        {"slug": slug, "version": versions[slug]} for slug in required
                    ],
                },
            )
            if response.status_code != 201:
                fail(
                    f"session {name} creation returned {response.status_code}: {response.text}"
                )
            token = api.cookies.get("chatter_session")
            if not token:
                fail("server did not set the chatter_session cookie")
            tokens[name] = token
            # Do not share the cookie jar between the two people.
            api.cookies.clear()
        print("Created two anonymous sessions.")

    a, b = Client("A"), Client("B")
    headers = {"Cookie": f"chatter_session={tokens['A']}"}
    b_headers = {"Cookie": f"chatter_session={tokens['B']}"}

    async with websockets.connect(
        f"{ws_base}/ws", additional_headers=headers, max_size=16 * 1024
    ) as ws_a:
        a.ws = ws_a
        await a.send("hello", {"client_version": "1.0"})
        hello = await a.recv_until("hello.ack")
        if hello["payload"].get("active_match") is not None:
            fail("fresh session unexpectedly has an active match")

        async with websockets.connect(
            f"{ws_base}/ws", additional_headers=b_headers, max_size=16 * 1024
        ) as ws_b:
            b.ws = ws_b
            await b.send("hello", {"client_version": "1.0"})
            await b.recv_until("hello.ack")

            await a.send("queue.join")
            await a.recv_until("queue.joined")
            print("A is queued.")

            await b.send("queue.join")
            matched_b = await b.recv_until("queue.matched")
            matched_a = await a.recv_until("queue.matched")
            if matched_a["payload"]["match_id"] != matched_b["payload"]["match_id"]:
                fail("the two clients were not put in the same match")
            if matched_a["payload"]["partner"]["display_name"] != "SmokeB":
                fail("A sees the wrong partner name")
            if matched_b["payload"]["partner"]["display_name"] != "SmokeA":
                fail("B sees the wrong partner name")
            print("Match established on both sockets.")

            body = f"hello from the smoke test {uuid.uuid4().hex[:6]}"
            await a.send(
                "chat.message", {"client_msg_id": str(uuid.uuid4()), "body": body}
            )
            received = await b.recv_until("chat.message")
            if received["payload"].get("sender") != "stranger":
                fail("B did not see A's message as from a stranger")
            if received["payload"].get("body") != body:
                fail("message body changed in transit")
            echo = await a.recv_until("chat.message")
            if echo["payload"].get("sender") != "you":
                fail("A did not receive its own message as 'you'")
            print("Message delivered to both sides with the right perspective.")

            await b.send("chat.end", {"reason": "leave"})
            ended_b = await b.recv_until("chat.ended")
            ended_a = await a.recv_until("chat.ended")
            if ended_b["payload"].get("by") != "you":
                fail("B did not see its own ending as 'you'")
            if ended_a["payload"].get("by") != "stranger":
                fail("A did not see the ending as from the stranger")
            if ended_a["payload"].get("reason") != "left":
                fail("unexpected end reason for A")
            print("Chat ended for both sockets.")

    print("SMOKE PASSED: legal -> sessions -> match -> message -> end")


def main() -> None:
    parser = argparse.ArgumentParser(description="Two-client realtime smoke test.")
    parser.add_argument("--base-url", default="http://localhost:8002")
    args = parser.parse_args()
    asyncio.run(main_async(args.base_url))


if __name__ == "__main__":
    main()
