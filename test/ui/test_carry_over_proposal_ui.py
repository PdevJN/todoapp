"""前日までの未完了を、起動時に繰越として提案するダイアログの画面テスト。"""

import asyncio
import json
from datetime import date, timedelta

from nicegui import ui
from nicegui.testing import User

from test.ui.harness import AppEnv, click_displayed, hides, make_item, press, shows
from todoapp.domain.models import ScheduleType

YESTERDAY = date.today() - timedelta(days=1)


def _past_item(name: str = "資料作成", **kwargs: object):  # type: ignore[no-untyped-def]
    return make_item(name, ScheduleType.ONE_TIME, anchor_date=YESTERDAY, **kwargs)


async def test_unfinished_item_without_estimate_is_proposed_and_carried(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[_past_item()])
    await app_user.open("/")
    await asyncio.sleep(1.5)

    await shows(app_user, "前日までの未完了")
    app_user.find(kind=ui.button, marker="proposal-confirm").click()

    await hides(app_user, "前日までの未完了")
    item = app_env.todos().items[0]
    assert item.anchor_date == date.today()
    assert item.carried_from == YESTERDAY


async def test_unchecked_items_are_not_carried_and_close_changes_nothing(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[_past_item("残す"), _past_item("移す")])
    await app_user.open("/")
    await asyncio.sleep(1.5)
    await shows(app_user, "前日までの未完了")

    checks = app_user.find(kind=ui.checkbox, marker="proposal-item").elements
    next(c for c in checks if c.text.startswith("残す")).set_value(False)
    app_user.find(kind=ui.button, marker="proposal-confirm").click()
    await hides(app_user, "前日までの未完了")

    anchors = {i.name: i.anchor_date for i in app_env.todos().items}
    assert anchors == {"残す": YESTERDAY, "移す": date.today()}


async def test_close_does_not_carry(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[_past_item()])
    await app_user.open("/")
    await asyncio.sleep(1.5)
    await shows(app_user, "前日までの未完了")

    app_user.find(kind=ui.button, marker="proposal-close").click()

    await hides(app_user, "前日までの未完了")
    assert app_env.todos().items[0].anchor_date == YESTERDAY


async def test_no_proposal_when_there_is_nothing_to_carry(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("今日の分", ScheduleType.ONE_TIME)])
    await app_user.open("/")
    await asyncio.sleep(1.5)

    await hides(app_user, "前日までの未完了")


async def test_no_proposal_when_turned_off_in_settings(app_user: User, app_env: AppEnv) -> None:
    (app_env.directory / "config.json").write_text(json.dumps({"carry_over_proposal": False}), encoding="utf-8")
    app_env.seed(items=[_past_item()])
    await app_user.open("/")
    await asyncio.sleep(1.5)

    await hides(app_user, "前日までの未完了")


async def test_settings_proposal_is_on_by_default_and_can_be_turned_off(app_user: User, app_env: AppEnv) -> None:
    await app_user.open("/")

    await press(app_user, "o")
    await shows(app_user, "前日までの未完了を繰越として提案する")
    assert app_user.find(kind=ui.checkbox, marker="settings-proposal").elements.pop().value is True
    app_user.find(kind=ui.checkbox, marker="settings-proposal").click()
    click_displayed(app_user, "保存")

    config = json.loads((app_env.directory / "config.json").read_text(encoding="utf-8"))
    assert config["carry_over_proposal"] is False


async def test_turning_the_setting_on_does_not_propose_until_the_next_day(app_user: User, app_env: AppEnv) -> None:
    (app_env.directory / "config.json").write_text(json.dumps({"carry_over_proposal": False}), encoding="utf-8")
    app_env.seed(items=[_past_item()])
    await app_user.open("/")
    await asyncio.sleep(1.5)

    await press(app_user, "o")
    await shows(app_user, "前日までの未完了を繰越として提案する")
    app_user.find(kind=ui.checkbox, marker="settings-proposal").click()
    click_displayed(app_user, "保存")
    await asyncio.sleep(1.5)

    await hides(app_user, "前日までの未完了")
    assert json.loads((app_env.directory / "config.json").read_text(encoding="utf-8"))["carry_over_proposal"] is True
