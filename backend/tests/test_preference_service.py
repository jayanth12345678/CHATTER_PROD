"""Unit tests for the mutual-consent preference rules. No database needed."""

from __future__ import annotations

from types import SimpleNamespace

from app.models.enums import MatchGender
from app.services.preference_service import PreferenceService

service = PreferenceService()


def test_looking_for_round_trips_in_canonical_order():
    values = service.parse_looking_for("man,woman,man,unknown")
    assert values == [MatchGender.MAN, MatchGender.WOMAN]
    assert service.serialize_looking_for(values) == "woman,man"
    assert service.serialize_looking_for([]) is None


def test_empty_looking_for_means_everyone():
    assert service.mutual_match(
        viewer_gender="woman",
        viewer_looking_for=[],
        viewer_fallback_active=False,
        partner_gender="man",
        partner_looking_for=[],
        partner_fallback_active=False,
    )


def test_specific_filters_are_mutual():
    assert service.mutual_match(
        viewer_gender="woman",
        viewer_looking_for=[MatchGender.MAN],
        viewer_fallback_active=False,
        partner_gender="man",
        partner_looking_for=[MatchGender.WOMAN],
        partner_fallback_active=False,
    )
    assert not service.mutual_match(
        viewer_gender="man",
        viewer_looking_for=[MatchGender.WOMAN],
        viewer_fallback_active=False,
        partner_gender="man",
        partner_looking_for=[MatchGender.WOMAN],
        partner_fallback_active=False,
    )


def test_fallback_only_expands_the_side_that_opted_in():
    # The viewer is open to fallback; the partner is not. The partner's filter
    # still excludes the viewer, so there is no match.
    assert not service.mutual_match(
        viewer_gender="man",
        viewer_looking_for=[MatchGender.WOMAN],
        viewer_fallback_active=True,
        partner_gender="man",
        partner_looking_for=[MatchGender.WOMAN],
        partner_fallback_active=False,
    )
    # When both sides' own filters are satisfied or their own fallback is active,
    # the pair is allowed.
    assert service.mutual_match(
        viewer_gender="man",
        viewer_looking_for=[MatchGender.WOMAN],
        viewer_fallback_active=True,
        partner_gender="man",
        partner_looking_for=[MatchGender.WOMAN],
        partner_fallback_active=True,
    )


def test_unspecified_gender_needs_an_everyone_filter_or_fallback():
    assert not service.mutual_match(
        viewer_gender=None,
        viewer_looking_for=[],
        viewer_fallback_active=False,
        partner_gender="woman",
        partner_looking_for=[MatchGender.MAN],
        partner_fallback_active=False,
    )
    assert service.mutual_match(
        viewer_gender=None,
        viewer_looking_for=[],
        viewer_fallback_active=False,
        partner_gender="woman",
        partner_looking_for=[MatchGender.MAN],
        partner_fallback_active=True,
    )


def test_fallback_needs_opt_in_and_waits_for_the_threshold():
    assert not service.fallback_active(
        open_to_fallback=False, waited_ms=10_000_000, threshold_seconds=45
    )
    assert not service.fallback_active(
        open_to_fallback=True, waited_ms=44_000, threshold_seconds=45
    )
    assert service.fallback_active(
        open_to_fallback=True, waited_ms=45_000, threshold_seconds=45
    )


def test_safe_lane_gets_a_queue_head_start_but_not_an_unbounded_one():
    assert (
        service.queue_score(now_ms=1_000_000, safe_lane=False, priority_seconds=60)
        == 1_000_000
    )
    assert (
        service.queue_score(now_ms=1_000_000, safe_lane=True, priority_seconds=60)
        == 940_000
    )


def test_view_parses_a_session_row():
    session = SimpleNamespace(
        gender="woman",
        looking_for="man,nonbinary",
        open_to_fallback=False,
        safe_lane=True,
    )
    view = service.view(session)
    assert view.gender == MatchGender.WOMAN
    assert view.looking_for == [MatchGender.MAN, MatchGender.NONBINARY]
    assert view.open_to_fallback is False
    assert view.safe_lane is True
