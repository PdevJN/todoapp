import pytest
from nicegui import ui
from nicegui.testing import User

from test.ui.harness import AppEnv, hides, make_item, press, select_tab, shows
from todoapp.domain.models import Category, Difficulty, Group, ScheduleType
from todoapp.domain.service import DifficultySummary, InterruptTotals, GroupSummary, ItemGapRow
from todoapp.ui.category_summary_dialog import UNCATEGORIZED_COLOR, difficulty_pie_data, gap_pie_data, group_pie_data, interrupt_pie_data, pie_chart_data


def test_pie_chart_data_uses_category_name_color_and_seconds() -> None:
    work = Category(name="仕事", color="#112233")

    data = pie_chart_data([(work, 3600)])

    assert data == [{"name": "仕事", "value": 3600, "itemStyle": {"color": "#112233"}}]


def test_pie_chart_data_excludes_zero_second_categories() -> None:
    work = Category(name="仕事")
    sales = Category(name="営業")

    data = pie_chart_data([(work, 60), (sales, 0)])

    assert [d["name"] for d in data] == ["仕事"]


def test_pie_chart_data_shows_uncategorized_in_gray_at_the_end() -> None:
    work = Category(name="仕事")

    data = pie_chart_data([(work, 60), (None, 1800)])

    assert data[-1] == {"name": "未定", "value": 1800, "itemStyle": {"color": UNCATEGORIZED_COLOR}}


def test_pie_chart_data_is_empty_without_records() -> None:
    assert pie_chart_data([]) == []
    assert pie_chart_data([(None, 0)]) == []


def test_gap_pie_data_uses_absolute_gap_and_gap_colors() -> None:
    over = ItemGapRow("超過", 600, 900, 600, 300)
    under = ItemGapRow("余り", 600, 300, 600, -300)

    data = gap_pie_data([over, under])

    assert [(d["name"], d["value"]) for d in data] == [("超過", 300), ("余り", 300)]
    assert data[0]["itemStyle"]["color"] == "rgba(229, 57, 53, 0.34)"
    assert data[1]["itemStyle"]["color"] == "rgba(30, 136, 229, 0.34)"


def test_gap_pie_data_tooltip_shows_signed_gap_estimate_and_cumulative() -> None:
    row = ItemGapRow("設計", 600, 967, 720, 247)

    data = gap_pie_data([row])

    assert data[0]["tooltip"] == "設計  GAP +00:04 (見積り 00:12 / 累積 00:16)"


def test_gap_pie_data_excludes_rows_without_gap_or_with_zero_gap() -> None:
    rows = [
        ItemGapRow("見積り無し", 60, 60, None, None),
        ItemGapRow("削除済み", 60, None, None, None),
        ItemGapRow("ぴったり", 60, 185, 185, 0.0),
        ItemGapRow("丸めて0", 60, 184.88, 185, -0.12),
        ItemGapRow("対象", 60, 100, 50, 50),
    ]

    assert [d["name"] for d in gap_pie_data(rows)] == ["対象"]


def test_gap_pie_data_is_empty_without_rows() -> None:
    assert gap_pie_data([]) == []


def test_group_pie_data_uses_cumulative_seconds_and_group_color_and_skips_zero() -> None:
    summaries = [
        GroupSummary(Group(name="設計", color="teal"), 2, 5 * 3600, 3600.0, 0),
        GroupSummary(Group(name="空", color="red"), 0, None, 0.0, 0),
    ]

    assert group_pie_data(summaries) == [{"name": "設計", "value": 3600.0, "itemStyle": {"color": "teal"}}]


async def test_summary_dialog_group_tab_lists_groups(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(
        items=[make_item("ログイン画面", ScheduleType.ONE_TIME, estimate_hours=2.0, group_id=group.id)],
        groups=[group],
    )
    await app_user.open("/")

    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")
    select_tab(app_user, "グループ別")

    await shows(app_user, "テスト設計")
    await shows(app_user, "02:00:00")
    await shows(app_user, "見積りがあるアイテム 1件の 見積り − 累積")


def test_group_pie_data_uses_top_level_groups_with_rolled_up_totals() -> None:
    a = Group(name="A社案件", color="red", id="a")
    b = Group(name="設計", color="blue", id="b", parent_id="a")
    summaries = [
        GroupSummary(a, 3, 3600, 5400.0, 0, parent_id=None, depth=1),
        GroupSummary(b, 2, 3600, 3600.0, 0, parent_id="a", depth=2),
        GroupSummary(Group(name="空", id="z"), 0, None, 0.0, 0, parent_id=None, depth=1),
    ]
    assert group_pie_data(summaries) == [{"name": "A社案件", "value": 5400.0, "itemStyle": {"color": "red"}}]


async def _open_group_tab(app_user: User) -> None:
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")
    select_tab(app_user, "グループ別")


async def test_group_tab_shows_tree_rows_and_a_direct_row_for_parents(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    app_env.seed(
        items=[make_item("直接", group_id="a", estimate_hours=1.0), make_item("子", group_id="b", estimate_hours=2.0)],
        groups=[a, b],
    )
    await _open_group_tab(app_user)

    await shows(app_user, "A社案件")
    await shows(app_user, "設計")
    await shows(app_user, "(このグループに直接入れたもの)")


async def test_group_tab_has_no_direct_row_when_nothing_is_directly_in_the_parent(
    app_user: User, app_env: AppEnv
) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    app_env.seed(items=[make_item("子", group_id="b")], groups=[a, b])
    await _open_group_tab(app_user)

    await shows(app_user, "設計")
    await hides(app_user, "(このグループに直接入れたもの)")


def _set_toggle(user: User, marker: str, value: str) -> None:
    [toggle] = user.find(marker=marker).elements
    assert isinstance(toggle, ui.toggle)
    toggle.set_value(value)


async def test_group_tab_toggle_collapses_the_children(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    app_env.seed(items=[make_item("直接", group_id="a")], groups=[a, b])  # 設計は空(メインパネルのバッジに出ない)
    await _open_group_tab(app_user)
    _set_toggle(app_user, "summary-group-filter", "all")  # 空の`設計`は既定の`進行中のみ`では隠れる
    await shows(app_user, "設計")

    app_user.find(marker="group-summary-toggle-a").click()
    await hides(app_user, "設計")

    app_user.find(marker="group-summary-toggle-a").click()
    await shows(app_user, "設計")


def test_difficulty_pie_data_uses_accumulated_seconds_and_difficulty_colors() -> None:
    summaries = [
        DifficultySummary(Difficulty.EASY, 2, 3600, 1800.0, -1800.0, 1),
        DifficultySummary(Difficulty.NORMAL, 0, None, 0.0, None, 0),
        DifficultySummary(Difficulty.HARD, 1, None, 7200.0, None, 0),
        DifficultySummary(None, 3, None, 600.0, None, 0),
    ]

    data = difficulty_pie_data(summaries)

    assert [d["name"] for d in data] == ["易", "難", "未設定"]  # 0秒の難易度は含めない
    assert [d["value"] for d in data] == [1800.0, 7200.0, 600.0]
    assert data[0]["itemStyle"] == {"color": "#03a9f4"}
    assert data[2]["itemStyle"] == {"color": UNCATEGORIZED_COLOR}
    assert data[0]["tooltip"] == "易  累積 00:30・2件 / GAP -00:30"
    assert data[1]["tooltip"] == "難  累積 02:00・1件 / GAP -"


def test_difficulty_pie_data_is_empty_without_accumulated_time() -> None:
    assert difficulty_pie_data([DifficultySummary(Difficulty.EASY, 1, None, 0.0, None, 0)]) == []


async def test_difficulty_tab_shows_totals_per_difficulty(app_user: User, app_env: AppEnv) -> None:
    easy = make_item("易しい", ScheduleType.ONE_TIME, estimate_hours=3.0, difficulty=Difficulty.EASY)
    app_env.seed(items=[easy, make_item("難しい", ScheduleType.ONE_TIME, difficulty=Difficulty.HARD)])
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")

    select_tab(app_user, "難易度別")

    await shows(app_user, "未設定")
    await shows(app_user, "03:00:00")  # 易の見積り合計


async def test_item_tab_shows_the_difficulty_column(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("難しい", ScheduleType.ONE_TIME, difficulty=Difficulty.HARD)])
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")
    select_tab(app_user, "アイテム別")

    await shows(app_user, "難易度")


def test_interrupt_pie_data_has_kind_slices_and_a_planned_slice() -> None:
    totals = InterruptTotals([("会議", 2, 2700.0), ("仕事", 0, 0.0), ("", 1, 600.0), ("電話", 1, 300.0)], 3600.0)

    data = interrupt_pie_data(totals)

    assert [d["name"] for d in data] == ["会議", "未分類", "電話", "予定タスク"]  # 0秒は含めない
    assert [d["value"] for d in data] == [2700.0, 600.0, 300.0, 3600.0]
    assert data[1]["itemStyle"] == {"color": UNCATEGORIZED_COLOR}
    assert data[3]["itemStyle"] == {"color": "#1976d2"}


def test_interrupt_pie_data_is_empty_without_any_time() -> None:
    assert interrupt_pie_data(InterruptTotals([("会議", 0, 0.0)], 0.0)) == []


async def test_interrupt_tab_lists_kinds_and_totals(app_user: User, app_env: AppEnv) -> None:
    from datetime import datetime, timedelta

    from todoapp.domain.models import ExecutionRecord

    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    record = ExecutionRecord(
        item_id="manual:x",
        item_name="会議",
        start_time=start,
        end_time=start + timedelta(minutes=30),
        manual=True,
        interrupt_kind="会議",
    )
    app_env.seed(records=[record])
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")

    select_tab(app_user, "割り込み別")

    await shows(app_user, "割り込み合計")
    await shows(app_user, "00:30:00")
    await shows(app_user, "未分類")


async def test_each_tab_shows_its_scope(app_user: User, app_env: AppEnv) -> None:
    from datetime import date

    from todoapp.ui.formatting import format_weekday

    app_env.seed()
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")

    today = date.today()
    day = f"{today:%m/%d}{format_weekday(today)}"
    expected = {
        "category": f"{day}の実行時間",
        "item": f"{day}の対象・実行したアイテム(累積・見積り・GAPは全期間)",
        "group": "全期間・終わっていないアイテムがあるグループ(合計は完了・終了済みを含む)",
        "difficulty": "全期間・現存する全アイテム(完了・終了済みを含む)",
        "interrupt": f"{day}の割り込み",
    }
    for tab, text in expected.items():
        [label] = app_user.find(marker=f"summary-scope-{tab}").elements
        assert isinstance(label, ui.label) and label.text == text
    # 稼働集計は月・期間の切り替えが範囲を示すため出さない
    with pytest.raises(AssertionError):
        app_user.find(marker="summary-scope-work")


async def test_item_tab_headers_explain_today_and_all_time(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認")])
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")
    select_tab(app_user, "アイテム別")

    await shows(app_user, "全期間")
