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
