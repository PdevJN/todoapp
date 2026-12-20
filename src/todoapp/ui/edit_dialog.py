from __future__ import annotations

from collections.abc import Callable
from datetime import date

from nicegui import ui

from todoapp.domain.models import (
    DIFFICULTY_LABELS,
    DIFFICULTY_UNSET_LABEL,
    DIVIDER_DEFAULT_COLOR,
    ITEM_NAME_MAX_LENGTH,
    MAX_SCHEDULE_INTERVAL,
    Difficulty,
    Group,
    TodoItem,
    NthWeekday,
    REPEATING_SCHEDULES,
    ScheduleType,
    group_path_text,
    next_due_dates,
    is_divider,
    ordered_groups,
    today_estimate_seconds,
    validate_divider_color,
    validate_end_date,
    validate_item_name,
    validate_schedule_interval,
)
from todoapp.domain.estimate_suggestion import EstimateSuggestion
from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.divider_style import DIVIDER_CLASS, DIVIDER_CSS, divider_style
from todoapp.ui.formatting import (
    SCHEDULE_LABELS,
    WEEKDAY_NAMES,
    format_next_dates,
    format_suggestion,
    format_suggestion_tip,
    format_work_balance,
    hours_minutes_to_estimate,
)
from todoapp.ui.estimate_input import UNIT_HOURS, UNIT_LABELS, UNIT_MINUTES, EstimateInput
from todoapp.ui.link_rows_editor import LinkRowsEditor

# ui.selectのoption/selected-itemスロットでPRJコード・種別をバッジ表示するため、
# ラベル文字列にこの区切り文字で埋め込む(_props["options"]への直接介入は
# ChoiceElement.update()と競合しクライアントに反映されないことがあるため避ける)
_CATEGORY_LABEL_SEP = "\x1f"

# 基準日を使わないスケジュール(基準日の入力欄を隠す)。間隔1の毎日も使わない(_uses_anchor)
_NO_ANCHOR_SCHEDULES = {ScheduleType.UNDECIDED.value}

_INTERVAL_UNITS = {ScheduleType.DAILY: "日おき", ScheduleType.WEEKLY: "週おき", ScheduleType.MONTHLY: "か月おき"}


def _category_label(name: str, prj_code: str = "", kind: str = "", color: str = "grey") -> str:
    return f"{name}{_CATEGORY_LABEL_SEP}{prj_code}{_CATEGORY_LABEL_SEP}{kind}{_CATEGORY_LABEL_SEP}{color}"


def today_estimate_to_save(value: float, opened_value: float, opened_day: date, today: date) -> float | None:
    """編集フォームで保存する本日の見積り。保存しない(今の値を保つ)ときは`None`。

    同じ日のうちは、開いた時点から変えたときだけ保存する(触らずに保存して「0で解除」扱いにしないため)。
    0:00をまたいだ場合は、開いた時点の値が前日のものなので、表示中の値を今日の分として保存する。
    """
    if opened_day != today or value != opened_value:
        return value
    return None

class EditDialog(DialogMixin):
    def __init__(
        self,
        service: TodoService,
        refresh_all: Callable[[], None],
        get_standard_work_hours: Callable[[], float],
        open_group_create: Callable[[Callable[[Group], None]], None],
        is_read_only_view: Callable[[], bool] = lambda: False,
    ) -> None:
        self._is_read_only_view = is_read_only_view
        self._hide_daily_estimate = False  # 今日以外の日の表示から開いたときは、毎回の見積りを出さない
        self._service = service
        self._open_group_create = open_group_create
        self._get_standard_work_hours = get_standard_work_hours
        self._refresh_all = refresh_all
        self._item_id: str | None = None
        self._link_editor = LinkRowsEditor()
        self._suggestion: EstimateSuggestion | None = None
        self._opened_today_estimate = 0.0  # フォームを開いた時点の本日の見積り(変えたときだけ保存する)
        self._opened_day = date.today()  # フォームを開いた日(0:00をまたいだかを判定する)
        self._opened_daily_estimate = 0.0  # フォームを開いた時点の毎回の見積り
        self._today_estimate_was_set = False  # フォームを開いた時点で今日の分が設定済みか

    def build(self) -> None:
        ui.add_css(DIVIDER_CSS)  # 区切りの見本(メインパネルと同じ見た目)
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("アイテムの編集").classes("text-lg font-bold")
            # 長い名前が入力欄に収まらないよう、折り返して高さが伸びるテキストエリアにする(改行は入力させない)
            self._name_input = (
                ui.textarea(label="アイテム名")
                .props(f"autogrow rows=1 maxlength={ITEM_NAME_MAX_LENGTH}")
                .classes("w-full")
                .mark("edit-name")
            )
            self._name_input.on("keydown.enter.prevent", lambda: None)
            self._name_input.on_value_change(self._update_divider_preview)
            self._schedule_select = ui.select(
                SCHEDULE_LABELS,
                label="スケジュール",
                value=ScheduleType.ONE_TIME.value,
            ).classes("w-full").mark("edit-schedule")
            self._schedule_select.on_value_change(self._update_anchor_visibility)
            self._interval_input = (
                ui.number(label="間隔", min=1, max=MAX_SCHEDULE_INTERVAL, step=1, precision=0, value=1)
                .classes("w-full")
                .mark("edit-interval")
            )
            self._interval_input.on_value_change(self._update_anchor_visibility)
            self._month_mode_select = (
                ui.select({"day": "日付(基準日と同じ日)", "nth": "第N曜日"}, label="指定方法", value="day")
                .classes("w-full")
                .mark("edit-month-mode")
            )
            self._month_mode_select.on_value_change(self._update_anchor_visibility)
            with ui.row().classes("w-full no-wrap gap-2") as self._nth_row:
                self._nth_select = (
                    ui.select({1: "第1", 2: "第2", 3: "第3", 4: "第4", -1: "最終"}, label="第N", value=1)
                    .classes("flex-grow")
                    .mark("edit-nth")
                )
                self._nth_weekday_select = (
                    ui.select({i: f"{name}曜" for i, name in enumerate(WEEKDAY_NAMES)}, label="曜日", value=0)
                    .classes("flex-grow")
                    .mark("edit-nth-weekday")
                )
            self._anchor_input = ui.input(label="基準日").props("type=date").classes("w-full").mark("edit-anchor")
            # 繰り返しの最終日(空欄は期限なし)。当日・未定では隠し、保存すると消える
            self._end_date_input = (
                ui.input(label="終了日(空欄は期限なし)").props("type=date clearable").classes("w-full").mark("edit-end-date")
            )
            # 稼働日でない日(土日祝・格子でオフにした日)は出さない。繰り返しのときだけ出し、当日・未定では隠す
            self._workdays_only_switch = ui.switch("稼働日だけ表示").mark("edit-workdays-only")
            self._workdays_only_switch.on_value_change(self._update_next_dates)
            # 区切り(昼食・移動など作業ではない動き)。オンにすると背景色を選べ、見積り・難易度は持たない
            self._divider_switch = ui.switch("区切り(背景色で目立たせる)").mark("edit-divider")
            self._divider_switch.on_value_change(self._update_divider_visibility)
            self._divider_color_input = (
                ui.color_input(label="区切りの色", value=DIVIDER_DEFAULT_COLOR, preview=True)
                .classes("w-full")
                .mark("edit-divider-color")
            )
            self._divider_color_input.on_value_change(self._update_divider_preview)
            # 色コードでは想像しにくいため、メインパネルと同じ見た目の区切り行を見本に出す(入力中の名前・色)
            self._divider_preview_color = DIVIDER_DEFAULT_COLOR
            with ui.row().classes(f"{DIVIDER_CLASS} w-full items-center rounded px-2 py-0.5 text-sm").mark(
                "edit-divider-preview"
            ) as self._divider_preview:
                self._divider_preview_name = ui.label("").classes("ellipsis").mark("edit-divider-preview-name")
            self._next_dates_label = ui.label("").classes("text-sm text-gray-600").mark("edit-next-dates")
            for changing in (self._nth_select, self._nth_weekday_select, self._anchor_input, self._end_date_input):
                changing.on_value_change(self._update_next_dates)
            # 3種類の見積りは1つの枠にまとめる(区切りのときは枠ごと隠す)
            self._estimate_group = ui.column().classes("w-full gap-1 border rounded p-2").mark("edit-estimate-group")
            with self._estimate_group:
                with ui.row().classes("w-full items-center justify-between no-wrap"):
                    ui.label("見積り").classes("text-gray-600 font-bold")
                    # 3つの入力欄の単位をまとめて切り替える(optionキーでも切り替わる)
                    self._unit_toggle = (
                        ui.toggle(UNIT_LABELS, value=UNIT_MINUTES, on_change=self._on_unit_change)
                        .props("dense no-caps")
                        .mark("edit-estimate-unit")
                    )
                    self._unit_toggle.tooltip("単位を切り替え(optionキーでも切り替え)")
                with ui.row().classes("w-full items-center no-wrap gap-2"):
                    ui.label("タスク全体の見積もり").classes("text-gray-600 w-40")
                    self._estimate_input = EstimateInput(mark="edit-estimate-value")
                with ui.row().classes("w-full items-center no-wrap gap-2"):
                    ui.label("本日の見積り").classes("text-gray-600 w-40")
                    self._today_estimate_input = EstimateInput(mark="edit-today-value")
                self._suggestion_row = ui.row().classes("w-full items-center no-wrap gap-2")
                with self._suggestion_row:
                    self._suggestion_label = ui.label("").classes("text-sm text-gray-600").mark("edit-suggestion")
                    with self._suggestion_label:
                        self._suggestion_tooltip = ui.tooltip("").style("white-space: pre-line")
                    ui.button("反映", on_click=self._apply_suggestion).props("flat dense").mark("edit-suggestion-apply")
                self._work_balance_label = ui.label("").classes("text-sm").mark("edit-work-balance")
                # 繰り返しで区切りでないときだけ出す。値があるときは開いて始める
                self._daily_estimate_row = (
                    ui.expansion("毎回の見積り")
                    .props("dense")
                    .classes("w-full")
                    .mark("edit-daily-row")
                )
                with self._daily_estimate_row:
                    self._daily_estimate_input = EstimateInput(mark="edit-daily-value")
                    # 今日の分が設定済みのまま毎回の見積りを変えたときだけ、反映が翌日からだと知らせる
                    self._daily_note = (
                        ui.label("今日の本日の見積りは設定済みのため、この変更は翌日から反映されます")
                        .classes("text-xs text-gray-600")
                        .mark("edit-daily-note")
                    )
                    self._daily_note.set_visibility(False)
                    self._daily_estimate_input.element.on_value_change(self._update_daily_note)
            self._today_estimate_input.element.on_value_change(self._update_work_balance)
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
        self._hide_daily_estimate = self._is_read_only_view()
        # 推奨値はフォームを開いた時点の実績で決める(開いている間は再計算しない)
        self._suggestion = self._service.today_estimate_suggestion(item_id, date.today())
        if self._suggestion is not None:
            self._suggestion_label.set_text(format_suggestion(self._suggestion))
            self._suggestion_tooltip.set_text(format_suggestion_tip(self._suggestion))
        self._name_input.value = item.name
        self._schedule_select.value = item.schedule_type.value
        self._anchor_input.value = item.anchor_date.isoformat()
        self._end_date_input.value = item.end_date.isoformat() if item.end_date else ""
        self._unit_toggle.value = UNIT_MINUTES  # 開くたびに分入力から始める
        self._estimate_input.hours = item.estimate_hours
        # 限定見積りは設定した日だけ有効なので、他の日は未設定として表示する
        today_estimate = today_estimate_seconds(item, date.today())
        self._today_estimate_input.hours = (today_estimate or 0) / 3600
        # 本日の見積りは、開いた時点の値から変えたときだけ保存する(触らずに保存して「0で解除」扱いにしないため)
        self._opened_today_estimate = self._today_estimate_input.hours
        self._opened_day = date.today()
        self._today_estimate_was_set = item.today_estimate_date == date.today()
        self._opened_daily_estimate = item.daily_estimate_hours
        self._daily_estimate_input.hours = item.daily_estimate_hours
        self._update_daily_note()
        self._daily_estimate_row.value = item.daily_estimate_hours > 0
        category_options: dict[str | None, str] = {None: _category_label("未定")}
        category_options.update(
            {c.id: _category_label(c.name, c.prj_code, c.kind, c.color) for c in self._service.selectable_categories(keep_id=item.category_id)}
        )
        self._category_select.set_options(category_options, value=item.category_id)
        self._set_group_options(item.group_id)
        self._difficulty_select.value = item.difficulty.value if item.difficulty is not None else None
        self._interval_input.value = item.interval
        self._workdays_only_switch.value = item.workdays_only
        self._month_mode_select.value = "nth" if item.nth_weekday is not None else "day"
        if item.nth_weekday is not None:
            self._nth_select.value = item.nth_weekday.nth
            self._nth_weekday_select.value = item.nth_weekday.weekday
        self._divider_switch.value = is_divider(item)
        self._divider_color_input.value = item.divider_color or DIVIDER_DEFAULT_COLOR
        self._link_editor.load(item.links, self._service.link_templates)
        self._update_anchor_visibility()
        self._update_divider_visibility()
        self._update_divider_preview()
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
        editing = self._today_estimate_input.hours
        others = self._service.today_estimate_total_seconds(date.today(), exclude_item_id=self._item_id)
        standard_hours = self._get_standard_work_hours()
        text, over = format_work_balance(standard_hours, others + editing * 3600)
        self._work_balance_label.set_text(f"{text}(標準労働時間 {standard_hours:g}時間 − 本日の見積り合計)")
        if over:
            self._work_balance_label.classes(add="text-negative", remove="text-gray-600")
        else:
            self._work_balance_label.classes(add="text-gray-600", remove="text-negative")

    def _update_daily_note(self) -> None:
        changed = self._daily_estimate_input.hours != hours_minutes_to_estimate(0, round(self._opened_daily_estimate * 60))
        self._daily_note.set_visibility(self._today_estimate_was_set and changed)

    def _on_unit_change(self) -> None:
        """単位(分・時間)を、3つの見積り欄でまとめて切り替える。"""
        unit = str(self._unit_toggle.value)
        for estimate_input in (self._estimate_input, self._today_estimate_input, self._daily_estimate_input):
            estimate_input.set_unit(unit)

    def toggle_estimate_unit(self) -> None:
        """単位を分⇔時間で切り替える(optionキー)。"""
        self._unit_toggle.value = UNIT_HOURS if self._unit_toggle.value == UNIT_MINUTES else UNIT_MINUTES

    def _update_divider_visibility(self) -> None:
        divider = bool(self._divider_switch.value)
        self._divider_color_input.set_visibility(divider)
        self._divider_preview.set_visibility(divider)
        for element in (self._estimate_group, self._difficulty_select):
            element.set_visibility(not divider)
        self._update_suggestion_visibility()
        self._update_daily_estimate_visibility()

    def _update_daily_estimate_visibility(self) -> None:
        """毎回の見積りは、繰り返しで区切りでなく、今日以外の日の表示から開いたのでないときだけ出す(値は保つ)。"""
        repeating = ScheduleType(self._schedule_select.value) in REPEATING_SCHEDULES
        self._daily_estimate_row.set_visibility(
            repeating and not self._divider_switch.value and not self._hide_daily_estimate
        )

    def _update_divider_preview(self) -> None:
        """見本の行を入力中の名前・色にする。色コードとして正しくない(打ちかけ)間は、直前の正しい色のまま。"""
        color = str(self._divider_color_input.value or "").strip().lower()
        if validate_divider_color(color) is None:
            self._divider_preview_color = color
        self._divider_preview.style(divider_style(self._divider_preview_color))
        self._divider_preview_name.set_text(str(self._name_input.value or "").strip() or "区切り")

    def _update_suggestion_visibility(self) -> None:
        """提案は、提案がある・区切りでない・スケジュールが未定でない、のすべてを満たすときだけ出す。"""
        visible = (
            self._suggestion is not None
            and not self._divider_switch.value
            and self._schedule_select.value != ScheduleType.UNDECIDED.value
        )
        self._suggestion_row.set_visibility(visible)

    def _apply_suggestion(self) -> None:
        """推奨値を本日の見積りの時間・分へ入れる(保存はしない。残り時間のラベルは入力欄の変更で再計算される)。"""
        if self._suggestion is None:
            return
        self._today_estimate_input.hours = self._suggestion.seconds / 3600

    def _interval_value(self) -> int:
        return int(self._interval_input.value or 1)

    def _uses_anchor(self, schedule_type: ScheduleType, interval: int) -> bool:
        """基準日を使うか。未定と、間隔1の毎日(常に対象)は使わない。"""
        if schedule_type.value in _NO_ANCHOR_SCHEDULES:
            return False
        return not (schedule_type is ScheduleType.DAILY and interval < 2)

    def _update_anchor_visibility(self) -> None:
        schedule = ScheduleType(self._schedule_select.value)
        repeating = schedule in REPEATING_SCHEDULES
        nth_mode = schedule is ScheduleType.MONTHLY and self._month_mode_select.value == "nth"
        self._anchor_input.set_visibility(self._uses_anchor(schedule, self._interval_value()))
        self._anchor_input.props(f'label="{"基準日(この日以降の対象月から)" if nth_mode else "基準日"}"')
        self._end_date_input.set_visibility(repeating)
        self._workdays_only_switch.set_visibility(repeating)
        self._interval_input.set_visibility(repeating)
        self._interval_input.props(f'label="間隔({_INTERVAL_UNITS.get(schedule, "")})"')
        self._month_mode_select.set_visibility(schedule is ScheduleType.MONTHLY)
        self._nth_row.set_visibility(nth_mode)
        self._update_next_dates()
        self._update_suggestion_visibility()
        self._update_daily_estimate_visibility()

    def _update_next_dates(self) -> None:
        """入力中の繰り返し設定で、次の対象日(直近3件)を表示する。毎日・間隔1(稼働日だけ表示でない)や当日・未定では出さない。"""
        schedule = ScheduleType(self._schedule_select.value)
        interval = self._interval_value()
        workdays_only = bool(self._workdays_only_switch.value)
        if schedule not in REPEATING_SCHEDULES or (
            schedule is ScheduleType.DAILY and interval < 2 and not workdays_only
        ):
            self._next_dates_label.set_visibility(False)
            return
        try:
            # 間隔1の毎日は基準日を使わないため、基準日の欄が空・不正でも今日で代える
            anchor = (
                date.fromisoformat(self._anchor_input.value)
                if self._uses_anchor(schedule, interval)
                else date.today()
            )
            end_date = date.fromisoformat(self._end_date_input.value) if self._end_date_input.value else None
        except ValueError:
            self._next_dates_label.set_visibility(False)
            return
        nth_weekday = (
            NthWeekday(int(self._nth_select.value), int(self._nth_weekday_select.value))
            if schedule is ScheduleType.MONTHLY and self._month_mode_select.value == "nth"
            else None
        )
        preview = TodoItem(
            name="",
            schedule_type=schedule,
            anchor_date=anchor,
            interval=interval,
            nth_weekday=nth_weekday,
            end_date=end_date,
            workdays_only=workdays_only,
        )
        self._next_dates_label.set_text(
            format_next_dates(next_due_dates(preview, date.today(), 3, self._service.is_workday))
        )
        self._next_dates_label.set_visibility(True)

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
        interval = self._interval_value() if schedule_type in REPEATING_SCHEDULES else 1
        nth_weekday = (
            NthWeekday(int(self._nth_select.value), int(self._nth_weekday_select.value))
            if schedule_type is ScheduleType.MONTHLY and self._month_mode_select.value == "nth"
            else None
        )
        error = validate_schedule_interval(schedule_type, interval, nth_weekday)
        if error is not None:
            ui.notify(error, type="warning")
            return
        # 基準日を使わない(未定・間隔1の毎日)ときは、今の基準日を保つ(保存した日に置き換えると、編集一覧の絞り込みが変わるため)
        current = next((i for i in self._service.items if i.id == self._item_id), None)
        anchor_date = (
            date.fromisoformat(self._anchor_input.value)
            if self._uses_anchor(schedule_type, interval)
            else (current.anchor_date if current is not None else date.today())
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
        today_estimate = self._today_estimate_input.hours
        daily_estimate = (
            self._daily_estimate_input.hours
            if schedule_type in REPEATING_SCHEDULES and not divider
            else 0.0
        )
        # 1回の保存は、Undoでも1件として戻せるようにまとめる
        with self._service.undo_group("アイテムを編集"):
            self._service.edit_item(
                self._item_id,
                name=name,
                schedule_type=schedule_type,
                anchor_date=anchor_date,
                estimate_hours=self._estimate_input.hours,
                today_estimate_hours=today_estimate_to_save(
                    today_estimate, self._opened_today_estimate, self._opened_day, date.today()
                ),
            )
            self._service.set_item_recurrence(self._item_id, interval, nth_weekday)
            self._service.set_item_workdays_only(self._item_id, bool(self._workdays_only_switch.value))
            self._service.set_item_end_date(self._item_id, end_date)
            self._service.set_item_category(self._item_id, self._category_select.value)
            self._service.set_items_group([self._item_id], group_id)
            self._service.set_items_difficulty([self._item_id], difficulty)
            self._service.set_item_divider(self._item_id, divider_color)
            self._service.set_item_links(self._item_id, links)
            self._service.set_item_daily_estimate(self._item_id, daily_estimate)
            # 今日の分が未設定なら、今日にも入れる(編集中のアイテムだけ。他のアイテムの自動の分をこの保存のUndoに含めない)
            self._service.apply_daily_estimates(date.today(), item_ids={self._item_id})
        self.dialog.close()
        self._refresh_all()

    def _delete(self) -> None:
        if self._item_id is None:
            return
        self._service.delete_item(self._item_id)
        self.dialog.close()
        self._refresh_all()
