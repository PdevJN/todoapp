"""実績からの本日の見積りの提案(サービス: 実績の集め方)。"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from test.domain.test_service import _service
from todoapp.domain.models import ExecutionRecord, ScheduleType, TodoItem
from todoapp.domain.service import TodoService

TODAY = date(2026, 8, 30)
M = 60


def _record(
    service: TodoService, item: TodoItem, day: date, start: time, minutes: float, **kwargs: object
) -> ExecutionRecord:
    begin = datetime.combine(day, start)
    record = ExecutionRecord(
        item_id=item.id, item_name=item.name, start_time=begin, end_time=begin + timedelta(minutes=minutes), **kwargs  # type: ignore[arg-type]
    )
    service.records.append(record)
    return record


def _ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def test_sums_each_day_and_returns_newest_first() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(3), time(9), 30)
    _record(service, item, _ago(1), time(9), 20)
    _record(service, item, _ago(1), time(15), 25)  # 同じ日の2つ目の記録は足す

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(1), 45 * M), (_ago(3), 30 * M)]


def test_excludes_today_and_the_running_record() -> None:
    service, _, clock = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, TODAY, time(7), 60)
    service.start(item.id)
    clock.advance(600)

    assert service.daily_actuals_before(item.id, TODAY) == []
    assert service.today_estimate_suggestion(item.id, TODAY) is None  # 今日しか実績が無い


def test_does_not_mix_another_item_with_the_same_name() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    other = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(1), time(9), 10)
    _record(service, other, _ago(1), time(10), 50)
    _record(service, other, _ago(2), time(10), 50)

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(1), 10 * M)]


def test_split_records_at_midnight_go_to_each_day() -> None:
    service, _, _ = _service()
    item = service.add_item("夜間作業", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(2), time(23, 30), 30)  # 0:00で分割済みの前半
    _record(service, item, _ago(1), time(0), 15)  # 後半

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(1), 15 * M), (_ago(2), 30 * M)]


def test_includes_records_reassigned_from_an_interrupt() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(1), time(9), 40, from_interrupt=True)

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(1), 40 * M)]


def test_zero_second_days_are_not_counted() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(1), time(9), 0)
    _record(service, item, _ago(2), time(9), 30)

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(2), 30 * M)]


def test_suggestion_combines_the_actuals() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    for days, minutes in ((1, 40), (2, 50), (3, 47)):
        _record(service, item, _ago(days), time(9), minutes)

    suggestion = service.today_estimate_suggestion(item.id, TODAY)

    assert suggestion is not None
    assert suggestion.seconds == 45 * M  # 中央値47分 → 45分
    assert [day for day, _ in suggestion.samples] == [_ago(1), _ago(2), _ago(3)]


def test_no_suggestion_without_actuals() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))

    assert service.today_estimate_suggestion(item.id, TODAY) is None


def test_divider_and_undecided_items_still_get_a_suggestion() -> None:
    """区切り・未定で保存済みでも、フォームで通常に戻せば出せるよう推奨値は返す(隠すのはフォーム側)。"""
    service, _, _ = _service()
    divider = service.add_item("昼食", ScheduleType.DAILY, _ago(10))
    _record(service, divider, _ago(1), time(12), 60)
    service.set_item_divider(divider.id, "#ff9800")
    undecided = service.add_item("いつか", ScheduleType.UNDECIDED, _ago(10))
    _record(service, undecided, _ago(1), time(9), 30)

    assert service.today_estimate_suggestion(divider.id, TODAY) is not None
    assert service.today_estimate_suggestion(undecided.id, TODAY) is not None


def test_no_suggestion_for_a_missing_item() -> None:
    service, _, _ = _service()

    assert service.today_estimate_suggestion("missing", TODAY) is None


def test_running_record_across_midnight_counts_only_until_midnight() -> None:
    service, _, clock = _service()  # 時計は TODAY 9:00
    item = service.add_item("夜間作業", ScheduleType.DAILY, _ago(10))
    # 0:00の分割がまだ走っていない、前日23:30開始の実行中の記録
    service.records.append(
        ExecutionRecord(item_id=item.id, item_name=item.name, start_time=datetime.combine(_ago(1), time(23, 30)))
    )

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(1), 30 * M)]


def test_one_time_item_carried_over_gets_a_suggestion() -> None:
    service, _, _ = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, _ago(2))
    _record(service, item, _ago(2), time(9), 60)

    suggestion = service.today_estimate_suggestion(item.id, TODAY)

    assert suggestion is not None
    assert suggestion.seconds == 60 * M


def test_unknown_item_gives_none() -> None:
    service, _, _ = _service()

    assert service.today_estimate_suggestion("missing", TODAY) is None
