"""稼働日だけ表示(編集フォームのスイッチ・メインパネルでの表示)。"""

from datetime import date, timedelta

from nicegui.testing import User

from test.ui.harness import AppEnv, _row_of, _wait_until, click_displayed, click_row, hides, make_item, minutes_ago, press, set_value, shows
from todoapp.domain.models import ExecutionRecord, ScheduleType


def _is_shown(user: User, marker: str) -> bool:
    try:
        return len(user.find(marker=marker).elements) == 1
    except AssertionError:
        return False


def _next_dates_text(user: User) -> str:
    [label] = user.find(marker="edit-next-dates").elements
    return str(getattr(label, "text", ""))


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


async def test_switch_is_shown_only_for_repeating_schedules(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)], workday_overrides={date.today(): True})
    await _open_edit(app_user, "メール確認")
    assert _is_shown(app_user, "edit-workdays-only")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)

    assert not _is_shown(app_user, "edit-workdays-only")


async def test_saving_the_switch_is_one_undo_step(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)], workday_overrides={date.today(): True})
    await _open_edit(app_user, "メール確認")
    set_value(app_user, "edit-workdays-only", True)
    set_value(app_user, "edit-interval", 2)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    saved = app_env.todos().items[0]
    assert (saved.interval, saved.workdays_only) == (2, True)

    await press(app_user, "z", ctrl=True)

    await _wait_until(lambda: app_env.todos().items[0].interval == 1, "取り消されません")
    assert app_env.todos().items[0].workdays_only is False  # 間隔と同じ1回のUndoで戻る


async def test_switching_to_one_time_turns_it_off_on_save(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY, workdays_only=True)], workday_overrides={date.today(): True})
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].workdays_only is False


async def test_plain_daily_shows_the_next_dates_when_the_switch_is_on(app_user: User, app_env: AppEnv) -> None:
    tomorrow = date.today() + timedelta(days=1)
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)], workday_overrides={tomorrow: False})
    await _open_edit(app_user, "メール確認")
    assert not _is_shown(app_user, "edit-next-dates")

    set_value(app_user, "edit-workdays-only", True)

    assert _is_shown(app_user, "edit-next-dates")
    assert tomorrow.strftime("%m/%d") not in _next_dates_text(app_user)  # 稼働日でない明日は飛ばす


async def test_main_panel_hides_on_items_on_a_non_workday(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[make_item("メール確認", ScheduleType.DAILY, workdays_only=True), make_item("家事", ScheduleType.DAILY)],
        workday_overrides={date.today(): False},
    )

    await app_user.open("/")

    await shows(app_user, "家事")
    await app_user.should_not_see("メール確認")


async def test_running_item_stays_visible_on_a_non_workday(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY, workdays_only=True)
    app_env.seed(
        items=[item],
        records=[ExecutionRecord(item_id=item.id, item_name=item.name, start_time=minutes_ago(1))],
        workday_overrides={date.today(): False},
    )

    await app_user.open("/")

    await shows(app_user, "メール確認")
    # 画面下のフローティング表示にも名前が出るため、クリックできる行があることまで確かめる(止められるように)
    assert _row_of(app_user, "メール確認") is not None
