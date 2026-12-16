"""毎回の見積り(編集フォームと、メインパネルからの自動の適用)。"""

from datetime import date

from nicegui.testing import User

from test.ui.harness import AppEnv, click_displayed, click_row, make_item, press, set_value, shows
from todoapp.domain.models import ScheduleType, today_estimate_seconds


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
