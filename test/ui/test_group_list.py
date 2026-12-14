"""グループ一覧(`Shift+G`)と、グループの追加・編集・削除・並び替え。"""

from typing import Any

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, click_displayed, hides, make_item, press, set_value, shows
from todoapp.domain.models import Group, ScheduleType
from todoapp.ui.vendor.sortable_table.sortable_table import SortableTable


def _group_table(user: User) -> ui.table:
    [table] = [t for t in user.find(kind=ui.table).elements if any(c["name"] == "count" for c in t.columns)]
    return table


def _rows(user: User) -> list[dict[str, Any]]:
    return list(_group_table(user).rows)


def _select_row(user: User, group_id: str) -> None:
    UserInteraction(user, {_group_table(user)}, None).trigger("rowClick", [{}, {"id": group_id}])


async def _open(user: User) -> None:
    await user.open("/")
    await press(user, "G", shift=True)
    await shows(user, "グループ一覧")


async def _wait_rows(user: User, count: int) -> None:
    await _wait_until(lambda: len(_rows(user)) == count, f"グループ一覧の行が{count}件になりません")


async def test_group_list_shows_totals_per_group(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    item = make_item("ログイン画面", ScheduleType.ONE_TIME, estimate_hours=2.0, group_id=group.id)
    app_env.seed(items=[item], groups=[group])

    await _open(app_user)

    [row] = _rows(app_user)
    assert (row["name"], row["count"], row["estimate"], row["cumulative"], row["remaining"]) == (
        "テスト設計",
        1,
        "02:00:00",
        "00:00:00",
        "02:00:00",
    )
    assert row["over"] is False
    assert row["remaining_tip"] == "見積りがあるアイテム 1件の 見積り − 累積"


async def test_adding_a_group_with_enter(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    app_user.find(content="新しいグループ名").type("  テスト設計  ").trigger("keydown.enter.exact")

    await _wait_rows(app_user, 1)
    assert [g.name for g in app_env.todos().groups] == ["テスト設計"]


async def test_invalid_group_names_are_rejected_with_a_warning(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(groups=[Group(name="既存")])
    await _open(app_user)

    app_user.find(content="新しいグループ名").type("既存").trigger("keydown.enter.exact")
    await app_user.should_see("同じ名前のグループが既にあります")

    app_user.find(content="新しいグループ名").type("a\tb").trigger("keydown.enter.exact")
    await app_user.should_see("グループ名に制御文字は使えません")

    assert [g.name for g in app_env.todos().groups] == ["既存"]


async def test_editing_a_group_saves_name_and_color(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="旧")
    app_env.seed(groups=[group])
    await _open(app_user)
    _select_row(app_user, group.id)

    await press(app_user, "e")
    await shows(app_user, "グループの編集")
    set_value(app_user, "group-name-input", "新")
    click_displayed(app_user, "保存")

    await hides(app_user, "グループの編集")
    assert [g.name for g in app_env.todos().groups] == ["新"]


async def test_renaming_to_the_same_name_is_not_a_duplicate(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="同じ")
    app_env.seed(groups=[group])
    await _open(app_user)
    _select_row(app_user, group.id)

    await press(app_user, "e")
    await shows(app_user, "グループの編集")
    click_displayed(app_user, "保存")

    await hides(app_user, "グループの編集")


async def test_delete_key_removes_the_selected_group_and_unlinks_items(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="G")
    app_env.seed(items=[make_item("x", group_id=group.id)], groups=[group])
    await _open(app_user)
    _select_row(app_user, group.id)

    await press(app_user, "Delete")
    await shows(app_user, "削除しますか")  # 属するアイテムがあるため確認ダイアログ
    # 確認メッセージにも「削除する」を含むため、ボタンだけを対象にする
    app_user.find(kind=ui.button, content="削除する").click()

    await _wait_until(lambda: app_env.todos().groups == [], "グループが削除されません")
    assert app_env.todos().items[0].group_id is None


async def test_dropping_a_row_reorders_groups(app_user: User, app_env: AppEnv) -> None:
    a, b, c = Group(name="A"), Group(name="B"), Group(name="C")
    app_env.seed(groups=[a, b, c])
    await _open(app_user)
    table = _group_table(app_user)
    [sortable] = [e for e in app_user.find(SortableTable).elements if e.props["table-html-id"] == table.html_id]

    UserInteraction(app_user, {sortable}, None).trigger("reorder", {"old_index": 0, "new_index": 2})

    assert [g.name for g in app_env.todos().groups] == ["B", "C", "A"]


async def test_undo_works_while_the_group_list_is_open_and_prunes_selection(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)
    app_user.find(content="新しいグループ名").type("G").trigger("keydown.enter.exact")
    await _wait_rows(app_user, 1)
    _select_row(app_user, app_env.todos().groups[0].id)

    await press(app_user, "z", ctrl=True)

    assert app_env.todos().groups == []
    await press(app_user, "e")  # 選択が残っていると、存在しないグループの編集でKeyErrorになる
    await hides(app_user, "グループの編集")


async def test_escape_closes_the_group_list(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)
    await press(app_user, "Escape")
    await hides(app_user, "グループ一覧")


async def test_undo_after_delete_does_not_leave_a_stale_checked_row(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="G")
    app_env.seed(groups=[group])
    await _open(app_user)
    _select_row(app_user, group.id)

    await press(app_user, "Delete")  # 属するアイテムが無いので確認なしで削除
    await _wait_rows(app_user, 0)
    await press(app_user, "z", ctrl=True)
    await _wait_rows(app_user, 1)

    assert _group_table(app_user).selected == []  # 戻した行が、選択状態と食い違ってチェック済みにならない


async def test_deleting_from_the_edit_dialog_leaves_no_hidden_selection(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="G")
    app_env.seed(groups=[group])
    await _open(app_user)
    _select_row(app_user, group.id)
    await press(app_user, "e")
    await shows(app_user, "グループの編集")

    click_displayed(app_user, "削除")
    await hides(app_user, "グループの編集")
    await press(app_user, "Escape")  # 見えない選択が残っていると、1回目のESCは選択解除に使われて一覧が閉じない

    await hides(app_user, "グループ一覧")


async def test_unchecking_every_row_clears_the_current_group(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="G")
    app_env.seed(groups=[group])
    await _open(app_user)
    table = _group_table(app_user)
    UserInteraction(app_user, {table}, None).trigger(
        "selection", {"added": True, "rows": [{"id": group.id}], "keys": [group.id]}
    )
    UserInteraction(app_user, {table}, None).trigger(
        "selection", {"added": False, "rows": [{"id": group.id}], "keys": [group.id]}
    )

    await press(app_user, "e")  # チェックを全部外したら、編集の対象は無い

    await hides(app_user, "グループの編集")


async def test_empty_enter_in_the_new_group_input_warns(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    app_user.find(content="新しいグループ名").type("   ").trigger("keydown.enter.exact")

    await app_user.should_see("グループ名を入力してください")


async def test_ctrl_and_shift_click_select_multiple_groups(app_user: User, app_env: AppEnv) -> None:
    a, b, c = Group(name="A"), Group(name="B"), Group(name="C")
    app_env.seed(groups=[a, b, c])
    await _open(app_user)
    table = _group_table(app_user)

    def click(group: Group, **flags: bool) -> None:
        UserInteraction(app_user, {table}, None).trigger("rowClick", [flags, {"id": group.id}])

    click(a)
    click(c, ctrlKey=True)
    assert {r["id"] for r in table.selected} == {a.id, c.id}

    click(a, ctrlKey=True)  # 個別トグル(外す)
    assert {r["id"] for r in table.selected} == {c.id}

    click(a)
    click(c, shiftKey=True)  # 範囲選択
    assert {r["id"] for r in table.selected} == {a.id, b.id, c.id}


async def test_slash_path_creates_the_hierarchy_in_one_go(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(groups=[Group(name="A社案件", id="a")])
    await _open(app_user)

    app_user.find(content="新しいグループ名").type("A社案件 / テスト設計 / ログイン画面").trigger("keydown.enter.exact")

    await _wait_until(lambda: len(app_env.todos().groups) == 3, "階層が作られません")
    groups = {g.name: g for g in app_env.todos().groups}
    assert groups["A社案件"].id == "a"
    assert groups["テスト設計"].parent_id == "a"
    assert groups["ログイン画面"].parent_id == groups["テスト設計"].id


async def test_escaped_slash_is_a_literal_character(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    app_user.find(content="新しいグループ名").type(r"入出力\/設定").trigger("keydown.enter.exact")

    await _wait_rows(app_user, 1)
    assert [g.name for g in app_env.todos().groups] == ["入出力/設定"]


async def test_invalid_path_creates_nothing(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    app_user.find(content="新しいグループ名").type("A / / C").trigger("keydown.enter.exact")

    await app_user.should_see("グループ名を入力してください")
    assert app_env.todos().groups == []
