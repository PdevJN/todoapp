"""繰り返しアイテムを稼働日だけ表示する(判定と保存)。"""

from __future__ import annotations

from datetime import date

import pytest

from todoapp.domain.models import ScheduleType, TodoItem, is_due_today, next_due_dates

SAT = date(2026, 12, 19)  # 土曜
SUN = date(2026, 12, 20)
MON = date(2026, 12, 21)


def _weekday_only(day: date) -> bool:
    return day.weekday() < 5


def _item(schedule_type: ScheduleType = ScheduleType.DAILY, anchor: date = date(2026, 12, 1), **kwargs: object) -> TodoItem:
    return TodoItem(name="x", schedule_type=schedule_type, anchor_date=anchor, **kwargs)  # type: ignore[arg-type]


# --- 保存 ---------------------------------------------------------------------------------


def test_workdays_only_is_saved_only_when_on() -> None:
    assert "workdays_only" not in _item().to_dict()
    assert _item(workdays_only=True).to_dict()["workdays_only"] is True


def test_workdays_only_round_trips() -> None:
    assert TodoItem.from_dict(_item(workdays_only=True).to_dict()).workdays_only is True


@pytest.mark.parametrize("bad", [None, "true", 1, "yes"])
def test_missing_or_invalid_workdays_only_is_read_as_off(bad: object) -> None:
    data = _item().to_dict()
    if bad is not None:
        data["workdays_only"] = bad

    assert TodoItem.from_dict(data).workdays_only is False


# --- 判定 ---------------------------------------------------------------------------------


def test_on_item_is_not_due_on_a_non_workday() -> None:
    item = _item(workdays_only=True)

    assert is_due_today(item, SAT, is_workday=False) is False
    assert is_due_today(item, MON, is_workday=True) is True


def test_off_item_ignores_the_workday() -> None:
    assert is_due_today(_item(), SAT, is_workday=False) is True


def test_default_is_workday_keeps_the_old_result() -> None:
    assert is_due_today(_item(workdays_only=True), SAT) is True


def test_one_time_and_undecided_are_unchanged() -> None:
    one_time = _item(ScheduleType.ONE_TIME, SAT, workdays_only=True)
    undecided = _item(ScheduleType.UNDECIDED, SAT, workdays_only=True)

    assert is_due_today(one_time, SAT, is_workday=False) is True  # 当日は対象外(保存時にFalseへ揃えるが、判定でも見ない)
    assert is_due_today(undecided, SAT, is_workday=True) is False


def test_every_other_day_counts_calendar_days_and_skips_the_holiday_hit() -> None:
    # 基準日12/17(木)から隔日: 12/17・19(土)・21(月)…。土曜の回は出さず、次は暦日どおり月曜
    item = _item(ScheduleType.DAILY, date(2026, 12, 17), interval=2, workdays_only=True)

    assert is_due_today(item, SAT, is_workday=False) is False
    assert is_due_today(item, date(2026, 12, 20), is_workday=False) is False
    assert is_due_today(item, MON, is_workday=True) is True


def test_monthly_on_a_saturday_is_not_moved() -> None:
    # 毎月19日。2026-12-19は土曜なので出さず、前後(18日・21日)にもずらさない
    item = _item(ScheduleType.MONTHLY, date(2026, 11, 19), workdays_only=True)

    assert is_due_today(item, SAT, is_workday=False) is False
    assert is_due_today(item, date(2026, 12, 18), is_workday=True) is False
    assert is_due_today(item, MON, is_workday=True) is False


# --- 次の対象日 -----------------------------------------------------------------------------


def test_next_due_dates_skips_non_workdays() -> None:
    item = _item(workdays_only=True)

    assert next_due_dates(item, date(2026, 12, 18), 3, _weekday_only) == [date(2026, 12, 18), MON, date(2026, 12, 22)]


def test_next_due_dates_without_a_predicate_treats_every_day_as_a_workday() -> None:
    item = _item(workdays_only=True)

    assert next_due_dates(item, date(2026, 12, 18), 2) == [date(2026, 12, 18), SAT]


# --- サービス -----------------------------------------------------------------------------


def _service_with(*items: TodoItem):  # type: ignore[no-untyped-def]
    from test.domain.test_service import _service

    service, _, _ = _service()
    for item in items:
        service._data.items.append(item)  # 判定だけを見るため直接入れる
    return service


def test_items_due_today_hides_on_items_on_weekends() -> None:
    on = _item(workdays_only=True)
    off = _item()
    service = _service_with(on, off)

    assert service.items_due_today(SAT) == [off]
    assert service.items_due_today(MON) == [on, off]


def test_holidays_are_not_workdays_after_set_holidays() -> None:
    on = _item(workdays_only=True)
    service = _service_with(on)
    holiday = date(2026, 12, 22)  # 火曜を祝日にする

    assert service.items_due_today(holiday) == [on]  # 祝日データが無い間は土日だけ除く
    service.set_holidays({holiday: "テストの日"})
    assert service.items_due_today(holiday) == []
    assert service.is_workday(holiday) is False


def test_workday_override_wins_over_the_weekend() -> None:
    on = _item(workdays_only=True)
    service = _service_with(on)
    service.set_workday(SAT, True, {})  # 格子で土曜を稼働日にする

    assert service.items_due_today(SAT) == [on]
    service.set_workday(MON, False, {})  # 平日をオフにする
    assert service.items_due_today(MON) == []


def test_set_item_workdays_only_saves_and_undoes() -> None:
    from test.domain.test_service import _service

    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, date(2026, 12, 1))

    service.set_item_workdays_only(item.id, True)

    assert item.workdays_only is True
    service.undo()
    assert service.items[0].workdays_only is False


def test_set_item_workdays_only_is_off_for_non_repeating_items() -> None:
    from test.domain.test_service import _service

    service, _, _ = _service()
    one_time = service.add_item("当日", ScheduleType.ONE_TIME, date(2026, 12, 1))

    service.set_item_workdays_only(one_time.id, True)

    assert one_time.workdays_only is False
