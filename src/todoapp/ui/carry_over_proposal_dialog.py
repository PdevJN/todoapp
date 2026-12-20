from __future__ import annotations

from collections.abc import Callable
from datetime import date

from nicegui import ui

from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin


class CarryOverProposalDialog(DialogMixin):
    """前日までに終わらなかった`当日`アイテムを、今日へ繰り越すか提案するダイアログ(起動時・日付変更時)。

    見積りの有無は問わない。既定は全てチェックで、チェックしたものだけを繰り越す。
    """

    def __init__(self, service: TodoService, refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._checks: dict[str, ui.checkbox] = {}

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("前日までの未完了").classes("text-lg font-bold")
            ui.label("今日へ繰り越すアイテムを選んでください").classes("text-sm text-gray-600")
            self._column = ui.column().classes("w-full gap-0")
            with ui.row().classes("w-full justify-end mt-2 gap-2"):
                ui.button("閉じる", on_click=self.dialog.close).props("flat").mark("proposal-close")
                ui.button("今日へ繰り越す", on_click=self._confirm).mark("proposal-confirm")

    def open_for(self, item_ids: list[str]) -> None:
        by_id = {item.id: item for item in self._service.items}
        self._checks = {}
        self._column.clear()
        with self._column:
            for item_id in item_ids:
                item = by_id.get(item_id)
                if item is None:
                    continue
                label = f"{item.name}({item.anchor_date.strftime('%m/%d')}〜)"
                self._checks[item_id] = ui.checkbox(label, value=True).mark("proposal-item")
        self.dialog.open()

    def _confirm(self) -> None:
        chosen = [item_id for item_id, check in self._checks.items() if check.value]
        carried = self._service.carry_over(chosen, date.today(), proposal=True) if chosen else []
        self.dialog.close()
        if carried:
            ui.notify(f"{len(carried)}件を今日へ繰り越しました")
            self._refresh_all()
