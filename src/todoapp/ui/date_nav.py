"""表示する日を切り替える`◀`・日付入力・`(月)`・`▶`の行(作業ログ・集計画面)。

`◀`・`▶`は前後の稼働日へ、Shiftを押しながらクリックすると未稼働日も含めて1日ずつ移動する。
キー操作(`←`・`→`)は`ui/keyboard.py`から`step_workday()`・`shift()`を呼ぶ。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from nicegui import ui
from nicegui.events import GenericEventArguments, ValueChangeEventArguments

from todoapp.ui.formatting import format_weekday


class DateNav:
    def __init__(
        self,
        next_workday: Callable[[date, int], date | None],
        on_change: Callable[[date], None],
        marker_prefix: str,
    ) -> None:
        self._next_workday = next_workday
        self._on_change = on_change
        self._marker_prefix = marker_prefix
        self.value = date.today()

    def build(self) -> ui.row:
        with ui.row().classes("items-center gap-1") as row:
            self._button("chevron_left", -1).mark(f"{self._marker_prefix}-prev-day")
            self._input = ui.input(value=self.value.isoformat(), on_change=self._on_input_change).props(
                "type=date dense"
            )
            self._weekday_label = ui.label(format_weekday(self.value))
            self._button("chevron_right", 1).mark(f"{self._marker_prefix}-next-day")
        return row

    def set(self, day: date) -> None:
        """表示日を変える(変わった場合は`on_change`が呼ばれる)。"""
        self._input.value = day.isoformat()

    def shift(self, days: int) -> None:
        self.set(self.value + timedelta(days=days))

    def step_workday(self, direction: int) -> None:
        """前後の稼働日へ表示日を切り替える(未稼働日は飛ばす)。無ければ警告する。"""
        target = self._next_workday(self.value, direction)
        if target is None:
            ui.notify("移動できる稼働日がありません", type="warning")
            return
        self.set(target)

    def _button(self, icon: str, direction: int) -> ui.button:
        button = ui.button(icon=icon).props("flat dense round")
        button.on("click", lambda e: self._on_click(direction, e), args=["shiftKey"])
        return button

    def _on_click(self, direction: int, e: GenericEventArguments) -> None:
        if isinstance(e.args, dict) and e.args.get("shiftKey"):
            self.shift(direction)
        else:
            self.step_workday(direction)

    def _on_input_change(self, e: ValueChangeEventArguments[str]) -> None:
        if not e.value:
            return
        self.value = date.fromisoformat(e.value)
        self._weekday_label.set_text(format_weekday(self.value))
        self._on_change(self.value)
