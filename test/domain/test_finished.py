"""終わったアイテムの判定と、集計画面の絞り込み用の集計(グループ別・難易度別)。"""

from datetime import date, timedelta

from todoapp.domain.models import Difficulty, ScheduleType, TodoItem, is_finished
from test.domain.test_groups import _item, _service, _spend

TODAY = date(2026, 8, 30)


def test_done_one_time_and_undecided_are_finished() -> None:
    assert is_finished(TodoItem(name="a", anchor_date=TODAY, schedule_type=ScheduleType.ONE_TIME, done_date=TODAY - timedelta(days=3)), TODAY)
    assert is_finished(TodoItem(name="b", anchor_date=TODAY, schedule_type=ScheduleType.UNDECIDED, done_date=TODAY - timedelta(days=3)), TODAY)
    assert not is_finished(TodoItem(name="c", anchor_date=TODAY, schedule_type=ScheduleType.ONE_TIME), TODAY)


def test_repeating_is_finished_only_after_its_end_date() -> None:
    done_today = TodoItem(name="a", anchor_date=TODAY, schedule_type=ScheduleType.DAILY, done_date=TODAY)
    assert not is_finished(done_today, TODAY)  # 繰り返しの完了はその日だけ
    assert not is_finished(TodoItem(name="b", anchor_date=TODAY, schedule_type=ScheduleType.DAILY, end_date=TODAY), TODAY)
    assert is_finished(TodoItem(name="c", anchor_date=TODAY, schedule_type=ScheduleType.DAILY, end_date=TODAY - timedelta(days=1)), TODAY)


def test_group_summary_counts_unfinished_items_including_descendants() -> None:
    service = _service()
    parent = service.add_group("A社案件")
    child = service.add_group("テスト設計", parent_id=parent.id)
    empty = service.add_group("空")
    done = _item(service, "済み", estimate=1.0)
    open_ = _item(service, "途中", estimate=1.0)
    service.set_items_group([done.id], parent.id)
    service.set_items_group([open_.id], child.id)
    service.toggle_done([done.id], TODAY)
    _spend(service, done, 2)

    summaries = {s.group.id: s for s in service.group_summaries()}

    assert summaries[parent.id].unfinished_count == 1  # 子の途中のアイテム
    assert summaries[parent.id].direct.unfinished_count == 0
    assert summaries[parent.id].cumulative_seconds == 2 * 3600  # 合計は終わったアイテムも含む
    assert summaries[child.id].unfinished_count == 1
    assert summaries[empty.id].unfinished_count == 0


def test_difficulty_summaries_can_be_limited_to_finished_items() -> None:
    service = _service()
    done = _item(service, "済み", estimate=1.0)
    open_ = _item(service, "途中", estimate=2.0)
    service.set_items_difficulty([done.id, open_.id], Difficulty.HARD)
    service.toggle_done([done.id], TODAY)
    _spend(service, done, 3)

    hard_all = service.difficulty_summaries()[2]
    hard_finished = service.difficulty_summaries(finished_only=True)[2]

    assert (hard_all.item_count, hard_all.estimate_seconds) == (2, 3 * 3600)
    assert (hard_finished.item_count, hard_finished.estimate_seconds, hard_finished.gap_seconds) == (1, 3600, 2 * 3600)
