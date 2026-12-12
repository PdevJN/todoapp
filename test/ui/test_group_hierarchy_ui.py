"""グループの階層(親グループ・一覧の階層表示・選択)のUI。"""

from typing import Any

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, click_displayed, hides, make_item, press, set_value, shows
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
