from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from nicegui import ui

from todoapp.domain.models import (
    DIFFICULTY_CHART_COLORS,
    DIFFICULTY_COLORS,
    DIFFICULTY_LABELS,
    DIFFICULTY_UNSET_LABEL,
    INTERRUPT_UNCLASSIFIED_LABEL,
    Category,
)
from todoapp.domain.service import DifficultySummary, GroupSummary, InterruptTotals, ItemGapRow, TodoService
from todoapp.repository.config_repository import WeekStart
from todoapp.ui.date_nav import DateNav
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.formatting import (
    DONE_TEXT_CLASSES,
    format_duration,
    format_gap,
    format_group_remaining_value,
    format_hhmm,
    format_signed_hhmm,
    format_weekday,
    group_remaining_notes,
    group_remaining_tip,
    gap_background,
)
from todoapp.ui.shift_seconds import time_pair
from todoapp.ui.work_summary_panel import WorkSummaryPanel

UNCATEGORIZED_COLOR = "#9e9e9e"
_TAB_CATEGORY = "カテゴリ別"
_TAB_ITEM = "アイテム別"
_TAB_GROUP = "グループ別"
_TAB_DIFFICULTY = "難易度別"
_TAB_INTERRUPT = "割り込み別"
_TAB_WORK = "稼働集計"
_TABS = (_TAB_CATEGORY, _TAB_ITEM, _TAB_GROUP, _TAB_DIFFICULTY, _TAB_INTERRUPT, _TAB_WORK)
# valueは秒。カテゴリ別は一覧と同じHH:MM:SSで表示する
_CATEGORY_TOOLTIP_FORMATTER = (
    "p => { const s = Math.round(p.value); const f = n => String(n).padStart(2, '0');"
    " return `${p.name}  ${f(Math.floor(s / 3600))}:${f(Math.floor(s % 3600 / 60))}:${f(s % 60)}"
    " (${p.percent}%)`; }"
)
# アイテム別は、Python側で整形済みの文字列(系列データのtooltip)に、|GAP|全体に対する割合を添える
_GAP_TOOLTIP_FORMATTER = "p => `${p.data.tooltip} (${p.percent}%)`"
_ITEM_ROW_CLASSES = "w-full items-center border-b py-1 px-1 no-wrap gap-1"
# 数値の列は全タブで同じ幅にする(`Shift`で秒まで出しても`+100:00:00`が収まる幅)
_ITEM_NUMBER_CLASSES = "w-24 text-right font-mono px-1"
_ALL_TIME_SCOPE = "全期間・現存する全アイテム(完了・終了済みを含む)"
_DATED_TABS = (_TAB_CATEGORY, _TAB_ITEM, _TAB_INTERRUPT)

# 全期間のタブの絞り込み(開くたびに既定から。保存しない)。「終わった」は`is_finished()`
_GROUP_FILTER_ACTIVE = "active"
_GROUP_FILTER_ALL = "all"
_GROUP_FILTER_LABELS = {_GROUP_FILTER_ACTIVE: "進行中のみ", _GROUP_FILTER_ALL: "すべて"}
_GROUP_SCOPES = {
    _GROUP_FILTER_ACTIVE: "全期間・終わっていないアイテムがあるグループ(合計は完了・終了済みを含む)",
    _GROUP_FILTER_ALL: _ALL_TIME_SCOPE,
}
_DIFFICULTY_FILTER_ALL = "all"
_DIFFICULTY_FILTER_FINISHED = "finished"
_DIFFICULTY_FILTER_LABELS = {_DIFFICULTY_FILTER_ALL: "すべて", _DIFFICULTY_FILTER_FINISHED: "終わったものだけ"}
_DIFFICULTY_SCOPES = {
    _DIFFICULTY_FILTER_ALL: _ALL_TIME_SCOPE,
    _DIFFICULTY_FILTER_FINISHED: "全期間・終わったアイテム(完了した当日・未定と、終了日を過ぎた繰り返し)",
}


def _day_text(day: date) -> str:
    """集計の範囲の表示用の日付(`12/15(火)`)。"""
    return f"{day:%m/%d}{format_weekday(day)}"


def pie_chart_data(totals: list[tuple[Category | None, float]]) -> list[dict[str, Any]]:
    """カテゴリ別の合計時間(秒)を円グラフの系列データにする。0秒は除外し、未定はグレーで表す。"""
    return [
        {
            "name": category.name if category is not None else "未定",
            "value": seconds,
            "itemStyle": {"color": category.color if category is not None else UNCATEGORIZED_COLOR},
        }
        for category, seconds in totals
        if seconds > 0
    ]


def gap_pie_data(rows: list[ItemGapRow]) -> list[dict[str, Any]]:
    """アイテムごとのGAPを円グラフの系列データにする。扇の大きさは|GAP|、色は表のGAPセルと同じ赤/青の濃淡。

    GAPが無い(見積り未設定・削除済み)アイテムと、秒に丸めてGAPが0のアイテムは含めない。
    """
    data: list[dict[str, Any]] = []
    for row in rows:
        if row.gap_seconds is None or row.estimate_seconds is None or row.cumulative_seconds is None:
            continue
        color = gap_background(row.gap_seconds, row.estimate_seconds)
        if color is None:
            continue
        data.append(
            {
                "name": row.name,
                "value": abs(row.gap_seconds),
                "itemStyle": {"color": color},
                "tooltip": (
                    f"{row.name}  GAP {format_signed_hhmm(row.gap_seconds)}"
                    f" (見積り {format_hhmm(row.estimate_seconds)} / 累積 {format_hhmm(row.cumulative_seconds)})"
                ),
            }
        )
    return data


def group_pie_data(summaries: list[GroupSummary]) -> list[dict[str, Any]]:
    """最上位のグループごとの累積合計(秒。子孫を含む)を円グラフの系列データにする。0秒のグループは除外し、色はグループの色。"""
    return [
        {"name": s.group.name, "value": s.cumulative_seconds, "itemStyle": {"color": s.group.color}}
        for s in summaries
        if s.depth == 1 and s.cumulative_seconds > 0
    ]


_PLANNED_COLOR = "#1976d2"
_KIND_COLORS = ["#ef6c00", "#8e24aa", "#00897b", "#c0ca33", "#6d4c41", "#5c6bc0"]


def interrupt_pie_data(totals: InterruptTotals) -> list[dict[str, Any]]:
    """割り込みの種類ごとの時間(秒)と、予定タスクの時間を円グラフの系列データにする。0秒の扇は除外し、未分類はグレー。"""
    data: list[dict[str, Any]] = []
    for index, (kind, _count, seconds) in enumerate(totals.rows):
        if seconds <= 0:
            continue
        color = UNCATEGORIZED_COLOR if kind == "" else _KIND_COLORS[index % len(_KIND_COLORS)]
        data.append({"name": kind or INTERRUPT_UNCLASSIFIED_LABEL, "value": seconds, "itemStyle": {"color": color}})
    if totals.planned_seconds > 0:
        data.append({"name": "予定タスク", "value": totals.planned_seconds, "itemStyle": {"color": _PLANNED_COLOR}})
    return data


def difficulty_pie_data(summaries: list[DifficultySummary]) -> list[dict[str, Any]]:
    """難易度ごとの累積合計(秒。全アイテム)を円グラフの系列データにする。0秒の難易度は除外し、色は難易度の色(未設定はグレー)。"""
    data: list[dict[str, Any]] = []
    for s in summaries:
        if s.cumulative_seconds <= 0:
            continue
        name = DIFFICULTY_LABELS[s.difficulty] if s.difficulty is not None else DIFFICULTY_UNSET_LABEL
        color = DIFFICULTY_CHART_COLORS[s.difficulty] if s.difficulty is not None else UNCATEGORIZED_COLOR
        data.append(
            {
                "name": name,
                "value": s.cumulative_seconds,
                "itemStyle": {"color": color},
                "tooltip": (
                    f"{name}  累積 {format_hhmm(s.cumulative_seconds)}・{s.item_count}件"
                    f" / GAP {format_signed_hhmm(s.gap_seconds) if s.gap_seconds is not None else '-'}"
                ),
            }
        )
    return data


class CategorySummaryDialog(DialogMixin):
    def __init__(
        self,
        service: TodoService,
        get_standard_work_hours: Callable[[], float],
        get_overtime_target_hours: Callable[[], float],
        holidays: dict[date, str],
        get_interrupt_kinds: Callable[[], list[str]],
        open_workday_settings: Callable[[], None],
        next_workday: Callable[[date, int], date | None],
        get_week_start: Callable[[], WeekStart],
    ) -> None:
        self._service = service
        # カテゴリ別・アイテム別・割り込み別の表示日(開くたびに今日から。保存しない)
        self._view_date = date.today()
        self._date_nav = DateNav(next_workday, self._on_view_date_change, "summary")
        self._group_filter = _GROUP_FILTER_ACTIVE
        self._difficulty_filter = _DIFFICULTY_FILTER_ALL
        self._get_interrupt_kinds = get_interrupt_kinds
        self._selected_key: str | None = None
        self._built = False
        self._scope_labels: dict[str, ui.label] = {}
        # グラフの表示状態はタブごとに独立して持つ
        self._pie_visible = dict.fromkeys(_TABS, False)
        self._collapsed_groups: set[str] = set()  # 折りたたんだグループ(開くたびに空から)
        self.work_panel = WorkSummaryPanel(
            service,
            get_standard_work_hours,
            get_overtime_target_hours,
            holidays,
            open_workday_settings,
            get_week_start=get_week_start,
        )

    def build(self) -> None:
        # 列が多いため広げる。Quasarのダイアログは既定で最大560pxのため、max-widthも明示してウィンドウ幅に収める
        with ui.dialog() as self.dialog, ui.card().classes("gap-2").style(
            "width: 44rem; max-width: calc(100vw - 2rem)"
        ).mark("summary-card"):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label("集計画面").classes("text-lg font-bold")
                # 円グラフの表示中は、選択中と分かるようボタンの色を変える(テーマ選択と同じ考え方)
                self.pie_button = (
                    ui.button(icon="pie_chart", on_click=self._toggle_pie)
                    .props("flat dense round")
                    .mark("summary-chart-toggle")
                )
                self.pie_button.tooltip("グラフの表示を切り替え")
            with ui.tabs(on_change=self._on_tab_change).classes("w-full") as self.tabs:
                self.category_tab = ui.tab(_TAB_CATEGORY)
                self.item_tab = ui.tab(_TAB_ITEM)
                self.group_tab = ui.tab(_TAB_GROUP)
                self.difficulty_tab = ui.tab(_TAB_DIFFICULTY)
                self.interrupt_tab = ui.tab(_TAB_INTERRUPT)
                self.work_tab = ui.tab(_TAB_WORK)
            # 日付を持つタブ(カテゴリ別・アイテム別・割り込み別)を表示している間だけ出す
            self._date_nav_row = self._date_nav.build().mark("summary-date-nav")
            # タブの領域が縮められると、はみ出した内容(稼働日の格子の下の方など)がクリップされて押せなくなる。
            # 縮めずに内容の高さを保ち、ダイアログ(カード)側をスクロールさせる
            with ui.tab_panels(self.tabs, value=_TAB_CATEGORY).classes("w-full flex-none"):
                with ui.tab_panel(self.category_tab).classes("p-0 gap-2"):
                    self.pie_container, self.pie_chart, self.pie_empty_label = self._build_pie(
                        _CATEGORY_TOOLTIP_FORMATTER, "本日の記録はまだありません"
                    )
                    self._scope_labels["category"] = self._scope_label("category")
                    self.category_container = ui.column().classes("w-full gap-1")
                    ui.separator()
                    ui.label("種別ごとの集計").classes("text-sm font-bold text-gray-600")
                    self.kind_container = ui.column().classes("w-full gap-1")
                with ui.tab_panel(self.item_tab).classes("p-0 gap-2"):
                    self.gap_pie_container, self.gap_pie_chart, self.gap_pie_empty_label = self._build_pie(
                        _GAP_TOOLTIP_FORMATTER, "GAPのあるアイテムがありません"
                    )
                    self._scope_labels["item"] = self._scope_label("item")
                    self.item_container = ui.column().classes("w-full gap-0")
                with ui.tab_panel(self.group_tab).classes("p-0 gap-2"):
                    self.group_pie_container, self.group_pie_chart, self.group_pie_empty_label = self._build_pie(
                        _CATEGORY_TOOLTIP_FORMATTER, "累積のあるグループがありません"
                    )
                    self._group_filter_toggle = (
                        ui.toggle(_GROUP_FILTER_LABELS, value=self._group_filter, on_change=self._on_group_filter_change)
                        .props("dense")
                        .mark("summary-group-filter")
                    )
                    self._scope_labels["group"] = self._scope_label("group")
                    self.group_container = ui.column().classes("w-full gap-0")
                with ui.tab_panel(self.difficulty_tab).classes("p-0 gap-2"):
                    self.difficulty_pie_container, self.difficulty_pie_chart, self.difficulty_pie_empty_label = (
                        self._build_pie(_GAP_TOOLTIP_FORMATTER, "累積のある難易度がありません")
                    )
                    self._difficulty_filter_toggle = (
                        ui.toggle(
                            _DIFFICULTY_FILTER_LABELS,
                            value=self._difficulty_filter,
                            on_change=self._on_difficulty_filter_change,
                        )
                        .props("dense")
                        .mark("summary-difficulty-filter")
                    )
                    self._scope_labels["difficulty"] = self._scope_label("difficulty")
                    self.difficulty_container = ui.column().classes("w-full gap-0")
                with ui.tab_panel(self.interrupt_tab).classes("p-0 gap-2"):
                    self.interrupt_pie_container, self.interrupt_pie_chart, self.interrupt_pie_empty_label = (
                        self._build_pie(_CATEGORY_TOOLTIP_FORMATTER, "本日の割り込みの記録はまだありません")
                    )
                    self._scope_labels["interrupt"] = self._scope_label("interrupt")
                    self.interrupt_container = ui.column().classes("w-full gap-0")
                with ui.tab_panel(self.work_tab).classes("p-0 gap-2"):
                    self.work_panel.build()
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end").mark("summary-close")
        self._built = True

    def _scope_label(self, key: str) -> ui.label:
        # タブごとに集計の範囲(今日だけ・全期間)が違うため、表の上に明示する
        return ui.label("").classes("text-xs text-gray-500").mark(f"summary-scope-{key}")

    def _build_pie(self, tooltip_formatter: str, empty_text: str) -> tuple[ui.column, ui.echart, ui.label]:
        container = ui.column().classes("w-full items-center")
        with container:
            chart = ui.echart(_pie_options(tooltip_formatter)).classes("w-full h-64")
            empty_label = ui.label(empty_text).classes("text-gray-400 italic")
        return container, chart, empty_label

    def open(self) -> None:
        self._pie_visible = dict.fromkeys(_TABS, False)
        self._collapsed_groups = set()  # 折りたたんだグループ(開くたびに空から)
        self.tabs.set_value(_TAB_CATEGORY)
        self.work_panel.reset()
        self._view_date = date.today()
        self._date_nav.set(self._view_date)
        self._group_filter = _GROUP_FILTER_ACTIVE
        self._group_filter_toggle.set_value(self._group_filter)
        self._difficulty_filter = _DIFFICULTY_FILTER_ALL
        self._difficulty_filter_toggle.set_value(self._difficulty_filter)
        self._apply_date_nav_visibility()
        self.refresh()
        self.dialog.open()

    def accepts_date_keys(self) -> bool:
        """`←`・`→`で表示日を動かせるか(表示中で、日付を持つタブを選んでいるとき)。"""
        return self.is_open() and self.tabs.value in _DATED_TABS

    def accepts_off_days_key(self) -> bool:
        """`option`で休みの日の行を切り替えられるか(表示中で、稼働集計を週表示しているとき)。"""
        return self.is_open() and self.tabs.value == _TAB_WORK and self.work_panel.is_week_mode()

    def toggle_work_off_days(self) -> None:
        self.work_panel.toggle_off_days()

    def step_view_workday(self, direction: int) -> None:
        self._date_nav.step_workday(direction)

    def shift_view_date(self, days: int) -> None:
        self._date_nav.shift(days)

    def _on_view_date_change(self, day: date) -> None:
        self._view_date = day
        self.refresh()

    def _on_group_filter_change(self) -> None:
        self._group_filter = str(self._group_filter_toggle.value)
        self._refresh_scope_labels(self._view_date)
        self._refresh_groups(self._group_summaries())

    def _on_difficulty_filter_change(self) -> None:
        self._difficulty_filter = str(self._difficulty_filter_toggle.value)
        self._refresh_scope_labels(self._view_date)
        self._refresh_difficulties(self._difficulty_summaries())

    def _group_summaries(self) -> list[GroupSummary]:
        summaries = self._service.group_summaries()
        if self._group_filter == _GROUP_FILTER_ALL:
            return summaries
        # 終わっていないアイテムが子孫を含めて1件も無いグループは隠す(親の件数は子孫を含むので、親は残る)
        return [s for s in summaries if s.unfinished_count > 0]

    def _difficulty_summaries(self) -> list[DifficultySummary]:
        return self._service.difficulty_summaries(finished_only=self._difficulty_filter == _DIFFICULTY_FILTER_FINISHED)

    def _apply_date_nav_visibility(self) -> None:
        self._date_nav_row.set_visibility(self.tabs.value in _DATED_TABS)

    def _day_header(self) -> str:
        """列見出し。今日なら`本日`、過去・未来の日なら`12/14`。"""
        return "本日" if self._view_date == date.today() else f"{self._view_date:%m/%d}"

    def _no_records_text(self) -> str:
        return "本日の記録はまだありません" if self._view_date == date.today() else "この日の記録はありません"

    def refresh(self) -> None:
        today = self._view_date  # カテゴリ別・アイテム別・割り込み別の表示日
        self._refresh_scope_labels(today)
        category_totals = self._service.category_today_totals(today)
        self._refresh_pie(self._service.category_today_all_totals(today))
        self._refresh_items(self._service.item_gap_rows(today))
        self._refresh_groups(self._group_summaries())
        self._refresh_difficulties(self._difficulty_summaries())
        self._refresh_interrupts(today)
        if self.is_open():
            self.work_panel.refresh()
        categories_by_id = {c.id: c for c in self._service.categories}

        self.category_container.clear()
        with self.category_container:
            rows = [
                (category_id, categories_by_id.get(category_id) if category_id else None, seconds)
                for category_id, seconds in category_totals.items()
            ]
            if not rows:
                ui.label(self._no_records_text()).classes("text-gray-400 italic")
            else:
                with ui.row().classes("w-full justify-between px-1 text-xs text-gray-500 font-bold"):
                    ui.label("カテゴリ")
                    ui.label(self._day_header())
            for category_id, category, seconds in rows:
                self._render_category_row(category_id, category, seconds)
            if rows:
                with ui.row().classes("w-full justify-between items-center py-1 px-1 font-bold"):
                    ui.label("合計")
                    _duration_cell(sum(seconds for _, _, seconds in rows), "font-mono text-right")

        kind_totals = self._service.kind_today_totals(today)
        self.kind_container.clear()
        with self.kind_container:
            if not kind_totals:
                ui.label("-").classes("text-gray-400")
            else:
                with ui.row().classes(f"{_ITEM_ROW_CLASSES} text-xs text-gray-500 font-bold"):
                    ui.label("種別").classes("col")
                    ui.label(self._day_header()).classes(_ITEM_NUMBER_CLASSES)
            for kind in sorted(kind_totals):
                with ui.row().classes(_ITEM_ROW_CLASSES):
                    with ui.label(kind).classes("col ellipsis"):
                        ui.tooltip(kind)
                    _duration_cell(kind_totals[kind])

    def _refresh_scope_labels(self, today: date) -> None:
        day = _day_text(today)
        texts = {
            "category": f"{day}の実行時間",
            "item": f"{day}の対象・実行したアイテム(累積・見積り・GAPは全期間)",
            "group": _GROUP_SCOPES[self._group_filter],
            "difficulty": _DIFFICULTY_SCOPES[self._difficulty_filter],
            "interrupt": f"{day}の割り込み",
        }
        for key, text in texts.items():
            self._scope_labels[key].set_text(text)

    def _on_tab_change(self) -> None:
        # タブの初期値が設定される組み立て中にも呼ばれるため、部品が揃うまでは何もしない
        if self._built:
            self._apply_pie_visibility()
            self._apply_date_nav_visibility()

    def _refresh_items(self, rows: list[ItemGapRow]) -> None:
        self._update_pie(self.gap_pie_chart, self.gap_pie_empty_label, gap_pie_data(rows))
        self.item_container.clear()
        with self.item_container:
            if not rows:
                ui.label(
                    "本日のアイテムはありません" if self._view_date == date.today() else "この日のアイテムはありません"
                ).classes("text-gray-400 italic")
                return
            self._render_item_header()
            for row in rows:
                self._render_item_row(row)
            with ui.row().classes(f"{_ITEM_ROW_CLASSES} font-bold"):
                ui.label("合計").classes("col")
                ui.label("").classes("w-12")
                _duration_cell(sum(row.today_seconds for row in rows))
                for _ in range(3):  # 累積・見積り・GAPは全期間の値で、本日の合計とは足し合わせない
                    ui.label("").classes(_ITEM_NUMBER_CLASSES)

    def _refresh_groups(self, summaries: list[GroupSummary]) -> None:
        self._update_pie(self.group_pie_chart, self.group_pie_empty_label, group_pie_data(summaries))
        self.group_container.clear()
        with self.group_container:
            if not summaries:
                ui.label("グループはまだありません").classes("text-gray-400 italic")
                return
            with ui.row().classes(f"{_ITEM_ROW_CLASSES} text-xs text-gray-500 font-bold"):
                ui.label("グループ").classes("col")
                for label in ("件数", "見積り合計", "累積合計"):
                    ui.label(label).classes(_ITEM_NUMBER_CLASSES)
                ui.label("残り").classes(_ITEM_NUMBER_CLASSES)
            parent_of = {s.group.id: s.parent_id for s in summaries}
            has_children = {s.parent_id for s in summaries if s.parent_id is not None}
            for summary in summaries:
                if self._is_hidden_group(summary.group.id, parent_of):
                    continue
                self._render_group_row(summary, summary.group.id in has_children)
                if (
                    summary.group.id in has_children
                    and summary.direct.item_count > 0
                    and summary.group.id not in self._collapsed_groups
                ):
                    self._render_group_row(summary.as_direct(), False, direct=True)

    def _refresh_interrupts(self, today: date) -> None:
        totals = self._service.interrupt_today_totals(today, self._get_interrupt_kinds())
        self._update_pie(self.interrupt_pie_chart, self.interrupt_pie_empty_label, interrupt_pie_data(totals))
        self.interrupt_container.clear()
        with self.interrupt_container:
            with ui.row().classes(f"{_ITEM_ROW_CLASSES} text-xs text-gray-500 font-bold"):
                ui.label("種類").classes("col")
                ui.label("件数").classes(_ITEM_NUMBER_CLASSES)
                ui.label("合計時間").classes(_ITEM_NUMBER_CLASSES)
            for kind, count, seconds in totals.rows:
                with ui.row().classes(_ITEM_ROW_CLASSES):
                    ui.label(kind or INTERRUPT_UNCLASSIFIED_LABEL).classes(
                        "col font-medium ellipsis" + (" text-gray-500" if kind == "" else "")
                    )
                    ui.label(str(count)).classes(_ITEM_NUMBER_CLASSES)
                    _duration_cell(seconds)
            with ui.row().classes(f"{_ITEM_ROW_CLASSES} font-bold"):
                ui.label("割り込み合計").classes("col")
                ui.label(str(sum(count for _, count, _ in totals.rows))).classes(_ITEM_NUMBER_CLASSES)
                _duration_cell(sum(seconds for _, _, seconds in totals.rows))

    def _refresh_difficulties(self, summaries: list[DifficultySummary]) -> None:
        self._update_pie(self.difficulty_pie_chart, self.difficulty_pie_empty_label, difficulty_pie_data(summaries))
        self.difficulty_container.clear()
        with self.difficulty_container:
            with ui.row().classes(f"{_ITEM_ROW_CLASSES} text-xs text-gray-500 font-bold"):
                ui.label("難易度").classes("col")
                for label in ("件数", "見積り合計", "累積合計"):
                    ui.label(label).classes(_ITEM_NUMBER_CLASSES)
                with ui.label("GAP").classes(_ITEM_NUMBER_CLASSES):
                    ui.tooltip("見積りがあるアイテムだけの 累積 − 見積り の和(見積り未設定は含めない)")
            for summary in summaries:
                self._render_difficulty_row(summary)

    def _render_difficulty_row(self, summary: DifficultySummary) -> None:
        with ui.row().classes(_ITEM_ROW_CLASSES):
            with ui.row().classes("col items-center no-wrap gap-0"):
                if summary.difficulty is not None:
                    ui.badge(DIFFICULTY_LABELS[summary.difficulty]).props(f"color={DIFFICULTY_COLORS[summary.difficulty]}")
                else:
                    ui.label(DIFFICULTY_UNSET_LABEL).classes("text-gray-500")
            ui.label(str(summary.item_count)).classes(_ITEM_NUMBER_CLASSES)
            _duration_cell(summary.estimate_seconds)
            _duration_cell(summary.cumulative_seconds)
            # 件数はセルの幅に収まらないため、ツールチップで示す
            gap_label = _gap_cell(summary.gap_seconds)
            if summary.gap_seconds is not None:
                with gap_label:
                    ui.tooltip(f"見積りがあるアイテム {summary.estimated_count}件の 累積 − 見積り")
            background = gap_background(summary.gap_seconds, summary.estimate_seconds)
            if background is not None:
                gap_label.style(f"background: {background}")

    def _is_hidden_group(self, group_id: str, parent_of: dict[str, str | None]) -> bool:
        parent = parent_of.get(group_id)
        seen: set[str] = set()
        while parent is not None and parent not in seen:
            if parent in self._collapsed_groups:
                return True
            seen.add(parent)
            parent = parent_of.get(parent)
        return False

    def _toggle_group(self, group_id: str) -> None:
        self._collapsed_groups ^= {group_id}
        self._refresh_groups(self._group_summaries())

    def _render_group_row(self, summary: GroupSummary, has_children: bool, direct: bool = False) -> None:
        depth = summary.depth + (1 if direct else 0)
        with ui.row().classes(_ITEM_ROW_CLASSES):
            with ui.row().classes("col items-center no-wrap gap-0").style(f"padding-left: {(depth - 1) * 1.25}rem"):
                if has_children:
                    collapsed = summary.group.id in self._collapsed_groups
                    ui.button(
                        icon="chevron_right" if collapsed else "expand_more",
                        on_click=lambda gid=summary.group.id: self._toggle_group(gid),
                    ).props("flat dense round size=xs").mark(f"group-summary-toggle-{summary.group.id}")
                else:
                    ui.element("span").style("display: inline-block; width: 1.75rem")
                name = "(このグループに直接入れたもの)" if direct else summary.group.name
                classes = "ellipsis text-gray-500 italic" if direct else "font-medium ellipsis"
                with ui.label(name).classes(classes):
                    ui.tooltip(name)
            ui.label(str(summary.item_count)).classes(_ITEM_NUMBER_CLASSES)
            _duration_cell(summary.estimate_seconds)
            _duration_cell(summary.cumulative_seconds)
            remaining_label = _time_cell(
                format_group_remaining_value(summary, seconds=False),
                format_group_remaining_value(summary, seconds=True),
                _ITEM_NUMBER_CLASSES + " rounded",
            )
            # `(超過 1件・見積りなし 2件)`はセルの幅に収まらないため、説明と一緒にツールチップで示す
            tip = group_remaining_tip(summary)
            if tip is not None:
                with remaining_label:
                    ui.tooltip("\n".join([*group_remaining_notes(summary), tip])).style("white-space: pre-line")
            # `アイテム別`のGAPと同じ赤(超過)/青(余り)の濃淡。GAP = 累積合計 − 見積り合計 = −残り
            remaining = summary.remaining_seconds
            background = gap_background(-remaining if remaining is not None else None, summary.estimate_seconds)
            if background is not None:
                remaining_label.style(f"background: {background}")

    def _render_item_header(self) -> None:
        with ui.row().classes(f"{_ITEM_ROW_CLASSES} text-xs text-gray-500 font-bold"):
            ui.label("アイテム名").classes("col")
            ui.label("難易度").classes("w-12 text-center")
            today_text = f"{_day_text(self._view_date)}の実行時間"
            for label, tip in ((self._day_header(), today_text), ("累積", "全期間"), ("見積り", "全期間"), ("GAP", "全期間")):
                with ui.label(label).classes(_ITEM_NUMBER_CLASSES):
                    ui.tooltip(tip)

    def _render_item_row(self, row: ItemGapRow) -> None:
        with ui.row().classes(_ITEM_ROW_CLASSES):
            name_classes = "col font-medium ellipsis" + (f" {DONE_TEXT_CLASSES}" if row.done else "")
            # 長い名前は`...`で省略されるため、マウスオーバーで全文を表示する(作業ログと同じ)
            with ui.label(row.name).classes(name_classes):
                ui.tooltip(row.name)
            difficulty_text = DIFFICULTY_LABELS[row.difficulty] if row.difficulty is not None else "-"
            ui.label(difficulty_text).classes("w-12 text-center")
            _duration_cell(row.today_seconds)
            _duration_cell(row.cumulative_seconds)
            estimate_cell = _duration_cell(row.estimate_seconds)
            if row.today_estimate_seconds is not None:
                # 本日の見積りは、括弧書きでは列に収まらないため2段目に小さく出す
                with estimate_cell, ui.element("div").classes("text-xs text-gray-500"):
                    time_pair(
                        f"本日 {format_hhmm(row.today_estimate_seconds)}",
                        f"本日 {format_duration(row.today_estimate_seconds)}",
                    )
            gap_label = _gap_cell(row.gap_seconds)
            background = gap_background(row.gap_seconds, row.estimate_seconds)
            if background is not None:
                gap_label.style(f"background: {background}")

    def _toggle_pie(self) -> None:
        tab = self.tabs.value
        self._pie_visible[tab] = not self._pie_visible[tab]
        self._apply_pie_visibility()

    def _apply_pie_visibility(self) -> None:
        self.pie_container.set_visibility(self._pie_visible[_TAB_CATEGORY])
        self.gap_pie_container.set_visibility(self._pie_visible[_TAB_ITEM])
        self.group_pie_container.set_visibility(self._pie_visible[_TAB_GROUP])
        self.difficulty_pie_container.set_visibility(self._pie_visible[_TAB_DIFFICULTY])
        self.interrupt_pie_container.set_visibility(self._pie_visible[_TAB_INTERRUPT])
        self.work_panel.chart_container.set_visibility(self._pie_visible[_TAB_WORK])
        # 表示中の円グラフは、選択中と分かるよう表示中のタブでのボタンの色を変える
        self.pie_button.props(f"color={'primary' if self._pie_visible[self.tabs.value] else 'grey'}")

    @staticmethod
    def _update_pie(
        chart: ui.echart, empty_label: ui.label, data: list[dict[str, Any]]
    ) -> None:
        chart.options["series"][0]["data"] = data
        chart.update()
        chart.set_visibility(bool(data))
        empty_label.set_visibility(not data)

    def _refresh_pie(self, totals: list[tuple[Category | None, float]]) -> None:
        self._update_pie(self.pie_chart, self.pie_empty_label, pie_chart_data(totals))
        self._apply_pie_visibility()

    def _select(self, key: str) -> None:
        self._selected_key = key
        self.refresh()

    def _render_category_row(self, category_id: str | None, category: Category | None, seconds: float) -> None:
        key = category_id or "__uncategorized__"
        is_selected = self._selected_key == key
        name = category.name if category is not None else "未定"

        classes = "w-full justify-between items-center border-b py-1 px-1 rounded cursor-pointer"
        classes += " bg-blue-200" if is_selected else ""
        with ui.row().classes(classes) as row:
            row.on("click", lambda k=key: self._select(k))
            with ui.row().classes("items-center gap-1"):
                ui.label(name).classes("font-medium")
                if category is not None and category.prj_code:
                    ui.badge(category.prj_code).props("outline")
            _duration_cell(seconds, "text-gray-500 font-mono text-right")


def _time_cell(short: str, full: str, classes: str = _ITEM_NUMBER_CLASSES) -> ui.element:
    """時分で表示し、`Shift`を押している間だけ秒まで表示するセル(`ui/shift_seconds.py`)。"""
    cell = ui.element("div").classes(classes)
    with cell:
        time_pair(short, full)
    return cell


def _duration_cell(seconds: float | None, classes: str = _ITEM_NUMBER_CLASSES) -> ui.element:
    if seconds is None:
        return _time_cell("-", "-", classes)
    return _time_cell(format_hhmm(seconds), format_duration(seconds), classes)


def _gap_cell(gap_seconds: float | None) -> ui.element:
    if gap_seconds is None:
        return _time_cell("-", "-", _ITEM_NUMBER_CLASSES + " rounded")
    return _time_cell(format_signed_hhmm(gap_seconds), format_gap(gap_seconds), _ITEM_NUMBER_CLASSES + " rounded")


def _pie_options(tooltip_formatter: str) -> dict[str, Any]:
    return {
        "tooltip": {
            "trigger": "item",
            ":formatter": tooltip_formatter,
            # 端に近い扇でもツールチップが円グラフの領域(ダイアログ内)からはみ出さないよう内側へ寄せ、
            # 長い文字列(アイテム別のGAPなど)は幅に収まるよう折り返す
            "confine": True,
            "extraCssText": "max-width: 90%; white-space: normal; word-break: break-all;",
        },
        "series": [
            {
                "type": "pie",
                "radius": ["35%", "65%"],
                # 文字色はテーマに関わらず読めるよう、各扇の色に合わせる
                "label": {"color": "inherit"},
                "data": [],
            }
        ],
    }
