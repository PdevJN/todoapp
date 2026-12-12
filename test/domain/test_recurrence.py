from __future__ import annotations

from datetime import date

import pytest

from todoapp.domain.models import (
    NthWeekday,
    ScheduleType,
    TodoItem,
    is_due_today,
    nth_weekday_of_month,
    validate_schedule_interval,
)

MON, WED, FRI = 0, 2, 4


def _item(
    schedule_type: ScheduleType,
    anchor: date,
    interval: int = 1,
    nth_weekday: NthWeekday | None = None,
) -> TodoItem:
    return TodoItem(
        name="x", schedule_type=schedule_type, anchor_date=anchor, interval=interval, nth_weekday=nth_weekday
    )


# --- データ ---------------------------------------------------------------------------


def test_defaults_are_not_saved() -> None:
    data = _item(ScheduleType.WEEKLY, date(2026, 12, 7)).to_dict()

    assert "interval" not in data
    assert "nth_weekday" not in data


def test_interval_and_nth_weekday_round_trip() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 1), 2, NthWeekday(2, WED))

    restored = TodoItem.from_dict(item.to_dict())

    assert restored.interval == 2
    assert restored.nth_weekday == NthWeekday(2, WED)


@pytest.mark.parametrize("bad", [0, 100, -1, "2", 2.5, True, None])
def test_invalid_saved_interval_is_read_as_one(bad: object) -> None:
    data = _item(ScheduleType.WEEKLY, date(2026, 12, 7)).to_dict()
    data["interval"] = bad

    assert TodoItem.from_dict(data).interval == 1


@pytest.mark.parametrize(
    "bad",
    [{"nth": 0, "weekday": 1}, {"nth": 5, "weekday": 1}, {"nth": 2, "weekday": 7}, {"nth": "2", "weekday": 1}, "x", {}],
)
def test_invalid_saved_nth_weekday_is_read_as_unset(bad: object) -> None:
    data = _item(ScheduleType.MONTHLY, date(2026, 12, 1)).to_dict()
    data["nth_weekday"] = bad

    assert TodoItem.from_dict(data).nth_weekday is None


# --- nth_weekday_of_month ---------------------------------------------------------------


def test_nth_weekday_of_month() -> None:
    assert nth_weekday_of_month(2026, 12, 2, WED) == date(2026, 12, 9)
    assert nth_weekday_of_month(2026, 12, 1, MON) == date(2026, 12, 7)
    assert nth_weekday_of_month(2026, 12, 4, WED) == date(2026, 12, 23)


def test_last_weekday_differs_from_fourth_when_the_month_has_five() -> None:
    # 2026年12月は水曜が2・9・16・23・30日の5回
    assert nth_weekday_of_month(2026, 12, 4, WED) == date(2026, 12, 23)
    assert nth_weekday_of_month(2026, 12, -1, WED) == date(2026, 12, 30)
    # 2026年2月は金曜が6・13・20・27日の4回
    assert nth_weekday_of_month(2026, 2, -1, FRI) == date(2026, 2, 27)


# --- 毎日 ---------------------------------------------------------------------------------


def test_daily_interval_one_ignores_the_anchor() -> None:
    item = _item(ScheduleType.DAILY, date(2026, 12, 20))

    assert is_due_today(item, date(2026, 12, 1))


def test_every_other_day_counts_from_the_anchor() -> None:
    item = _item(ScheduleType.DAILY, date(2026, 12, 10), 2)

    assert is_due_today(item, date(2026, 12, 10))
    assert not is_due_today(item, date(2026, 12, 11))
    assert is_due_today(item, date(2026, 12, 12))
    assert is_due_today(item, date(2027, 1, 1))  # 年をまたいでも数える(22日後)
    assert not is_due_today(item, date(2026, 12, 8))  # 基準日より前


# --- 週次 ---------------------------------------------------------------------------------


def test_every_other_week_is_due_on_the_anchor_weekday_every_second_week() -> None:
    item = _item(ScheduleType.WEEKLY, date(2026, 12, 7), 2)  # 月曜

    assert is_due_today(item, date(2026, 12, 7))
    assert not is_due_today(item, date(2026, 12, 14))
    assert is_due_today(item, date(2026, 12, 21))
    assert not is_due_today(item, date(2026, 12, 22))  # 曜日が違う
    assert not is_due_today(item, date(2026, 11, 23))  # 基準日より前


def test_every_third_week() -> None:
    item = _item(ScheduleType.WEEKLY, date(2026, 12, 7), 3)

    assert is_due_today(item, date(2026, 12, 28))
    assert not is_due_today(item, date(2026, 12, 21))


# --- 月次(日付指定) ---------------------------------------------------------------------


def test_every_other_month_skips_the_months_between() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 10, 15), 2)

    assert is_due_today(item, date(2026, 10, 15))
    assert not is_due_today(item, date(2026, 11, 15))
    assert is_due_today(item, date(2026, 12, 15))
    assert is_due_today(item, date(2027, 2, 15))  # 年をまたぐ


def test_monthly_interval_clamps_to_the_end_of_short_months() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 31), 2)

    assert is_due_today(item, date(2027, 2, 28))
    assert not is_due_today(item, date(2027, 2, 27))
    leap = _item(ScheduleType.MONTHLY, date(2027, 12, 31), 2)
    assert is_due_today(leap, date(2028, 2, 29))  # うるう年


# --- 月次(第N曜日) -----------------------------------------------------------------------


def test_second_wednesday_every_month() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 1), 1, NthWeekday(2, WED))

    assert is_due_today(item, date(2026, 12, 9))
    assert not is_due_today(item, date(2026, 12, 16))
    assert is_due_today(item, date(2027, 1, 13))


def test_nth_weekday_in_the_anchor_month_before_the_anchor_is_skipped() -> None:
    # 基準日が12/10なので、その月の第2水曜(12/9)は対象外。翌月から数える
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 10), 1, NthWeekday(2, WED))

    assert not is_due_today(item, date(2026, 12, 9))
    assert is_due_today(item, date(2027, 1, 13))


def test_last_friday_with_a_two_month_interval() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 1), 2, NthWeekday(-1, FRI))

    assert is_due_today(item, date(2026, 12, 25))
    assert not is_due_today(item, date(2027, 1, 29))
    assert is_due_today(item, date(2027, 2, 26))


def test_end_date_and_undecided_still_apply() -> None:
    item = _item(ScheduleType.WEEKLY, date(2026, 12, 7), 2)
    item.end_date = date(2026, 12, 20)

    assert is_due_today(item, date(2026, 12, 7))
    assert not is_due_today(item, date(2027, 1, 4))
    undecided = _item(ScheduleType.UNDECIDED, date(2026, 12, 7))
    assert not is_due_today(undecided, date(2026, 12, 7))


# --- 検証 ---------------------------------------------------------------------------------


def test_validate_schedule_interval() -> None:
    weekly = ScheduleType.WEEKLY
    assert validate_schedule_interval(weekly, 2, None) is None
    assert validate_schedule_interval(weekly, 0, None) is not None
    assert validate_schedule_interval(weekly, 100, None) is not None
    assert validate_schedule_interval(ScheduleType.ONE_TIME, 2, None) is not None
    assert validate_schedule_interval(ScheduleType.UNDECIDED, 2, None) is not None
    assert validate_schedule_interval(ScheduleType.ONE_TIME, 1, None) is None


def test_validate_nth_weekday_only_for_monthly() -> None:
    nth = NthWeekday(2, WED)
    assert validate_schedule_interval(ScheduleType.MONTHLY, 1, nth) is None
    assert validate_schedule_interval(ScheduleType.WEEKLY, 1, nth) is not None
    assert validate_schedule_interval(ScheduleType.MONTHLY, 1, NthWeekday(5, WED)) is not None
    assert validate_schedule_interval(ScheduleType.MONTHLY, 1, NthWeekday(2, 7)) is not None


# --- サービス -----------------------------------------------------------------------------


def test_set_item_recurrence_saves_and_undoes() -> None:
    from test.domain.test_service import _service

    service, _, _ = _service()
    item = service.add_item("定例", ScheduleType.MONTHLY, date(2026, 12, 1))

    service.set_item_recurrence(item.id, 2, NthWeekday(2, WED))

    assert (item.interval, item.nth_weekday) == (2, NthWeekday(2, WED))
    service.undo()
    assert (service.items[0].interval, service.items[0].nth_weekday) == (1, None)


def test_set_item_recurrence_normalizes_for_the_schedule() -> None:
    from test.domain.test_service import _service

    service, _, _ = _service()
    weekly = service.add_item("週", ScheduleType.WEEKLY, date(2026, 12, 7))
    one_time = service.add_item("当日", ScheduleType.ONE_TIME, date(2026, 12, 7))

    service.set_item_recurrence(weekly.id, 2, NthWeekday(2, WED))  # 月次以外は第N曜日を持たない
    service.set_item_recurrence(one_time.id, 3, None)  # 当日は間隔を持たない

    assert (weekly.interval, weekly.nth_weekday) == (2, None)
    assert one_time.interval == 1


# --- 次の対象日 -----------------------------------------------------------------------------


def test_next_due_dates_lists_upcoming_dates_including_the_start_day() -> None:
    from todoapp.domain.models import next_due_dates

    item = _item(ScheduleType.WEEKLY, date(2026, 12, 14), 2)  # 月曜・隔週

    assert next_due_dates(item, date(2026, 12, 13), 3) == [date(2026, 12, 14), date(2026, 12, 28), date(2027, 1, 11)]
    assert next_due_dates(item, date(2026, 12, 14), 1) == [date(2026, 12, 14)]


def test_next_due_dates_skips_the_week_off_the_cycle() -> None:
    from todoapp.domain.models import next_due_dates

    item = _item(ScheduleType.WEEKLY, date(2026, 12, 7), 2)

    assert next_due_dates(item, date(2026, 12, 13), 2) == [date(2026, 12, 21), date(2027, 1, 4)]


def test_next_due_dates_respects_the_end_date_and_may_be_shorter() -> None:
    from todoapp.domain.models import next_due_dates

    item = _item(ScheduleType.WEEKLY, date(2026, 12, 7), 2)
    item.end_date = date(2026, 12, 31)

    assert next_due_dates(item, date(2026, 12, 13), 3) == [date(2026, 12, 21)]


def test_next_due_dates_is_empty_for_undecided_and_far_cycles_are_found() -> None:
    from todoapp.domain.models import next_due_dates

    assert next_due_dates(_item(ScheduleType.UNDECIDED, date(2026, 12, 7)), date(2026, 12, 13), 3) == []
    yearly_like = _item(ScheduleType.MONTHLY, date(2027, 6, 1), 12)  # 基準日が先の月次
    assert next_due_dates(yearly_like, date(2026, 12, 13), 1) == [date(2027, 6, 1)]
