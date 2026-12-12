from __future__ import annotations

from collections.abc import Callable
from datetime import date

from nicegui import ui

from todoapp.domain.models import (
    DIFFICULTY_LABELS,
    DIFFICULTY_UNSET_LABEL,
    DIVIDER_DEFAULT_COLOR,
    ITEM_NAME_MAX_LENGTH,
    Difficulty,
    Group,
    REPEATING_SCHEDULES,
    ScheduleType,
    group_path_text,
    is_divider,
    ordered_groups,
    today_estimate_seconds,
    validate_divider_color,
    validate_end_date,
    validate_item_name,
)
from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.formatting import (
    SCHEDULE_LABELS,
    estimate_to_hours_minutes,
    format_work_balance,
    hours_minutes_to_estimate,
)
from todoapp.ui.link_rows_editor import LinkRowsEditor

# ui.selectのoption/selected-itemスロットでPRJコード・種別をバッジ表示するため、
# ラベル文字列にこの区切り文字で埋め込む(_props["options"]への直接介入は
# ChoiceElement.update()と競合しクライアントに反映されないことがあるため避ける)
_CATEGORY_LABEL_SEP = "\x1f"

# 基準日を使わないスケジュール(基準日の入力欄を隠す)
_NO_ANCHOR_SCHEDULES = {ScheduleType.DAILY.value, ScheduleType.UNDECIDED.value}


def _category_label(name: str, prj_code: str = "", kind: str = "", color: str = "grey") -> str:
    return f"{name}{_CATEGORY_LABEL_SEP}{prj_code}{_CATEGORY_LABEL_SEP}{kind}{_CATEGORY_LABEL_SEP}{color}"


class EditDialog(DialogMixin):
    def __init__(
        self,
        service: TodoService,
        refresh_all: Callable[[], None],
        get_standard_work_hours: Callable[[], float],
        open_group_create: Callable[[Callable[[Group], None]], None],
    ) -> None:
        self._service = service
        self._open_group_create = open_group_create
        self._get_standard_work_hours = get_standard_work_hours
        self._refresh_all = refresh_all
        self._item_id: str | None = None
        self._link_editor = LinkRowsEditor()

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("アイテムの編集").classes("text-lg font-bold")
            # 長い名前が入力欄に収まらないよう、折り返して高さが伸びるテキストエリアにする(改行は入力させない)
            self._name_input = (
                ui.textarea(label="アイテム名")
                .props(f"autogrow rows=1 maxlength={ITEM_NAME_MAX_LENGTH}")
                .classes("w-full")
            )
            self._name_input.on("keydown.enter.prevent", lambda: None)
            self._schedule_select = ui.select(
                SCHEDULE_LABELS,
                label="スケジュール",
                value=ScheduleType.ONE_TIME.value,
            ).classes("w-full").mark("edit-schedule")
            self._schedule_select.on_value_change(self._update_anchor_visibility)
            self._anchor_input = ui.input(label="基準日").props("type=date").classes("w-full")
            # 繰り返しの最終日(空欄は期限なし)。当日・未定では隠し、保存すると消える
            self._end_date_input = (
                ui.input(label="終了日(空欄は期限なし)").props("type=date clearable").classes("w-full").mark("edit-end-date")
            )
            # 区切り(昼食・移動など作業ではない動き)。オンにすると背景色を選べ、見積り・難易度は持たない
            self._divider_switch = ui.switch("区切り(背景色で目立たせる)").mark("edit-divider")
            self._divider_switch.on_value_change(self._update_divider_visibility)
            self._divider_color_input = (
                ui.color_input(label="区切りの色", value=DIVIDER_DEFAULT_COLOR).classes("w-full").mark("edit-divider-color")
            )
            self._estimate_row = ui.row().classes("w-full items-center no-wrap gap-2")
            with self._estimate_row:
                ui.label("見積り").classes("text-gray-600")
                self._estimate_hours_input = ui.number(label="時間", min=0, step=1).classes("flex-grow")
                self._estimate_minutes_input = ui.number(
                    label="分", min=0, max=59, step=1, precision=0
                ).classes("flex-grow")
            self._today_estimate_row = ui.row().classes("w-full items-center no-wrap gap-2")
            with self._today_estimate_row:
                ui.label("本日の見積り").classes("text-gray-600")
                self._today_estimate_hours_input = ui.number(label="時間", min=0, step=1).classes("flex-grow")
                self._today_estimate_minutes_input = ui.number(
                    label="分", min=0, max=59, step=1, precision=0
                ).classes("flex-grow")
            self._work_balance_label = ui.label("").classes("text-sm")
            for today_input in (self._today_estimate_hours_input, self._today_estimate_minutes_input):
                today_input.on_value_change(self._update_work_balance)
            self._category_select = ui.select(
                {None: _category_label("未定")}, label="カテゴリ", value=None
            ).classes("w-full")
            self._category_select.add_slot(
                "option",
                r"""
                <q-item v-bind="props.itemProps" :class="'bg-' + props.opt.label.split('\u001f')[3] + ' text-white'">
                    <q-item-section>
                        <div class="row items-center q-gutter-x-sm">
                            <span>{{ props.opt.label.split('\u001f')[0] }}</span>
                            <q-badge v-if="props.opt.label.split('\u001f')[1]" outline color="white">
                                {{ props.opt.label.split('\u001f')[1] }}
                            </q-badge>
                            <q-badge v-if="props.opt.label.split('\u001f')[2]" outline color="white">
                                {{ props.opt.label.split('\u001f')[2] }}
                            </q-badge>
                        </div>
                    </q-item-section>
                </q-item>
                """,
            )
            self._category_select.add_slot(
                "selected-item",
                r"""<q-badge :color="props.opt.label.split('\u001f')[3]">{{ props.opt.label.split('\u001f')[0] }}</q-badge>""",
            )
            with ui.row().classes("w-full items-center no-wrap gap-2"):
                self._group_select = (
                    ui.select({None: "グループなし"}, label="グループ(入力で絞り込み)", value=None, with_input=True)
                    .classes("flex-grow")
                    .mark("edit-group")
                )
                ui.button("新規グループ", icon="add", on_click=lambda: self._open_group_create(self._on_group_created)).props(
                    "flat dense"
                )
            self._difficulty_select = (
                ui.select(
                    {None: DIFFICULTY_UNSET_LABEL, **{d.value: label for d, label in DIFFICULTY_LABELS.items()}},
                    label="難易度",
                    value=None,
                )
                .classes("w-full")
                .mark("edit-difficulty")
            )
            self._link_editor.build()
            with ui.row().classes("w-full justify-between mt-2"):
                ui.button("削除", on_click=self._delete).props("flat color=negative")
                with ui.row().classes("gap-2"):
                    ui.button("キャンセル", on_click=self.dialog.close).props("flat")
                    ui.button("保存", on_click=self._save)

    def open_for(self, item_id: str) -> None:
        item = next((i for i in self._service.items if i.id == item_id), None)
        if item is None:
            return
        self._item_id = item_id
        self._name_input.value = item.name
        self._schedule_select.value = item.schedule_type.value
        self._anchor_input.value = item.anchor_date.isoformat()
        self._end_date_input.value = item.end_date.isoformat() if item.end_date else ""
        hours, minutes = estimate_to_hours_minutes(item.estimate_hours)
        self._estimate_hours_input.value = hours
        self._estimate_minutes_input.value = minutes
        # 限定見積りは設定した日だけ有効なので、他の日は未設定として表示する
        today_estimate = today_estimate_seconds(item, date.today())
        today_hours, today_minutes = estimate_to_hours_minutes((today_estimate or 0) / 3600)
        self._today_estimate_hours_input.value = today_hours
        self._today_estimate_minutes_input.value = today_minutes
        category_options: dict[str | None, str] = {None: _category_label("未定")}
        category_options.update(
            {c.id: _category_label(c.name, c.prj_code, c.kind, c.color) for c in self._service.selectable_categories(keep_id=item.category_id)}
        )
        self._category_select.set_options(category_options, value=item.category_id)
        self._set_group_options(item.group_id)
        self._difficulty_select.value = item.difficulty.value if item.difficulty is not None else None
        self._divider_switch.value = is_divider(item)
        self._divider_color_input.value = item.divider_color or DIVIDER_DEFAULT_COLOR
        self._link_editor.load(item.links, self._service.link_templates)
        self._update_anchor_visibility()
        self._update_divider_visibility()
        self._update_work_balance()
        self.dialog.open()

    def _set_group_options(self, selected: str | None) -> None:
        groups = self._service.groups
        options: dict[str | None, str] = {None: "グループなし"}
        # ラベルはパス全体(親の名前でも絞り込める)。最近使ったグループを先頭へ移す(重複させない)
        for group in self._service.recent_groups():
            options[group.id] = group_path_text(groups, group.id)
        for group, _ in ordered_groups(groups):
            if group.id not in options:
                options[group.id] = group_path_text(groups, group.id)
        self._group_select.set_options(options, value=selected if selected in options else None)

    def _on_group_created(self, group: Group) -> None:
        self._set_group_options(group.id)  # 作ったグループを、このフォームで選択済みにする

    def _update_work_balance(self) -> None:
        """標準労働時間から、本日の見積り合計(編集中の入力値を含む)を引いた残りを表示する。"""
        if self._item_id is None:
            return
        editing = hours_minutes_to_estimate(
            float(self._today_estimate_hours_input.value or 0),
            float(self._today_estimate_minutes_input.value or 0),
        )
        others = self._service.today_estimate_total_seconds(date.today(), exclude_item_id=self._item_id)
        standard_hours = self._get_standard_work_hours()
        text, over = format_work_balance(standard_hours, others + editing * 3600)
        self._work_balance_label.set_text(f"{text}(標準労働時間 {standard_hours:g}時間 − 本日の見積り合計)")
        if over:
            self._work_balance_label.classes(add="text-negative", remove="text-gray-600")
        else:
            self._work_balance_label.classes(add="text-gray-600", remove="text-negative")

    def _update_divider_visibility(self) -> None:
        divider = bool(self._divider_switch.value)
        self._divider_color_input.set_visibility(divider)
        for element in (self._estimate_row, self._today_estimate_row, self._work_balance_label, self._difficulty_select):
            element.set_visibility(not divider)

    def _update_anchor_visibility(self) -> None:
        self._anchor_input.set_visibility(self._schedule_select.value not in _NO_ANCHOR_SCHEDULES)
        self._end_date_input.set_visibility(ScheduleType(self._schedule_select.value) in REPEATING_SCHEDULES)

    def _save(self) -> None:
        if self._item_id is None:
            return
        name = self._name_input.value.strip()
        if not name:
            ui.notify("アイテム名を入力してください", type="warning")
            return
        error = validate_item_name(name)
        if error is not None:
            ui.notify(error, type="warning")
            return
        links = self._link_editor.collect()
        if links is None:
            return
        schedule_type = ScheduleType(self._schedule_select.value)
        anchor_date = (
            date.fromisoformat(self._anchor_input.value)
            if schedule_type.value not in _NO_ANCHOR_SCHEDULES
            else date.today()
        )
        end_date = (
            date.fromisoformat(self._end_date_input.value)
            if schedule_type in REPEATING_SCHEDULES and self._end_date_input.value
            else None
        )
        error = validate_end_date(schedule_type, anchor_date, end_date)
        if error is not None:
            ui.notify(error, type="warning")
            return
        divider = bool(self._divider_switch.value)
        divider_color = str(self._divider_color_input.value or "").strip().lower() if divider else None
        if divider_color is not None:
            error = validate_divider_color(divider_color)
            if error is not None:
                ui.notify(error, type="warning")
                return
        group_id = self._group_select.value
        if group_id is not None and not self._service.group_exists(group_id):
            ui.notify("選んだグループが見つかりません(別の画面で削除された可能性があります)", type="warning")
            return
        difficulty_value = self._difficulty_select.value
        difficulty = Difficulty(difficulty_value) if difficulty_value and not divider else None
        # 1回の保存は、Undoでも1件として戻せるようにまとめる
        with self._service.undo_group("アイテムを編集"):
            self._service.edit_item(
                self._item_id,
                name=name,
                schedule_type=schedule_type,
                anchor_date=anchor_date,
                estimate_hours=hours_minutes_to_estimate(
                    float(self._estimate_hours_input.value or 0), float(self._estimate_minutes_input.value or 0)
                ),
                today_estimate_hours=hours_minutes_to_estimate(
                    float(self._today_estimate_hours_input.value or 0),
                    float(self._today_estimate_minutes_input.value or 0),
                ),
            )
            self._service.set_item_end_date(self._item_id, end_date)
            self._service.set_item_category(self._item_id, self._category_select.value)
            self._service.set_items_group([self._item_id], group_id)
            self._service.set_items_difficulty([self._item_id], difficulty)
            self._service.set_item_divider(self._item_id, divider_color)
            self._service.set_item_links(self._item_id, links)
        self.dialog.close()
        self._refresh_all()

    def _delete(self) -> None:
        if self._item_id is None:
            return
        self._service.delete_item(self._item_id)
        self.dialog.close()
        self._refresh_all()
