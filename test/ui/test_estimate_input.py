"""見積りの入力欄(1欄+単位の切り替え)。"""

from nicegui.testing import User

from test.ui.harness import AppEnv, click_displayed, click_row, make_item, press, set_value, shows
from todoapp.domain.models import ScheduleType
from todoapp.ui.estimate_input import UNIT_HOURS, UNIT_MINUTES, hours_to_input_value, input_value_to_hours


def test_hours_to_input_value() -> None:
    assert hours_to_input_value(1.5, UNIT_MINUTES) == 90
    assert hours_to_input_value(1.5, UNIT_HOURS) == 1.5
    assert hours_to_input_value(80 / 60, UNIT_HOURS) == 1.33
    assert hours_to_input_value(0, UNIT_MINUTES) == 0


def test_input_value_to_hours_rounds_to_the_minute() -> None:
    assert input_value_to_hours(90, UNIT_MINUTES) == 1.5
    assert input_value_to_hours(1.5, UNIT_HOURS) == 1.5
    assert input_value_to_hours(1.33, UNIT_HOURS) == 80 / 60  # 79.8分 → 80分
    assert input_value_to_hours(None, UNIT_MINUTES) == 0


def test_unit_roundtrip_keeps_every_minute() -> None:
    for minutes in range(0, 600):
        hours = minutes / 60
        shown = hours_to_input_value(hours, UNIT_HOURS)
        assert input_value_to_hours(shown, UNIT_HOURS) == hours


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


def _element(app_user: User, marker: str):
    [element] = app_user.find(marker=marker).elements
    return element


async def test_form_starts_in_minutes_and_switching_the_unit_converts_all_three(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY, estimate_hours=1.5, daily_estimate_hours=0.5)])
    await _open_edit(app_user, "メール確認")

    assert _element(app_user, "edit-estimate-value").value == 90
    assert _element(app_user, "edit-daily-value").value == 30

    set_value(app_user, "edit-estimate-unit", UNIT_HOURS)
    assert _element(app_user, "edit-estimate-value").value == 1.5
    assert _element(app_user, "edit-daily-value").value == 0.5

    set_value(app_user, "edit-estimate-unit", UNIT_MINUTES)
    assert _element(app_user, "edit-estimate-value").value == 90


async def test_saving_in_hours_stores_the_same_estimate(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.ONE_TIME)])
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-estimate-unit", UNIT_HOURS)
    set_value(app_user, "edit-estimate-value", 1.5)
    click_displayed(app_user, "保存")

    assert app_env.todos().items[0].estimate_hours == 1.5


async def test_alt_key_toggles_the_unit_while_the_form_is_open(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.ONE_TIME, estimate_hours=1.5)])
    await _open_edit(app_user, "メール確認")

    await press(app_user, "Alt", alt=True)
    assert _element(app_user, "edit-estimate-unit").value == UNIT_HOURS
    assert _element(app_user, "edit-estimate-value").value == 1.5

    await press(app_user, "Alt", alt=True)
    assert _element(app_user, "edit-estimate-unit").value == UNIT_MINUTES
