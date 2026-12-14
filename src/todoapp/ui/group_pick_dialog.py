from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from todoapp.domain.models import GROUP_PATH_INPUT_MAX_LENGTH, group_path_text
from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.group_name_check import GROUP_PATH_HINT, check_new_group_path
from todoapp.ui.group_pick_filter import filter_group_rows
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER

_CURSOR_CLASS = "group-pick-cursor"
# `グループなし`の行とカーソルの枠線。ライト・ダークのどちらでも見えるよう、色を明示する(ダークは`body--dark`を起点にする)
_DIALOG_CSS = """
.group-pick-none { background: #eeeeee; color: #212121; }
body.body--dark .group-pick-none { background: #3f3f46; color: #f4f4f5; }
.group-pick-cursor { outline: 2px solid #000000; outline-offset: 1px; }
body.body--dark .group-pick-cursor { outline-color: #ffffff; }
"""


class GroupPickDialog(DialogMixin):
    """選択中のアイテムへグループをまとめて割り当てる(`グループなし`で外す)。検索・最近使った・`↑`/`↓`/`Enter`で選べる。"""

    def __init__(self, service: TodoService, refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._item_ids: set[str] = set()
        self._candidates: list[str] = []  # キーボードで選べる候補(表示順)
        self._cursor: int | None = None
        self._rows: list[tuple[str, ui.label]] = []  # 描画した行(候補と同じ順)

    def build(self) -> None:
        ui.add_css(_DIALOG_CSS)
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("グループを選択").classes("text-lg font-bold")
            self._count_label = ui.label("").classes("text-sm text-gray-500")
            self._search = (
                ui.input(placeholder="検索(親の名前でも探せます。↑↓で選んでEnter)")
                .props("dense clearable")
                .classes("w-full")
                .mark("group-pick-search")
            )
            self._search.on_value_change(self._render)
            self._search.on("keydown.enter.exact", self._on_enter, js_handler=IME_SAFE_ENTER_HANDLER)
            self._search.on("keydown.down", lambda: self._move(1))
            self._search.on("keydown.up", lambda: self._move(-1))
            self._container = ui.column().classes("w-full gap-1").style("max-height: 50vh; overflow-y: auto")
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                self._new_group_input = ui.input(placeholder="新しいグループ名(追加して割り当て)").props(
                    f"maxlength={GROUP_PATH_INPUT_MAX_LENGTH}"
                ).classes("flex-grow")
                self._new_group_input.on("keydown.enter.exact", self._create_and_assign, js_handler=IME_SAFE_ENTER_HANDLER)
                ui.button("追加", on_click=self._create_and_assign)
            ui.label(GROUP_PATH_HINT).classes("text-xs text-grey-7")
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end")

    def open_for(self, item_ids: set[str]) -> None:
        self._item_ids = set(item_ids)
        self._new_group_input.value = ""
        self._search.value = ""
        self._count_label.set_text(f"{len(self._item_ids)}件のアイテム")
        self._render()
        self.dialog.open()
        self._search.run_method("focus")

    def _render(self) -> None:
        groups = self._service.groups
        query = str(self._search.value or "")
        searching = bool(query.strip())
        result = filter_group_rows(groups, query)
        recents = [] if searching else self._service.recent_groups()
        # 候補の順は、最近使った → 絞り込み後の一覧。検索中は、最初に一致した行から始める
        self._candidates = [g.id for g in recents] + [g.id for g, _ in result.rows]
        if recents:
            self._cursor = 0
        elif searching and result.matched_ids:
            self._cursor = self._candidates.index(result.matched_ids[0])
        else:
            self._cursor = None
        self._rows = []
        self._container.clear()
        with self._container:
            if recents:
                ui.label("最近使った").classes("text-xs text-gray-500 mt-1")
                for group in recents:
                    self._row(group.id, group_path_text(groups, group.id), group.color, depth=1)
            if not searching:
                ui.label("グループなし").classes("group-pick-none w-full shrink-0 px-3 py-1 rounded cursor-pointer").on(
                    "click", lambda: self._assign(None)
                )
            if not result.rows:
                ui.label("該当するグループがありません").classes("text-gray-400 italic px-3")
            for group, depth in result.rows:
                self._row(group.id, group.name, group.color, depth, tooltip=group_path_text(groups, group.id))
        self._mark_cursor()

    def _row(self, group_id: str, text: str, color: str, depth: int, tooltip: str | None = None) -> None:
        indent = (depth - 1) * 1.25
        # `ellipsis`(overflow: hidden)の行は縦並びの中で縮められるため、`shrink-0`で縮めずにスクロールさせる
        label = ui.label(text).classes(f"shrink-0 px-3 py-1 rounded cursor-pointer text-white bg-{color} ellipsis")
        label.style(f"margin-left: {indent}rem; width: calc(100% - {indent}rem)")
        label.on("click", lambda gid=group_id: self._assign(gid))
        if tooltip:
            with label:
                ui.tooltip(tooltip)
        self._rows.append((group_id, label))

    def _mark_cursor(self) -> None:
        """カーソルの行を強調する(`_rows`は候補と同じ順)。"""
        for index, (_, label) in enumerate(self._rows):
            if index == self._cursor:
                label.classes(add=_CURSOR_CLASS)
            else:
                label.classes(remove=_CURSOR_CLASS)

    def _move(self, delta: int) -> None:
        if not self._candidates:
            return
        last = len(self._candidates) - 1
        if self._cursor is None:
            self._cursor = 0 if delta > 0 else last
        else:
            self._cursor = max(0, min(last, self._cursor + delta))
        self._mark_cursor()

    def _on_enter(self) -> None:
        if self._cursor is None or not self._candidates:
            return
        self._assign(self._candidates[self._cursor])

    def _create_and_assign(self) -> None:
        names, error = check_new_group_path(self._service, self._new_group_input.value)
        if error is not None:
            ui.notify(error, type="warning")
            return
        self._assign(self._service.add_group_path(names).id)

    def _assign(self, group_id: str | None) -> None:
        if group_id is not None and not self._service.group_exists(group_id):
            ui.notify("グループが見つかりません(別の画面で削除された可能性があります)", type="warning")
            self.dialog.close()
            self._refresh_all()
            return
        self._service.set_items_group(self._item_ids, group_id)
        self.dialog.close()
        self._refresh_all()
