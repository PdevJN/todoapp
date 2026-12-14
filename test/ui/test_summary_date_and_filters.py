"""集計画面の日付の移動(カテゴリ別・アイテム別・割り込み別)と、全期間タブの絞り込み(グループ別・難易度別)。"""

from datetime import date, datetime, time, timedelta

from nicegui import ui
from nicegui.testing import User

from test.ui.harness import AppEnv, hides, make_item, make_record, press, select_tab, shows
from todoapp.domain.models import Difficulty, Group, ScheduleType
from todoapp.ui.formatting import format_weekday

TODAY = date.today()
YESTERDAY = TODAY - timedelta(days=1)
_WORKDAYS_AROUND_TODAY = {d: True for d in (YESTERDAY, TODAY, TODAY + timedelta(days=1))}


def _day(day: date) -> str:
    return f"{day:%m/%d}{format_weekday(day)}"


def _scope(user: User, key: str) -> str:
    [label] = user.find(marker=f"summary-scope-{key}").elements
    assert isinstance(label, ui.label)
    return str(label.text)


def _set_toggle(user: User, marker: str, value: str) -> None:
    [toggle] = user.find(marker=marker).elements
    assert isinstance(toggle, ui.toggle)
    toggle.set_value(value)


async def _open_summary(app_user: User) -> None:
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")


def _yesterday_record_env(app_env: AppEnv) -> None:
    item = make_item("設計")
    start = datetime.combine(YESTERDAY, time(9, 0))
    app_env.seed(
        items=[item],
        records=[make_record(item, start, start + timedelta(hours=2))],
        workday_overrides=_WORKDAYS_AROUND_TODAY,
    )


async def test_prev_day_button_shows_the_previous_workday(app_user: User, app_env: AppEnv) -> None:
    _yesterday_record_env(app_env)
    await _open_summary(app_user)
    await shows(app_user, "本日の記録はまだありません")

    app_user.find(marker="summary-prev-day").click()

    assert _scope(app_user, "category") == f"{_day(YESTERDAY)}の実行時間"
    assert _scope(app_user, "interrupt") == f"{_day(YESTERDAY)}の割り込み"
    await shows(app_user, "02:00")


async def test_arrow_keys_move_the_summary_date(app_user: User, app_env: AppEnv) -> None:
    _yesterday_record_env(app_env)
    await _open_summary(app_user)

    await press(app_user, "ArrowLeft")
    assert _scope(app_user, "category") == f"{_day(YESTERDAY)}の実行時間"

    await press(app_user, "ArrowRight", shift=True)
    assert _scope(app_user, "category") == f"{_day(TODAY)}の実行時間"


async def test_date_navigation_is_hidden_on_the_all_time_tabs(app_user: User, app_env: AppEnv) -> None:
    app_env.seed()
    await _open_summary(app_user)
    [nav] = app_user.find(marker="summary-date-nav").elements
    assert nav.visible

    select_tab(app_user, "グループ別")
    assert not nav.visible


async def test_reopening_starts_from_today(app_user: User, app_env: AppEnv) -> None:
    _yesterday_record_env(app_env)
    await _open_summary(app_user)
    app_user.find(marker="summary-prev-day").click()
    app_user.find(marker="summary-close").click()
    await hides(app_user, "集計画面")

    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")

    assert _scope(app_user, "category") == f"{_day(TODAY)}の実行時間"


async def test_group_tab_hides_finished_groups_until_all_is_selected(app_user: User, app_env: AppEnv) -> None:
    parent = Group(name="A社案件")
    child = Group(name="テスト設計", parent_id=parent.id)
    finished = Group(name="終わった案件")
    app_env.seed(
        items=[
            make_item("途中", ScheduleType.ONE_TIME, group_id=child.id),
            make_item("済み", ScheduleType.ONE_TIME, group_id=finished.id, done_date=TODAY),
        ],
        groups=[parent, child, finished],
    )
    await _open_summary(app_user)
    select_tab(app_user, "グループ別")

    await shows(app_user, "A社案件")  # 終わっていない子孫があるので親も残る
    await shows(app_user, "テスト設計")
    await hides(app_user, "終わった案件")

    _set_toggle(app_user, "summary-group-filter", "all")

    await shows(app_user, "終わった案件")


async def test_difficulty_tab_can_be_limited_to_finished_items(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[
            make_item("済み", ScheduleType.ONE_TIME, difficulty=Difficulty.HARD, estimate_hours=1.0, done_date=TODAY),
            make_item("途中", ScheduleType.ONE_TIME, difficulty=Difficulty.HARD, estimate_hours=2.0),
        ]
    )
    await _open_summary(app_user)
    select_tab(app_user, "難易度別")
    await shows(app_user, "03:00")  # 見積り合計(すべて)

    _set_toggle(app_user, "summary-difficulty-filter", "finished")

    await hides(app_user, "03:00")
    assert "終わったアイテム" in _scope(app_user, "difficulty")
