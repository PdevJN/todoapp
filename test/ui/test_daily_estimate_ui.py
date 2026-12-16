"""毎回の見積り(編集フォームと、メインパネルからの自動の適用)。"""

from datetime import date, timedelta

from nicegui.testing import User

from test.ui.harness import AppEnv, click_displayed, click_row, hides, make_item, press, select_toggle, set_value, shows
from todoapp.domain.models import DailyEstimate, ScheduleType, today_estimate_seconds


def _is_shown(user: User, marker: str) -> bool:
    try:
        return len(user.find(marker=marker).elements) == 1
    except AssertionError:
        return False


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


async def test_row_is_shown_only_for_repeating_non_divider(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)])
    await _open_edit(app_user, "メール確認")
    assert _is_shown(app_user, "edit-daily-row")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    assert not _is_shown(app_user, "edit-daily-row")

    set_value(app_user, "edit-schedule", ScheduleType.DAILY.value)
    set_value(app_user, "edit-divider", True)
    assert not _is_shown(app_user, "edit-daily-row")


async def test_saving_without_touching_today_applies_the_default(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)])
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-daily-minutes", 30)
    click_displayed(app_user, "保存")

    [item] = app_env.todos().items
    assert item.daily_estimate_hours == 0.5
    assert today_estimate_seconds(item, date.today()) == 30 * 60


async def test_existing_today_value_is_kept_when_the_default_changes(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY, today_estimate_hours=1.0, today_estimate_date=date.today())
    app_env.seed(items=[item])
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-daily-minutes", 30)
    click_displayed(app_user, "保存")

    [saved] = app_env.todos().items
    assert saved.daily_estimate_hours == 0.5
    assert today_estimate_seconds(saved, date.today()) == 3600


async def test_switching_to_one_time_clears_the_default(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY, daily_estimate_hours=0.5)])
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    click_displayed(app_user, "保存")

    assert app_env.todos().items[0].daily_estimate_hours == 0.0


async def test_save_is_one_undo(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)])
    await _open_edit(app_user, "メール確認")
    set_value(app_user, "edit-daily-minutes", 30)
    click_displayed(app_user, "保存")

    await press(app_user, "z", ctrl=True)

    [item] = app_env.todos().items
    assert item.daily_estimate_hours == 0.0
    assert today_estimate_seconds(item, date.today()) is None


# --- メインパネルからの自動の適用 --------------------------------------------------------------


async def test_opening_the_main_panel_applies_the_default(app_user: User, app_env: AppEnv) -> None:
    yesterday = date.today() - timedelta(days=1)
    item = make_item(
        "メール確認",
        ScheduleType.DAILY,
        anchor_date=yesterday,
        daily_estimate_hours=0.5,
        today_estimate_hours=0.5,
        today_estimate_date=yesterday,
    )
    app_env.seed(items=[item], estimate_history=[DailyEstimate(yesterday, item.id, 30 * 60)])

    await app_user.open("/")

    await shows(app_user, "本日の見積り 30分")
    [saved] = app_env.todos().items
    assert today_estimate_seconds(saved, date.today()) == 30 * 60
    assert [e.day for e in app_env.todos().estimate_history] == [yesterday, date.today()]


async def test_unskipping_on_the_main_panel_applies_the_default(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY, daily_estimate_hours=0.5, skip_date=date.today())
    app_env.seed(items=[item])
    await app_user.open("/")
    select_toggle(app_user, "スキップのみ")
    await shows(app_user, "メール確認")
    click_row(app_user, "メール確認")

    await press(app_user, "S", shift=True)

    await hides(app_user, "メール確認")  # スキップのみの絞り込みから外れる(再描画で毎回の見積りが入る)
    [saved] = app_env.todos().items
    assert today_estimate_seconds(saved, date.today()) == 30 * 60


# --- 保存する本日の見積りの判定 ---------------------------------------------------------------


def test_today_estimate_is_saved_only_when_changed_on_the_same_day() -> None:
    from todoapp.ui.edit_dialog import today_estimate_to_save

    today = date.today()
    assert today_estimate_to_save(0.5, 0.5, today, today) is None
    assert today_estimate_to_save(0.0, 0.5, today, today) == 0.0


def test_today_estimate_shown_is_saved_after_midnight() -> None:
    from todoapp.ui.edit_dialog import today_estimate_to_save

    today = date.today()
    # 前日に開いたフォームの値は前日のもの。日付が変わった後の保存では、表示中の値を今日の分として書く
    assert today_estimate_to_save(0.0, 0.0, today - timedelta(days=1), today) == 0.0

