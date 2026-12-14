from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, timedelta

from nicegui import ui

from todoapp.domain.service import TodoService
from todoapp.domain.work_summary import validate_period
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.formatting import WEEKDAY_LABELS

_LAST_WEEKDAY_MESSAGE = "稼働する曜日を1つ以上残してください"


def _add_months(day: date, months: int) -> date:
    """`day`の月から`months`か月後(負は前)の1日。"""
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def _month_days(first: date) -> list[date]:
    next_first = _add_months(first, 1)
    return [first + timedelta(days=offset) for offset in range((next_first - first).days)]


class WorkdayDialog(DialogMixin):
    """稼働日の設定画面(`w`キー・集計画面の`稼働日を設定`)。曜日の既定・カレンダー・期間でまとめて設定・変更した日の一覧。

    稼働日の設定はUndoの対象外。閉じたときに`refresh_all()`でメインパネル・集計画面へ反映する。
    """

    def __init__(self, service: TodoService, holidays: Mapping[date, str], refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._holidays = holidays
        self._refresh_all = refresh_all
        self._month_start = date.today().replace(day=1)
        self._months = 1

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-[44rem] max-w-full gap-3"):
            ui.label("稼働日の設定").classes("text-lg font-bold")
            ui.label("稼働する曜日の既定").classes("text-sm font-bold text-gray-600")
            self._weekday_row = ui.row().classes("gap-1")
            ui.label("祝日は曜日に関わらず休みです(日ごとの指定が優先されます)").classes("text-xs text-gray-500")
            with ui.row().classes("w-full items-center gap-2"):
                self._months_toggle = (
                    ui.toggle({1: "1か月", 3: "3か月"}, value=1, on_change=self._on_months_change)
                    .props("dense")
                    .mark("workday-months")
                )
                ui.button(icon="chevron_left", on_click=lambda: self._shift_month(-1)).props("flat dense").mark("workday-prev")
                ui.button(icon="chevron_right", on_click=lambda: self._shift_month(1)).props("flat dense").mark("workday-next")
            self._calendar_row = ui.row().classes("w-full gap-4 items-start")
            ui.label("期間でまとめて設定").classes("text-sm font-bold text-gray-600")
            with ui.row().classes("w-full items-center gap-2"):
                self._range_start = ui.input(label="開始日").props("type=date dense").mark("workday-range-start")
                self._range_end = ui.input(label="終了日").props("type=date dense").mark("workday-range-end")
                ui.button("稼働日にする", on_click=lambda: self._apply_range(True)).props("flat").mark("workday-range-on")
                ui.button("休みにする", on_click=lambda: self._apply_range(False)).props("flat").mark("workday-range-off")
            ui.label("既定から変えた日").classes("text-sm font-bold text-gray-600")
            # 画面が低いとカードの中身が縮み、overflowの枠は高さ0まで潰れて見えなくなるため、縮ませない(カード全体でスクロールする)
            self._overrides_column = ui.column().classes("w-full gap-1 shrink-0").style("max-height: 30vh; overflow-y: auto")
            # 集計画面から開くと同名の`閉じる`が重なって見えるため、マーカーで区別できるようにする
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end").mark("workday-close")
        # 閉じたら、メインパネル(稼働日だけ表示のアイテム)・集計画面へ反映する
        self.dialog.on_value_change(lambda e: None if e.value else self._refresh_all())

    def open(self) -> None:
        """開くたびに今月の1か月表示から始める(保存しない)。"""
        self._month_start = date.today().replace(day=1)
        self._months = 1
        self._months_toggle.value = 1
        self._range_start.value = ""
        self._range_end.value = ""
        self._render()
        self.dialog.open()

    def _on_months_change(self) -> None:
        self._months = int(self._months_toggle.value or 1)
        self._render()

    def _shift_month(self, delta: int) -> None:
        self._month_start = _add_months(self._month_start, delta)
        self._render()

    def _render(self) -> None:
        self._render_weekdays()
        self._render_calendar()
        self._render_overrides()

    def _render_weekdays(self) -> None:
        workweek = self._service.workweek
        self._weekday_row.clear()
        with self._weekday_row:
            for weekday, label in enumerate(WEEKDAY_LABELS):
                on = weekday in workweek
                ui.button(label, on_click=lambda w=weekday: self._toggle_weekday(w)).props(
                    f"dense unelevated size=sm {'color=primary' if on else 'color=grey-4 text-color=grey-8'}"
                ).classes("w-9").mark(f"workweek-{weekday}")

    def _toggle_weekday(self, weekday: int) -> None:
        workweek = set(self._service.workweek)
        if weekday in workweek:
            if len(workweek) == 1:
                ui.notify(_LAST_WEEKDAY_MESSAGE, type="warning")
                return
            workweek.discard(weekday)
        else:
            workweek.add(weekday)
        self._service.set_workweek(frozenset(workweek))
        self._render()

    def _render_calendar(self) -> None:
        self._calendar_row.clear()
        with self._calendar_row:
            for index in range(self._months):
                first = _add_months(self._month_start, index)
                with ui.column().classes("gap-1"):
                    ui.label(f"{first.year}年{first.month}月").classes("text-sm font-bold text-gray-600")
                    with ui.grid(columns=7).classes("gap-1"):
                        for label in WEEKDAY_LABELS:
                            ui.label(label).classes("text-xs text-center text-gray-500")
                        for _ in range(first.weekday()):  # 月曜始まりで、月初の曜日まで空ける
                            ui.label("")
                        for day in _month_days(first):
                            self._render_day(day)

    def _render_day(self, day: date) -> None:
        workday = self._service.is_workday(day)
        holiday_name = self._holidays.get(day)
        if workday:
            props = "color=primary"
        elif holiday_name:
            props = "color=green-2 text-color=green-9"
        else:
            props = "color=grey-4 text-color=grey-8"
        button = (
            ui.button(str(day.day), on_click=lambda d=day, w=workday: self._toggle_day(d, not w))
            .props(f"dense unelevated size=sm {props}")
            .classes("w-8")
            .mark(f"workday-day-{day.isoformat()}")
        )
        if day in self._service.workday_overrides:
            button.classes("outline outline-2 outline-orange-400")  # 既定から変更した日
        state = "稼働日" if workday else "非稼働日"
        with button:
            ui.tooltip(f"{holiday_name}・{state}" if holiday_name else state)

    def _toggle_day(self, day: date, workday: bool) -> None:
        self._service.set_workday(day, workday)
        self._render()

    def _reset_day(self, day: date) -> None:
        self._service.reset_workday(day)
        self._render()

    def _apply_range(self, workday: bool) -> None:
        try:
            start = date.fromisoformat(self._range_start.value)
            end = date.fromisoformat(self._range_end.value)
        except (TypeError, ValueError):
            ui.notify("開始日と終了日を選択してください", type="warning")
            return
        message = validate_period(start, end)
        if message is not None:
            ui.notify(message, type="warning")
            return
        self._service.set_workday_range(start, end, workday)
        days = (end - start).days + 1
        ui.notify(f"{start:%m/%d}〜{end:%m/%d}の{days}日を{'稼働日' if workday else '休み'}にしました")
        self._render()

    def _render_overrides(self) -> None:
        overrides = self._service.workday_overrides
        self._overrides_column.clear()
        with self._overrides_column:
            if not overrides:
                ui.label("既定から変えた日はありません").classes("text-gray-400 italic")
                return
            for day in sorted(overrides):
                with ui.row().classes("w-full items-center gap-3 no-wrap"):
                    ui.label(f"{day:%Y/%m/%d}({WEEKDAY_LABELS[day.weekday()]})").classes("font-mono w-36")
                    ui.label(self._holidays.get(day, "")).classes("text-sm text-gray-500 w-28 ellipsis")
                    ui.label("稼働日" if overrides[day] else "休み").classes("w-12")
                    ui.button(
                        "既定に戻す", on_click=lambda d=day: self._reset_day(d)
                    ).props("flat dense").mark(f"workday-reset-{day.isoformat()}")
