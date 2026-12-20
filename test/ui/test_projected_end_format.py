from __future__ import annotations

from datetime import datetime

from todoapp.ui.formatting import format_projected_end

NOW = datetime(2026, 12, 14, 15, 0, 0)


def test_same_day() -> None:
    assert format_projected_end(NOW, 3 * 3600 + 30 * 60) == "終了予定 18:30"


def test_next_day_is_marked() -> None:
    assert format_projected_end(NOW, 10 * 3600) == "終了予定 翌01:00"


def test_seconds_are_rounded_to_the_nearest_minute() -> None:
    assert format_projected_end(NOW, 29) == "終了予定 15:00"
    assert format_projected_end(NOW, 31) == "終了予定 15:01"


def test_shortfall_is_noted_inside_the_label() -> None:
    assert format_projected_end(NOW, 3600 + 45 * 60, 45 * 60) == "終了予定 16:45(休憩不足 45分)"
    assert format_projected_end(NOW, 3600 + 90 * 60, 90 * 60) == "終了予定 17:30(休憩不足 1時間30分)"


def test_no_note_without_a_shortfall() -> None:
    assert format_projected_end(NOW, 3600, 0) == "終了予定 16:00"
    assert format_projected_end(NOW, 3600, 20) == "終了予定 16:00"  # 30秒未満は数えない
