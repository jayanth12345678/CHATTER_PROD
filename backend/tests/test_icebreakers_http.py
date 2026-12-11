"""HTTP contract for the Conversation Deck."""

from __future__ import annotations

import pytest

from conftest import make_session

pytestmark = pytest.mark.usefixtures("api")


def test_icebreaker_deck_requires_a_session(client) -> None:
    response = client.get("/v1/icebreakers")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_icebreaker_deck_returns_a_stable_tone(api) -> None:
    http, _ = make_session("DeckTester")
    try:
        response = http.get(
            "/v1/icebreakers", params={"tone": "playful", "limit": 4}
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        deck = response.json()
        assert deck["tone"] == "playful"
        assert len(deck["prompts"]) == 4
        assert all(prompt["tone"] == "playful" for prompt in deck["prompts"])
        assert all(prompt["text"].strip() for prompt in deck["prompts"])

        repeated = http.get(
            "/v1/icebreakers", params={"tone": "playful", "limit": 4}
        ).json()
        assert [prompt["id"] for prompt in repeated["prompts"]] == [
            prompt["id"] for prompt in deck["prompts"]
        ]

        invalid_tone = http.get("/v1/icebreakers", params={"tone": "spicy"})
        assert invalid_tone.status_code == 422

        invalid_limit = http.get("/v1/icebreakers", params={"limit": 99})
        assert invalid_limit.status_code == 422
    finally:
        http.close()
