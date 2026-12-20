"""設定ダイアログでの休憩の決まりの編集。"""

import json

from nicegui.testing import User

from test.ui.harness import AppEnv, click_displayed, press, set_value, shows


async def _open_settings(app_user: User) -> None:
    await app_user.open("/")
    await press(app_user, "o")
    await shows(app_user, "休憩")


def _value(user: User, marker: str) -> float:
    [element] = user.find(marker=marker).elements
    return float(getattr(element, "value"))


def _config(app_env: AppEnv) -> dict[str, object]:
    path = app_env.directory / "config.json"
    return dict(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else {}


async def test_dialog_shows_the_default_break_rule(app_user: User) -> None:
    await _open_settings(app_user)

    assert _value(app_user, "settings-break-short-hours") == 6
    assert _value(app_user, "settings-break-long-hours") == 8
    assert _value(app_user, "settings-break-short-minutes") == 45
    assert _value(app_user, "settings-break-long-minutes") == 60


async def test_saving_stores_the_break_rule(app_user: User, app_env: AppEnv) -> None:
    await _open_settings(app_user)

    set_value(app_user, "settings-break-short-hours", 5)
    set_value(app_user, "settings-break-short-minutes", 30)
    click_displayed(app_user, "保存")

    saved = _config(app_env)
    assert saved["break_short_threshold_hours"] == 5
    assert saved["break_short_minutes"] == 30
    assert saved["break_long_threshold_hours"] == 8


async def test_invalid_rule_is_not_saved(app_user: User, app_env: AppEnv) -> None:
    await _open_settings(app_user)

    set_value(app_user, "settings-break-short-hours", 10)  # 基準2(8時間)より大きい
    click_displayed(app_user, "保存")

    await app_user.should_see("基準1は基準2以下にしてください")
    assert "break_short_threshold_hours" not in _config(app_env)
