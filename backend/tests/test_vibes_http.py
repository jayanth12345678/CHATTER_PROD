"""HTTP contract for the vibe catalog and vibe onboarding."""

from __future__ import annotations

import httpx
import pytest

from conftest import BASE_URL, legal_versions, make_session

pytestmark = pytest.mark.usefixtures("api")


def test_catalog_is_public_curated_and_uncached(client):
    response = client.get("/v1/vibes")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()

    slugs = [interest["slug"] for interest in body["interests"]]
    assert "music" in slugs
    assert "deep-talk" in slugs
    assert len(slugs) == len(set(slugs))
    assert all(interest["label"] for interest in body["interests"])
    assert [intent["value"] for intent in body["intents"]] == [
        "chat",
        "friends",
        "deep",
        "flirting",
        "company",
    ]
    assert [mood["value"] for mood in body["moods"]] == [
        "cozy",
        "curious",
        "playful",
        "lowkey",
        "bold",
    ]
    assert [stamp["value"] for stamp in body["stamps"]] == [
        "funny",
        "great-listener",
        "wholesome",
        "chaotic-good",
        "deep",
        "calm",
        "bold",
        "game-master",
        "kind",
        "interesting",
    ]
    assert body["stamps"][1]["label"] == "Great listener"


def test_vibe_is_stored_and_returned_with_labels(api):
    http, created = make_session(
        "VibeTester",
        vibe={
            "interests": ["music", "films", "games"],
            "intent": "deep",
            "mood": "curious",
        },
    )
    try:
        expected = {
            "interests": ["Music", "Films & TV", "Games"],
            "intent": "deep talks",
            "mood": "curious",
        }
        assert created["session"]["vibe"] == expected
        me = http.get("/v1/sessions/me")
        assert me.status_code == 200
        assert me.json()["session"]["vibe"] == expected
    finally:
        http.close()


def test_incomplete_or_unknown_vibe_is_rejected(api):
    required, versions, _ = legal_versions()
    accepted = [{"slug": slug, "version": versions[slug]} for slug in required]

    def create(**vibe):
        return httpx.post(
            f"{BASE_URL}/v1/sessions",
            headers={"X-Forwarded-For": "10.8.8.8"},
            json={
                "display_name": "BadVibe",
                "age_confirmed": True,
                "guidelines_accepted": True,
                "accepted": accepted,
                **vibe,
            },
        )

    two_interests = create(interests=["music", "films"], intent="chat", mood="cozy")
    assert two_interests.status_code == 422

    missing_mood = create(interests=["music", "films", "games"], intent="chat")
    assert missing_mood.status_code == 422

    unknown_interest = create(
        interests=["music", "films", "free-text"], intent="chat", mood="cozy"
    )
    assert unknown_interest.status_code == 422

    duplicates = create(
        interests=["music", "music", "films"], intent="chat", mood="cozy"
    )
    assert duplicates.status_code == 422
