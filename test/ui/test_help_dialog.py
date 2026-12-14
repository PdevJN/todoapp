"""キー操作ヘルプ(メインパネル右下の`?`ボタン)。"""

from typing import Any, cast

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, shows


async def test_long_keys_wrap_inside_the_key_column(app_user: User, app_env: AppEnv) -> None:
    """長いキーは幅の固定されたキーの欄からはみ出さず(説明に重ならず)、欄の中で折り返す。"""
    await app_user.open("/")
    [help_button] = [b for b in app_user.find(kind=ui.button).elements if cast(Any, b).props.get("icon") == "help"]
    UserInteraction(app_user, {help_button}, None).click()
    await shows(app_user, "キー操作ヘルプ")

    [key] = [e for e in app_user.find(kind=ui.label, content="Shift + Cmd/Ctrl + Z / Ctrl + Y").elements if e.text == "Shift + Cmd/Ctrl + Z / Ctrl + Y"]
    assert "w-52" in key.classes
    assert "whitespace-nowrap" not in key.classes
    assert "break-words" in key.classes
