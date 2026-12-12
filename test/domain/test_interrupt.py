from datetime import date, datetime, timedelta

import pytest

from todoapp.domain.models import DEFAULT_INTERRUPT_KINDS, AppData, ExecutionRecord, ScheduleType
from todoapp.domain.service import TodoService

START = datetime(2026, 12, 12, 9, 0, 0)
TODAY = date(2026, 12, 12)


def test_default_kinds() -> None:
    assert DEFAULT_INTERRUPT_KINDS == ("会議", "仕事", "調整", "会話")


def test_interrupt_kind_round_trips() -> None:
    record = ExecutionRecord(item_id="manual:x", item_name="会議", start_time=START, manual=True, interrupt_kind="会議")

    data = record.to_dict()

    assert data["interrupt_kind"] == "会議"
    assert ExecutionRecord.from_dict(data).interrupt_kind == "会議"


def test_unclassified_kind_is_kept_and_none_is_not_written() -> None:
    unclassified = ExecutionRecord(item_id="manual:x", item_name="割り込み", start_time=START, manual=True, interrupt_kind="")
    plain = ExecutionRecord(item_id="a", item_name="a", start_time=START)

    assert ExecutionRecord.from_dict(unclassified.to_dict()).interrupt_kind == ""
    assert "interrupt_kind" not in plain.to_dict()


def test_legacy_record_reads_as_not_an_interrupt() -> None:
    data = ExecutionRecord(item_id="a", item_name="a", start_time=START).to_dict()

    assert ExecutionRecord.from_dict(data).interrupt_kind is None


def test_non_string_kind_reads_as_not_an_interrupt() -> None:
    data = ExecutionRecord(item_id="a", item_name="a", start_time=START).to_dict()
    invalid: object
    for invalid in (3, [], {}, True):
        data["interrupt_kind"] = invalid
        assert ExecutionRecord.from_dict(data).interrupt_kind is None


class _Repository:
    def load(self) -> AppData:
        return AppData(items=[], records=[])

    def save(self, data: AppData) -> None:
        pass


class _Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _service(now: datetime = datetime(2026, 12, 12, 10, 0, 0)) -> tuple[TodoService, _Clock]:
    clock = _Clock(now)
    return TodoService(_Repository(), clock=clock), clock


def test_start_interrupt_creates_a_running_manual_record() -> None:
    service, _ = _service()

    record = service.start_interrupt()

    assert service.running_record() is record
    assert (record.manual, record.interrupt_kind, record.item_name) == (True, "", "割り込み")
    assert record.item_id == f"manual:{record.id}"
    assert service.is_interrupt_running()


def test_start_interrupt_stops_the_running_item() -> None:
    service, clock = _service()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start(item.id)
    clock.now = datetime(2026, 12, 12, 10, 30, 0)

    service.start_interrupt()

    stopped = next(r for r in service.records if r.item_id == item.id)
    assert stopped.end_time == datetime(2026, 12, 12, 10, 30, 0)


def test_stop_interrupt_stops_and_returns_the_record() -> None:
    service, clock = _service()
    started = service.start_interrupt()
    clock.now = datetime(2026, 12, 12, 10, 20, 0)

    stopped = service.stop_interrupt()

    assert stopped is started
    assert started.end_time == datetime(2026, 12, 12, 10, 20, 0)
    assert service.running_record() is None
    assert not service.is_interrupt_running()


def test_stop_interrupt_does_nothing_for_a_running_item() -> None:
    service, _ = _service()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start(item.id)

    assert service.stop_interrupt() is None
    assert service.running_record() is not None


def test_starting_an_item_stops_the_interrupt_and_leaves_it_unclassified() -> None:
    service, _ = _service()
    interrupt = service.start_interrupt()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)

    service.start(item.id)

    assert interrupt.end_time is not None
    assert interrupt.interrupt_kind == ""


def test_set_interrupt_kind_renames_the_record() -> None:
    service, _ = _service()
    record = service.start_interrupt()
    service.stop_interrupt()

    service.set_interrupt_kind(record.id, "会議")

    assert (record.interrupt_kind, record.item_name) == ("会議", "会議")


def test_set_interrupt_kind_sets_and_clears_the_category() -> None:
    service, _ = _service()
    category = service.add_category("開発")
    record = service.start_interrupt()
    service.stop_interrupt()

    service.set_interrupt_kind(record.id, "会議", category.id)
    assert record.category_id == category.id
    assert service.category_for_record(record) is category

    service.set_interrupt_kind(record.id, "会議")  # カテゴリを指定しなければ未定に戻す
    assert record.category_id is None


def test_set_interrupt_kind_rejects_an_unknown_category() -> None:
    service, _ = _service()
    record = service.start_interrupt()
    service.stop_interrupt()

    with pytest.raises(KeyError):
        service.set_interrupt_kind(record.id, "会議", "missing")
    assert record.interrupt_kind == ""  # 失敗したら変更しない


def test_set_interrupt_kind_rejects_running_and_non_interrupt_records() -> None:
    service, _ = _service()
    running = service.start_interrupt()
    with pytest.raises(ValueError):
        service.set_interrupt_kind(running.id, "会議")
    service.stop_interrupt()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start(item.id)
    service.stop_running()
    normal = next(r for r in service.records if r.item_id == item.id)
    with pytest.raises(ValueError):
        service.set_interrupt_kind(normal.id, "会議")


def test_assign_interrupt_to_item_moves_the_time_into_the_item() -> None:
    service, clock = _service()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    record = service.start_interrupt()
    clock.now = datetime(2026, 12, 12, 11, 0, 0)
    service.stop_interrupt()

    service.assign_interrupt_to_item(record.id, item.id)

    assert (record.item_id, record.item_name, record.manual, record.interrupt_kind, record.category_id) == (
        item.id,
        "設計",
        False,
        None,
        None,
    )
    assert service.cumulative_seconds(item.id) == 3600


def test_assign_interrupt_to_item_rejects_running_records() -> None:
    service, _ = _service()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    record = service.start_interrupt()

    with pytest.raises(ValueError):
        service.assign_interrupt_to_item(record.id, item.id)


def test_midnight_split_keeps_the_interrupt_flags() -> None:
    service, clock = _service(datetime(2026, 12, 12, 23, 50, 0))
    service.start_interrupt()
    clock.now = datetime(2026, 12, 13, 0, 10, 0)

    service.keep_alive(detect_suspend=False)

    first, second = service.records
    assert first.end_time == datetime(2026, 12, 13, 0, 0, 0)
    assert (second.manual, second.interrupt_kind, second.item_id) == (True, "", first.item_id)
    assert service.running_record() is second


def test_undo_does_not_stop_a_running_interrupt() -> None:
    service, _ = _service()
    service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start_interrupt()

    service.undo()

    assert service.is_interrupt_running()


def test_interrupt_today_totals() -> None:
    service, clock = _service(datetime(2026, 12, 12, 9, 0, 0))
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    # 会議 30分、会議 15分、未分類 10分、予定タスク 1時間、昨日の会議(対象外)
    for minutes, kind in ((30, "会議"), (15, "会議"), (10, "")):
        record = service.start_interrupt()
        clock.now += timedelta(minutes=minutes)
        service.stop_interrupt()
        if kind:
            service.set_interrupt_kind(record.id, kind)
    service.start(item.id)
    clock.now += timedelta(hours=1)
    service.stop_running()
    service.records.append(
        ExecutionRecord(
            item_id="manual:old",
            item_name="会議",
            start_time=datetime(2026, 12, 11, 9, 0, 0),
            end_time=datetime(2026, 12, 11, 10, 0, 0),
            manual=True,
            interrupt_kind="会議",
        )
    )
    # 割り込みでない手動記録は予定タスクに含めない
    service.add_manual_record(None, "手動", datetime(2026, 12, 12, 8, 0, 0), datetime(2026, 12, 12, 8, 30, 0))

    totals = service.interrupt_today_totals(TODAY, ["会議", "仕事"])

    assert totals.rows == [("会議", 2, 45 * 60.0), ("仕事", 0, 0.0), ("", 1, 10 * 60.0)]
    assert totals.planned_seconds == 3600.0


def test_interrupt_today_totals_lists_unknown_kinds_after_unclassified() -> None:
    service, clock = _service(datetime(2026, 12, 12, 9, 0, 0))
    record = service.start_interrupt()
    clock.now += timedelta(minutes=5)
    service.stop_interrupt()
    record.interrupt_kind = "電話"  # 一覧から消えた種類

    totals = service.interrupt_today_totals(TODAY, ["会議"])

    assert totals.rows == [("会議", 0, 0.0), ("", 0, 0.0), ("電話", 1, 300.0)]


def test_executed_task_names_exclude_interrupts() -> None:
    service, clock = _service(datetime(2026, 12, 12, 9, 0, 0))
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start(item.id)
    clock.now += timedelta(minutes=30)
    unclassified = service.start_interrupt()  # 実行中のアイテムを止めて割り込みを始める
    clock.now += timedelta(minutes=10)
    service.stop_interrupt()
    classified = service.start_interrupt()
    clock.now += timedelta(minutes=10)
    service.stop_interrupt()
    service.set_interrupt_kind(classified.id, "会議")
    service.add_manual_record(None, "手動", datetime(2026, 12, 12, 12, 0, 0), datetime(2026, 12, 12, 12, 30, 0))

    assert unclassified.item_name == "割り込み"
    assert service.executed_task_names(TODAY) == ["設計", "手動"]  # 割り込み・会議は候補に出さない


def test_record_before_and_after_skip_interrupts() -> None:
    service, clock = _service(datetime(2026, 12, 12, 9, 0, 0))
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start(item.id)  # 09:00-09:30
    clock.now = datetime(2026, 12, 12, 9, 30, 0)
    service.start_interrupt()  # 09:30-09:40(割り込み)
    clock.now = datetime(2026, 12, 12, 9, 40, 0)
    service.stop_interrupt()
    service.start(item.id)  # 09:50-10:20
    clock.now = datetime(2026, 12, 12, 9, 50, 0)
    service.stop_running()
    service.records[-1].start_time = datetime(2026, 12, 12, 9, 50, 0)
    service.records[-1].end_time = datetime(2026, 12, 12, 10, 20, 0)

    before = service.record_before(datetime(2026, 12, 12, 9, 45, 0), 30)  # 直前は割り込み(09:40)ではなく設計(09:30終了)
    after = service.record_after(datetime(2026, 12, 12, 9, 35, 0), 30)  # 直後は割り込みではなく設計(09:50開始)

    assert before is not None and (before.item_name, before.interrupt_kind) == ("設計", None)
    assert after is not None and after.start_time == datetime(2026, 12, 12, 9, 50, 0)
    assert service.record_before(datetime(2026, 12, 12, 9, 41, 0), 5) is None  # 範囲内の非割り込みが無ければ出さない


# --- 付け替え後の再割り振り(from_interrupt) --------------------------------------------------


def _assigned_record(service: TodoService, clock: object, item_name: str = "設計") -> tuple[ExecutionRecord, str]:
    item = service.add_item(item_name, ScheduleType.ONE_TIME, TODAY)
    record = service.start_interrupt()
    clock.now = datetime(2026, 12, 12, 11, 0, 0)  # type: ignore[attr-defined]
    service.stop_interrupt()
    service.assign_interrupt_to_item(record.id, item.id)
    return record, item.id


def test_from_interrupt_round_trips_and_is_written_only_when_true() -> None:
    plain = ExecutionRecord(item_id="a", item_name="a", start_time=START)
    marked = ExecutionRecord(item_id="a", item_name="a", start_time=START, from_interrupt=True)

    assert "from_interrupt" not in plain.to_dict()
    assert ExecutionRecord.from_dict(marked.to_dict()).from_interrupt is True
    assert ExecutionRecord.from_dict(plain.to_dict()).from_interrupt is False


def test_assigning_marks_the_record_as_from_interrupt() -> None:
    service, clock = _service()

    record, _ = _assigned_record(service, clock)

    assert record.from_interrupt is True
    assert record.manual is False


def test_an_assigned_record_can_be_moved_to_another_item_and_keeps_the_mark() -> None:
    service, clock = _service()
    record, first_id = _assigned_record(service, clock)
    other = service.add_item("レビュー", ScheduleType.ONE_TIME, TODAY)

    service.assign_interrupt_to_item(record.id, other.id)

    assert (record.item_id, record.item_name, record.from_interrupt) == (other.id, "レビュー", True)
    assert service.cumulative_seconds(first_id) == 0
    assert service.cumulative_seconds(other.id) == 3600


def test_an_assigned_record_can_go_back_to_an_interrupt_kind() -> None:
    service, clock = _service()
    record, item_id = _assigned_record(service, clock)

    service.set_interrupt_kind(record.id, "会議")

    assert (record.manual, record.interrupt_kind, record.item_name, record.from_interrupt) == (True, "会議", "会議", False)
    assert record.item_id == f"manual:{record.id}"
    assert service.cumulative_seconds(item_id) == 0


def test_a_plain_record_is_still_rejected() -> None:
    service, _ = _service()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start(item.id)
    service.stop_running()
    normal = next(r for r in service.records if r.item_id == item.id)

    with pytest.raises(ValueError):
        service.assign_interrupt_to_item(normal.id, item.id)


def test_midnight_split_keeps_from_interrupt() -> None:
    service, clock = _service(datetime(2026, 12, 12, 23, 50, 0))
    item = service.add_item("設計", ScheduleType.DAILY, TODAY)
    service.start(item.id)
    running = service.running_record()
    assert running is not None
    running.from_interrupt = True
    clock.now = datetime(2026, 12, 13, 0, 10, 0)

    service.keep_alive(detect_suspend=False)

    assert [r.from_interrupt for r in service.records] == [True, True]
