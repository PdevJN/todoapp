from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from todoapp.domain.models import (
    CATEGORY_COLORS,
    GROUP_NAME_MAX_LENGTH,
    group_path_text,
    selectable_group_parents,
    validate_group_name,
    validate_group_parent,
)
from todoapp.domain.service import TodoService
from todoapp.ui.confirm_dialog import ConfirmDialog
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.selection_ring import SELECTION_RING_CLASS, SELECTION_RING_CSS


class GroupEditDialog(DialogMixin):
    def __init__(self, service: TodoService, refresh_all: Callable[[], None], confirm_dialog: ConfirmDialog) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._confirm_dialog = confirm_dialog
        self._group_id: str | None = None
        self._selected_color = CATEGORY_COLORS[0]
        self._color_swatches: dict[str, ui.button] = {}

    def build(self) -> None:
        ui.add_css(SELECTION_RING_CSS)
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("グループの編集").classes("text-lg font-bold")
            with ui.row().classes("items-center gap-2 w-full no-wrap"):
                self._color_badge = ui.badge("").props("outline")
                self._name_input = (
                    ui.input(label="グループ名")
                    .props(f"maxlength={GROUP_NAME_MAX_LENGTH}")
                    .classes("flex-grow")
                    .mark("group-name-input")
                )
            self._parent_select = (
                ui.select({None: "なし(最上位)"}, label="親グループ", value=None).classes("w-full").mark("group-parent-select")
            )
            ui.label("カラー").classes("text-sm text-gray-500 -mb-1")
            with ui.row().classes("gap-1"):
                for color in CATEGORY_COLORS:
                    swatch = ui.button(on_click=lambda _, c=color: self._select_color(c))
                    swatch.props(f"round unelevated color={color} size=sm")
                    self._color_swatches[color] = swatch
            with ui.row().classes("w-full justify-between mt-2"):
                ui.button("削除", on_click=self._confirm_delete).props("flat color=negative")
                with ui.row().classes("gap-2"):
                    ui.button("キャンセル", on_click=self.dialog.close).props("flat")
                    ui.button("保存", on_click=self._save)

    def open_for(self, group_id: str) -> None:
        group = next((g for g in self._service.groups if g.id == group_id), None)
        if group is None:
            return
        self._group_id = group_id
        self._name_input.value = group.name
        options: dict[str | None, str] = {None: "なし(最上位)"}
        options.update(
            {g.id: "　" * (depth - 1) + g.name for g, depth in selectable_group_parents(self._service.groups, group_id)}
        )
        if group.parent_id is not None and group.parent_id not in options and any(g.id == group.parent_id for g in self._service.groups):
            # 階層の上限を超えた保存データでも、今の親を「なし」と偽らず表示する
            options[group.parent_id] = group_path_text(self._service.groups, group.parent_id)
        self._parent_select.set_options(options, value=group.parent_id if group.parent_id in options else None)
        self._select_color(group.color)
        self.dialog.open()

    def _select_color(self, color: str) -> None:
        self._selected_color = color
        self._color_badge.props(f"color={color}")
        for swatch_color, swatch in self._color_swatches.items():
            if swatch_color == color:
                swatch.classes(add=SELECTION_RING_CLASS)
            else:
                swatch.classes(remove=SELECTION_RING_CLASS)

    def _save(self) -> None:
        if self._group_id is None:
            return
        name = self._name_input.value.strip()
        parent_id = self._parent_select.value
        error = validate_group_name(name)
        current = next((g for g in self._service.groups if g.id == self._group_id), None)
        if error is None and (current is None or current.parent_id != parent_id):
            error = validate_group_parent(self._service.groups, self._group_id, parent_id)
        # 名前も親も変えない保存では、既にある同名の兄弟(親の削除の繰り上げで生まれる)を理由に止めない
        unchanged = current is not None and current.name == name and current.parent_id == parent_id
        if error is None and not unchanged and self._service.is_group_name_taken(name, parent_id, exclude_id=self._group_id):
            error = "同じ名前のグループが既にあります"
        if error is not None:
            ui.notify(error, type="warning")
            return
        self._service.edit_group(self._group_id, name=name, color=self._selected_color, parent_id=parent_id)
        self.dialog.close()
        self._refresh_all()

    def _confirm_delete(self) -> None:
        if self._group_id is None:
            return
        linked_count = self._service.group_item_count([self._group_id])
        child_count = self._service.group_child_count([self._group_id])
        if linked_count == 0 and child_count == 0:
            self._delete()
            return
        notes = []
        if child_count:
            notes.append(f"子グループ{child_count}件は1つ上の階層へ移ります")
        if linked_count:
            notes.append(f"アイテム{linked_count}件はグループなしに戻ります")
        self._confirm_dialog.open(f"このグループを削除します。{'。'.join(notes)}。削除しますか?", self._delete)

    def _delete(self) -> None:
        if self._group_id is None:
            return
        self._service.delete_groups([self._group_id])
        self.dialog.close()
        self._refresh_all()
