from datetime import date, datetime, timedelta

import pytest

from todoapp.domain.models import AppData, ExecutionRecord, ScheduleType, TodoItem
from todoapp.domain.service import TodoService

TODAY = date(2026, 8, 30)


class FakeRepository:
    def load(self) -> AppData:
        return AppData(items=[], records=[])

    def save(self, data: AppData) -> None:
        pass


def _service() -> TodoService:
    return TodoService(FakeRepository(), clock=lambda: datetime(2026, 8, 30, 12, 0, 0))


def _item(service: TodoService, name: str, estimate: float = 0.0) -> TodoItem:
    return service.add_item(name, ScheduleType.ONE_TIME, TODAY, estimate_hours=estimate)


def _spend(service: TodoService, item: TodoItem, hours: float, *, running: bool = False) -> None:
    start = datetime(2026, 8, 30, 0, 0, 0)
    end = None if running else start + timedelta(hours=hours)
    service.records.append(ExecutionRecord(item_id=item.id, item_name=item.name, start_time=start, end_time=end))


def test_add_edit_move_and_delete_groups() -> None:
    service = _service()
    a, b, c = service.add_group("A"), service.add_group("B"), service.add_group("C")
    service.edit_group(a.id, name="A2", color="red", parent_id=None)
    service.move_group_to(c.id, a.id)

    assert [(g.name, g.color) for g in service.groups] == [("C", c.color), ("A2", "red"), ("B", b.color)]
    service.delete_groups([b.id])
    assert [g.name for g in service.groups] == ["C", "A2"]


def test_group_name_taken_ignores_the_group_being_edited() -> None:
    service = _service()
    a = service.add_group("A")
    service.add_group("B")

    assert service.is_group_name_taken("B")
    assert not service.is_group_name_taken("A", exclude_id=a.id)
    assert service.is_group_name_taken("B", exclude_id=a.id)
    assert not service.is_group_name_taken("C")


def test_set_items_group_assigns_and_clears_and_undoes_as_one_step() -> None:
    service = _service()
    group = service.add_group("G")
    x, y = _item(service, "x"), _item(service, "y")

    service.set_items_group([x.id, y.id], group.id)
    assert [i.group_id for i in service.items] == [group.id, group.id]
    assert service.group_for_item(x.id) == group

    assert service.undo() == "グループの設定"
    assert [i.group_id for i in service.items] == [None, None]

    service.set_items_group([x.id], group.id)
    service.set_items_group([x.id], None)
    assert service.group_for_item(x.id) is None


def test_set_items_group_without_change_does_not_push_history() -> None:
    service = _service()
    group = service.add_group("G")
    x = _item(service, "x")
    service.set_items_group([x.id], group.id)

    service.set_items_group([x.id], group.id)

    assert service.undo() == "グループの設定"  # 1回目の分だけ
    assert service.undo() != "グループの設定"


def test_delete_groups_returns_items_to_no_group_and_undo_restores_them() -> None:
    service = _service()
    group = service.add_group("G")
    x = _item(service, "x")
    service.set_items_group([x.id], group.id)
    assert service.group_item_count([group.id]) == 1

    service.delete_groups([group.id])
    assert service.items[0].group_id is None

    assert service.undo() == "グループを削除"
    assert service.items[0].group_id == group.id
    assert [g.id for g in service.groups] == [group.id]


def test_item_pointing_to_a_missing_group_is_treated_as_no_group() -> None:
    service = _service()
    x = _item(service, "x")
    x.group_id = "missing"

    assert service.group_for_item(x.id) is None
    assert service.group_summaries() == []


def test_group_summary_totals() -> None:
    service = _service()
    group = service.add_group("テスト設計")
    a = _item(service, "ログイン画面", estimate=2.0)  # 3時間使った(超過)
    b = _item(service, "一覧画面", estimate=3.0)  # 1時間使った
    c = _item(service, "設定画面")  # 見積りなし、30分使った
    other = _item(service, "別", estimate=1.0)  # グループ外
    service.set_items_group([a.id, b.id, c.id], group.id)
    _spend(service, a, 3)
    _spend(service, b, 1)
    _spend(service, c, 0.5)
    _spend(service, other, 9)

    summary = service.group_summary(group.id)

    assert summary.item_count == 3
    assert summary.estimate_seconds == 5 * 3600
    assert summary.cumulative_seconds == 4.5 * 3600
    # 残りは見積りのあるアイテムだけで数える(見積りなしの30分は引かない)
    assert summary.remaining_seconds == 3600
    assert (summary.estimated_count, summary.estimated_cumulative_seconds) == (2, 4 * 3600)
    assert summary.over_count == 1


def test_group_summary_remaining_goes_negative_when_over_budget() -> None:
    service = _service()
    group = service.add_group("G")
    a = _item(service, "a", estimate=1.0)
    service.set_items_group([a.id], group.id)
    _spend(service, a, 2)

    assert service.group_summary(group.id).remaining_seconds == -3600


def test_group_without_estimates_or_records() -> None:
    service = _service()
    empty = service.add_group("空")
    no_estimate = service.add_group("見積りなし")
    x = _item(service, "x")
    service.set_items_group([x.id], no_estimate.id)

    assert service.group_summary(empty.id).item_count == 0
    assert service.group_summary(empty.id).estimate_seconds is None
    assert service.group_summary(empty.id).remaining_seconds is None
    assert service.group_summary(no_estimate.id).estimate_seconds is None
    assert service.group_summary(no_estimate.id).cumulative_seconds == 0


def test_group_summary_counts_running_and_done_items_but_not_deleted_ones() -> None:
    service = _service()
    group = service.add_group("G")
    running = _item(service, "running", estimate=1.0)
    done = _item(service, "done", estimate=1.0)
    deleted = _item(service, "deleted", estimate=1.0)
    service.set_items_group([running.id, done.id, deleted.id], group.id)
    _spend(service, running, 0, running=True)  # 0:00開始・現在12:00 → 12時間(実行中も含む)
    _spend(service, done, 0.5)
    service.set_done([done.id], True, TODAY)
    _spend(service, deleted, 5)
    service.delete_item(deleted.id)

    summary = service.group_summary(group.id)

    assert summary.item_count == 2
    assert summary.cumulative_seconds == 12.5 * 3600
    assert summary.over_count == 1  # 実行中の12時間が見積り1時間を超えている


def test_group_summary_of_unknown_group_raises() -> None:
    with pytest.raises(KeyError):
        _service().group_summary("missing")


def test_group_exists() -> None:
    service = _service()
    group = service.add_group("G")

    assert service.group_exists(group.id)
    service.delete_groups([group.id])
    assert not service.group_exists(group.id)


def test_name_uniqueness_is_scoped_to_the_same_parent() -> None:
    service = _service()
    a, b = service.add_group("A社"), service.add_group("B社")
    service.add_group("設計", parent_id=a.id)

    assert service.is_group_name_taken("設計", parent_id=a.id)
    assert not service.is_group_name_taken("設計", parent_id=b.id)
    assert not service.is_group_name_taken("設計")
    assert service.is_group_name_taken("A社")
    assert not service.is_group_name_taken("設計", parent_id="gone")


def test_add_group_with_unknown_parent_raises() -> None:
    with pytest.raises(KeyError):
        _service().add_group("X", parent_id="gone")


def test_edit_group_changing_parent_moves_it_to_the_end_of_the_new_siblings() -> None:
    service = _service()
    a, b = service.add_group("A"), service.add_group("B")
    x = service.add_group("X", parent_id=a.id)
    y = service.add_group("Y", parent_id=b.id)
    z = service.add_group("Z", parent_id=b.id)

    service.edit_group(x.id, name="X", color=x.color, parent_id=b.id)

    assert [g.name for g in service.groups if g.parent_id == b.id] == ["Y", "Z", "X"]
    service.edit_group(y.id, name="Y2", color=y.color, parent_id=b.id)
    assert [g.name for g in service.groups if g.parent_id == b.id] == ["Y2", "Z", "X"]
    assert z.parent_id == b.id


def test_move_group_to_only_between_siblings() -> None:
    service = _service()
    a, b = service.add_group("A"), service.add_group("B")
    x = service.add_group("X", parent_id=a.id)
    y = service.add_group("Y", parent_id=a.id)

    service.move_group_to(y.id, x.id)
    assert [g.name for g in service.groups if g.parent_id == a.id] == ["Y", "X"]
    with pytest.raises(ValueError):
        service.move_group_to(x.id, b.id)


def test_delete_group_promotes_children_one_level_up_and_ungroups_its_items() -> None:
    service = _service()
    a = service.add_group("A")
    b = service.add_group("B", parent_id=a.id)
    c = service.add_group("C", parent_id=b.id)
    item = _item(service, "直接")
    other = _item(service, "孫")
    service.set_items_group([item.id], b.id)
    service.set_items_group([other.id], c.id)

    assert service.group_child_count([b.id]) == 1
    service.delete_groups([b.id])

    assert [g.id for g in service.groups] == [a.id, c.id]
    assert c.parent_id == a.id
    assert item.group_id is None
    assert other.group_id == c.id


def test_delete_top_level_group_makes_children_top_level() -> None:
    service = _service()
    a = service.add_group("A")
    b = service.add_group("B", parent_id=a.id)
    service.delete_groups([a.id])
    assert b.parent_id is None


def test_delete_parent_and_child_together_promotes_grandchild_to_nearest_survivor() -> None:
    service = _service()
    a = service.add_group("A")
    b = service.add_group("B", parent_id=a.id)
    c = service.add_group("C", parent_id=b.id)
    d = service.add_group("D", parent_id=c.id)
    service.delete_groups([b.id, c.id])
    assert d.parent_id == a.id


def test_undo_restores_the_hierarchy() -> None:
    service = _service()
    a = service.add_group("A")
    b = service.add_group("B", parent_id=a.id)
    service.delete_groups([a.id])
    assert b.parent_id is None

    service.undo()

    restored = {g.id: g for g in service.groups}
    assert restored[b.id].parent_id == a.id


def test_summaries_roll_up_descendants_and_keep_direct_totals() -> None:
    service = _service()
    a = service.add_group("A社案件")
    b = service.add_group("テスト設計", parent_id=a.id)
    c = service.add_group("ログイン画面", parent_id=b.id)
    direct = _item(service, "直接", estimate=1.0)
    mid = _item(service, "プロセス直下", estimate=2.0)
    leaf = _item(service, "動き", estimate=3.0)
    no_estimate = _item(service, "見積りなし")
    service.set_items_group([direct.id], a.id)
    service.set_items_group([mid.id], b.id)
    service.set_items_group([leaf.id, no_estimate.id], c.id)
    _spend(service, leaf, 4.0)
    _spend(service, no_estimate, 1.0)

    summaries = {s.group.id: s for s in service.group_summaries()}

    top = summaries[a.id]
    assert (top.item_count, top.estimate_seconds, top.cumulative_seconds, top.over_count) == (4, 6 * 3600, 5 * 3600, 1)
    assert top.remaining_seconds == 2 * 3600  # 見積りなしの1時間は引かない
    assert top.estimated_count == 3
    assert top.direct.estimated_count == 1 and top.direct.remaining_seconds == 3600
    assert summaries[c.id].as_direct().remaining_seconds == -3600  # 動き: 見積り3時間・累積4時間
    assert top.direct.item_count == 1 and top.direct.estimate_seconds == 3600 and top.direct.cumulative_seconds == 0
    assert (summaries[b.id].item_count, summaries[b.id].estimate_seconds) == (3, 6 * 3600 - 3600)
    assert (summaries[c.id].item_count, summaries[c.id].depth, summaries[c.id].parent_id) == (2, 3, b.id)
    assert top.depth == 1 and top.parent_id is None


def test_summaries_are_in_depth_first_order_and_as_direct_replaces_totals() -> None:
    service = _service()
    a = service.add_group("A")
    d = service.add_group("D")
    b = service.add_group("B", parent_id=a.id)
    item = _item(service, "x", estimate=1.0)
    service.set_items_group([item.id], a.id)

    summaries = service.group_summaries()

    assert [s.group.id for s in summaries] == [a.id, b.id, d.id]
    direct = summaries[0].as_direct()
    assert (direct.item_count, direct.estimate_seconds) == (1, 3600)
    assert summaries[1].estimate_seconds is None


def test_summary_with_dangling_parent_is_top_level_and_dangling_item_group_is_ignored() -> None:
    service = _service()
    orphan = service.add_group("孤児")
    orphan.parent_id = "gone"
    item = _item(service, "x", estimate=1.0)
    item.group_id = "also-gone"

    [summary] = service.group_summaries()

    assert (summary.group.id, summary.depth, summary.parent_id, summary.item_count) == (orphan.id, 1, None, 0)


def test_recent_groups_are_newest_first_unique_and_skip_deleted() -> None:
    service = _service()
    a, b, c = service.add_group("A"), service.add_group("B"), service.add_group("C")
    items = [_item(service, name) for name in ("x", "y", "z", "w")]
    service.set_items_group([items[0].id], a.id)
    service.set_items_group([items[1].id], b.id)
    service.set_items_group([items[2].id], c.id)
    service.set_items_group([items[3].id], a.id)

    assert [g.name for g in service.recent_groups()] == ["A", "C", "B"]
    service.delete_groups([c.id])
    assert [g.name for g in service.recent_groups()] == ["A", "B"]
    assert [g.name for g in service.recent_groups(limit=1)] == ["A"]


def test_clearing_the_group_does_not_touch_recent_groups() -> None:
    service = _service()
    a = service.add_group("A")
    item = _item(service, "x")
    service.set_items_group([item.id], a.id)
    service.set_items_group([item.id], None)
    assert [g.name for g in service.recent_groups()] == ["A"]


def test_recent_groups_are_limited_to_five_by_default() -> None:
    service = _service()
    item = _item(service, "x")
    for index in range(7):
        service.set_items_group([item.id], service.add_group(f"G{index}").id)
    assert [g.name for g in service.recent_groups()] == ["G6", "G5", "G4", "G3", "G2"]


def test_edit_group_with_dangling_parent_keeps_its_position_when_parent_is_unchanged() -> None:
    service = _service()
    a = service.add_group("A")
    x = service.add_group("X")
    y = service.add_group("Y")
    x.parent_id = "zz"  # 存在しない親(最上位として扱う)

    service.edit_group(x.id, name="X2", color=x.color, parent_id=None)

    assert [g.id for g in service.groups] == [a.id, x.id, y.id]


def test_reassigning_the_same_group_does_not_refresh_recent_groups() -> None:
    service = _service()
    a, b = service.add_group("A"), service.add_group("B")
    item = _item(service, "x")
    other = _item(service, "y")
    service.set_items_group([item.id], a.id)
    service.set_items_group([other.id], b.id)

    service.set_items_group([item.id], a.id)  # 変化なし(編集フォームの保存など)

    assert [g.name for g in service.recent_groups()] == ["B", "A"]
