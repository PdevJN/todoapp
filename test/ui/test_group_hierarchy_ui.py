"""グループの階層(親グループ・一覧の階層表示・選択)のUI。"""

from typing import Any

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, click_displayed, hides, make_item, press, set_value, shows
from test.ui.test_app_flows import _drop_row
from todoapp.domain.models import Group


def _group_table(user: User) -> ui.table:
    [table] = [t for t in user.find(kind=ui.table).elements if any(c["name"] == "count" for c in t.columns)]
    return table


def _rows(user: User) -> list[dict[str, Any]]:
    return list(_group_table(user).rows)


def _select_row(user: User, group_id: str) -> None:
    UserInteraction(user, {_group_table(user)}, None).trigger("rowClick", [{}, {"id": group_id}])


async def _open_list(user: User) -> None:
    await user.open("/")
    await press(user, "G", shift=True)
    await shows(user, "グループ一覧")


async def _open_edit(user: User, group_id: str) -> None:
    await _open_list(user)
    _select_row(user, group_id)
    await press(user, "e")
    await shows(user, "グループの編集")


async def test_edit_dialog_changes_the_parent(app_user: User, app_env: AppEnv) -> None:
    a, b = Group(name="A社案件"), Group(name="B社案件")
    child = Group(name="設計", parent_id=a.id)
    app_env.seed(groups=[a, b, child])
    await _open_edit(app_user, child.id)

    set_value(app_user, "group-parent-select", b.id)
    click_displayed(app_user, "保存")

    await hides(app_user, "グループの編集")
    saved = {g.name: g.parent_id for g in app_env.todos().groups}
    assert saved["設計"] == b.id


async def test_parent_options_exclude_self_descendants_and_too_deep(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A")
    b = Group(name="B", parent_id=a.id)
    c = Group(name="C", parent_id=b.id)
    d = Group(name="D")
    app_env.seed(groups=[a, b, c, d])
    await _open_edit(app_user, b.id)

    [select] = app_user.find(marker="group-parent-select").elements
    assert isinstance(select, ui.select)
    assert set(select.options) == {None, a.id, d.id}


async def test_same_name_is_blocked_only_under_the_same_parent(app_user: User, app_env: AppEnv) -> None:
    a, b = Group(name="A社案件"), Group(name="B社案件")
    under_a = Group(name="設計", parent_id=a.id)
    under_b = Group(name="設計", parent_id=b.id)
    app_env.seed(groups=[a, b, under_a, under_b])
    await _open_edit(app_user, under_b.id)

    set_value(app_user, "group-parent-select", a.id)
    click_displayed(app_user, "保存")
    await app_user.should_see("同じ名前のグループが既にあります")

    assert [g.parent_id for g in app_env.todos().groups if g.name == "設計"].count(a.id) == 1


async def test_delete_confirmation_mentions_children_and_items(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件")
    child = Group(name="設計", parent_id=a.id)
    item = make_item("x", group_id=a.id)
    app_env.seed(items=[item], groups=[a, child])
    await _open_edit(app_user, a.id)

    click_displayed(app_user, "削除")

    await shows(app_user, "子グループ1件は1つ上の階層へ移ります")
    await shows(app_user, "アイテム1件はグループなしに戻ります")


def _tree() -> list[Group]:
    a = Group(name="A社案件", id="a")
    return [a, Group(name="設計", id="b", parent_id="a"), Group(name="製造", id="c", parent_id="a"), Group(name="B社案件", id="d")]


async def test_group_list_shows_the_tree_with_rolled_up_totals(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[make_item("x", estimate_hours=1.0, group_id="b"), make_item("y", estimate_hours=2.0, group_id="c")],
        groups=_tree(),
    )
    await _open_list(app_user)

    rows = {r["id"]: r for r in _rows(app_user)}
    assert [r["id"] for r in _rows(app_user)] == ["a", "b", "c", "d"]
    assert (rows["a"]["depth"], rows["b"]["depth"]) == (1, 2)
    assert rows["a"]["count"] == 2 and rows["a"]["estimate"] == "03:00:00"
    assert rows["a"]["has_children"] is True and rows["d"]["has_children"] is False


async def test_toggle_collapses_and_expands_children(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(groups=_tree())
    await _open_list(app_user)

    UserInteraction(app_user, {_group_table(app_user)}, None).trigger("toggle", "a")
    await _wait_until(lambda: [r["id"] for r in _rows(app_user)] == ["a", "d"], "子の行が閉じません")
    assert _rows(app_user)[0]["collapsed"] is True

    UserInteraction(app_user, {_group_table(app_user)}, None).trigger("toggle", "a")
    await _wait_until(lambda: len(_rows(app_user)) == 4, "子の行が開きません")


async def test_adding_from_the_list_creates_a_top_level_group(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(groups=_tree())
    await _open_list(app_user)

    app_user.find(content="新しいグループ名").type("C社案件").trigger("keydown.enter.exact")

    await _wait_until(lambda: len(_rows(app_user)) == 5, "グループが追加されません")
    assert [(g.name, g.parent_id) for g in app_env.todos().groups][-1] == ("C社案件", None)


async def test_dropping_among_siblings_reorders_but_other_parents_are_ignored(
    app_user: User, app_env: AppEnv
) -> None:
    app_env.seed(groups=_tree())
    await _open_list(app_user)

    _drop_row(app_user, column="count", fixed_rows=0, old_index=1, new_index=2)
    await _wait_until(lambda: [g.id for g in app_env.todos().groups] == ["a", "c", "b", "d"], "兄弟の並び替えができません")

    _drop_row(app_user, column="count", fixed_rows=0, old_index=0, new_index=1)
    assert [g.id for g in app_env.todos().groups] == ["a", "c", "b", "d"]


async def test_deleting_selected_parent_with_children_asks_for_confirmation_and_promotes(
    app_user: User, app_env: AppEnv
) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    c = Group(name="ログイン", id="c", parent_id="b")
    app_env.seed(groups=[a, b, c])
    await _open_list(app_user)
    _select_row(app_user, "b")

    await press(app_user, "Delete")
    await shows(app_user, "子グループ1件は1つ上の階層へ移ります")
    app_user.find(kind=ui.button, content="削除する").click()

    await _wait_until(lambda: [g.id for g in app_env.todos().groups] == ["a", "c"], "グループが削除されません")
    assert [g.parent_id for g in app_env.todos().groups] == [None, "a"]


async def test_saving_without_renaming_is_allowed_even_when_a_same_named_sibling_exists(
    app_user: User, app_env: AppEnv
) -> None:
    first, second = Group(name="設計"), Group(name="設計")  # 親の削除の繰り上げで生まれた同名の兄弟
    app_env.seed(groups=[first, second])
    await _open_edit(app_user, second.id)

    click_displayed(app_user, "保存")  # 名前も親も変えない

    await hides(app_user, "グループの編集")


async def test_edit_dialog_keeps_showing_a_parent_beyond_the_depth_limit(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A")
    b = Group(name="B", parent_id=a.id)
    c = Group(name="C", parent_id=b.id)
    d = Group(name="D", parent_id=c.id)  # 4段目(保存データが上限を超えている)
    app_env.seed(groups=[a, b, c, d])
    await _open_edit(app_user, d.id)

    [select] = app_user.find(marker="group-parent-select").elements
    assert isinstance(select, ui.select)
    assert select.value == c.id

    click_displayed(app_user, "保存")  # 親を変えない保存は、上限の検証で止めない

    await hides(app_user, "グループの編集")
    assert {g.name: g.parent_id for g in app_env.todos().groups}["D"] == c.id
