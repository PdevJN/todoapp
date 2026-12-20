"""見積りの数値入力(1つの欄+単位)。単位(分・時間)を切り替えても、保存する値(時間の小数)は変わらない。"""

from __future__ import annotations

from nicegui import ui

from todoapp.ui.formatting import hours_minutes_to_estimate

UNIT_MINUTES = "min"
UNIT_HOURS = "hour"
UNIT_LABELS = {UNIT_MINUTES: "分", UNIT_HOURS: "時間"}

# 数字(単位が時間のときは小数点も)以外の打鍵とペーストを止める。単位は入力欄の`data-unit`で判定する
_KEYDOWN_JS = (
    "(e) => { if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {"
    " const ok = e.target.dataset.unit === 'hour' ? /^[0-9.]$/ : /^[0-9]$/; if (!ok.test(e.key)) e.preventDefault(); } }"
)
_PASTE_JS = (
    "(e) => { const t = (e.clipboardData || window.clipboardData).getData('text');"
    " const ok = e.target.dataset.unit === 'hour' ? /^[0-9.]+$/ : /^[0-9]+$/; if (!ok.test(t)) e.preventDefault(); }"
)


def hours_to_input_value(hours: float, unit: str) -> float:
    """見積り(時間の小数)を、単位に合わせた入力値にする(分は整数、時間は小数第2位まで)。"""
    minutes = max(round(hours * 60), 0)
    return minutes if unit == UNIT_MINUTES else round(minutes / 60, 2)


def input_value_to_hours(value: float | None, unit: str) -> float:
    """単位に合わせた入力値を、分単位に丸めた見積り(時間の小数)にする。"""
    number = float(value or 0)
    return hours_minutes_to_estimate(0, number) if unit == UNIT_MINUTES else hours_minutes_to_estimate(number, 0)


class EstimateInput:
    """見積り1つ分の入力欄。保存値は常に時間の小数で出し入れする(`hours`)。"""

    def __init__(self, *, mark: str) -> None:
        self._unit = UNIT_MINUTES
        self.element = ui.number(min=0, step=1, precision=0).classes("w-28").mark(mark)
        self.element.on("keydown", js_handler=_KEYDOWN_JS)
        self.element.on("paste", js_handler=_PASTE_JS)
        self._apply_unit()

    @property
    def hours(self) -> float:
        return input_value_to_hours(self.element.value, self._unit)

    @hours.setter
    def hours(self, hours: float) -> None:
        self.element.value = hours_to_input_value(hours, self._unit)

    def set_unit(self, unit: str) -> None:
        """単位を切り替える。表示中の値は同じ長さのまま、新しい単位で表し直す。"""
        if unit == self._unit:
            return
        hours = self.hours
        self._unit = unit
        self._apply_unit()
        self.hours = hours

    def _apply_unit(self) -> None:
        minutes = self._unit == UNIT_MINUTES
        self.element.props(f"data-unit={self._unit} inputmode={'numeric' if minutes else 'decimal'}")
        self.element.props(f'suffix="{UNIT_LABELS[self._unit]}" step={1 if minutes else "any"}')
        self.element.precision = 0 if minutes else None
