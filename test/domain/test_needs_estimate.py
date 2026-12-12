from __future__ import annotations

from datetime import date, timedelta

from todoapp.domain.models import ScheduleType, TodoItem, needs_estimate

TODAY = date(2026, 12, 14)


def _item(**kwargs: object) -> TodoItem:
    base: dict[str, object] = {"name": "作業", "schedule_type": ScheduleType.DAILY, "anchor_date": TODAY}
    base.update(kwargs)
    return TodoItem(**base)  # type: ignore[arg-type]


def test_item_without_estimate_needs_one() -> None:
    assert needs_estimate(_item(), TODAY) is True


def test_item_with_estimate_does_not_need_one() -> None:
    assert needs_estimate(_item(estimate_hours=0.5), TODAY) is False


def test_done_item_is_excluded() -> None:
    assert needs_estimate(_item(schedule_type=ScheduleType.ONE_TIME, done_date=TODAY), TODAY) is False


def test_skipped_item_is_excluded() -> None:
    assert needs_estimate(_item(skip_date=TODAY), TODAY) is False


def test_divider_is_excluded() -> None:
    assert needs_estimate(_item(divider_color="#ffe082"), TODAY) is False


def test_undecided_item_is_excluded() -> None:
    assert needs_estimate(_item(schedule_type=ScheduleType.UNDECIDED), TODAY) is False


def test_ended_item_is_excluded() -> None:
    assert needs_estimate(_item(end_date=TODAY - timedelta(days=1)), TODAY) is False


def test_item_with_today_estimate_does_not_need_one() -> None:
    assert needs_estimate(_item(today_estimate_hours=1.0, today_estimate_date=TODAY), TODAY) is False


def test_expired_today_estimate_still_needs_one() -> None:
    yesterday = TODAY - timedelta(days=1)
    assert needs_estimate(_item(today_estimate_hours=1.0, today_estimate_date=yesterday), TODAY) is True
