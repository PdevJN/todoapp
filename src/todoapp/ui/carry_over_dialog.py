from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from nicegui import ui

from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.formatting import format_weekday

MAX_CARRY_OVER_DAYS = 365


class CarryOverDialog(DialogMixin):
    """繰越先を`今日から何日後`または`日付`で指定するダイアログ(`Shift+R`)。両方の入力は連動する。"""

    def __init__(self, on_confirm: Callable[[date], None]) -> None:
        self._on_confirm = on_confirm
        self._syncing = False

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-80 gap-2"):
            self._title = ui.label("繰越先を選択").classes("text-lg font-bold")
            self._days_input = (
                ui.number(label="今日から(日後)", min=0, max=MAX_CARRY_OVER_DAYS, step=1, precision=0)
                .props("dense")
                .classes("w-full")
                .mark("carry-over-days")
            )
            self._days_input.on_value_change(self._on_days_change)
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                self._date_input = (
                    ui.input(label="日付").props("type=date dense").classes("flex-1").mark("carry-over-date")
                )
                self._date_input.on_value_change(self._on_date_change)
                self._weekday_label = ui.label("")
            with ui.row().classes("w-full justify-end mt-2 gap-2"):
                ui.button("キャンセル", on_click=self.dialog.close).props("flat")
                ui.button("繰越", on_click=self._confirm).mark("carry-over-confirm")

    def open_for(self, count: int, initial: date) -> None:
        """`initial`(次の稼働日)を初期値にして開く。"""
        self._title.set_text(f"繰越先を選択({count}件)")
        self._set_days_and_date((initial - date.today()).days)
        self.dialog.open()

    def _set_days_and_date(self, days: int) -> None:
        self._syncing = True
        try:
            self._days_input.value = days
            self._date_input.value = (date.today() + timedelta(days=days)).isoformat()
            self._weekday_label.set_text(format_weekday(date.today() + timedelta(days=days)))
        finally:
            self._syncing = False

    def _on_days_change(self, _: object) -> None:
        if self._syncing or self._days_input.value is None:
            return
        self._set_days_and_date(int(self._days_input.value))

    def _on_date_change(self, _: object) -> None:
        if self._syncing:
            return
        try:
            chosen = date.fromisoformat(self._date_input.value)
        except (TypeError, ValueError):
            return
        self._syncing = True
        try:
            self._days_input.value = (chosen - date.today()).days
            self._weekday_label.set_text(format_weekday(chosen))
        finally:
            self._syncing = False

    def _confirm(self) -> None:
        try:
            target = date.fromisoformat(self._date_input.value)
        except (TypeError, ValueError):
            ui.notify("日付を入力してください", type="warning")
            return
        today = date.today()
        if target < today:
            ui.notify("繰越先は今日以降の日付を指定してください", type="warning")
            return
        if target > today + timedelta(days=MAX_CARRY_OVER_DAYS):
            ui.notify(f"繰越先は今日から{MAX_CARRY_OVER_DAYS}日後までを指定してください", type="warning")
            return
        self.dialog.close()
        self._on_confirm(target)
