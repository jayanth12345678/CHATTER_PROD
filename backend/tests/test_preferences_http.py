"""HTTP contract for private match preferences and Safe Lane validation."""

from __future__ import annotations

import httpx
import pytest

from conftest import BASE_URL, legal_versions, make_session

pytestmark = pytest.mark.usefixtures("api")


def test_defaults_are_everyone_with_fallback_and_no_safe_lane(api):
    http, created = make_session("PrefDefaults")
    try:
        preferences = created["session"]["preferences"]
        assert preferences == {
            "gender": None,
            "looking_for": [],
            "open_to_fallback": True,
            "safe_lane": False,
        }
        me = http.get("/v1/sessions/me")
        assert me.status_code == 200
        assert me.json()["session"]["preferences"] == preferences
    finally:
        http.close()


def test_preferences_are_stored_and_returned_in_canonical_order(api):
    http, created = make_session(
        "PrefStored",
        preferences={
            "gender": "woman",
            "looking_for": ["man", "nonbinary", "man"],
            "open_to_fallback": False,
            "safe_lane": True,
        },
    )
    try:
        preferences = created["session"]["preferences"]
        assert preferences["gender"] == "woman"
        assert preferences["looking_for"] == ["man", "nonbinary"]
        assert preferences["open_to_fallback"] is False
        assert preferences["safe_lane"] is True
    finally:
        http.close()


def test_preferences_can_be_changed_later(api):
    http, _ = make_session("PrefUpdate")
    try:
        updated = http.patch(
            "/v1/sessions/me/preferences",
            json={
                "gender": "woman",
                "looking_for": ["man", "nonbinary"],
                "open_to_fallback": False,
                "safe_lane": True,
            },
        )
        assert updated.status_code == 200
        preferences = updated.json()["session"]["preferences"]
        assert preferences["gender"] == "woman"
        assert preferences["looking_for"] == ["man", "nonbinary"]
        assert preferences["open_to_fallback"] is False
        assert preferences["safe_lane"] is True

        # Safe Lane cannot survive a switch to an ineligible gender.
        rejected = http.patch(
            "/v1/sessions/me/preferences",
            json={
                "gender": "man",
                "looking_for": ["woman"],
                "open_to_fallback": True,
                "safe_lane": True,
            },
        )
        assert rejected.status_code == 422
        still = http.get("/v1/sessions/me").json()["session"]["preferences"]
        assert still["gender"] == "woman"
        assert still["safe_lane"] is True

        # Turning Safe Lane off first is allowed.
        turned_off = http.patch(
            "/v1/sessions/me/preferences",
            json={
                "gender": "man",
                "looking_for": ["woman"],
                "open_to_fallback": True,
                "safe_lane": False,
            },
        )
        assert turned_off.status_code == 200
        assert turned_off.json()["session"]["preferences"]["gender"] == "man"
    finally:
        http.close()


def test_a_man_cannot_enable_safe_lane(api):
    required, versions, _ = legal_versions()
    accepted = [{"slug": slug, "version": versions[slug]} for slug in required]
    response = httpx.post(
        f"{BASE_URL}/v1/sessions",
        headers={"X-Forwarded-For": "10.9.9.1"},
        json={
            "display_name": "SafeLaneMan",
            "age_confirmed": True,
            "guidelines_accepted": True,
            "accepted": accepted,
            "gender": "man",
            "looking_for": ["woman"],
            "safe_lane": True,
        },
    )
    assert response.status_code == 422


def test_unknown_gender_values_are_rejected(api):
    required, versions, _ = legal_versions()
    accepted = [{"slug": slug, "version": versions[slug]} for slug in required]
    response = httpx.post(
        f"{BASE_URL}/v1/sessions",
        headers={"X-Forwarded-For": "10.9.9.2"},
        json={
            "display_name": "BadGender",
            "age_confirmed": True,
            "guidelines_accepted": True,
            "accepted": accepted,
            "gender": "alien",
        },
    )
    assert response.status_code == 422


def test_catalog_exposes_gender_options(api):
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as http:
        catalog = http.get("/v1/vibes").json()
    assert [option["value"] for option in catalog["genders"]] == [
        "woman",
        "man",
        "nonbinary",
    ]
    assert [option["value"] for option in catalog["looking_for"]] == [
        "woman",
        "man",
        "nonbinary",
    ]
    assert catalog["safe_lane_genders"] == ["woman", "nonbinary"]
