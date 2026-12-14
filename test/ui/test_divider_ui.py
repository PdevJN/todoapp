"""区切り行(背景色つき)の設定・表示。"""

from typing import Any, cast

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, click_displayed, click_row, hides, make_item, press, set_value, shows


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


def _is_visible(user: User, marker: str) -> bool:
    # `find`は非表示の要素を拾わない
    try:
        return len(user.find(marker=marker).elements) == 1
    except AssertionError:
        return False


async def test_edit_form_turns_an_item_into_a_divider_with_a_color(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("昼食", estimate_hours=1.0)])
    await _open_edit(app_user, "昼食")

    set_value(app_user, "edit-divider", True)
    set_value(app_user, "edit-divider-color", "#80cbc4")
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    saved = app_env.todos().items[0]
    assert saved.divider_color == "#80cbc4"
    assert saved.estimate_hours == 0  # 区切りは見積りを持たない


async def test_edit_form_hides_the_color_until_divider_is_on(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("昼食")])
    await _open_edit(app_user, "昼食")
    assert not _is_visible(app_user, "edit-divider-color")

    set_value(app_user, "edit-divider", True)

    assert _is_visible(app_user, "edit-divider-color")
    assert not _is_visible(app_user, "edit-difficulty")


async def test_edit_form_rejects_a_malformed_color(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("昼食")])
    await _open_edit(app_user, "昼食")
    set_value(app_user, "edit-divider", True)
    set_value(app_user, "edit-divider-color", "red")

    click_displayed(app_user, "保存")

    assert app_user.notify.contains("区切りの色は#RRGGBBの形式で指定してください")
    assert app_env.todos().items[0].divider_color is None


async def test_saving_the_divider_is_one_undo_step(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("昼食")])
    await _open_edit(app_user, "昼食")
    set_value(app_user, "edit-divider", True)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].divider_color is not None

    await press(app_user, "z", ctrl=True)

    await _wait_until(lambda: app_env.todos().items[0].divider_color is None, "取り消されません")


async def test_main_panel_row_uses_the_divider_color_as_background(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("昼食", divider_color="#ffe082"), make_item("通常")])

    await app_user.open("/")

    await shows(app_user, "昼食")
    [label] = app_user.find("昼食").elements
    row = cast(Any, cast(Any, label.parent_slot).parent)
    assert "todo-divider" in row.classes
    assert row.style.get("--divider-rgb") == "255, 224, 130"  # 濃さと文字色は、テーマ別のCSSで切り替える
    [normal] = app_user.find("通常").elements
    assert "todo-divider" not in cast(Any, cast(Any, normal.parent_slot).parent).classes


async def test_list_rows_carry_the_divider_color(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("昼食", divider_color="#1a237e"), make_item("通常")])
    await app_user.open("/")
    await press(app_user, "Escape")
    await shows(app_user, "編集一覧")
    [table] = [t for t in app_user.find(kind=ui.table).elements if any(c["name"] == "end" for c in t.columns)]

    rows = {r["name"]: r for r in table.rows}

    assert (rows["昼食"]["divider_color"], rows["昼食"]["divider_text_color"]) == ("#1a237e", "#ffffff")
    assert rows["通常"]["divider_color"] == ""


async def test_category_edit_dialog_saves_exclude_from_copy(app_user: User, app_env: AppEnv) -> None:
    from todoapp.domain.models import Category

    app_env.seed(categories=[Category(name="休憩")])
    await app_user.open("/")
    await press(app_user, "g")
    await shows(app_user, "カテゴリ一覧")
    category = app_env.todos().categories[0]
    [table] = [t for t in app_user.find(kind=ui.table).elements if any(c["name"] == "prj_code" for c in t.columns)]
    UserInteraction(app_user, {table}, None).trigger("rowClick", [{}, {"id": category.id}])
    await press(app_user, "e")
    await shows(app_user, "カテゴリの編集")

    set_value(app_user, "category-exclude-copy", True)
    click_displayed(app_user, "保存")
    await hides(app_user, "カテゴリの編集")

    assert app_env.todos().categories[0].exclude_from_copy is True


async def test_selected_divider_row_is_marked_for_the_dark_theme_outline(app_user: User, app_env: AppEnv) -> None:
    """ダークの選択色(`bg-blue-50`の!important)が区切りの色を青で上書きしないよう区切りの色を保ち、選択は太い枠で示す。"""
    from todoapp.ui.main_view import _DIVIDER_CSS

    app_env.seed(items=[make_item("昼食", divider_color="#1a237e"), make_item("通常")])
    await app_user.open("/")
    await shows(app_user, "昼食")
    [label] = app_user.find("昼食").elements
    row = cast(Any, cast(Any, label.parent_slot).parent)
    assert "border-primary" not in row.classes

    click_row(app_user, "昼食")

    assert {"todo-divider", "border-primary", "bg-blue-50"} <= set(row.classes)
    assert "body.body--dark .todo-divider.bg-blue-50 { background-color: rgba(var(--divider-rgb), 0.85) !important; }" in _DIVIDER_CSS
    assert "body.body--dark .todo-divider.border-primary { outline: 2px solid" in _DIVIDER_CSS
