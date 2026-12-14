from __future__ import annotations

from collections.abc import Callable

from nicegui import ui
from nicegui.events import GenericEventArguments, TableSelectionEventArguments

from todoapp.domain.models import GROUP_PATH_INPUT_MAX_LENGTH, group_parent_id
from todoapp.domain.service import TodoService
from todoapp.ui.app_state import AppState
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.formatting import format_duration, format_group_remaining, group_remaining_tip
from todoapp.ui.group_name_check import GROUP_PATH_HINT, check_new_group_path
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER
from todoapp.ui.table_layout import FIT_TABLE_CLASS, FIT_TABLE_CSS, fixed_width
from todoapp.ui.vendor.sortable_table.sortable_table import SortableTable

# グループ列が残りの幅を取り、他の列は幅を固定する(`ui/table_layout.py`)
COLUMNS = [
    {"name": "name", "label": "グループ", "field": "name", "align": "left"},
    fixed_width({"name": "count", "label": "件数", "field": "count", "align": "right"}, 3.5),
    fixed_width({"name": "estimate", "label": "見積り合計", "field": "estimate", "align": "right"}, 6.5),
    fixed_width({"name": "cumulative", "label": "累積合計", "field": "cumulative", "align": "right"}, 6.5),
    fixed_width({"name": "remaining", "label": "残り", "field": "remaining", "align": "right"}, 10, ellipsis=True),
]


class GroupListDialog(DialogMixin):
    def __init__(self, service: TodoService, state: AppState, refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._state = state
        self._refresh_all = refresh_all
        self._rendered_ids: list[str] = []
        self._collapsed: set[str] = set()  # 折りたたんだグループ(保存しない)

    def build(self) -> None:
        ui.add_css(FIT_TABLE_CSS)
        with ui.dialog().props("persistent") as self.dialog, ui.card().classes("gap-2").style(
            "width: 44rem; max-width: calc(100vw - 2rem)"
        ):
            ui.label("グループ一覧").classes("text-lg font-bold")
            self.table = (
                ui.table(columns=COLUMNS, rows=[], row_key="id", selection="multiple", on_select=self._on_select)
                .props("dense")
                .classes(f"{FIT_TABLE_CLASS} w-full")
            )
            self.table.on("rowClick", self._on_row_click, args=[["ctrlKey", "metaKey", "shiftKey"], ["id"]])
            SortableTable(self.table, self._on_reorder)
            self.table.on("toggle", self._on_toggle)
            self.table.add_slot(
                "body-cell-name",
                r"""
                <q-td :props="props">
                    <div class="row items-center no-wrap" :style="{ paddingLeft: (props.row.depth - 1) * 1.25 + 'rem' }">
                        <q-btn v-if="props.row.has_children" flat dense round size="xs"
                               :icon="props.row.collapsed ? 'chevron_right' : 'expand_more'"
                               @click.stop="() => $parent.$emit('toggle', props.row.id)" />
                        <span v-else style="display: inline-block; width: 1.75rem"></span>
                        <q-badge :color="props.row.color" class="ellipsis" style="max-width: 100%">
                            {{ props.row.name }}
                            <q-tooltip max-width="20rem" style="word-break: break-all">{{ props.row.name }}</q-tooltip>
                        </q-badge>
                    </div>
                </q-td>
                """,
            )
            self.table.add_slot(
                "body-cell-remaining",
                r"""
                <q-td :props="props" :class="props.row.over ? 'text-negative' : ''">
                    {{ props.value }}
                    <q-tooltip v-if="props.value !== '-'" style="white-space: pre-line">{{ props.value }}
{{ props.row.remaining_tip }}</q-tooltip>
                </q-td>
                """,
            )
            self._new_group_input = ui.input(placeholder="新しいグループ名を入力してEnter").props(
                f"maxlength={GROUP_PATH_INPUT_MAX_LENGTH}"
            ).classes("w-full")
            ui.label(GROUP_PATH_HINT).classes("text-xs text-grey-7")
            self._new_group_input.on("keydown.enter.exact", self._add_group, js_handler=IME_SAFE_ENTER_HANDLER)
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end")

    def open(self) -> None:
        self.refresh()
        self.dialog.open()

    def refresh(self) -> None:
        summaries = self._service.group_summaries()
        parent_of = {s.group.id: s.parent_id for s in summaries}
        self._collapsed &= set(parent_of)  # 存在しなくなったグループの開閉状態は捨てる
        parents_with_children = {s.parent_id for s in summaries if s.parent_id is not None}

        def hidden(group_id: str) -> bool:
            parent = parent_of.get(group_id)
            seen: set[str] = set()
            while parent is not None and parent not in seen:
                if parent in self._collapsed:
                    return True
                seen.add(parent)
                parent = parent_of.get(parent)
            return False

        rows = []
        for summary in summaries:
            if hidden(summary.group.id):
                continue
            remaining, over = format_group_remaining(summary)
            rows.append(
                {
                    "id": summary.group.id,
                    "name": summary.group.name,
                    "color": summary.group.color,
                    "depth": summary.depth,
                    "has_children": summary.group.id in parents_with_children,
                    "collapsed": summary.group.id in self._collapsed,
                    "count": summary.item_count,
                    "estimate": format_duration(summary.estimate_seconds) if summary.estimate_seconds is not None else "-",
                    "cumulative": format_duration(summary.cumulative_seconds),
                    "remaining": remaining,
                    "remaining_tip": group_remaining_tip(summary) or "",
                    "over": over,
                }
            )
        self._rendered_ids = [str(row["id"]) for row in rows]
        self.table.update_rows(rows, clear_selection=False)
        # 削除・Undo・折りたたみで見えなくなったグループを選択から外し、表のチェックを選択状態に揃える
        valid = set(self._rendered_ids)
        self._state.select_groups(self._state.selected_group_ids & valid)
        if self._state.selected_group_id not in valid:
            self._state.select_group(None)
        self.table.selected = [{"id": i} for i in self._rendered_ids if i in self._state.selected_group_ids]

    def _on_toggle(self, e: GenericEventArguments) -> None:
        group_id = e.args if isinstance(e.args, str) else e.args[0]
        self._collapsed ^= {group_id}
        self.refresh()

    def _on_reorder(self, old_index: int, new_index: int) -> None:
        ids = self._rendered_ids
        if 0 <= old_index < len(ids) and 0 <= new_index < len(ids) and old_index != new_index:
            by_id = {g.id: g for g in self._service.groups}
            moved = by_id.get(ids[old_index])
            target = by_id.get(ids[new_index])
            if moved is not None:
                wanted = group_parent_id(by_id, moved)
                # 移動先の行が兄弟の子孫なら、その兄弟の位置へ入れる。別の親の行なら無視する
                seen: set[str] = set()
                while target is not None and target.id not in seen and group_parent_id(by_id, target) != wanted:
                    seen.add(target.id)
                    parent = group_parent_id(by_id, target)
                    target = by_id.get(parent) if parent is not None else None
                if target is not None and group_parent_id(by_id, target) == wanted and target.id != moved.id:
                    self._service.move_group_to(moved.id, target.id)
        self._refresh_all()

    def _add_group(self) -> None:
        names, error = check_new_group_path(self._service, self._new_group_input.value)
        if error is not None:
            ui.notify(error, type="warning")
            return
        self._service.add_group_path(names)
        self._new_group_input.value = ""
        self._refresh_all()

    def _on_select(self, e: TableSelectionEventArguments) -> None:
        ids = {row["id"] for row in e.selection}
        self._state.select_groups(ids)
        self._state.select_group(next(iter(ids)) if ids else None)

    def _on_row_click(self, e: GenericEventArguments) -> None:
        flags = e.args[0] or {}
        group_id = e.args[1]["id"]
        ids = self._rendered_ids
        anchor = self._state.selected_group_id
        if flags.get("shiftKey") and anchor in ids:
            low, high = sorted((ids.index(anchor), ids.index(group_id)))
            selected = set(ids[low : high + 1])  # 範囲選択。起点は動かさない
        elif flags.get("ctrlKey") or flags.get("metaKey"):
            selected = self._state.selected_group_ids ^ {group_id}  # 個別トグル
            self._state.select_group(group_id if group_id in selected else next(iter(selected), None))
        else:
            selected = {group_id}
            self._state.select_group(group_id)
        self._state.select_groups(selected)
        self.table.selected = [{"id": i} for i in ids if i in selected]

    def select_all(self) -> None:
        self.table.selected = [{"id": group_id} for group_id in self._rendered_ids]
        self._state.select_groups(set(self._rendered_ids))

    def move_selection(self, delta: int) -> None:
        if not self._rendered_ids:
            return
        current = self._state.selected_group_id
        if current in self._rendered_ids:
            index = max(0, min(len(self._rendered_ids) - 1, self._rendered_ids.index(current) + delta))
        else:
            index = 0 if delta > 0 else len(self._rendered_ids) - 1
        new_id = self._rendered_ids[index]
        self._state.select_group(new_id)
        self._state.select_groups({new_id})
        self.table.selected = [{"id": new_id}]

    def has_selection(self) -> bool:
        return bool(self._state.selected_group_id or self._state.selected_group_ids)

    def clear_selection(self) -> None:
        self.table.selected = []
        self._state.select_group(None)
        self._state.select_groups(set())

    def close(self) -> None:
        self.dialog.close()
