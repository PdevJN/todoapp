"""手動追加ダイアログで、選んだ日に実施済みのタスク名から選べること。"""

from collections.abc import AsyncGenerator
from datetime import date, datetime
from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_simulation import user_simulation

from todoapp.domain.service import TodoService
from todoapp.repository.json_repository import JsonTodoRepository
from todoapp.ui.manual_record_dialog import ManualRecordDialog

DAY = date(2026, 11, 18)
OTHER_DAY = date(2026, 11, 17)


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute)


@pytest.fixture
async def dialog_env(tmp_path: Path) -> AsyncGenerator[tuple[User, TodoService, ManualRecordDialog]]:
    service = TodoService(JsonTodoRepository(tmp_path / "todos.json"))
    dialog = ManualRecordDialog(service, refresh_all=lambda: None)

    def root() -> None:
        ui.label("manual record")
        dialog.build()

    async with user_simulation(root=root) as user:
        await user.open("/")
        yield user, service, dialog


def _options(dialog: ManualRecordDialog) -> list[str]:
    return list(dialog._task_select.options)  # noqa: SLF001


async def test_options_are_the_distinct_task_names_of_the_day_in_start_order(
    dialog_env: tuple[User, TodoService, ManualRecordDialog],
) -> None:
    user, service, dialog = dialog_env
    service.add_manual_record(None, "午後の作業", _at(DAY, 13), _at(DAY, 14))
    service.add_manual_record(None, "午前の作業", _at(DAY, 9), _at(DAY, 10))
    service.add_manual_record(None, "午前の作業", _at(DAY, 11), _at(DAY, 12))
    service.add_manual_record(None, "前日の作業", _at(OTHER_DAY, 9), _at(OTHER_DAY, 10))
    assert user.client is not None

    with user.client:
        dialog.open_for(DAY)

    assert _options(dialog) == ["午前の作業", "午後の作業"]
    assert dialog._task_select.visible  # noqa: SLF001


async def test_selecting_a_task_fills_the_name_input(dialog_env: tuple[User, TodoService, ManualRecordDialog]) -> None:
    user, service, dialog = dialog_env
    service.add_manual_record(None, "設計", _at(DAY, 9), _at(DAY, 10))
    assert user.client is not None
    with user.client:
        dialog.open_for(DAY)
        dialog._task_select.set_value("設計")  # noqa: SLF001

    assert dialog._name_input.value == "設計"  # noqa: SLF001
    assert dialog._task_select.value is None  # noqa: SLF001  同じタスクをもう一度選べる


async def test_options_follow_the_selected_date_and_hide_when_empty(
    dialog_env: tuple[User, TodoService, ManualRecordDialog],
) -> None:
    user, service, dialog = dialog_env
    service.add_manual_record(None, "前日の作業", _at(OTHER_DAY, 9), _at(OTHER_DAY, 10))
    assert user.client is not None
    with user.client:
        dialog.open_for(DAY)
    assert not dialog._task_select.visible  # noqa: SLF001

    with user.client:
        dialog._date_input.value = OTHER_DAY.isoformat()  # noqa: SLF001

    assert _options(dialog) == ["前日の作業"]
    assert dialog._task_select.visible  # noqa: SLF001


def _label_texts(dialog: ManualRecordDialog) -> tuple[str, str]:
    return dialog._before_label.text, dialog._after_label.text  # noqa: SLF001


async def test_labels_show_the_nearest_task_before_start_and_after_end_within_the_window(
    dialog_env: tuple[User, TodoService, ManualRecordDialog],
) -> None:
    user, service, dialog = dialog_env
    service.add_manual_record(None, "遠い前", _at(DAY, 6), _at(DAY, 7))  # 30分より前
    service.add_manual_record(None, "直前の作業", _at(DAY, 8, 40), _at(DAY, 8, 50))
    service.add_manual_record(None, "直後の作業", _at(DAY, 10, 10), _at(DAY, 10, 30))
    service.add_manual_record(None, "遠い後", _at(DAY, 12), _at(DAY, 13))
    assert user.client is not None
    with user.client:
        dialog.open_for(DAY)
        dialog._start_input.value = "09:00:00"  # noqa: SLF001
        dialog._end_input.value = "10:00:00"  # noqa: SLF001

    assert _label_texts(dialog) == ("直前: 直前の作業(08:40〜08:50)", "直後: 直後の作業(10:10〜10:30)")


async def test_labels_are_hidden_when_nothing_is_within_the_window(
    dialog_env: tuple[User, TodoService, ManualRecordDialog],
) -> None:
    user, service, dialog = dialog_env
    service.add_manual_record(None, "遠い作業", _at(DAY, 6), _at(DAY, 7))
    assert user.client is not None
    with user.client:
        dialog.open_for(DAY)
        dialog._start_input.value = "09:00:00"  # noqa: SLF001
        dialog._end_input.value = "10:00:00"  # noqa: SLF001

    assert _label_texts(dialog) == ("", "")
    assert not dialog._before_label.visible  # noqa: SLF001
    assert not dialog._after_label.visible  # noqa: SLF001


async def test_clicking_a_label_fills_the_task_name(dialog_env: tuple[User, TodoService, ManualRecordDialog]) -> None:
    user, service, dialog = dialog_env
    service.add_manual_record(None, "直前の作業", _at(DAY, 8, 40), _at(DAY, 8, 50))
    assert user.client is not None
    with user.client:
        dialog.open_for(DAY)
        dialog._start_input.value = "09:00:00"  # noqa: SLF001
        dialog._pick_neighbor("manual-before-label")  # noqa: SLF001

    assert dialog._name_input.value == "直前の作業"  # noqa: SLF001


async def test_window_comes_from_the_setting_and_zero_hides_the_labels(tmp_path: Path) -> None:
    service = TodoService(JsonTodoRepository(tmp_path / "todos.json"))
    service.add_manual_record(None, "直前の作業", _at(DAY, 8, 40), _at(DAY, 8, 50))
    minutes = {"value": 5}
    dialog = ManualRecordDialog(service, refresh_all=lambda: None, get_nearby_task_minutes=lambda: minutes["value"])

    def root() -> None:
        ui.label("manual record")
        dialog.build()

    async with user_simulation(root=root) as user:
        await user.open("/")
        assert user.client is not None
        with user.client:
            dialog.open_for(DAY)
            dialog._start_input.value = "09:00:00"  # noqa: SLF001
        assert _label_texts(dialog)[0] == ""  # 8:50は5分より前

        minutes["value"] = 30
        with user.client:
            dialog._refresh_neighbors()  # noqa: SLF001
        assert _label_texts(dialog)[0] == "直前: 直前の作業(08:40〜08:50)"

        minutes["value"] = 0
        with user.client:
            dialog._refresh_neighbors()  # noqa: SLF001
        assert _label_texts(dialog)[0] == ""
