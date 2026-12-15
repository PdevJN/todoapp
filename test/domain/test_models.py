from datetime import date, datetime, timedelta
from typing import Any

import pytest

from todoapp.domain.models import (
    Category,
    DoneFilter,
    ExecutionRecord,
    ScheduleType,
    TodoItem,
    can_carry_over,
    carry_over_target,
    expired_category_tooltip,
    has_ended,
    is_category_expired,
    is_done,
    is_due_today,
    is_skipped,
    matches_done_filter,
    today_estimate_seconds,
    validate_end_date,
)


def _item(schedule_type: ScheduleType, anchor_date: date) -> TodoItem:
    return TodoItem(name="test", schedule_type=schedule_type, anchor_date=anchor_date)


def test_daily_is_always_due() -> None:
    item = _item(ScheduleType.DAILY, date(2026, 1, 1))
    assert is_due_today(item, date(2026, 8, 30))


def test_weekly_is_due_on_same_weekday_only() -> None:
    anchor = date(2026, 8, 24)  # Monday
    item = _item(ScheduleType.WEEKLY, anchor)
    assert is_due_today(item, date(2026, 8, 31))  # next Monday
    assert not is_due_today(item, date(2026, 8, 30))  # Sunday


def test_monthly_is_due_on_same_day_only() -> None:
    anchor = date(2026, 1, 15)
    item = _item(ScheduleType.MONTHLY, anchor)
    assert is_due_today(item, date(2026, 8, 15))
    assert not is_due_today(item, date(2026, 8, 14))


def test_monthly_clamps_to_last_day_of_short_month() -> None:
    anchor = date(2026, 1, 31)
    item = _item(ScheduleType.MONTHLY, anchor)
    assert is_due_today(item, date(2026, 2, 28))


def test_monthly_is_not_due_the_day_after_the_clamped_day() -> None:
    # 境界値分析: 月末調整される側の上限境界(調整後の月末日の翌日=翌月1日)は対象外
    anchor = date(2026, 1, 31)
    item = _item(ScheduleType.MONTHLY, anchor)
    assert not is_due_today(item, date(2026, 3, 1))


def test_monthly_clamps_to_leap_day_in_leap_year() -> None:
    # 境界値分析: 基準日30日が閏年2月は29日(閏日)にクランプされ、
    # 平年のクランプ先(28日)とは異なる境界になることを確認する
    anchor = date(2026, 1, 30)
    item = _item(ScheduleType.MONTHLY, anchor)
    assert is_due_today(item, date(2028, 2, 29))
    assert not is_due_today(item, date(2028, 2, 28))


def test_weekly_is_due_exactly_one_week_later_across_year_boundary() -> None:
    # 境界値分析: 年またぎでも「同じ曜日」の判定が7日後の境界で成立することを確認する
    anchor = date(2025, 12, 29)
    item = _item(ScheduleType.WEEKLY, anchor)
    one_week_later = anchor + timedelta(days=7)
    assert one_week_later.year != anchor.year
    assert is_due_today(item, anchor)  # 基準日そのものも対象日になる
    assert is_due_today(item, one_week_later)
    assert not is_due_today(item, anchor + timedelta(days=1))
    assert not is_due_today(item, anchor + timedelta(days=6))


def test_one_time_is_due_only_on_anchor_date() -> None:
    anchor = date(2026, 8, 30)
    item = _item(ScheduleType.ONE_TIME, anchor)
    assert is_due_today(item, anchor)
    assert not is_due_today(item, date(2026, 8, 29))
    assert not is_due_today(item, date(2026, 8, 31))


def test_todo_item_dict_roundtrip() -> None:
    item = _item(ScheduleType.WEEKLY, date(2026, 8, 24))
    restored = TodoItem.from_dict(item.to_dict())
    assert restored == item


def test_execution_record_dict_roundtrip_preserves_id() -> None:
    record = ExecutionRecord(
        item_id="item-1",
        item_name="散歩",
        start_time=datetime(2026, 8, 30, 9, 0, 0),
        end_time=datetime(2026, 8, 30, 9, 10, 0),
    )
    restored = ExecutionRecord.from_dict(record.to_dict())
    assert restored == record


def test_execution_record_from_dict_assigns_id_when_missing() -> None:
    data = {
        "item_id": "item-1",
        "item_name": "散歩",
        "start_time": "2026-08-30T09:00:00",
        "end_time": None,
    }
    restored = ExecutionRecord.from_dict(data)
    assert restored.id


def test_category_dict_roundtrip() -> None:
    category = Category(name="仕事", kind="業務", expiry_date=date(2026, 12, 31), prj_code="PRJ-001")
    restored = Category.from_dict(category.to_dict())
    assert restored == category


def test_category_from_dict_assigns_id_when_missing() -> None:
    data = {"name": "仕事", "kind": "", "expiry_date": None}
    restored = Category.from_dict(data)
    assert restored.id
    assert restored.color
    assert restored.prj_code == ""


def test_is_category_expired_when_past_expiry_date() -> None:
    category = Category(name="仕事", expiry_date=date(2026, 1, 1))
    assert is_category_expired(category, date(2026, 1, 2))
    assert not is_category_expired(category, date(2025, 12, 31))


def test_is_category_expired_when_no_expiry_date() -> None:
    category = Category(name="仕事")
    assert not is_category_expired(category, date(2099, 1, 1))


def test_is_category_expired_on_the_expiry_date_itself_is_not_expired() -> None:
    # 境界値分析: 判定は`expiry_date < today`(厳密未満)のため、
    # 有効期限日当日はまだ「期限切れ」とはみなされない
    category = Category(name="仕事", expiry_date=date(2026, 1, 1))
    assert not is_category_expired(category, date(2026, 1, 1))


def test_expired_category_tooltip_shows_expiry_date() -> None:
    category = Category(name="仕事", expiry_date=date(2026, 1, 1))
    assert expired_category_tooltip(category) == "有効期限切れ(2026-01-01)"


def test_todo_item_done_date_roundtrip() -> None:
    item = _item(ScheduleType.DAILY, date(2026, 8, 24))
    item.done_date = date(2026, 8, 30)

    assert TodoItem.from_dict(item.to_dict()) == item


def test_todo_item_from_dict_without_done_date_is_not_done() -> None:
    data = _item(ScheduleType.DAILY, date(2026, 8, 24)).to_dict()
    del data["done_date"]

    assert TodoItem.from_dict(data).done_date is None


def test_item_without_done_date_is_not_done() -> None:
    for schedule_type in ScheduleType:
        assert is_done(_item(schedule_type, date(2026, 8, 30)), date(2026, 8, 30)) is False


def test_repeating_item_is_done_only_on_the_day_it_was_completed() -> None:
    for schedule_type in (ScheduleType.DAILY, ScheduleType.WEEKLY, ScheduleType.MONTHLY):
        item = _item(schedule_type, date(2026, 8, 30))
        item.done_date = date(2026, 8, 30)

        assert is_done(item, date(2026, 8, 30)) is True
        assert is_done(item, date(2026, 8, 31)) is False
        assert is_done(item, date(2026, 9, 6)) is False


def test_one_time_item_stays_done() -> None:
    item = _item(ScheduleType.ONE_TIME, date(2026, 8, 30))
    item.done_date = date(2026, 8, 30)

    assert is_done(item, date(2026, 8, 30)) is True
    assert is_done(item, date(2026, 9, 30)) is True


def test_matches_done_filter() -> None:
    today = date(2026, 8, 30)
    done_item = _item(ScheduleType.DAILY, today)
    done_item.done_date = today
    open_item = _item(ScheduleType.DAILY, today)

    assert matches_done_filter(open_item, today, DoneFilter.ACTIVE) is True
    assert matches_done_filter(done_item, today, DoneFilter.ACTIVE) is False
    assert matches_done_filter(open_item, today, DoneFilter.DONE) is False
    assert matches_done_filter(done_item, today, DoneFilter.DONE) is True
    assert matches_done_filter(open_item, today, DoneFilter.ALL) is True
    assert matches_done_filter(done_item, today, DoneFilter.ALL) is True


def test_weekly_is_not_due_before_anchor_date() -> None:
    # 境界値分析: 基準日当日は対象、基準日の1週間前(同じ曜日)は対象外
    anchor = date(2026, 8, 24)  # Monday
    item = _item(ScheduleType.WEEKLY, anchor)
    assert is_due_today(item, anchor)
    assert not is_due_today(item, date(2026, 8, 17))
    assert is_due_today(item, date(2026, 8, 31))


def test_monthly_is_not_due_before_anchor_date() -> None:
    # 境界値分析: 基準日当日は対象、基準日の前月の同じ日は対象外
    anchor = date(2026, 8, 15)
    item = _item(ScheduleType.MONTHLY, anchor)
    assert is_due_today(item, anchor)
    assert not is_due_today(item, date(2026, 7, 15))
    assert is_due_today(item, date(2026, 9, 15))


def test_monthly_clamped_day_before_anchor_date_is_not_due() -> None:
    # 月末調整でも、基準日より前の月は対象外(2/28は基準日1/31より後なので対象)
    anchor = date(2026, 3, 31)
    item = _item(ScheduleType.MONTHLY, anchor)
    assert not is_due_today(item, date(2026, 2, 28))
    assert is_due_today(item, date(2026, 4, 30))


def test_daily_is_due_even_before_anchor_date() -> None:
    # 毎日は基準日を使わない(編集フォームでも設定できない)
    item = _item(ScheduleType.DAILY, date(2026, 8, 30))
    assert is_due_today(item, date(2026, 1, 1))


def _estimate_item(hours: float, on: date | None) -> TodoItem:
    return TodoItem(
        name="設計",
        schedule_type=ScheduleType.DAILY,
        anchor_date=date(2026, 8, 30),
        today_estimate_hours=hours,
        today_estimate_date=on,
    )


def test_today_estimate_seconds_is_active_only_on_the_set_date() -> None:
    item = _estimate_item(1.5, date(2026, 8, 30))
    assert today_estimate_seconds(item, date(2026, 8, 30)) == 5400
    assert today_estimate_seconds(item, date(2026, 8, 31)) is None


def test_today_estimate_seconds_is_none_when_unset() -> None:
    assert today_estimate_seconds(_estimate_item(0.0, None), date(2026, 8, 30)) is None
    assert today_estimate_seconds(_estimate_item(0.0, date(2026, 8, 30)), date(2026, 8, 30)) is None


def test_today_estimate_seconds_rounds_to_seconds() -> None:
    item = _estimate_item(10 / 60, date(2026, 8, 30))
    assert today_estimate_seconds(item, date(2026, 8, 30)) == 600


def test_todo_item_roundtrips_today_estimate_and_loads_legacy_data() -> None:
    item = _estimate_item(1.5, date(2026, 8, 30))
    assert TodoItem.from_dict(item.to_dict()) == item
    legacy = {k: v for k, v in item.to_dict().items() if not k.startswith("today_estimate")}
    loaded = TodoItem.from_dict(legacy)
    assert loaded.today_estimate_hours == 0.0
    assert loaded.today_estimate_date is None


def test_validate_category_fields() -> None:
    from todoapp.domain.models import validate_category_fields

    assert validate_category_fields("仕事", "業務", "PRJ-001_a.b") is None
    assert validate_category_fields("あ" * 30) is None
    assert validate_category_fields("あ" * 31) is not None
    assert validate_category_fields(kind="あ" * 21) is not None
    assert validate_category_fields(prj_code="A" * 21) is not None
    assert validate_category_fields("a\tb") is not None
    assert validate_category_fields("a\nb") is not None
    assert validate_category_fields("a​b") is not None
    assert validate_category_fields(prj_code="PRJ 001") is not None
    assert validate_category_fields(prj_code="ＰＲＪ") is not None
    assert validate_category_fields(prj_code="") is None


def test_validate_item_name() -> None:
    from todoapp.domain.models import validate_item_name

    assert validate_item_name("資料作成") is None
    assert validate_item_name("あ" * 50) is None
    assert validate_item_name("あ" * 51) is not None
    assert validate_item_name("a\tb") is not None
    assert validate_item_name("a\nb") is not None
    assert validate_item_name("a​b") is not None


def test_undecided_item_round_trips_through_dict() -> None:
    item = _item(ScheduleType.UNDECIDED, date(2026, 8, 30))

    assert TodoItem.from_dict(item.to_dict()).schedule_type is ScheduleType.UNDECIDED
    assert item.to_dict()["schedule_type"] == "undecided"


def test_is_skipped_only_for_repeating_items_on_the_skipped_day() -> None:
    today = date(2026, 8, 30)
    for schedule_type in (ScheduleType.DAILY, ScheduleType.WEEKLY, ScheduleType.MONTHLY):
        item = _item(schedule_type, today)
        assert is_skipped(item, today) is False  # skip_dateなし

        item.skip_date = today
        assert is_skipped(item, today) is True
        assert is_skipped(item, today + timedelta(days=1)) is False  # 翌日は自動で解除
        assert is_skipped(item, today - timedelta(days=1)) is False


def test_non_repeating_items_are_never_skipped() -> None:
    today = date(2026, 8, 30)
    for schedule_type in (ScheduleType.ONE_TIME, ScheduleType.UNDECIDED):
        item = _item(schedule_type, today)
        item.skip_date = today

        assert is_skipped(item, today) is False


def test_matches_done_filter_with_skipped_items() -> None:
    today = date(2026, 8, 30)
    skipped = _item(ScheduleType.DAILY, today)
    skipped.skip_date = today
    open_item = _item(ScheduleType.DAILY, today)

    assert matches_done_filter(skipped, today, DoneFilter.ACTIVE) is False  # 未完了のみには出さない
    assert matches_done_filter(skipped, today, DoneFilter.DONE) is False
    assert matches_done_filter(skipped, today, DoneFilter.SKIPPED) is True
    assert matches_done_filter(skipped, today, DoneFilter.ALL) is True
    assert matches_done_filter(open_item, today, DoneFilter.SKIPPED) is False
    assert matches_done_filter(open_item, today, DoneFilter.ACTIVE) is True


def test_skip_date_round_trips_and_defaults_to_none() -> None:
    item = _item(ScheduleType.DAILY, date(2026, 8, 24))
    item.skip_date = date(2026, 8, 30)
    assert TodoItem.from_dict(item.to_dict()).skip_date == date(2026, 8, 30)

    data = item.to_dict()
    del data["skip_date"]
    assert TodoItem.from_dict(data).skip_date is None


_TODAY = date(2026, 8, 30)


def _carry_item(**kwargs: Any) -> TodoItem:
    kwargs.setdefault("schedule_type", ScheduleType.ONE_TIME)
    kwargs.setdefault("anchor_date", _TODAY)
    kwargs.setdefault("estimate_hours", 2.0)
    return TodoItem(name="資料作成", **kwargs)


def test_can_carry_over_for_unfinished_one_time_item_with_remaining_estimate() -> None:
    assert can_carry_over(_carry_item(), _TODAY, remaining_seconds=600) is True


def test_can_carry_over_is_false_when_estimate_is_used_up_or_unset() -> None:
    assert can_carry_over(_carry_item(), _TODAY, remaining_seconds=0) is False
    assert can_carry_over(_carry_item(estimate_hours=0.0), _TODAY, remaining_seconds=0) is False


def test_can_carry_over_is_false_when_done() -> None:
    assert can_carry_over(_carry_item(done_date=_TODAY), _TODAY, remaining_seconds=600) is False


@pytest.mark.parametrize(
    "schedule_type",
    [ScheduleType.DAILY, ScheduleType.WEEKLY, ScheduleType.MONTHLY, ScheduleType.UNDECIDED],
)
def test_can_carry_over_is_false_for_other_schedules(schedule_type: ScheduleType) -> None:
    assert can_carry_over(_carry_item(schedule_type=schedule_type), _TODAY, remaining_seconds=600) is False


def test_can_carry_over_is_false_for_future_anchor_and_true_for_past_anchor() -> None:
    assert can_carry_over(_carry_item(anchor_date=_TODAY + timedelta(days=1)), _TODAY, 600) is False
    assert can_carry_over(_carry_item(anchor_date=_TODAY - timedelta(days=1)), _TODAY, 600) is True


def test_carry_over_target_is_today_for_past_anchor_and_next_workday_for_today_anchor() -> None:
    next_workday = _TODAY + timedelta(days=3)
    assert carry_over_target(_carry_item(anchor_date=_TODAY - timedelta(days=3)), _TODAY, next_workday) == _TODAY
    assert carry_over_target(_carry_item(anchor_date=_TODAY), _TODAY, next_workday) == next_workday


def test_carried_from_round_trips_and_defaults_to_none_for_legacy_data() -> None:
    item = _carry_item(carried_from=date(2026, 8, 28))
    assert TodoItem.from_dict(item.to_dict()) == item
    assert item.to_dict()["carried_from"] == "2026-08-28"
    legacy = {k: v for k, v in item.to_dict().items() if k != "carried_from"}
    assert TodoItem.from_dict(legacy).carried_from is None
    assert _carry_item().to_dict()["carried_from"] is None


# 終了日(繰り返しのアイテムの実行対象の終わり)


@pytest.mark.parametrize("schedule_type", [ScheduleType.DAILY, ScheduleType.WEEKLY, ScheduleType.MONTHLY])
def test_repeating_item_is_due_through_its_end_date_and_not_after(schedule_type: ScheduleType) -> None:
    anchor = date(2026, 8, 3)  # 月曜
    end = date(2026, 9, 3)
    item = TodoItem(name="t", schedule_type=schedule_type, anchor_date=anchor, end_date=end)
    # 終了日当日は対象(週次は木曜、月次は3日なので、終了日がちょうど実行日になる日を選ぶ)
    last_due = {ScheduleType.DAILY: end, ScheduleType.WEEKLY: date(2026, 8, 31), ScheduleType.MONTHLY: end}[schedule_type]
    assert is_due_today(item, last_due)
    after = {ScheduleType.DAILY: end + timedelta(days=1), ScheduleType.WEEKLY: date(2026, 9, 7), ScheduleType.MONTHLY: date(2026, 10, 3)}[schedule_type]
    assert not is_due_today(item, after)
    assert has_ended(item, end + timedelta(days=1))
    assert not has_ended(item, end)


def test_end_date_is_ignored_for_one_time_and_undecided() -> None:
    one_time = TodoItem(name="t", schedule_type=ScheduleType.ONE_TIME, anchor_date=_TODAY, end_date=_TODAY - timedelta(days=1))
    assert is_due_today(one_time, _TODAY)
    assert not has_ended(one_time, _TODAY)
    undecided = TodoItem(name="t", schedule_type=ScheduleType.UNDECIDED, anchor_date=_TODAY, end_date=_TODAY - timedelta(days=1))
    assert not has_ended(undecided, _TODAY)


def test_item_without_end_date_never_ends() -> None:
    item = TodoItem(name="t", schedule_type=ScheduleType.DAILY, anchor_date=_TODAY)
    assert not has_ended(item, date(2099, 1, 1))
    assert is_due_today(item, date(2099, 1, 1))


def test_end_date_round_trips_and_defaults_to_none_for_legacy_data() -> None:
    item = TodoItem(name="t", schedule_type=ScheduleType.DAILY, anchor_date=_TODAY, end_date=date(2026, 12, 31))
    assert item.to_dict()["end_date"] == "2026-12-31"
    assert TodoItem.from_dict(item.to_dict()) == item
    legacy = {k: v for k, v in item.to_dict().items() if k != "end_date"}
    assert TodoItem.from_dict(legacy).end_date is None


def test_validate_end_date() -> None:
    anchor = date(2026, 8, 10)
    assert validate_end_date(ScheduleType.WEEKLY, anchor, None) is None
    assert validate_end_date(ScheduleType.WEEKLY, anchor, anchor) is None
    assert validate_end_date(ScheduleType.MONTHLY, anchor, anchor - timedelta(days=1)) == "終了日は基準日以降の日付にしてください"
    assert validate_end_date(ScheduleType.WEEKLY, anchor, anchor - timedelta(days=1)) is not None
    # 毎日は基準日を使わないため、過去の終了日も許す(すぐに終わらせる場合)
    assert validate_end_date(ScheduleType.DAILY, anchor, anchor - timedelta(days=30)) is None
    # 当日・未定は終了日を持たない
    assert validate_end_date(ScheduleType.ONE_TIME, anchor, anchor + timedelta(days=1)) == "終了日は繰り返し(毎日・週次・月次)のアイテムだけに設定できます"
