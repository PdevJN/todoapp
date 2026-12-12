from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from todoapp.domain.models import GROUP_NAME_MAX_LENGTH
from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.group_name_check import check_new_group_name
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER


class GroupPickDialog(DialogMixin):
    """選択中のアイテムへグループをまとめて割り当てる(`グループなし`で外す)。"""

    def __init__(self, service: TodoService, refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._item_ids: set[str] = set()

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-80 gap-2"):
            ui.label("グループを選択").classes("text-lg font-bold")
            self._count_label = ui.label("").classes("text-sm text-gray-500")
            self._container = ui.column().classes("w-full gap-1")
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                self._new_group_input = ui.input(placeholder="新しいグループ名(追加して割り当て)").props(
                    f"maxlength={GROUP_NAME_MAX_LENGTH}"
                ).classes("flex-grow")
                self._new_group_input.on("keydown.enter.exact", self._create_and_assign, js_handler=IME_SAFE_ENTER_HANDLER)
                ui.button("追加", on_click=self._create_and_assign)
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end")

    def open_for(self, item_ids: set[str]) -> None:
        self._item_ids = set(item_ids)
        self._new_group_input.value = ""
        self._count_label.set_text(f"{len(self._item_ids)}件のアイテム")
        self._container.clear()
        with self._container:
            ui.label("グループなし").classes("w-full px-3 py-1 rounded cursor-pointer bg-grey-3").on(
                "click", lambda: self._assign(None)
            )
            for group in self._service.groups:
                ui.label(group.name).classes(
                    f"w-full px-3 py-1 rounded cursor-pointer text-white bg-{group.color} ellipsis"
                ).on("click", lambda gid=group.id: self._assign(gid))
        self.dialog.open()

    def _create_and_assign(self) -> None:
        name = self._new_group_input.value.strip()
        error = check_new_group_name(self._service, name)
        if error is not None:
            ui.notify(error, type="warning")
            return
        self._assign(self._service.add_group(name).id)

    def _assign(self, group_id: str | None) -> None:
        if group_id is not None and not self._service.group_exists(group_id):
            ui.notify("グループが見つかりません(別の画面で削除された可能性があります)", type="warning")
            self.dialog.close()
            self._refresh_all()
            return
        self._service.set_items_group(self._item_ids, group_id)
        self.dialog.close()
        self._refresh_all()
