"""実績からの本日の見積りの提案(文言)。"""

from __future__ import annotations

from datetime import date

import pytest

from todoapp.domain.estimate_suggestion import EstimateSuggestion
from todoapp.ui.formatting import format_suggestion, format_suggestion_tip

M = 60
DAY = date(2026, 12, 9)  # 水曜


def _suggestion(seconds: int, count: int) -> EstimateSuggestion:
    return EstimateSuggestion(seconds, [(DAY, 50 * M)] * count)


@pytest.mark.parametrize(
    ("count", "note"),
    [(1, "(前回の実績)"), (2, "(直近2回の中央値)"), (3, "(直近3回の中央値)"), (5, "(直近5回の中央値)")],
)
def test_label_names_how_many_days_were_used(count: int, note: str) -> None:
    assert format_suggestion(_suggestion(45 * M, count)) == f"実績からの推奨 45分{note}"


def test_label_uses_hours_and_minutes() -> None:
    assert format_suggestion(_suggestion(90 * M, 5)) == "実績からの推奨 1時間30分(直近5回の中央値)"


def test_tip_lists_each_day_newest_first() -> None:
    suggestion = EstimateSuggestion(45 * M, [(date(2026, 12, 10), 40 * M), (DAY, 50 * M)])

    assert format_suggestion_tip(suggestion) == "12/10(木) 40分\n12/09(水) 50分"


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(50 * M + 29, "50分"), (50 * M + 30, "51分"), (90 * M, "1時間30分")],  # 分に四捨五入(半分は切り上げ)
)
def test_tip_rounds_each_actual_to_minutes(seconds: float, text: str) -> None:
    assert format_suggestion_tip(EstimateSuggestion(45 * M, [(DAY, seconds)])) == f"12/09(水) {text}"


def test_tip_shows_under_a_minute_instead_of_zero() -> None:
    assert format_suggestion_tip(EstimateSuggestion(5 * M, [(DAY, 29)])) == "12/09(水) 1分未満"
