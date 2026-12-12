"""難易度の設定(編集フォーム)・バッジ・絞り込み。"""

from typing import Any, cast

from nicegui import ui
from nicegui.testing import User

from test.ui.harness import AppEnv, _wait_until, click_displayed, click_row, hides, make_item, press, set_value, shows
from todoapp.domain.models import Difficulty, ScheduleType


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    await _edit_row(app_user, name)


async def _edit_row(app_user: User, name: str) -> None:
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


async def test_edit_form_sets_and_clears_the_difficulty(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")])
    await _open_edit(app_user, "画面A")
    [select] = app_user.find(marker="edit-difficulty").elements
    assert cast(Any, select).value is None

    set_value(app_user, "edit-difficulty", "hard")
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].difficulty is Difficulty.HARD

    await _edit_row(app_user, "画面A")
    [select] = app_user.find(marker="edit-difficulty").elements
    assert cast(Any, select).value == "hard"
    set_value(app_user, "edit-difficulty", None)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].difficulty is None


async def test_saving_the_form_with_a_difficulty_is_one_undo_step(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")])
    await _open_edit(app_user, "画面A")
    set_value(app_user, "edit-difficulty", "easy")
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].difficulty is Difficulty.EASY

    await press(app_user, "z", ctrl=True)

    await _wait_until(lambda: app_env.todos().items[0].difficulty is None, "取り消されません")


def _list_table(user: User) -> ui.table:
    [table] = [t for t in user.find(kind=ui.table).elements if any(c["name"] == "end" for c in t.columns)]
    return table


async def _open_list(user: User) -> ui.table:
    await user.open("/")
    await press(user, "Escape")
    await shows(user, "編集一覧")
    return _list_table(user)


async def test_main_panel_shows_the_difficulty_badge_with_tooltip(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("難しい作業", difficulty=Difficulty.HARD), make_item("未設定の作業")])

    await app_user.open("/")

    await shows(app_user, "難しい作業")
    tooltips = [t.text for t in app_user.find(kind=ui.tooltip).elements]
    assert "難易度: 難" in tooltips
    assert sum(1 for t in tooltips if t.startswith("難易度:")) == 1  # 未設定はバッジを出さない


async def test_list_rows_carry_the_difficulty_label_and_color(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("A", difficulty=Difficulty.EASY), make_item("B")])
    table = await _open_list(app_user)

    rows = {r["name"]: r for r in table.rows}

    assert (rows["A"]["difficulty_label"], rows["A"]["difficulty_color"]) == ("易", "light-blue")
    assert rows["B"]["difficulty_label"] == ""


async def test_list_difficulty_filter_narrows_the_list(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[
            make_item("A", ScheduleType.ONE_TIME, difficulty=Difficulty.EASY),
            make_item("B", ScheduleType.ONE_TIME, difficulty=Difficulty.HARD),
            make_item("C", ScheduleType.ONE_TIME),
        ]
    )
    table = await _open_list(app_user)
    assert {r["name"] for r in table.rows} == {"A", "B", "C"}

    set_value(app_user, "list-difficulty-filter", "hard")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"B"}, "難で絞り込まれません")

    set_value(app_user, "list-difficulty-filter", "__none__")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"C"}, "未設定で絞り込まれません")

    set_value(app_user, "list-difficulty-filter", "__all__")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A", "B", "C"}, "絞り込みを解除できません")
