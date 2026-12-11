"""Pure post-chat rating rules and stamp aggregation. No database needed."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.core.errors import AppError
from app.models.enums import MatchStatus, VibeStamp
from app.services.rating_service import (
    evaluate_eligibility,
    rank_stamps,
    stamp_weight,
)

FIRST = uuid.UUID("11111111-1111-4111-8111-111111111111")
SECOND = uuid.UUID("22222222-2222-4222-8222-222222222222")

BASE = {
    "match_status": MatchStatus.ENDED,
    "duration_seconds": 240.0,
    "message_counts": {FIRST: 5, SECOND: 5},
    "participants": (FIRST, SECOND),
    "has_report": False,
    "has_block": False,
    "already_rated": False,
    "session_age_seconds": 7200.0,
    "completed_matches": 0,
    "daily_ratings": 0,
    "min_seconds": 180,
    "min_messages": 5,
    "min_session_age_seconds": 3600,
    "min_completed_matches": 3,
    "daily_limit": 20,
}


def evaluate(**overrides):
    return evaluate_eligibility(**{**BASE, **overrides})


def test_a_real_chat_is_eligible():
    assert evaluate().eligible is True
    assert evaluate().reason is None


def test_active_match_is_not_eligible():
    result = evaluate(match_status=MatchStatus.ACTIVE)
    assert (result.eligible, result.reason) == (False, "still_active")


def test_short_chat_is_not_eligible():
    result = evaluate(duration_seconds=179.9)
    assert (result.eligible, result.reason) == (False, "too_short")


def test_both_people_must_send_enough_messages():
    result = evaluate(message_counts={FIRST: 9, SECOND: 4})
    assert (result.eligible, result.reason) == (False, "too_few_messages")


def test_report_or_block_closes_notes():
    assert evaluate(has_report=True).reason == "reported"
    assert evaluate(has_block=True).reason == "blocked"


def test_one_sided_effort_needs_age_or_history():
    assert evaluate(session_age_seconds=60, completed_matches=2).reason == (
        "new_session"
    )
    assert evaluate(session_age_seconds=60, completed_matches=3).eligible is True
    assert evaluate(session_age_seconds=3600, completed_matches=0).eligible is True


def test_daily_limit_and_duplicate_order():
    assert evaluate(daily_ratings=20).reason == "daily_limit"
    result = evaluate(already_rated=True, match_status=MatchStatus.ACTIVE)
    assert (result.eligible, result.reason) == (False, "already_rated")


def test_connection_rooms_never_ask_would_you_talk_again():
    result = evaluate(is_connection=True)
    assert (result.eligible, result.reason) == (False, "connection_chat")


def test_error_codes_make_rate_limits_retryable_and_others_final():
    limited = evaluate(daily_ratings=20).as_error()
    assert isinstance(limited, AppError)
    assert limited.code == "RATE_LIMITED"
    assert limited.status_code == 429
    assert limited.retryable is True

    short = evaluate(duration_seconds=10).as_error()
    assert short.code == "RATING_NOT_ELIGIBLE"
    assert short.status_code == 409
    assert short.details == {"reason": "too_short"}


def test_stamp_weight_halves_every_half_life():
    assert stamp_weight(age_days=0, half_life_days=90) == 1.0
    assert stamp_weight(age_days=90, half_life_days=90) == 0.5
    assert stamp_weight(age_days=180, half_life_days=90) == 0.25
    assert stamp_weight(age_days=5, half_life_days=0) == 1.0


def test_rank_stamps_decays_old_notes_caps_and_ignores_unknown_tags():
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    rows = [
        ("funny", now),
        ("funny", now - timedelta(days=90)),
        ("calm", now - timedelta(days=1)),
        ("kind", now - timedelta(days=90)),
        ("not-a-stamp", now),
    ]
    ranked = rank_stamps(rows, now=now, half_life_days=90, limit=3)

    assert [stamp.tag for stamp in ranked] == [
        VibeStamp.FUNNY,
        VibeStamp.CALM,
        VibeStamp.KIND,
    ]
    assert [stamp.count for stamp in ranked] == [2, 1, 1]
    assert [stamp.label for stamp in ranked] == ["Funny", "Calm", "Kind"]
