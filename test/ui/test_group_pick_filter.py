from todoapp.domain.models import Group
from todoapp.ui.group_pick_filter import filter_group_rows


def _groups() -> list[Group]:
    return [
        Group(name="A社案件", id="a"),
        Group(name="テスト設計", id="b", parent_id="a"),
        Group(name="ログイン画面", id="c", parent_id="b"),
        Group(name="製造", id="e", parent_id="a"),
        Group(name="B社案件", id="d"),
        Group(name="テスト設計", id="f", parent_id="d"),
    ]


def test_empty_query_returns_all_rows_in_tree_order() -> None:
    result = filter_group_rows(_groups(), "  ")
    assert [(g.id, depth) for g, depth in result.rows] == [("a", 1), ("b", 2), ("c", 3), ("e", 2), ("d", 1), ("f", 2)]
    assert result.matched_ids == ["a", "b", "c", "e", "d", "f"]


def test_query_matches_the_whole_path_and_keeps_ancestors() -> None:
    result = filter_group_rows(_groups(), "ログイン")
    assert [g.id for g, _ in result.rows] == ["a", "b", "c"]
    assert result.matched_ids == ["c"]


def test_query_on_a_parent_name_matches_its_whole_subtree() -> None:
    result = filter_group_rows(_groups(), "b社")
    assert result.matched_ids == ["d", "f"]


def test_same_name_in_different_parents_is_told_apart_by_path() -> None:
    assert filter_group_rows(_groups(), "a社案件 / テスト").matched_ids == ["b", "c"]


def test_no_match_returns_nothing() -> None:
    result = filter_group_rows(_groups(), "存在しない")
    assert result.rows == [] and result.matched_ids == []
