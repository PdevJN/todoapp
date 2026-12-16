"""毎回の見積り(繰り返しアイテムの、対象日ごとに入る本日の見積り)。"""

from __future__ import annotations

from datetime import date

import pytest

from todoapp.domain.models import ScheduleType, TodoItem, needs_estimate

TODAY = date(2026, 8, 30)


def _item(**kwargs: object) -> TodoItem:
    base: dict[str, object] = {"name": "メール確認", "schedule_type": ScheduleType.DAILY, "anchor_date": TODAY}
    base.update(kwargs)
    return TodoItem(**base)  # type: ignore[arg-type]


# --- 保存 ---------------------------------------------------------------------------------


def test_daily_estimate_is_saved_only_when_positive() -> None:
    assert "daily_estimate_hours" not in _item().to_dict()
    assert _item(daily_estimate_hours=0.5).to_dict()["daily_estimate_hours"] == 0.5


def test_daily_estimate_round_trips() -> None:
    assert TodoItem.from_dict(_item(daily_estimate_hours=0.5).to_dict()).daily_estimate_hours == 0.5


@pytest.mark.parametrize("bad", [None, "0.5", True, -1, 0, float("nan"), float("inf")])
def test_missing_or_invalid_daily_estimate_is_read_as_zero(bad: object) -> None:
    data = _item().to_dict()
    if bad is not None:
        data["daily_estimate_hours"] = bad

    assert TodoItem.from_dict(data).daily_estimate_hours == 0.0


# --- 見積りなし -----------------------------------------------------------------------------


def test_item_with_daily_estimate_does_not_need_an_estimate() -> None:
    assert needs_estimate(_item(daily_estimate_hours=0.5), TODAY) is False


def test_cleared_today_with_daily_estimate_still_does_not_need_one() -> None:
    item = _item(daily_estimate_hours=0.5, today_estimate_hours=0.0, today_estimate_date=TODAY)

    assert needs_estimate(item, TODAY) is False
