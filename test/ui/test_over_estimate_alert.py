"""実行中のアイテムが見積り(通常・本日の限定)を超えた瞬間の通知と音。"""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

import pytest
from nicegui.testing import User
from nicegui.testing.user_simulation import user_simulation

from test.ui.harness import AppEnv, make_item, make_record, minutes_ago
from todoapp.domain.models import TodoItem
from todoapp.domain.service import TodoService
from todoapp.main import build_app_ui
from todoapp.repository.config_repository import ConfigRepository
from todoapp.repository.holiday_repository import HolidayRepository
from todoapp.repository.json_repository import JsonTodoRepository


@asynccontextmanager
async def _open_app(env: AppEnv) -> AsyncIterator[tuple[User, TodoService]]:
    repository = JsonTodoRepository(env.directory / "todos.json")
    shared = TodoService(repository)

    def root() -> None:
        build_app_ui(
            repository,
            ConfigRepository(env.directory / "config.json"),
            HolidayRepository(env.directory / "holidays.json"),
            service=shared,
        )

    async with user_simulation(root=root) as user:
        await user.open("/")
        yield user, shared


# 0時台でも超過になるよう、実行時間(本日の0:00から最大1時間)より十分短い見積り(3.6秒)にする
SMALL_ESTIMATE_HOURS = 0.001


def _seed_running(env: AppEnv, **item_kwargs: Any) -> TodoItem:
    item = make_item("設計", **item_kwargs)
    env.seed(items=[item], records=[make_record(item, minutes_ago(60), None)])
    return item


@pytest.fixture
def sounds(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    played: list[str] = []
    monkeypatch.setattr("todoapp.ui.main_view.play_alert_sound", lambda: played.append("beep"))
    return played


async def _wait_for(condition: Callable[[], bool], message: str, timeout: float = 5.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not condition():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError(message)
        await asyncio.sleep(0.05)


async def test_alerts_once_with_sound_when_running_item_exceeds_estimate(app_env: AppEnv, sounds: list[str]) -> None:
    item = _seed_running(app_env, estimate_hours=100.0)
    async with _open_app(app_env) as (user, service):
        await asyncio.sleep(1.5)  # 見守りが始まる(超過していない状態を記録する)
        assert sounds == []
        next(i for i in service.items if i.id == item.id).estimate_hours = SMALL_ESTIMATE_HOURS
        await _wait_for(lambda: bool(sounds), "超過の音が鳴りません")
        await asyncio.sleep(2.5)  # 超過が続いても再通知しない

    assert sounds == ["beep"]
    user.notify.contains("「設計」が見積りを超過しました")


async def test_alerts_when_running_item_exceeds_todays_estimate(app_env: AppEnv, sounds: list[str]) -> None:
    item = _seed_running(app_env)
    async with _open_app(app_env) as (user, service):
        await asyncio.sleep(1.5)
        target = next(i for i in service.items if i.id == item.id)
        target.today_estimate_hours = SMALL_ESTIMATE_HOURS
        target.today_estimate_date = date.today()
        await _wait_for(lambda: bool(sounds), "本日の見積り超過の音が鳴りません")

    assert sounds == ["beep"]
    user.notify.contains("「設計」が本日の見積りを超過しました")


async def test_notifies_without_sound_when_sound_is_disabled(app_env: AppEnv, sounds: list[str]) -> None:
    (app_env.directory / "config.json").write_text(json.dumps({"over_estimate_sound": False}), encoding="utf-8")
    item = _seed_running(app_env, estimate_hours=100.0)
    async with _open_app(app_env) as (user, service):
        await asyncio.sleep(1.5)
        next(i for i in service.items if i.id == item.id).estimate_hours = SMALL_ESTIMATE_HOURS
        await _wait_for(lambda: user.notify.contains("超過しました"), "通知が出ません")

    assert sounds == []


async def test_does_not_alert_when_started_already_over_estimate(app_env: AppEnv, sounds: list[str]) -> None:
    _seed_running(app_env, estimate_hours=SMALL_ESTIMATE_HOURS)  # 実行済みで、最初から超過している
    async with _open_app(app_env) as (user, _service):
        await asyncio.sleep(3.0)

    assert sounds == []
    assert not user.notify.contains("超過しました")
