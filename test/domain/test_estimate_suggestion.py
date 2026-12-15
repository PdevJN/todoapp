"""実績からの本日の見積りの提案(推奨値の計算)。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from todoapp.domain.estimate_suggestion import EstimateSuggestion, suggest_today_estimate

M = 60
BASE = date(2026, 12, 14)


def _days(*minutes: float) -> list[tuple[date, float]]:
    """新しい順の(日付, 実績秒)。先頭がBASE、以降1日ずつ前。"""
    return [(BASE - timedelta(days=i), m * M) for i, m in enumerate(minutes)]


def test_no_actuals_gives_none() -> None:
    assert suggest_today_estimate([]) is None


def test_only_zero_days_gives_none() -> None:
    assert suggest_today_estimate(_days(0, 0)) is None


def test_odd_count_uses_the_middle_value() -> None:
    result = suggest_today_estimate(_days(40, 50, 45))

    assert result == EstimateSuggestion(45 * M, _days(40, 50, 45))


def test_even_count_averages_the_two_middle_values() -> None:
    # 中央値 (40 + 50) / 2 = 45分
    result = suggest_today_estimate(_days(30, 40, 50, 60))

    assert result is not None
    assert result.seconds == 45 * M


def test_uses_only_the_newest_five_days() -> None:
    result = suggest_today_estimate(_days(10, 10, 10, 10, 10, 90, 90, 90))

    assert result is not None
    assert result.seconds == 10 * M
    assert result.samples == _days(10, 10, 10, 10, 10)


def test_zero_days_are_skipped_before_taking_five() -> None:
    result = suggest_today_estimate(_days(20, 0, 20, 0, 20, 20, 20, 90))

    assert result is not None
    assert [m for _, m in result.samples] == [20 * M] * 5
    assert all(seconds > 0 for _, seconds in result.samples)


@pytest.mark.parametrize(
    ("minutes", "expected_minutes"),
    [
        (47, 45),
        (48, 50),
        (47.5, 50),  # ちょうど半分(2分30秒)は切り上げ
        (52.5, 55),  # 偶数丸めなら50になる
        (2, 5),  # 最低5分
        (0.1, 5),
        (90, 90),
    ],
)
def test_rounds_to_five_minutes_half_up_with_a_minimum(minutes: float, expected_minutes: int) -> None:
    result = suggest_today_estimate(_days(minutes))

    assert result is not None
    assert result.seconds == expected_minutes * M
