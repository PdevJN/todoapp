from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from todoapp.domain.models import GROUP_PATH_INPUT_MAX_LENGTH, Group
from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.group_name_check import GROUP_PATH_HINT, check_new_group_path
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER


class GroupCreateDialog(DialogMixin):
    """グループの名前だけを入れて、その場で新しいグループを作る(編集フォームの`新規グループ`から開く)。"""

    def __init__(self, service: TodoService, refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._on_created: Callable[[Group], None] | None = None

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("グループを作成").classes("text-lg font-bold")
            self._name_input = (
                ui.input(label="グループ名")
                .props(f"maxlength={GROUP_PATH_INPUT_MAX_LENGTH}")
                .classes("w-full")
                .mark("group-create-input")
            )
            ui.label(GROUP_PATH_HINT).classes("text-xs text-grey-7")
            self._name_input.on("keydown.enter.exact", self._create, js_handler=IME_SAFE_ENTER_HANDLER)
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button("キャンセル", on_click=self.dialog.close).props("flat")
                ui.button("作成して選択", on_click=self._create)

    def open(self, on_created: Callable[[Group], None]) -> None:
        self._on_created = on_created
        self._name_input.value = ""
        self.dialog.open()

    def _create(self) -> None:
        names, error = check_new_group_path(self._service, self._name_input.value)
        if error is not None:
            ui.notify(error, type="warning")
            return
        group = self._service.add_group_path(names)
        self.dialog.close()
        self._refresh_all()
        if self._on_created is not None:
            self._on_created(group)
