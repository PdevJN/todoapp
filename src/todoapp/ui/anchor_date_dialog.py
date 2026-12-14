from __future__ import annotations

from collections.abc import Callable
from datetime import date

from nicegui import ui

from todoapp.domain.models import ScheduleType, validate_end_date
from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin


class AnchorDateDialog(DialogMixin):
    """編集一覧の`基準日`のセルから開く、アイテムの基準日を変更するダイアログ(`未定`は基準日を持たないため対象外)。

    その場で開くポップアップにしないのは、キー操作の判定(`is_dialog_open()`)で表示中を判別できるようにするため。
    """

    def __init__(self, service: TodoService, refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._item_id: str | None = None

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("gap-2"):
            ui.label("基準日の設定").classes("text-lg font-bold")
            self._name_label = ui.label("").classes("text-gray-600").style("word-break: break-all")
            self._date_picker = ui.date(mask="YYYY-MM-DD").mark("anchor-date-picker")
            with ui.row().classes("w-full justify-end gap-2 mt-2"):
                ui.button("キャンセル", on_click=self.dialog.close).props("flat")
                ui.button("保存", on_click=self._save)

    def open_for(self, item_id: str) -> None:
        item = next((i for i in self._service.items if i.id == item_id), None)
        if item is None or item.schedule_type is ScheduleType.UNDECIDED:
            return
        self._item_id = item_id
        self._name_label.set_text(item.name)
        self._date_picker.value = item.anchor_date.isoformat()
        self.dialog.open()

    def _save(self) -> None:
        try:
            anchor_date = date.fromisoformat(self._date_picker.value)
        except (TypeError, ValueError):
            ui.notify("日付を選択してください", type="warning")
            return
        item = next((i for i in self._service.items if i.id == self._item_id), None)
        if item is None:
            self.dialog.close()
            return
        error = validate_end_date(item.schedule_type, anchor_date, item.end_date)
        if error is not None:
            ui.notify(error, type="warning")
            return
        self._service.set_item_anchor_date(item.id, anchor_date)
        self.dialog.close()
        self._refresh_all()
