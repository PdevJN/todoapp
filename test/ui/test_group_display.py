"""メインパネル・編集一覧でのグループのバッジ・絞り込み・合計行。"""

from typing import Any, cast

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, hides, make_item, press, set_value, shows
from todoapp.domain.models import Group, ScheduleType


def _list_table(user: User) -> ui.table:
    [table] = [t for t in user.find(kind=ui.table).elements if any(c["name"] == "end" for c in t.columns)]
    return table


async def _open_list(user: User) -> ui.table:
    await user.open("/")
    await press(user, "Escape")
    await shows(user, "編集一覧")
    return _list_table(user)


async def test_main_panel_shows_the_group_badge_with_totals_tooltip(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(
        items=[
            make_item("ログイン画面", ScheduleType.ONE_TIME, estimate_hours=2.0, group_id=group.id),
            make_item("グループ外", ScheduleType.ONE_TIME),
        ],
        groups=[group],
    )

    await app_user.open("/")

    await shows(app_user, "テスト設計")
    tooltips = [t.text for t in app_user.find(kind=ui.tooltip).elements]
    assert "見積り 02:00:00 / 累積 00:00:00 / 残り 02:00:00" in "".join(tooltips)


async def test_list_rows_carry_the_group_label_and_color(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計", color="teal")
    app_env.seed(items=[make_item("A", group_id=group.id), make_item("B")], groups=[group])

    table = await _open_list(app_user)

    rows = {row["name"]: row for row in table.rows}
    assert (rows["A"]["group_label"], rows["A"]["group_color"]) == ("テスト設計", "teal")
    assert rows["B"]["group_label"] == ""


async def test_item_pointing_to_a_missing_group_shows_no_badge(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("A", group_id="missing")])

    table = await _open_list(app_user)

    assert table.rows[0]["group_label"] == ""


async def test_group_filter_narrows_the_list(app_user: User, app_env: AppEnv) -> None:
    g1, g2 = Group(name="G1"), Group(name="G2")
    app_env.seed(
        items=[make_item("A", group_id=g1.id), make_item("B", group_id=g2.id), make_item("C")], groups=[g1, g2]
    )
    table = await _open_list(app_user)
    assert {r["name"] for r in table.rows} == {"A", "B", "C"}

    set_value(app_user, "list-group-filter", g1.id)
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A"}, "G1で絞り込まれません")

    set_value(app_user, "list-group-filter", "__none__")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"C"}, "グループなしで絞り込まれません")

    set_value(app_user, "list-group-filter", "__all__")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A", "B", "C"}, "絞り込みを解除できません")


async def test_summary_line_is_shown_only_while_filtering_by_a_group(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(
        items=[
            make_item("ログイン画面", estimate_hours=2.0, group_id=group.id),
            make_item("一覧画面", estimate_hours=3.0, group_id=group.id),
        ],
        groups=[group],
    )
    await _open_list(app_user)
    await hides(app_user, "見積り 05:00:00")

    set_value(app_user, "list-group-filter", group.id)
    await shows(app_user, "テスト設計: 見積り 05:00:00 / 累積 00:00:00 / 残り 05:00:00")

    set_value(app_user, "list-group-filter", "__all__")
    await hides(app_user, "見積り 05:00:00")


async def test_group_filter_resets_when_the_filtered_group_is_deleted(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="G")
    app_env.seed(items=[make_item("A", group_id=group.id), make_item("B")], groups=[group])
    table = await _open_list(app_user)
    set_value(app_user, "list-group-filter", group.id)
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A"}, "絞り込まれません")

    # メイン画面へ戻り、グループ一覧でそのグループを削除する
    await press(app_user, "Escape")
    await press(app_user, "G", shift=True)
    await shows(app_user, "グループ一覧")
    [group_table] = [t for t in app_user.find(kind=ui.table).elements if any(c["name"] == "count" for c in t.columns)]
    UserInteraction(app_user, {group_table}, None).trigger("rowClick", [{}, {"id": group.id}])
    await press(app_user, "Delete")
    app_user.find(kind=ui.button, content="削除する").click()

    [group_filter] = app_user.find(marker="list-group-filter").elements
    await _wait_until(lambda: cast(Any, group_filter).value == "__all__", "絞り込みが解除されません")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A", "B"}, "一覧が全件に戻りません")


async def test_edit_list_filter_on_a_parent_includes_descendants(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    other = Group(name="B社案件", id="d")
    app_env.seed(
        items=[make_item("直接", group_id="a"), make_item("子", group_id="b"), make_item("別", group_id="d")],
        groups=[a, b, other],
    )
    table = await _open_list(app_user)

    set_value(app_user, "list-group-filter", "a")

    await _wait_until(lambda: {r["name"] for r in table.rows} == {"直接", "子"}, "子孫まで絞り込まれません")


async def test_main_badge_tooltip_shows_the_path_and_each_level(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    app_env.seed(items=[make_item("動き", group_id="b", estimate_hours=1.0)], groups=[a, b])
    await app_user.open("/")
    await shows(app_user, "動き")

    text = "".join(t.text for t in app_user.find(kind=ui.tooltip).elements)
    assert "A社案件 / 設計" in text and "A社案件: " in text and "設計: " in text


async def test_group_filter_labels_include_path_for_same_names(app_user: User, app_env: AppEnv) -> None:
    a, b = Group(name="A社", id="a"), Group(name="B社", id="b")
    a_design = Group(name="設計", id="ad", parent_id="a")
    b_design = Group(name="設計", id="bd", parent_id="b")
    app_env.seed(items=[make_item("X")], groups=[a, a_design, b, b_design])
    await _open_list(app_user)

    [group_filter] = app_user.find(marker="list-group-filter").elements
    options = cast(Any, group_filter).options

    assert options["ad"].endswith("(A社 / 設計)")
    assert options["bd"].endswith("(B社 / 設計)")
    assert options["a"] == "A社"
