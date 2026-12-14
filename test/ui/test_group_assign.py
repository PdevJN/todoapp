"""アイテムへのグループの割り当て(編集フォームの選択欄・`a`キーのダイアログ)。"""

from typing import Any, cast

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, click_displayed, click_row, hides, make_item, press, set_value, shows
from test.ui.test_group_hierarchy_ui import _group_table
from todoapp.domain.models import Group


async def test_edit_form_assigns_and_clears_the_group(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(items=[make_item("ログイン画面")], groups=[group])
    await app_user.open("/")
    click_row(app_user, "ログイン画面")

    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")
    set_value(app_user, "edit-group", group.id)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].group_id == group.id

    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")
    set_value(app_user, "edit-group", None)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].group_id is None


async def test_a_key_assigns_the_group_to_all_selected_items(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(items=[make_item("画面A"), make_item("画面B"), make_item("画面C")], groups=[group])
    await app_user.open("/")
    click_row(app_user, "画面A")
    click_row(app_user, "画面B", shift=True)

    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    click_displayed(app_user, "テスト設計")

    await hides(app_user, "グループを選択")
    assert [i.group_id for i in app_env.todos().items] == [group.id, group.id, None]


async def test_a_key_can_remove_the_group(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="G")
    app_env.seed(items=[make_item("画面A", group_id=group.id)], groups=[group])
    await app_user.open("/")
    click_row(app_user, "画面A")

    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    click_displayed(app_user, "グループなし")

    await hides(app_user, "グループを選択")
    assert app_env.todos().items[0].group_id is None


async def test_a_key_without_selection_does_not_open_the_dialog(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")], groups=[Group(name="G")])
    await app_user.open("/")

    await press(app_user, "a")

    await hides(app_user, "グループを選択")


async def test_a_key_works_on_the_edit_list(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="割当先")
    item = make_item("画面A")
    app_env.seed(items=[item], groups=[group])
    await app_user.open("/")
    await press(app_user, "Escape")
    await shows(app_user, "編集一覧")
    [table] = [t for t in app_user.find(kind=ui.table).elements if any(c["name"] == "end" for c in t.columns)]
    UserInteraction(app_user, {table}, None).trigger("rowClick", [{}, {"id": item.id}])

    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    click_displayed(app_user, "割当先")

    await hides(app_user, "グループを選択")
    assert app_env.todos().items[0].group_id == group.id


# --- グループの作成(割り当てダイアログ・編集フォーム・新規登録の入力欄) --------------------------


async def test_pick_dialog_creates_a_group_and_assigns_it_to_the_selected_items(
    app_user: User, app_env: AppEnv
) -> None:
    app_env.seed(items=[make_item("画面A"), make_item("画面B")])
    await app_user.open("/")
    click_row(app_user, "画面A")
    click_row(app_user, "画面B", shift=True)
    await press(app_user, "a")
    await shows(app_user, "グループを選択")

    app_user.find(content="追加して割り当て").type("  新規設計  ").trigger("keydown.enter.exact")

    await hides(app_user, "グループを選択")
    data = app_env.todos()
    [group] = data.groups
    assert group.name == "新規設計"
    assert [i.group_id for i in data.items] == [group.id, group.id]


async def test_pick_dialog_rejects_invalid_and_duplicate_names(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")], groups=[Group(name="既存")])
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "a")
    await shows(app_user, "グループを選択")

    app_user.find(content="追加して割り当て").type("既存").trigger("keydown.enter.exact")
    await app_user.should_see("同じ名前のグループが既にあります")
    app_user.find(content="追加して割り当て").type("a\tb").trigger("keydown.enter.exact")
    await app_user.should_see("グループ名に制御文字は使えません")

    await shows(app_user, "グループを選択")  # ダイアログは開いたまま
    data = app_env.todos()
    assert [g.name for g in data.groups] == ["既存"]
    assert data.items[0].group_id is None


async def test_edit_form_can_create_a_group_and_selects_it(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")])
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    click_displayed(app_user, "新規グループ")
    await shows(app_user, "グループを作成")
    set_value(app_user, "group-create-input", "ここで作る")
    click_displayed(app_user, "作成して選択")
    await hides(app_user, "グループを作成")

    [group] = app_env.todos().groups  # グループはその場で作られる
    assert group.name == "ここで作る"
    [select] = app_user.find(marker="edit-group").elements
    assert cast(Any, select).value == group.id
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].group_id == group.id


async def test_edit_form_create_rejects_duplicate_name_and_keeps_the_dialog_open(
    app_user: User, app_env: AppEnv
) -> None:
    app_env.seed(items=[make_item("画面A")], groups=[Group(name="既存")])
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    click_displayed(app_user, "新規グループ")
    await shows(app_user, "グループを作成")
    set_value(app_user, "group-create-input", "既存")
    click_displayed(app_user, "作成して選択")

    await app_user.should_see("同じ名前のグループが既にあります")
    await shows(app_user, "グループを作成")
    assert [g.name for g in app_env.todos().groups] == ["既存"]


async def test_alt_enter_in_the_new_item_input_opens_the_group_pick(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(groups=[Group(name="G")])
    await app_user.open("/")

    app_user.find(content="新しいアイテム").type("画面X").trigger("keydown.enter.alt")

    await shows(app_user, "グループを選択")
    click_displayed(app_user, "G")
    await hides(app_user, "グループを選択")
    [item] = app_env.todos().items
    assert item.name == "画面X"
    assert item.group_id == app_env.todos().groups[0].id


def _tree_groups() -> list[Group]:
    a = Group(name="A社案件", id="a")
    return [
        a,
        Group(name="テスト設計", id="b", parent_id="a"),
        Group(name="ログイン画面", id="c", parent_id="b"),
        Group(name="製造", id="e", parent_id="a"),
        Group(name="B社案件", id="d"),
    ]


async def _open_pick(app_user: User, app_env: AppEnv, **item_kwargs: Any) -> None:
    app_env.seed(items=[make_item("画面A", **item_kwargs)], groups=_tree_groups())
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "a")
    await shows(app_user, "グループを選択")


async def test_pick_dialog_shows_the_tree(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)
    for name in ("A社案件", "テスト設計", "ログイン画面", "製造", "B社案件"):
        await shows(app_user, name)


async def test_search_filters_by_path_and_enter_assigns_the_first_match(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)

    search = app_user.find(marker="group-pick-search")
    search.type("ログイン")
    await hides(app_user, "B社案件")
    await shows(app_user, "A社案件")
    search.trigger("keydown.enter.exact")

    await hides(app_user, "グループを選択")
    assert app_env.todos().items[0].group_id == "c"


async def test_arrow_keys_move_the_cursor_and_enter_assigns(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)

    search = app_user.find(marker="group-pick-search")
    search.type("設計")  # テスト設計と、パスに含むログイン画面が一致(先頭はA社案件・祖先)
    await hides(app_user, "B社案件")
    search.trigger("keydown.down")
    search.trigger("keydown.enter.exact")

    await hides(app_user, "グループを選択")
    assert app_env.todos().items[0].group_id == "c"  # 最初の一致(テスト設計)から1つ下


async def test_enter_with_no_match_assigns_nothing(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)
    search = app_user.find(marker="group-pick-search")
    search.type("存在しない")
    await shows(app_user, "該当するグループがありません")
    search.trigger("keydown.enter.exact")
    assert app_env.todos().items[0].group_id is None
    await shows(app_user, "グループを選択")


async def test_recent_groups_are_listed_first_and_enter_picks_the_most_recent(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env, group_id="c")
    click_displayed(app_user, "製造")
    await hides(app_user, "グループを選択")

    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    await shows(app_user, "最近使った")
    await shows(app_user, "A社案件 / 製造")
    app_user.find(marker="group-pick-search").trigger("keydown.enter.exact")

    await hides(app_user, "グループを選択")
    assert app_env.todos().items[0].group_id == "e"


async def test_recent_group_that_was_deleted_is_not_listed(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)
    click_displayed(app_user, "製造")
    await hides(app_user, "グループを選択")

    await press(app_user, "G", shift=True)
    await shows(app_user, "グループ一覧")
    UserInteraction(app_user, {_group_table(app_user)}, None).trigger("rowClick", [{}, {"id": "e"}])
    await press(app_user, "Delete")
    await shows(app_user, "グループなしに戻ります")
    app_user.find(kind=ui.button, content="削除する").click()
    await _wait_until(lambda: all(g.id != "e" for g in app_env.todos().groups), "グループが削除されません")
    await press(app_user, "Escape")
    await hides(app_user, "グループ一覧")

    click_row(app_user, "画面A")
    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    await hides(app_user, "A社案件 / 製造")


async def test_edit_form_options_are_paths_with_recent_first(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A"), make_item("画面B")], groups=_tree_groups())
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    click_displayed(app_user, "製造")
    await hides(app_user, "グループを選択")

    click_row(app_user, "画面B")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    [select] = app_user.find(marker="edit-group").elements
    assert isinstance(select, ui.select)
    labels = list(select.options.values()) if isinstance(select.options, dict) else []
    assert labels[0] == "グループなし"
    assert labels[1] == "A社案件 / 製造"
    assert labels.count("A社案件 / 製造") == 1
    assert "A社案件 / テスト設計 / ログイン画面" in labels
    assert "use-input" in select.props


async def test_edit_form_can_assign_a_nested_group(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")], groups=_tree_groups())
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    set_value(app_user, "edit-group", "c")
    click_displayed(app_user, "保存")

    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].group_id == "c"


async def test_pick_dialog_creates_a_path_and_assigns_the_leaf(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")])
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "a")
    await shows(app_user, "グループを選択")

    app_user.find(content="追加して割り当て").type("A社 / 設計").trigger("keydown.enter.exact")

    await hides(app_user, "グループを選択")
    data = app_env.todos()
    leaf = next(g for g in data.groups if g.name == "設計")
    assert leaf.parent_id == next(g.id for g in data.groups if g.name == "A社")
    assert data.items[0].group_id == leaf.id


async def test_edit_form_create_dialog_accepts_a_path(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")])
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    click_displayed(app_user, "新規グループ")
    await shows(app_user, "グループを作成")
    set_value(app_user, "group-create-input", "A社 / 設計")
    click_displayed(app_user, "作成して選択")
    await hides(app_user, "グループを作成")

    leaf = next(g for g in app_env.todos().groups if g.name == "設計")
    [select] = app_user.find(marker="edit-group").elements
    assert cast(Any, select).value == leaf.id


async def test_pick_dialog_rows_are_readable_in_dark_mode_and_do_not_shrink(app_user: User, app_env: AppEnv) -> None:
    """`グループなし`とカーソルの枠線は色をテーマ別に明示し(ダークでも読める・見える)、行は縮めずにスクロールさせる。"""
    groups = [Group(name=f"グループ{n:02d}") for n in range(12)]
    app_env.seed(items=[make_item("画面A")], groups=groups)
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "a")
    await shows(app_user, "グループを選択")

    [none_row] = [e for e in app_user.find(kind=ui.label, content="グループなし").elements if e.text == "グループなし"]
    assert "group-pick-none" in none_row.classes
    assert "bg-grey-3" not in none_row.classes
    assert "shrink-0" in none_row.classes
    for n in range(12):
        [row] = app_user.find(kind=ui.label, content=f"グループ{n:02d}").elements
        assert "shrink-0" in row.classes

    # カーソルの枠線は、テーマ別に色を決めるクラス(黒固定の`ring-black`ではない)
    app_user.find(marker="group-pick-search").trigger("keydown.down")
    [first] = app_user.find(kind=ui.label, content="グループ00").elements
    assert "group-pick-cursor" in first.classes
    assert "ring-black" not in first.classes
