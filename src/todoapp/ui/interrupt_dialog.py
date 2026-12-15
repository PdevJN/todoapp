from __future__ import annotations

from collections.abc import Callable
from datetime import date

from nicegui import ui

from todoapp.domain.models import UNCATEGORIZED_NAME, TodoItem, group_path_text, is_done, is_skipped
from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER
from todoapp.ui.selection_ring import SELECTION_RING_CLASS, SELECTION_RING_CSS

_CURSOR_CLASS = SELECTION_RING_CLASS
# 予定タスクの行。ライト・ダークのどちらでも枠線と文字が読めるよう、色を明示する(ダークは`body--dark`を起点にする)
_ITEM_CSS = """
.interrupt-item { border: 1px solid #9e9e9e; background: #fafafa; color: #212121; }
.interrupt-item:hover { background: #e3f2fd; }
body.body--dark .interrupt-item { border-color: #71717a; background: #3f3f46; color: #f4f4f5; }
body.body--dark .interrupt-item:hover { background: #52525b; }
"""
_SECTION_CLASSES = "text-sm font-bold"


def interrupt_candidates(service: TodoService, today: date, query: str) -> list[TodoItem]:
    """割り振り先の予定タスク。本日の実行対象で、完了済み・スキップ中を除き、名前が`query`を含むもの。"""
    needle = query.strip()
    return [
        item
        for item in service.items_due_today(today)
        if not is_done(item, today) and not is_skipped(item, today) and needle in item.name
    ]


class InterruptDialog(DialogMixin):
    """割り込みの記録を、種類か予定タスクへ割り振る。閉じると未分類のまま残る。"""

    def __init__(
        self, service: TodoService, refresh_all: Callable[[], None], get_kinds: Callable[[], list[str]]
    ) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._get_kinds = get_kinds
        self._record_id: str | None = None
        self._candidates: list[str] = []
        self._cursor: int | None = None
        self._rows: list[ui.row] = []
        self._candidates_query = ""

    def build(self) -> None:
        ui.add_css(_ITEM_CSS)
        ui.add_css(SELECTION_RING_CSS)
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("割り込みの割り振り").classes("text-lg font-bold")
            self._info = ui.label("").classes("text-sm text-gray-500")
            ui.label("割り込みの種類(押すと確定)").classes(_SECTION_CLASSES)
            self._category_select = (
                ui.select({None: UNCATEGORIZED_NAME}, label="割り込みのカテゴリ", value=None)
                .props("dense")
                .classes("w-full")
                .mark("interrupt-category")
            )
            self._kinds_row = ui.row().classes("w-full gap-2")
            ui.separator()
            ui.label("予定タスク(押すとそのアイテムの累積に入れる)").classes(_SECTION_CLASSES)
            self._search = (
                ui.input(placeholder="検索(↑↓で選んでEnter)")
                .props("dense clearable")
                .classes("w-full")
                .mark("interrupt-search")
            )
            self._search.on_value_change(self._render_items)
            self._search.on("keydown.enter.exact", self._on_enter, js_handler=IME_SAFE_ENTER_HANDLER)
            self._search.on("keydown.down", lambda: self._move(1))
            self._search.on("keydown.up", lambda: self._move(-1))
            self._container = ui.column().classes("w-full gap-1").style("max-height: 40vh; overflow-y: auto")
            ui.button("閉じる(未分類のまま残す)", on_click=self.dialog.close).props("flat").classes("self-end")

    def open_for(self, record_id: str) -> None:
        record = next((r for r in self._service.records if r.id == record_id), None)
        if record is None or (record.interrupt_kind is None and not record.from_interrupt) or record.end_time is None:
            return
        self._record_id = record_id
        options: dict[str | None, str] = {None: UNCATEGORIZED_NAME}
        options.update({c.id: c.name for c in self._service.selectable_categories(keep_id=record.category_id)})
        self._category_select.set_options(options, value=record.category_id if record.category_id in options else None)
        minutes = int((record.end_time - record.start_time).total_seconds()) // 60
        self._info.set_text(f"{record.start_time.strftime('%H:%M')} から {minutes}分")
        self._kinds_row.clear()
        with self._kinds_row:
            for kind in self._get_kinds():
                button = ui.button(kind, on_click=lambda k=kind: self._set_kind(k)).props("dense")
                button.mark(f"interrupt-kind-{kind}")
        self._search.value = ""
        self._render_items()
        self.dialog.open()
        self._search.run_method("focus")

    def _render_items(self) -> None:
        query = str(self._search.value or "")
        items = interrupt_candidates(self._service, date.today(), query)
        self._candidates_query = query.strip()
        self._candidates = [item.id for item in items]
        self._cursor = 0 if self._candidates and query.strip() else None
        self._rows = []
        self._container.clear()
        with self._container:
            if not items:
                empty = "該当する予定タスクがありません" if self._candidates_query else "本日の実行対象に、完了前のアイテムがありません"
                ui.label(empty).classes("text-gray-400 italic px-3")
            groups_by_id = {g.id: g for g in self._service.groups}
            for item in items:
                row = ui.row().classes("interrupt-item w-full px-3 py-1 rounded cursor-pointer items-center no-wrap gap-2")
                row.mark(f"interrupt-item-{item.id}")
                row.on("click", lambda iid=item.id: self._assign(iid))
                with row:
                    with ui.label(item.name).classes("col ellipsis"):
                        ui.tooltip(item.name)
                    # 同じ名前のタスクを見分けられるよう、メインパネルと同じカテゴリ・グループのバッジを添える
                    category = self._service.category_for_item(item.id)
                    ui.badge(category.name if category is not None else UNCATEGORIZED_NAME).props(
                        f"outline color={category.color if category is not None else 'grey'}"
                    ).classes("shrink-0 max-w-[7rem] truncate").mark(f"interrupt-item-category-{item.id}")
                    group = groups_by_id.get(item.group_id) if item.group_id else None
                    if group is not None:
                        with ui.badge(group.name).props(f"color={group.color}").classes("shrink-0 max-w-[7rem] truncate").mark(
                            f"interrupt-item-group-{item.id}"
                        ):
                            ui.tooltip(group_path_text(self._service.groups, group.id))
                self._rows.append(row)
        self._mark_cursor()

    def _mark_cursor(self) -> None:
        for index, label in enumerate(self._rows):
            if index == self._cursor:
                label.classes(add=_CURSOR_CLASS)
            else:
                label.classes(remove=_CURSOR_CLASS)

    def _move(self, delta: int) -> None:
        if not self._candidates:
            return
        last = len(self._candidates) - 1
        self._cursor = (0 if delta > 0 else last) if self._cursor is None else max(0, min(last, self._cursor + delta))
        self._mark_cursor()

    def _on_enter(self) -> None:
        if self._cursor is not None and self._candidates:
            self._assign(self._candidates[self._cursor])

    def _set_kind(self, kind: str) -> None:
        if self._record_id is None:
            return
        self._service.set_interrupt_kind(self._record_id, kind, self._category_select.value)
        self._finish()

    def _assign(self, item_id: str) -> None:
        if self._record_id is None:
            return
        self._service.assign_interrupt_to_item(self._record_id, item_id)
        self._finish()

    def _finish(self) -> None:
        self.dialog.close()
        self._refresh_all()
