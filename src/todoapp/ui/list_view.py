from __future__ import annotations

from collections.abc import Callable
from collections import Counter
from datetime import date

from nicegui import ui
from nicegui.events import GenericEventArguments, TableSelectionEventArguments

from todoapp.domain.models import DIFFICULTY_COLORS, DIFFICULTY_LABELS, DIFFICULTY_UNSET_LABEL, ITEM_NAME_MAX_LENGTH, REPEATING_SCHEDULES, ScheduleType, divider_text_color, expired_category_tooltip, group_descendant_ids, group_path_text, has_control_chars, has_ended, is_category_expired, is_done, is_skipped, needs_estimate, ordered_groups
from todoapp.domain.service import TodoService
from todoapp.ui.app_state import AppState, Screen
from todoapp.ui.formatting import (
    SCHEDULE_LABELS,
    carried_badge_text,
    next_due_text,
    schedule_label,
    end_date_text,
    format_duration,
    format_group_remaining,
    format_group_summary,
)
from todoapp.ui.item_links import build_link_entries, open_link
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER
from todoapp.ui.table_layout import FIT_TABLE_CLASS, FIT_TABLE_CSS, fixed_width
from todoapp.ui.vendor.sortable_table.sortable_table import SortableTable

_GROUP_ALL = "__all__"
_GROUP_NONE = "__none__"
_DIFFICULTY_ALL = "__all__"
_DIFFICULTY_NONE = "__none__"
_DIFFICULTY_OPTIONS = {
    _DIFFICULTY_ALL: "すべて",
    _DIFFICULTY_NONE: DIFFICULTY_UNSET_LABEL,
    **{d.value: label for d, label in DIFFICULTY_LABELS.items()},
}

COLUMNS = [
    {"name": "name", "label": "アイテム名", "field": "name", "align": "left"},
    fixed_width({"name": "anchor", "label": "基準日", "field": "anchor", "align": "left"}, 5),
    fixed_width({"name": "end", "label": "終了日", "field": "end", "align": "left"}, 5),
    fixed_width({"name": "cumulative", "label": "累積経過時間", "field": "cumulative", "align": "right"}, 7),
    fixed_width({"name": "remaining", "label": "残りの完了時間", "field": "remaining", "align": "right"}, 7.5),
]


class ListView:
    def __init__(
        self,
        service: TodoService,
        state: AppState,
        refresh_all: Callable[[], None],
        open_end_date_dialog: Callable[[str], None],
        open_anchor_date_dialog: Callable[[str], None],
    ) -> None:
        self._service = service
        self._open_end_date_dialog = open_end_date_dialog
        self._open_anchor_date_dialog = open_anchor_date_dialog
        self._state = state
        self._refresh_all = refresh_all
        self._rendered_ids: list[str] = []
        # 入力途中の文字では絞り込まず、Enter・フォーカス移動で確定した値だけを使う
        self._applied_name_filter = ""

    def build(self) -> ui.column:
        root = ui.column().classes("w-full gap-2 p-4")
        with root:
            ui.label("編集一覧").classes("text-lg font-bold")
            with ui.row().classes("w-full gap-2 items-end"):
                self._name_filter = ui.input(label="アイテム名で絞り込み").props(f"maxlength={ITEM_NAME_MAX_LENGTH}").classes("flex-grow")
                self._name_filter.on("keydown.enter", self._apply_name_filter, js_handler=IME_SAFE_ENTER_HANDLER)
                self._name_filter.on("blur", self._apply_name_filter)
                self._schedule_filter = ui.select(
                    SCHEDULE_LABELS, label="スケジュール", multiple=True
                ).classes("w-48")
                self._schedule_filter.on_value_change(self.render.refresh)
                self._anchor_filter = ui.input(
                    label="基準日", value=date.today().isoformat()
                ).props("type=date")
                self._anchor_filter.on_value_change(self.render.refresh)
                self._group_filter = (
                    ui.select({_GROUP_ALL: "すべて"}, label="グループ", value=_GROUP_ALL)
                    .classes("w-48")
                    .mark("list-group-filter")
                )
                self._group_filter.on_value_change(self.render.refresh)
                self._difficulty_filter = (
                    ui.select(_DIFFICULTY_OPTIONS, label="難易度", value=_DIFFICULTY_ALL)
                    .classes("w-32")
                    .mark("list-difficulty-filter")
                )
                self._difficulty_filter.on_value_change(self.render.refresh)
            # 特定のグループで絞り込んでいる間だけ、そのグループの合計を表示する
            self._group_summary_label = ui.label("").classes("text-sm text-gray-600").mark("list-group-summary")
            self._group_summary_label.set_visibility(False)
            # 表はウィンドウ幅に収める(`ui/table_layout.py`)。アイテム名の列が残りの幅を取り、他の列は幅を固定する
            ui.add_css(FIT_TABLE_CSS)
            self.table = (
                ui.table(
                    columns=COLUMNS,
                    rows=[],
                    row_key="id",
                    selection="multiple",
                    on_select=self._on_select,
                )
                .props("dense")
                .classes(f"{FIT_TABLE_CLASS} w-full")
            )
            # QTableは既定でチェックボックス以外の行クリックでは選択されないため、
            # 行のどこをクリックしても選択できるようにrowClickでも選択状態を反映する
            self.table.on("rowClick", self._on_row_click, args=[[], ["id"]])
            self.table.on("openLink", self._on_open_link)
            self.table.on("editEndDate", self._on_edit_end_date)
            self.table.on("editAnchorDate", self._on_edit_anchor_date)
            # メインパネルと同様に、アイテム名の隣にスケジュール種別をバッジで併記する
            self.table.add_slot(
                "body-cell-name",
                r"""
                <q-td :props="props" style="white-space: normal">
                    <div class="row items-center q-gutter-x-sm">
                        <span style="word-break: break-all" :style="props.row.done ? 'text-decoration: line-through; color: #9e9e9e' : props.row.skipped ? 'color: #9e9e9e' : ''">{{ props.row.name }}</span>
                        <q-badge outline color="primary">
                            {{ props.row.schedule }}
                            <q-tooltip v-if="props.row.schedule_tip">{{ props.row.schedule_tip }}</q-tooltip>
                        </q-badge>
                        <q-badge v-if="props.row.skipped" outline color="grey">スキップ</q-badge>
                        <q-badge v-if="props.row.needs_estimate" outline color="orange">見積りなし<q-tooltip>見積り未設定(編集で設定できます)</q-tooltip></q-badge>
                        <q-badge v-if="props.row.carried" outline color="orange">{{ props.row.carried }}</q-badge>
                        <q-badge outline :color="props.row.category_color" class="ellipsis" style="max-width: 100%">
                            <span v-if="props.row.category_expired">❗️</span>{{ props.row.category_label }}
                            <q-tooltip max-width="20rem" style="word-break: break-all">
                                {{ props.row.category_label }}<template v-if="props.row.category_expired"> — {{ props.row.category_expired_tip }}</template>
                            </q-tooltip>
                        </q-badge>
                        <q-badge v-if="props.row.group_label" :color="props.row.group_color" class="ellipsis" style="max-width: 100%">
                            {{ props.row.group_label }}
                            <q-tooltip max-width="20rem" style="word-break: break-all">{{ props.row.group_label }}</q-tooltip>
                        </q-badge>
                        <q-badge v-if="props.row.difficulty_label" :color="props.row.difficulty_color">
                            {{ props.row.difficulty_label }}
                            <q-tooltip>難易度: {{ props.row.difficulty_label }}</q-tooltip>
                        </q-badge>
                        <q-badge v-if="props.row.divider_color" class="text-black" :style="{backgroundColor: props.row.divider_color, color: props.row.divider_text_color, border: '1px solid rgba(0,0,0,.3)'}">
                            区切り
                        </q-badge>
                        <q-btn v-if="props.row.links.length" flat dense round size="sm" icon="link"
                               @click.stop="props.row.links.length === 1 && $parent.$emit('openLink', {id: props.row.id, link: props.row.links[0].id})">
                            <q-tooltip>{{ props.row.links.map(l => l.label).join(' / ') }}</q-tooltip>
                            <q-menu v-if="props.row.links.length > 1">
                                <q-list dense style="min-width: 8rem">
                                    <q-item v-for="l in props.row.links" :key="l.id" clickable dense v-close-popup class="text-body2"
                                            @click.stop="$parent.$emit('openLink', {id: props.row.id, link: l.id})">
                                        <q-item-section>{{ l.label }}</q-item-section>
                                    </q-item>
                                </q-list>
                            </q-menu>
                        </q-btn>
                    </div>
                </q-td>
                """,
            )
            # 繰り返しのアイテムは、終了日のセルのクリックで終了日を変更できる(行の選択には伝えない)
            self.table.add_slot(
                "body-cell-end",
                r"""
                <q-td :props="props">
                    <span v-if="props.row.end_editable" class="cursor-pointer" style="text-decoration: underline dotted"
                          :class="props.row.ended ? 'text-grey' : ''"
                          @click.stop="$parent.$emit('editEndDate', {id: props.row.id})">
                        {{ props.row.end }}
                        <q-tooltip>{{ props.row.ended ? '終了済み(クリックで変更)' : 'クリックで終了日を設定' }}</q-tooltip>
                    </span>
                    <span v-else>-</span>
                </q-td>
                """,
            )
            # 未定以外は、基準日のセルのクリックで基準日を変更できる(行の選択には伝えない)
            self.table.add_slot(
                "body-cell-anchor",
                r"""
                <q-td :props="props">
                    <span v-if="props.row.anchor_editable" class="cursor-pointer" style="text-decoration: underline dotted"
                          @click.stop="$parent.$emit('editAnchorDate', {id: props.row.id})">
                        {{ props.row.anchor }}
                        <q-tooltip>クリックで基準日を変更</q-tooltip>
                    </span>
                    <span v-else>{{ props.row.anchor }}</span>
                </q-td>
                """,
            )
            # 行をドラッグ&ドロップで並べ替える(メインパネルと同じ並び)
            SortableTable(self.table, self._on_reorder)
            self.render()
        ui.timer(1.0, self._tick)
        return root

    def _apply_name_filter(self) -> None:
        value = (self._name_filter.value or "").strip()
        if has_control_chars(value):
            ui.notify("絞り込みに制御文字は使えません", type="warning")
            return
        if value != self._applied_name_filter:
            self._applied_name_filter = value
            self.render.refresh()

    def _on_reorder(self, old_index: int, new_index: int) -> None:
        # 絞り込みで一部が非表示でも、移動先に居たアイテムの位置へ動かして全体の並びを更新する
        ids = self._rendered_ids
        if 0 <= old_index < len(ids) and 0 <= new_index < len(ids) and old_index != new_index:
            self._service.move_item_to(ids[old_index], ids[new_index])
        self._refresh_all()

    def _on_open_link(self, e: GenericEventArguments) -> None:
        item = next((i for i in self._service.items if i.id == e.args["id"]), None)
        link = next((link for link in item.links if link.id == e.args["link"]), None) if item else None
        if link is not None:
            open_link(self._service.link_url(link))

    def _on_edit_end_date(self, e: GenericEventArguments) -> None:
        self._open_end_date_dialog(e.args["id"])

    def _on_edit_anchor_date(self, e: GenericEventArguments) -> None:
        self._open_anchor_date_dialog(e.args["id"])

    def _on_select(self, e: TableSelectionEventArguments) -> None:
        self._state.select_items({row["id"] for row in e.selection})
        if e.selection:
            self._state.select(e.selection[0]["id"])

    def _on_row_click(self, e: GenericEventArguments) -> None:
        item_id = e.args[1]["id"]
        self._state.select(item_id)
        self._state.select_items({item_id})
        self.table.selected = [{"id": item_id}]

    def select_all(self) -> None:
        rows = [{"id": item_id} for item_id in self._rendered_ids]
        self.table.selected = rows
        self._state.select_items(set(self._rendered_ids))

    def move_selection(self, delta: int) -> None:
        if not self._rendered_ids:
            return
        current = self._state.selected_item_id
        if current in self._rendered_ids:
            index = self._rendered_ids.index(current) + delta
            index = max(0, min(len(self._rendered_ids) - 1, index))
        else:
            index = 0 if delta > 0 else len(self._rendered_ids) - 1
        new_id = self._rendered_ids[index]
        self._state.select(new_id)
        self._state.select_items({new_id})
        self.table.selected = [{"id": new_id}]

    def has_selection(self) -> bool:
        return bool(self._state.selected_item_id or self._state.selected_item_ids)

    def clear_selection(self) -> None:
        self.table.selected = []
        self._state.select(None)
        self._state.select_items(set())

    def _tick(self) -> None:
        if self._state.screen is Screen.LIST and self._service.running_record() is not None:
            self.render.refresh()

    @ui.refreshable_method
    def render(self) -> None:
        today = date.today()
        name_filter = self._applied_name_filter
        schedule_filter = set(self._schedule_filter.value or [])
        anchor_filter_value = self._anchor_filter.value
        anchor_filter = date.fromisoformat(anchor_filter_value) if anchor_filter_value else None
        groups_by_id = {g.id: g for g in self._service.groups}
        group_options = {_GROUP_ALL: "すべて", _GROUP_NONE: "グループなし"}
        ordered = ordered_groups(self._service.groups)
        name_counts = Counter(g.name for g, _ in ordered)
        for g, depth in ordered:
            label = "　" * (depth - 1) + g.name
            # 同名のグループは、親を辿ったパスを添えて見分けられるようにする
            group_options[g.id] = f"{label}({group_path_text(self._service.groups, g.id)})" if name_counts[g.name] > 1 else label
        if self._group_filter.options != group_options:
            self._group_filter.set_options(group_options)
        if self._group_filter.value not in group_options:
            self._group_filter.value = _GROUP_ALL  # 絞り込み中のグループが無くなった(削除・Undo)ら解除する
        group_filter = self._group_filter.value
        difficulty_filter = self._difficulty_filter.value
        # 上の段を選ぶと、その下のグループのアイテムも含めて絞り込む
        filter_ids = {group_filter} | group_descendant_ids(self._service.groups, group_filter) if group_filter in groups_by_id else set()

        rows = []
        for item in self._service.items:
            if name_filter and name_filter not in item.name:
                continue
            if schedule_filter and item.schedule_type.value not in schedule_filter:
                continue
            # 未定と、間隔1の毎日(常に対象)は基準日を判定に使わないため、基準日の絞り込みでは除外しない
            is_undecided = item.schedule_type is ScheduleType.UNDECIDED
            ignores_anchor = is_undecided or (item.schedule_type is ScheduleType.DAILY and item.interval == 1)
            if anchor_filter is not None and not ignores_anchor and item.anchor_date != anchor_filter:
                continue
            group = groups_by_id.get(item.group_id) if item.group_id else None
            if group_filter == _GROUP_NONE and group is not None:
                continue
            if group_filter not in (_GROUP_ALL, _GROUP_NONE) and item.group_id not in filter_ids:
                continue
            item_difficulty = item.difficulty.value if item.difficulty is not None else _DIFFICULTY_NONE
            if difficulty_filter != _DIFFICULTY_ALL and item_difficulty != difficulty_filter:
                continue
            cumulative = self._service.cumulative_seconds(item.id)
            remaining = self._service.remaining_seconds(item.id)
            category = self._service.category_for_item(item.id)
            rows.append(
                {
                    "id": item.id,
                    "name": item.name,
                    "done": is_done(item, today),
                    "skipped": is_skipped(item, today),
                    "needs_estimate": needs_estimate(item, today),
                    "carried": carried_badge_text(item) or "",
                    "schedule": schedule_label(item),
                    "schedule_tip": next_due_text(item, today, self._service.is_workday) or "",
                    "anchor": "-" if is_undecided else item.anchor_date.strftime("%m/%d"),
                    "anchor_editable": not is_undecided,
                    "end": end_date_text(item),
                    "end_editable": item.schedule_type in REPEATING_SCHEDULES,
                    "ended": has_ended(item, today),
                    "cumulative": format_duration(cumulative),
                    "remaining": format_duration(remaining) if item.estimate_hours > 0 else "-",
                    "group_label": group.name if group else "",
                    "group_color": group.color if group else "grey",
                    "divider_color": item.divider_color or "",
                    "divider_text_color": divider_text_color(item.divider_color) if item.divider_color else "",
                    "difficulty_label": DIFFICULTY_LABELS[item.difficulty] if item.difficulty is not None else "",
                    "difficulty_color": DIFFICULTY_COLORS[item.difficulty] if item.difficulty is not None else "grey",
                    "category_label": category.name if category else "未定",
                    "category_color": category.color if category else "grey",
                    "category_expired": bool(category and is_category_expired(category, today)),
                    "category_expired_tip": expired_category_tooltip(category) if category else "",
                    "links": [
                        {"id": entry.link_id, "label": entry.label}
                        for entry in build_link_entries(item, self._service.link_templates)
                    ],
                }
            )
        self._rendered_ids = [str(row["id"]) for row in rows]
        self.table.update_rows(rows, clear_selection=False)
        summary = next((s for s in self._service.group_summaries() if s.group.id == group_filter), None)
        self._group_summary_label.set_visibility(summary is not None)
        if summary is not None:
            _, over = format_group_remaining(summary)
            self._group_summary_label.set_text(f"{summary.group.name}: {format_group_summary(summary)}")
            if over:
                self._group_summary_label.classes(add="text-negative", remove="text-gray-600")
            else:
                self._group_summary_label.classes(add="text-gray-600", remove="text-negative")
