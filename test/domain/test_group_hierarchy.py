from todoapp.domain.models import (
    GROUP_MAX_DEPTH,
    Group,
    group_depth,
    group_descendant_ids,
    group_height,
    group_parent_id,
    group_path,
    group_path_text,
    ordered_groups,
    selectable_group_parents,
    validate_group_parent,
)
from todoapp.domain.service import TodoService


def _tree() -> list[Group]:
    a = Group(name="A社案件", id="a")
    b = Group(name="テスト設計", id="b", parent_id="a")
    c = Group(name="ログイン画面", id="c", parent_id="b")
    d = Group(name="B社案件", id="d")
    e = Group(name="製造", id="e", parent_id="a")
    return [a, b, c, d, e]


def test_parent_id_round_trips_and_defaults_to_none() -> None:
    group = Group(name="G", parent_id="p")
    assert Group.from_dict(group.to_dict()).parent_id == "p"
    legacy = Group(name="G").to_dict()
    legacy.pop("parent_id", None)
    assert Group.from_dict(legacy).parent_id is None


def test_group_path_depth_and_text() -> None:
    groups = _tree()
    assert [g.id for g in group_path(groups, "c")] == ["a", "b", "c"]
    assert group_depth(groups, "c") == 3
    assert group_depth(groups, "a") == 1
    assert group_path_text(groups, "c") == "A社案件 / テスト設計 / ログイン画面"
    assert group_path(groups, "missing") == []


def test_descendants_and_height() -> None:
    groups = _tree()
    assert group_descendant_ids(groups, "a") == {"b", "c", "e"}
    assert group_descendant_ids(groups, "c") == set()
    assert group_height(groups, "a") == 3
    assert group_height(groups, "e") == 1


def test_ordered_groups_is_depth_first_in_sibling_order() -> None:
    assert [(g.id, depth) for g, depth in ordered_groups(_tree())] == [
        ("a", 1), ("b", 2), ("c", 3), ("e", 2), ("d", 1),
    ]


def test_dangling_or_cyclic_parents_are_treated_as_top_level() -> None:
    dangling = Group(name="X", id="x", parent_id="gone")
    selfref = Group(name="Y", id="y", parent_id="y")
    p, q = Group(name="P", id="p", parent_id="q"), Group(name="Q", id="q", parent_id="p")
    groups = [dangling, selfref, p, q]
    by_id = {g.id: g for g in groups}
    assert group_parent_id(by_id, dangling) is None
    assert group_parent_id(by_id, selfref) is None
    assert {g.id for g, _ in ordered_groups(groups)} == {"x", "y", "p", "q"}
    assert len(group_path(groups, "p")) <= 2


def test_validate_group_parent() -> None:
    groups = _tree()
    assert validate_group_parent(groups, None, None) is None
    assert validate_group_parent(groups, None, "gone") == "親グループが見つかりません"
    assert validate_group_parent(groups, None, "b") is None
    assert validate_group_parent(groups, None, "c") == f"グループは{GROUP_MAX_DEPTH}階層までです"
    assert validate_group_parent(groups, "a", "a") == "自分自身や自分の子孫は親にできません"
    assert validate_group_parent(groups, "a", "c") == "自分自身や自分の子孫は親にできません"
    assert validate_group_parent(groups, "b", "d") is None
    assert validate_group_parent(groups, "a", "d") == f"グループは{GROUP_MAX_DEPTH}階層までです"
    assert validate_group_parent(groups, "c", None) is None


def test_selectable_group_parents_excludes_self_descendants_and_too_deep() -> None:
    groups = _tree()
    assert [(g.id, depth) for g, depth in selectable_group_parents(groups, "b")] == [("a", 1), ("d", 1)]
    assert [g.id for g, _ in selectable_group_parents(groups, None)] == ["a", "b", "e", "d"]


def test_group_summaries_do_not_double_count_cyclic_groups() -> None:
    from datetime import date, datetime

    from todoapp.domain.models import AppData, Group, ScheduleType, TodoItem


    class _Repo:
        def load(self) -> AppData:
            x = Group(name="X", id="x", parent_id="y")
            y = Group(name="Y", id="y", parent_id="x")
            item = TodoItem(name="i", schedule_type=ScheduleType.ONE_TIME, anchor_date=date(2026, 8, 30), group_id="x", estimate_hours=1.0)
            return AppData(items=[item], records=[], groups=[x, y])

        def save(self, data: AppData) -> None:
            pass

    service = TodoService(_Repo(), clock=lambda: datetime(2026, 8, 30, 12, 0, 0))

    assert sum(s.item_count for s in service.group_summaries() if s.depth == 1) == 1


def test_parse_group_path_splits_on_slash_and_trims() -> None:
    from todoapp.domain.models import parse_group_path

    assert parse_group_path("A") == ["A"]
    assert parse_group_path(" A / B/C ") == ["A", "B", "C"]
    assert parse_group_path("A//B") == ["A", "", "B"]
    assert parse_group_path("") == [""]


def test_parse_group_path_escapes() -> None:
    from todoapp.domain.models import parse_group_path

    assert parse_group_path(r"入出力\/設定") == ["入出力/設定"]
    assert parse_group_path(r"A\\/B") == ["A\\", "B"]  # `\\`は`\`、その後の`/`は区切り
    assert parse_group_path(r"A\B") == ["A\\B"]  # 特別でない`\`はそのまま
    assert parse_group_path("A\\") == ["A\\"]
    assert parse_group_path("A／B") == ["A／B"]  # 全角は区切りではない


def _empty_service() -> TodoService:
    from datetime import datetime

    from todoapp.domain.models import AppData

    class _Repo:
        def load(self) -> AppData:
            return AppData(items=[], records=[])

        def save(self, data: AppData) -> None:
            pass

    return TodoService(_Repo(), clock=datetime.now)


def test_add_group_path_creates_missing_levels_and_reuses_existing() -> None:
    service = _empty_service()
    a = service.add_group("A社")

    leaf = service.add_group_path(["A社", "設計", "ログイン"])

    names = {g.id: g.name for g in service.groups}
    assert [g.name for g in service.groups] == ["A社", "設計", "ログイン"]
    assert service.groups[0].id == a.id  # 既存を再利用
    assert names[leaf.id] == "ログイン"
    assert service.groups[2].parent_id == service.groups[1].id
    assert service.groups[1].parent_id == a.id


def test_add_group_path_is_one_undo_step() -> None:
    service = _empty_service()

    service.add_group_path(["A", "B", "C"])
    service.undo()

    assert service.groups == []


def test_find_group_by_path() -> None:
    service = _empty_service()
    service.add_group_path(["A", "B"])

    assert service.find_group_by_path(["A", "B"]) is not None
    assert service.find_group_by_path(["B"]) is None
    assert service.find_group_by_path(["A", "C"]) is None
