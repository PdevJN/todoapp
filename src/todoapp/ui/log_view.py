from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta

from nicegui import ui
from nicegui.events import GenericEventArguments, ValueChangeEventArguments

from todoapp.domain.models import (
    INTERRUPT_UNCLASSIFIED_LABEL,
    Category,
    ExecutionRecord,
    expired_category_tooltip,
    is_category_expired,
)
from todoapp.domain.service import TodoService
from todoapp.ui.app_state import AppState
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.formatting import DONE_TEXT_CLASSES, format_duration, format_hhmm, format_weekday
from todoapp.ui.js_handlers import CLIPBOARD_COPY_HANDLER

_MODE_ORDER = "order"
_MODE_CATEGORY = "category"
_MODE_LABELS = {_MODE_ORDER: "実行順", _MODE_CATEGORY: "カテゴリ別"}

# `実行順`の時刻・経過時間は、通常は時分(HH:MM)で表示して幅を空け、`Shift`を押している間だけ
# 秒まで(HH:MM:SS)表示する。両方の表記を行に持たせ、`body`の`log-shift`クラスで切り替える
# (サーバー往復なしでクライアント側だけで切り替わる)。ウィンドウが非アクティブになったら解除する
_LOG_TIME_CSS = """
.log-time-short { display: inline; }
.log-time-full { display: none; }
body.log-shift .log-time-full { display: inline; }
body.log-shift .log-time-short { display: none; }
"""
_LOG_SHIFT_SCRIPT = (
    "<script>(() => {"
    "const set = (on) => document.body.classList.toggle('log-shift', on);"
    "document.addEventListener('keydown', (e) => { if (e.key === 'Shift') set(true); });"
    "document.addEventListener('keyup', (e) => { if (e.key === 'Shift') set(false); });"
    "window.addEventListener('blur', () => set(false));"
    "})();</script>"
)

# (カテゴリ(Noneは未定), 本日の合計秒数, [(タスク名, 本日の実行秒数)])
_CategoryRow = tuple[Category | None, float, list[tuple[str, float, bool]]]


class LogView(DialogMixin):
    def __init__(
        self,
        service: TodoService,
        state: AppState,
        open_timeline_edit: Callable[[str], None],
        next_workday: Callable[[date, int], date | None],
        open_interrupt_assign: Callable[[str], None],
    ) -> None:
        self._next_workday = next_workday
        self._open_interrupt_assign = open_interrupt_assign
        self._service = service
        self._state = state
        self._open_timeline_edit = open_timeline_edit
        self._rendered_record_ids: list[str] = []
        self._select_anchor_index: int | None = None
        self._mode = _MODE_ORDER
        self._view_date = date.today()
        self._category_signature: list[tuple[str | None, list[tuple[str, bool]]]] = []
        self._category_time_labels: list[tuple[ui.label, list[ui.label]]] = []

    def build(self) -> None:
        ui.add_css(_LOG_TIME_CSS)
        ui.add_body_html(_LOG_SHIFT_SCRIPT)
        with ui.dialog() as self.dialog, ui.card().classes("gap-2") as self._card:
            with ui.row().classes("w-full items-center justify-between"):
                ui.label("作業ログ").classes("text-lg font-bold")
                self.mode_toggle = ui.toggle(
                    _MODE_LABELS, value=self._mode, on_change=self._on_mode_change
                ).props("dense")
            # 表示する日を前後の日・日付入力で切り替える(開くたびに当日から始まり、保存しない)
            with ui.row().classes("items-center gap-1"):
                self._nav_button("chevron_left", -1).mark("log-prev-day")
                self._date_input = ui.input(
                    value=self._view_date.isoformat(), on_change=self._on_view_date_change
                ).props("type=date dense")
                self._weekday_label = ui.label(format_weekday(self._view_date))
                self._nav_button("chevron_right", 1).mark("log-next-day")
            self.log_container = ui.column().classes("w-full gap-1")
            with ui.row().classes("w-full justify-end gap-2"):
                self.copy_button = ui.button("経過時間をコピー", icon="content_copy").props("flat")
                self.copy_button.on("click", self._on_copied, js_handler=CLIPBOARD_COPY_HANDLER)
                self.copy_button.set_visibility(False)
                ui.button("閉じる", on_click=self.dialog.close).props("flat")
        self._apply_card_width()
        ui.timer(1.0, self._tick)

    def _apply_card_width(self) -> None:
        # `実行順`は、タスク名の幅を確保するためQuasarのダイアログの上限(560px)いっぱいにする。
        # `カテゴリ別`は従来の幅のまま
        wide = self._mode == _MODE_ORDER
        self._card.classes(add="w-[35rem]" if wide else "w-[32rem]", remove="w-[32rem]" if wide else "w-[35rem]")

    def open(self) -> None:
        self._mode = _MODE_ORDER
        self.mode_toggle.set_value(_MODE_ORDER)
        self._apply_card_width()
        self._view_date = date.today()
        self._date_input.set_value(self._view_date.isoformat())
        self._weekday_label.set_text(format_weekday(self._view_date))
        self._render()
        self.dialog.open()

    def refresh(self) -> None:
        self._render.refresh()

    def _tick(self) -> None:
        # 行を作り直すと表示中のツールチップが消えるため、構成が同じなら時間の文字だけ更新する
        if (
            not self.is_open()
            or self._mode != _MODE_CATEGORY
            or self._view_date != date.today()
            or self._service.running_record() is None
        ):
            return
        rows = self._category_rows()
        if _signature(rows) != self._category_signature:
            self._render.refresh()
            return
        self._update_copy_text(rows)
        for (total_label, item_labels), (_, seconds, items) in zip(self._category_time_labels, rows):
            total_label.set_text(format_hhmm(seconds))
            for item_label, (_, item_seconds, _) in zip(item_labels, items):
                item_label.set_text(format_duration(item_seconds))

    def _category_rows(self) -> list[_CategoryRow]:
        day = self._view_date
        items_by_category = self._service.category_today_item_totals(day)
        return [
            (category, seconds, items_by_category.get(category.id if category else None, []))
            for category, seconds in self._service.category_today_all_totals(day)
        ]

    def _update_copy_text(self, rows: list[_CategoryRow]) -> None:
        text = category_durations_text([(category, seconds) for category, seconds, _ in rows])
        self.copy_button.props["data-copy-text"] = text
        self.copy_button.set_enabled(bool(text.strip()))

    def _on_copied(self, e: GenericEventArguments) -> None:
        if e.args:
            ui.notify("経過時間をコピーしました", type="positive")
        else:
            ui.notify("クリップボードへのコピーに失敗しました", type="negative")

    def shift_view_date(self, days: int) -> None:
        self._date_input.value = (self._view_date + timedelta(days=days)).isoformat()

    def step_view_workday(self, direction: int) -> None:
        """前後の稼働日へ表示日を切り替える(未稼働日は飛ばす)。無ければ警告する。"""
        target = self._next_workday(self._view_date, direction)
        if target is None:
            ui.notify("移動できる稼働日がありません", type="warning")
            return
        self._date_input.value = target.isoformat()

    def _nav_button(self, icon: str, direction: int) -> ui.button:
        """`◀`/`▶`。通常は稼働日へ、Shiftを押しながらクリックすると1日ずつ(全日)移動する。"""
        button = ui.button(icon=icon).props("flat dense round")
        button.on("click", lambda e: self._on_nav_click(direction, e), args=["shiftKey"])
        return button

    def _on_nav_click(self, direction: int, e: GenericEventArguments) -> None:
        if isinstance(e.args, dict) and e.args.get("shiftKey"):
            self.shift_view_date(direction)
        else:
            self.step_view_workday(direction)

    def _on_view_date_change(self, e: ValueChangeEventArguments[str]) -> None:
        if not e.value:
            return
        self._view_date = date.fromisoformat(e.value)
        self._weekday_label.set_text(format_weekday(self._view_date))
        # 表示が切り替わると見えなくなる記録が選択されたままにならないよう、選択を解除する
        self._state.select_records(set())
        self._state.select_record(None)
        self._select_anchor_index = None
        self._render.refresh()

    def _on_mode_change(self, e: ValueChangeEventArguments[str]) -> None:
        # カテゴリ別表示では記録を選択できないため、切り替え時に記録の選択を解除する
        self._mode = e.value
        self.copy_button.set_visibility(self._mode == _MODE_CATEGORY)
        self._apply_card_width()
        self._state.select_records(set())
        self._state.select_record(None)
        self._select_anchor_index = None
        self._render.refresh()

    def select_all(self) -> None:
        if self._mode != _MODE_ORDER:
            return
        self._state.select_records(set(self._rendered_record_ids))
        self._render.refresh()

    def _on_row_click(self, record_id: str, e: GenericEventArguments) -> None:
        modifiers = e.args
        ctrl = bool(modifiers["ctrlKey"] or modifiers["metaKey"])
        shift = bool(modifiers["shiftKey"])
        index = self._rendered_record_ids.index(record_id) if record_id in self._rendered_record_ids else None

        if shift and self._select_anchor_index is not None and index is not None:
            lo, hi = sorted((self._select_anchor_index, index))
            self._state.select_records(set(self._rendered_record_ids[lo : hi + 1]))
        elif ctrl:
            selected = set(self._state.selected_record_ids)
            if record_id in selected:
                selected.discard(record_id)
            else:
                selected.add(record_id)
            self._state.select_records(selected)
            self._select_anchor_index = index
        else:
            self._state.select_records({record_id})
            self._select_anchor_index = index

        self._state.select_record(record_id)
        self._render.refresh()

    def move_selection(self, delta: int) -> None:
        if self._mode != _MODE_ORDER or not self._rendered_record_ids:
            return
        current = self._state.selected_record_id
        if current in self._rendered_record_ids:
            index = self._rendered_record_ids.index(current) + delta
            index = max(0, min(len(self._rendered_record_ids) - 1, index))
        else:
            index = 0 if delta > 0 else len(self._rendered_record_ids) - 1
        new_id = self._rendered_record_ids[index]
        self._select_anchor_index = index
        self._state.select_records({new_id})
        self._state.select_record(new_id)
        self._render.refresh()

    @ui.refreshable_method
    def _render(self) -> None:
        self.log_container.clear()
        with self.log_container:
            if self._mode == _MODE_CATEGORY:
                self._rendered_record_ids = []
                rows = self._category_rows()
                self._category_signature = _signature(rows)
                self._category_time_labels = [self._render_category_row(*row) for row in rows]
                self._update_copy_text(rows)
                return
            records = self._service.today_records(self._view_date)
            self._rendered_record_ids = [record.id for record in records]
            if not records:
                is_today = self._view_date == date.today()
                ui.label("本日の記録はまだありません" if is_today else "この日の記録はありません").classes("text-gray-400 italic")
                return
            for record in records:
                self._render_row(record)

    def _render_row(self, record: ExecutionRecord) -> None:
        is_selected = record.id in self._state.selected_record_ids
        elapsed = format_duration(record.elapsed_seconds(record.end_time or datetime.now()))
        start = record.start_time.strftime("%H:%M:%S")
        end = record.end_time.strftime("%H:%M:%S") if record.end_time else "実行中"

        classes = "w-full justify-between items-center border-b py-1 px-1 rounded cursor-pointer"
        classes += " bg-blue-200" if is_selected else ""
        with ui.row().classes(classes) as row:
            row.on(
                "click",
                lambda e, rid=record.id: self._on_row_click(rid, e),
                args=["ctrlKey", "metaKey", "shiftKey"],
            )
            # 記録のカテゴリをバッジで表示する(通常の記録はアイテムのカテゴリ。未設定・削除済みアイテムは未定)
            category = self._service.category_for_record(record)
            category_name = category.name if category is not None else "未定"
            category_color = category.color if category is not None else "grey"
            expired = category is not None and is_category_expired(category, date.today())
            # 左側(バッジ+タスク名)だけを縮められるようにし(最小幅を下回る狭さでは、時刻側が2段目へ折り返す)、長いタスク名は「...」で省略して
            # マウスオーバーで全文をツールチップ表示する(時刻・ボタン側は幅を固定して見切れを防ぐ)
            with ui.row().classes("items-center gap-2 no-wrap min-w-[12rem] flex-1 overflow-hidden"):
                # 長いカテゴリ名は幅を制限して「...」で省略し、マウスオーバーで全文を表示する。
                # ウィンドウが狭いときに右側の時刻へ重ならないよう、バッジも縮められるようにする
                with ui.badge(f"❗️{category_name}" if expired else category_name).props(
                    f"outline color={category_color}"
                ).classes("min-w-0 max-w-[6rem] truncate"):
                    ui.tooltip(
                        f"{category_name} — {expired_category_tooltip(category)}"
                        if expired and category is not None
                        else category_name
                    )
                if record.manual:
                    ui.badge("手動").props("color=red-2 text-color=red-10").classes("shrink-0")
                if record.interrupt_kind is not None:
                    kind_text = record.interrupt_kind or INTERRUPT_UNCLASSIFIED_LABEL
                    ui.badge(kind_text).props("color=orange-2 text-color=orange-10").classes("shrink-0").mark(
                        f"log-interrupt-badge-{record.id}"
                    )
                if record.from_interrupt:
                    with ui.badge("割り込み").props("color=orange-2 text-color=orange-10").classes("shrink-0").mark(
                        f"log-from-interrupt-badge-{record.id}"
                    ):
                        ui.tooltip("割り込みから付け替えた記録")
                with ui.label(record.item_name).classes("font-medium truncate min-w-0"):
                    ui.tooltip(record.item_name)
            with ui.row().classes("items-center gap-1 no-wrap shrink-0 ml-auto"):
                # 通常は時分、マウスオーバーまたは`Shift`押下中は秒まで表示する
                short_end = record.end_time.strftime("%H:%M") if record.end_time else "実行中"
                short_elapsed = format_hhmm(record.elapsed_seconds(record.end_time or datetime.now()))
                with ui.element("span").classes("text-gray-500 font-mono whitespace-nowrap"):
                    ui.label(f"{record.start_time.strftime('%H:%M')} - {short_end} ({short_elapsed})").classes(
                        "log-time-short"
                    )
                    ui.label(f"{start} - {end} ({elapsed})").classes("log-time-full")
                    ui.tooltip(f"{start} - {end} ({elapsed})")
                # 実行中の記録は終了時刻が未確定のためカレンダーでは編集できない。
                # 行クリック(選択)を発火させないよう、クリックの伝播を止める
                edit_button = ui.button(icon="calendar_month").props("flat dense round size=sm")
                edit_button.on("click.stop", lambda rid=record.id: self._open_timeline_edit(rid))
                edit_button.set_enabled(record.end_time is not None)
                edit_button.tooltip("カレンダーで時間を編集")
                if record.interrupt_kind is not None or record.from_interrupt:
                    assign_button = ui.button(icon="call_split").props("flat dense round size=sm")
                    assign_button.on("click.stop", lambda rid=record.id: self._open_interrupt_assign(rid))
                    assign_button.set_enabled(record.end_time is not None)
                    assign_button.tooltip("割り振り(種類・予定タスク)")
                    assign_button.mark(f"log-interrupt-assign-{record.id}")

    def _render_category_row(
        self, category: Category | None, seconds: float, items: list[tuple[str, float, bool]]
    ) -> tuple[ui.label, list[ui.label]]:
        classes = "w-full justify-between items-center border-b py-1 px-1 rounded"
        with ui.row().classes(classes + (" bg-gray-100" if category is None else "")):
            # 左側(カテゴリ名)だけを縮められるようにし、長い名前は「...」で省略する(合計時間側は幅を固定する)
            with ui.row().classes("items-center gap-1 no-wrap min-w-0 flex-1"):
                if category is None:
                    ui.label("未定").classes("font-medium text-gray-500")
                else:
                    expired = is_category_expired(category, date.today())
                    ui.label(f"❗️{category.name}" if expired else category.name).classes("font-medium truncate min-w-0")
                    if category.prj_code:
                        ui.badge(category.prj_code).props("outline").classes("shrink-0 max-w-[8rem] truncate")
            total_label = ui.label(format_hhmm(seconds)).classes("text-gray-500 font-mono shrink-0")
            item_labels: list[ui.label] = []
            with ui.tooltip().classes("text-sm"):
                if category is not None:
                    # 省略された名前の全文を、ツールチップの先頭に表示する
                    ui.label(category.name).classes("font-bold")
                    if is_category_expired(category, date.today()):
                        ui.label(expired_category_tooltip(category)).classes("text-negative")
                if not items:
                    ui.label("本日のタスクはありません" if self._view_date == date.today() else "この日のタスクはありません")
                for name, item_seconds, done in items:
                    # 完了したアイテムは、他の画面と同じく取り消し線とグレーで表示する
                    done_classes = f" {DONE_TEXT_CLASSES}" if done else ""
                    with ui.row().classes("w-full justify-between gap-4 no-wrap"):
                        ui.label(f"・{name}").classes(done_classes.strip())
                        item_labels.append(ui.label(format_duration(item_seconds)).classes("font-mono" + done_classes))
        return total_label, item_labels


def category_durations_text(totals: list[tuple[Category | None, float]]) -> str:
    """登録済みカテゴリの経過時間(HH:MM)を画面の並び順に1行ずつ並べる(未定と、コピーに含めない設定のカテゴリは含めない)。

    表示が`00:00`になる(記録が無い、または30秒未満の)カテゴリは、並びがずれないよう空行にする。
    """
    durations = (
        format_hhmm(seconds) for category, seconds in totals if category is not None and not category.exclude_from_copy
    )
    return "\n".join("" if duration == "00:00" else duration for duration in durations)


def _signature(rows: list[_CategoryRow]) -> list[tuple[str | None, list[tuple[str, bool]]]]:
    # 完了状態が変わったときも、取り消し線を反映するため行を作り直す対象にする
    return [
        (category.id if category else None, [(name, done) for name, _, done in items])
        for category, _, items in rows
    ]
