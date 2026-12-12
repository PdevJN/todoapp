"""アイテムへのグループの割り当て(編集フォームの選択欄・`a`キーのダイアログ)。"""

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, click_displayed, click_row, hides, make_item, press, set_value, shows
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
