"""Pure connection rules: pair ordering and the shared-streak day boundary."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from app.repositories.connections import ordered_pair
from app.services.connection_service import advance_streak, visible_streak

TODAY = date(2026, 12, 11)
YESTERDAY = TODAY - timedelta(days=1)
LONG_AGO = TODAY - timedelta(days=4)


def test_pair_order_is_stable_for_both_directions():
    first = uuid.UUID("11111111-1111-4111-8111-111111111111")
    second = uuid.UUID("22222222-2222-4222-8222-222222222222")
    assert ordered_pair(first, second) == (first, second)
    assert ordered_pair(second, first) == (first, second)


def test_consecutive_days_grow_the_streak():
    assert advance_streak(streak_days=4, last_date=YESTERDAY, today=TODAY) == (
        5,
        TODAY,
    )


def test_missing_a_day_restarts_at_one_without_guilt_copy():
    assert advance_streak(streak_days=9, last_date=LONG_AGO, today=TODAY) == (
        1,
        TODAY,
    )


def test_a_second_message_the_same_day_never_double_counts():
    assert advance_streak(streak_days=4, last_date=TODAY, today=TODAY) == (
        4,
        TODAY,
    )


def test_visible_streak_keeps_today_and_yesterday_but_not_older():
    assert visible_streak(streak_days=3, last_date=TODAY, today=TODAY) == (3, True)
    assert visible_streak(streak_days=3, last_date=YESTERDAY, today=TODAY) == (
        3,
        False,
    )
    assert visible_streak(streak_days=3, last_date=LONG_AGO, today=TODAY) == (
        0,
        False,
    )
    assert visible_streak(streak_days=0, last_date=None, today=TODAY) == (0, False)
