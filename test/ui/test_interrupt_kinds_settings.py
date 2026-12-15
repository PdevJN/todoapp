"""設定ダイアログでの割り込みの種類の編集(追加・並び替え・削除・名前の変更)。"""

import json

from nicegui.testing import User

from test.ui.harness import AppEnv, click_displayed, press, set_value, shows
from test.ui.test_interrupt_ui import _interrupt_record


def _saved_kinds(app_env: AppEnv) -> list[str]:
    return list(json.loads((app_env.directory / "config.json").read_text(encoding="utf-8"))["interrupt_kinds"])


def _config_exists(app_env: AppEnv) -> bool:
    return (app_env.directory / "config.json").exists()


async def _open_settings(app_user: User) -> None:
    await app_user.open("/")
    await press(app_user, "o")
    await shows(app_user, "割り込みの種類")


def _kind(user: User, index: int) -> str:
    [element] = user.find(marker=f"settings-kind-{index}").elements
    return str(getattr(element, "value", ""))


def _click(user: User, marker: str) -> None:
    user.find(marker=marker).click()


async def test_dialog_lists_the_default_kinds(app_user: User) -> None:
    await _open_settings(app_user)

    values = [_kind(app_user, i) for i in range(4)]

    assert values == ["会議", "仕事", "調整", "会話"]


async def test_add_move_delete_and_save(app_user: User, app_env: AppEnv) -> None:
    await _open_settings(app_user)

    _click(app_user, "settings-kind-add")
    set_value(app_user, "settings-kind-4", "電話")
    _click(app_user, "settings-kind-up-4")  # 電話を会話の前へ
    _click(app_user, "settings-kind-delete-2")  # 調整を削除
    click_displayed(app_user, "保存")

    assert _saved_kinds(app_env) == ["会議", "仕事", "電話", "会話"]


async def test_rename_updates_existing_records(app_user: User, app_env: AppEnv) -> None:
    record = _interrupt_record(interrupt_kind="会話", item_name="会話")
    app_env.seed(records=[record])
    await _open_settings(app_user)

    set_value(app_user, "settings-kind-3", "  雑談  ")
    click_displayed(app_user, "保存")

    assert _saved_kinds(app_env) == ["会議", "仕事", "調整", "雑談"]
    [saved] = app_env.todos().records
    assert (saved.interrupt_kind, saved.item_name) == ("雑談", "雑談")


async def test_moving_a_row_keeps_its_rename_tracking(app_user: User, app_env: AppEnv) -> None:
    record = _interrupt_record(interrupt_kind="会議", item_name="会議")
    app_env.seed(records=[record])
    await _open_settings(app_user)

    set_value(app_user, "settings-kind-0", "定例")
    _click(app_user, "settings-kind-down-0")
    click_displayed(app_user, "保存")

    assert _saved_kinds(app_env) == ["仕事", "定例", "調整", "会話"]
    assert app_env.todos().records[0].interrupt_kind == "定例"


async def test_invalid_kinds_are_not_saved(app_user: User, app_env: AppEnv) -> None:
    await _open_settings(app_user)

    set_value(app_user, "settings-kind-1", "会議")
    click_displayed(app_user, "保存")

    await app_user.should_see("割り込みの種類「会議」が重複しています")
    assert not _config_exists(app_env) or _saved_kinds(app_env) == ["会議", "仕事", "調整", "会話"]
    await shows(app_user, "割り込みの種類")  # ダイアログは開いたまま


async def test_cancel_discards_edits(app_user: User, app_env: AppEnv) -> None:
    await _open_settings(app_user)
    _click(app_user, "settings-kind-delete-0")
    click_displayed(app_user, "キャンセル")

    await press(app_user, "o")
    await shows(app_user, "割り込みの種類")

    assert _kind(app_user, 0) == "会議"
