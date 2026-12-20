from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from nicegui import ui
from nicegui.events import ValueChangeEventArguments

from todoapp.domain.service import TodoService
from todoapp.domain.work_summary import (
    WorkDayRow,
    MonthRow,
    WorkSummary,
    day_overtime_seconds,
    forecast_month_overtime,
    month_bounds,
    monthly_breakdown,
    overtime_exceeds_target,
    recent_complete_months,
    recent_months_stats,
    validate_period,
    week_bounds,
    weekly_overtime_target_seconds,
)
from todoapp.repository.config_repository import WeekStart
from todoapp.ui.formatting import format_hhmm, format_signed_hhmm, format_weekday

_MODE_WEEK = "week"
_MODE_MONTH = "month"
_MODE_PERIOD = "period"
_MODE_LABELS = {_MODE_WEEK: "週", _MODE_MONTH: "月", _MODE_PERIOD: "期間"}
_OVER_CLASS = "text-red-600"
_UNDER_CLASS = "text-green-600"
_GAP_OVER_CLASS = "text-red-600"
_GAP_UNDER_CLASS = "text-blue-600"
_BY_ITEM = "item"
_BY_CATEGORY = "category"
_BY_LABELS = {_BY_ITEM: "アイテム別", _BY_CATEGORY: "カテゴリ別"}
_FIRST_WEEKDAY: dict[WeekStart, int] = {"monday": 0, "sunday": 6}  # date.weekday()の番号

# 系列データのsecondsを`HH:MM:SS`で表示する。値の無い日(null)は行を出さない
_CHART_TOOLTIP_FORMATTER = (
    "params => { const f = s => { const a = Math.abs(Math.round(s)); const p = n => String(n).padStart(2, '0');"
    " return `${s < 0 ? '-' : ''}${p(Math.floor(a / 3600))}:${p(Math.floor(a % 3600 / 60))}:${p(a % 60)}`; };"
    " const lines = params.filter(x => x.data).map(x => `${x.marker}${x.seriesName} `"
    " + `${x.seriesName === 'GAP' && x.data.seconds > 0 ? '+' : ''}${f(x.data.seconds)}`);"
    " return [params[0].axisValue, ...lines].join('<br>'); }"
)


def _point(seconds: float) -> dict[str, float]:
    return {"value": round(seconds / 3600, 2), "seconds": seconds}


def work_chart_options(rows: list[WorkDayRow]) -> dict[str, Any]:
    """日別の棒グラフ(見積り・実績)と、見積りのある日のGAP(実績 − 見積り)の折れ線のオプション。"""
    has_estimate = any(row.estimate_seconds is not None for row in rows)
    series: list[dict[str, Any]] = []
    if has_estimate:
        series.append(
            {
                "name": "見積り",
                "type": "bar",
                "data": [_point(row.estimate_seconds) if row.estimate_seconds is not None else None for row in rows],
            }
        )
    series.append({"name": "実績", "type": "bar", "data": [_point(row.actual_seconds) for row in rows]})
    if has_estimate:
        series.append(
            {
                "name": "GAP",
                "type": "line",
                "data": [
                    _point(row.actual_seconds - row.estimate_seconds) if row.estimate_seconds is not None else None
                    for row in rows
                ],
            }
        )
    return {
        "tooltip": {"trigger": "axis", ":formatter": _CHART_TOOLTIP_FORMATTER, "confine": True},
        "legend": {"data": [s["name"] for s in series], "top": 0},
        "grid": {"left": 48, "right": 16, "top": 40, "bottom": 28},
        "xAxis": {"type": "category", "data": [f"{row.day.month}/{row.day.day}" for row in rows]},
        "yAxis": {"type": "value", "name": "時間", "axisLabel": {"formatter": "{value}h"}},
        "series": series,
    }


def _parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return None


class WorkSummaryPanel:
    """集計画面の`稼働集計`タブ。週・月・指定期間の稼働日数・合計・実績・残業時間・見積りGAPと日別グラフを表示する。"""

    def __init__(
        self,
        service: TodoService,
        get_standard_work_hours: Callable[[], float],
        get_overtime_target_hours: Callable[[], float],
        holidays: dict[date, str],
        open_workday_settings: Callable[[], None],
        get_week_start: Callable[[], WeekStart],
    ) -> None:
        self._service = service
        self._get_week_start = get_week_start  # 実行履歴カレンダーの週の始まりと共用する(描くたびに読み直す)
        self._week_anchor = date.today()  # 表示中の週に含まれる日
        self._open_workday_settings = open_workday_settings
        self._get_standard_work_hours = get_standard_work_hours
        self._get_overtime_target_hours = get_overtime_target_hours
        self._holidays = holidays
        self._built = False
        self._suppress_events = False
        self._mode = _MODE_MONTH
        self._breakdown_by = _BY_ITEM  # 週のアイテム別・カテゴリ別の切り替え(開くたびにアイテム別。保存しない)
        self._show_off_days = False  # 週の日別の表で休みの日の行を出すか(開くたびに隠す。保存しない)
        self._month_start = date.today().replace(day=1)
        self._period = month_bounds(self._month_start.year, self._month_start.month)

    def build(self) -> None:
        with ui.column().classes("w-full gap-2"):
            self._mode_toggle = ui.toggle(_MODE_LABELS, value=self._mode, on_change=self._on_mode_change).props(
                "dense"
            )
            with ui.row().classes("items-center gap-1") as self._week_row:
                ui.button(icon="chevron_left", on_click=lambda: self._shift_week(-1)).props(
                    "flat dense round"
                ).mark("work-prev-week")
                self._week_label = ui.label().classes("font-medium").mark("work-week-label")
                ui.button(icon="chevron_right", on_click=lambda: self._shift_week(1)).props(
                    "flat dense round"
                ).mark("work-next-week")
            with ui.row().classes("items-center gap-1") as self._month_row:
                ui.button(icon="chevron_left", on_click=lambda: self._shift_month(-1)).props(
                    "flat dense round"
                ).mark("work-prev-month")
                self._month_label = ui.label().classes("font-medium").mark("work-month-label")
                ui.button(icon="chevron_right", on_click=lambda: self._shift_month(1)).props(
                    "flat dense round"
                ).mark("work-next-month")
            with ui.row().classes("items-center gap-2") as self._period_row:
                self._start_input = (
                    ui.input(label="開始日", on_change=self._on_period_change).props("type=date dense").mark("work-start")
                )
                self._end_input = (
                    ui.input(label="終了日", on_change=self._on_period_change).props("type=date dense").mark("work-end")
                )
            self.chart_container = ui.column().classes("w-full items-center").mark("work-chart")
            with self.chart_container:
                self._chart = ui.echart(work_chart_options([])).classes("w-full h-64")
                self._chart_empty_label = ui.label("この期間の記録はありません").classes("text-gray-400 italic")
            self._summary_container = ui.column().classes("w-full gap-0")
            self._daily_container = ui.column().classes("w-full gap-0")
            self._week_breakdown_container = ui.column().classes("w-full gap-0")
            self._breakdown_container = ui.column().classes("w-full gap-0")
            self._recent_container = ui.column().classes("w-full gap-0")
            # 稼働日は専用の設定画面で変える(閉じるとrefresh_all()で集計も描き直す)
            ui.button("稼働日を設定", icon="event", on_click=self._open_workday_settings).props("flat").mark(
                "open-workday-settings"
            )
        self._built = True

    def reset(self) -> None:
        """集計画面を開くたびに、今月の月表示から始める(保存しない)。"""
        self._mode = _MODE_MONTH
        self._month_start = date.today().replace(day=1)
        self._period = month_bounds(self._month_start.year, self._month_start.month)
        self._week_anchor = date.today()
        self._show_off_days = False
        self._breakdown_by = _BY_ITEM
        self._suppress_events = True
        try:
            self._mode_toggle.set_value(_MODE_MONTH)
        finally:
            self._suppress_events = False
        self.refresh()

    def is_week_mode(self) -> bool:
        return self._built and self._mode == _MODE_WEEK

    def toggle_off_days(self) -> None:
        """週の日別の表で、休みの日の行の表示/非表示を切り替える(合計・上の数字は変えない)。"""
        self._show_off_days = not self._show_off_days
        self.refresh()

    def refresh(self) -> None:
        if not self._built:
            return
        start, end = self._range()
        self._week_row.set_visibility(self._mode == _MODE_WEEK)
        self._week_label.set_text(f"{start.month}/{start.day}{format_weekday(start)}〜{end.month}/{end.day}{format_weekday(end)}")
        self._month_row.set_visibility(self._mode == _MODE_MONTH)
        self._period_row.set_visibility(self._mode == _MODE_PERIOD)
        self._month_label.set_text(f"{self._month_start.year}年{self._month_start.month}月")
        self._suppress_events = True
        try:
            self._start_input.set_value(self._period[0].isoformat())
            self._end_input.set_value(self._period[1].isoformat())
        finally:
            self._suppress_events = False
        summary = self._service.work_summary(start, end, self._holidays, self._get_standard_work_hours())
        self._render_summary(summary)
        self._render_daily(summary)
        self._render_week_breakdown(start, end)
        self._render_breakdown(summary)
        self._render_recent_months(end)
        self._update_chart(summary)

    def _range(self) -> tuple[date, date]:
        if self._mode == _MODE_WEEK:
            return week_bounds(self._week_anchor, _FIRST_WEEKDAY[self._get_week_start()])
        if self._mode == _MODE_MONTH:
            return month_bounds(self._month_start.year, self._month_start.month)
        return self._period

    def _on_mode_change(self, e: ValueChangeEventArguments[str]) -> None:
        if self._suppress_events:
            return
        self._mode = e.value
        self.refresh()

    def _shift_week(self, weeks: int) -> None:
        self._week_anchor += timedelta(days=7 * weeks)
        self.refresh()

    def _shift_month(self, months: int) -> None:
        # 月初の日付から1か月ずらす(月初に31日を足して月初へ戻す方法で、月ごとの日数差を避ける)
        base = self._month_start
        if months > 0:
            self._month_start = (base + timedelta(days=31)).replace(day=1)
        else:
            self._month_start = (base - timedelta(days=1)).replace(day=1)
        self.refresh()

    def _on_period_change(self, _: ValueChangeEventArguments[str]) -> None:
        if self._suppress_events:
            return
        start = _parse_date(self._start_input.value)
        end = _parse_date(self._end_input.value)
        if start is None or end is None:
            return
        message = validate_period(start, end)
        if message is not None:
            ui.notify(message, type="warning")
            return
        self._period = (start, end)
        self.refresh()

    def _render_summary(self, summary: WorkSummary) -> None:
        target_hours = self._get_overtime_target_hours()
        has_estimate = summary.estimate_day_count > 0
        # 終わっていない期間は、今日までの稼働日との差なので残業ではなく過不足時間として表示する
        overtime_title = "過不足時間" if summary.in_progress else "残業時間"
        if self._mode == _MODE_PERIOD:
            overtime_title += "(合計)"
        if self._mode == _MODE_WEEK:
            # 月の目標は1か月分のため、週の最終日の月の稼働日数で日割りして週の稼働日数を掛けた目安と比べる
            week_target = self._weekly_target_seconds(summary, target_hours)
            if week_target is None:
                color_class = ""
                tooltip = "その月に稼働日が無いため、目安と比べない"
            else:
                over = overtime_exceeds_target(summary.overtime_seconds, week_target / 3600)
                color_class = _OVER_CLASS if over else _UNDER_CLASS
                tooltip = f"週の目安 {format_hhmm(week_target)}(月の目標 {target_hours:g}時間を日割り)"
        else:
            over = overtime_exceeds_target(summary.overtime_seconds, target_hours)
            color_class = _OVER_CLASS if over else _UNDER_CLASS
            tooltip = f"目標 {target_hours:g}時間"
        if summary.in_progress:
            tooltip = f"今日までの稼働日の標準労働時間との差。{tooltip}"
        self._summary_container.clear()
        with self._summary_container:
            self._summary_row("稼働日数", f"{summary.workday_count}日")
            self._summary_row("合計", format_hhmm(summary.total_seconds))
            self._summary_row("実績", format_hhmm(summary.actual_seconds))
            value_label = self._summary_row(
                overtime_title,
                format_signed_hhmm(summary.overtime_seconds),
                color_class=color_class,
                title_marker="work-overtime-title",
            )
            value_label.mark("work-overtime")
            with value_label:
                ui.tooltip(tooltip)
            self._summary_row("見積り", format_hhmm(summary.estimate_seconds) if has_estimate else "-")
            self._summary_row("見積りGAP", format_signed_hhmm(summary.gap_seconds) if has_estimate else "-")
            if self._mode == _MODE_WEEK:
                self._render_forecast(summary, target_hours)

    def _week_month_summary(self, summary: WorkSummary) -> WorkSummary:
        """週の最終日が属する月の集計(週の目安と、月末の残業時間の予測の基準)。"""
        month = month_bounds(summary.end.year, summary.end.month)
        return self._service.work_summary(*month, self._holidays, self._get_standard_work_hours())

    def _render_forecast(self, summary: WorkSummary, target_hours: float) -> None:
        """週のときだけ、今月ここまでのペースで続けた場合の月末の残業時間の予測を出す(月が終わっている・ペースが出せない場合は出さない)。"""
        month_summary = self._week_month_summary(summary)
        forecast = forecast_month_overtime(month_summary)
        if forecast is None:
            return
        over = overtime_exceeds_target(forecast.overtime_seconds, target_hours)
        tooltip = (
            f"今日までの実績 {format_hhmm(forecast.actual_to_date_seconds)} ÷ 稼働日 {forecast.elapsed_workdays}日"
            f" = 1日 {format_hhmm(forecast.pace_seconds)}。これを残り {forecast.remaining_workdays}日に続けると"
            f" 月末の実績 {format_hhmm(forecast.forecast_actual_seconds)} − 合計 {format_hhmm(forecast.total_seconds)}。"
            f"目標 {target_hours:g}時間"
        )
        value_label = self._summary_row(
            f"{month_summary.end.month}月末の残業時間(予測)",
            format_signed_hhmm(forecast.overtime_seconds),
            _OVER_CLASS if over else _UNDER_CLASS,
        ).mark("work-forecast")
        with value_label:
            ui.tooltip(tooltip)

    def _weekly_target_seconds(self, summary: WorkSummary, target_hours: float) -> float | None:
        month_summary = self._week_month_summary(summary)
        return weekly_overtime_target_seconds(
            target_hours, month_workday_count=month_summary.workday_count, week_workday_count=summary.workday_count
        )

    def _render_daily(self, summary: WorkSummary) -> None:
        """週のときだけ、日ごとの見積り・実績・GAP・残業と合計を表示する(明日以降の日は実績・GAP・残業を`-`)。"""
        self._daily_container.clear()
        self._daily_container.set_visibility(self._mode == _MODE_WEEK)
        if self._mode != _MODE_WEEK:
            return
        has_estimate = summary.estimate_day_count > 0
        with self._daily_container:
            off_days = sum(1 for row in summary.rows if not row.is_workday)
            with ui.row().classes("items-baseline gap-2 mt-2"):
                ui.label("日別").classes("text-sm font-bold text-gray-600")
                if off_days and not self._show_off_days:
                    ui.label(f"休み {off_days}日を非表示(option で表示)").classes("text-xs text-gray-400").mark(
                        "work-off-days-hint"
                    )
            self._daily_row(("日付", "見積り", "実績", "GAP", "残業"), header=True)
            for row in summary.rows:
                if not row.is_workday and not self._show_off_days:
                    continue
                future = row.day > summary.today
                overtime = day_overtime_seconds(row, summary.standard_seconds, summary.today)
                gap = None if future or row.estimate_seconds is None else row.actual_seconds - row.estimate_seconds
                name = f"{row.day.month}/{row.day.day}{format_weekday(row.day)}" + ("" if row.is_workday else " 休")
                self._daily_row(
                    (
                        name,
                        format_hhmm(row.estimate_seconds) if row.estimate_seconds is not None else "-",
                        "-" if future else format_hhmm(row.actual_seconds),
                        "-" if gap is None else format_signed_hhmm(gap),
                        "-" if overtime is None else format_signed_hhmm(overtime),
                    ),
                    gap=gap,
                    overtime=overtime,
                    off=not row.is_workday,
                ).mark(f"work-day-{row.day.isoformat()}")
            self._daily_row(
                (
                    "合計",
                    format_hhmm(summary.estimate_seconds) if has_estimate else "-",
                    format_hhmm(summary.actual_seconds),
                    format_signed_hhmm(summary.gap_seconds) if has_estimate else "-",
                    format_signed_hhmm(summary.overtime_seconds),
                ),
                bold=True,
            ).mark("work-day-total")

    @staticmethod
    def _daily_row(
        cells: tuple[str, str, str, str, str],
        *,
        gap: float | None = None,
        overtime: float | None = None,
        off: bool = False,
        bold: bool = False,
        header: bool = False,
    ) -> ui.row:
        """日別の表の1行。GAPは超過を赤・余りを青、残業はプラスを赤の文字にする。休みの日はグレー。"""
        row_classes = "w-full items-center border-b py-1 px-1 no-wrap gap-1"
        if header:
            row_classes += " text-xs text-gray-500 font-bold"
        elif off:
            row_classes += " text-gray-400"
        weight = " font-bold" if bold else ""

        def sign_class(seconds: float | None, minus_class: str) -> str:
            if seconds is None or round(seconds / 60) == 0:
                return ""
            return f" {_GAP_OVER_CLASS}" if seconds > 0 else (f" {minus_class}" if minus_class else "")

        with ui.row().classes(row_classes) as row:
            ui.label(cells[0]).classes("col ellipsis" + weight)
            ui.label(cells[1]).classes("w-20 text-right font-mono" + weight)
            ui.label(cells[2]).classes("w-20 text-right font-mono" + weight)
            ui.label(cells[3]).classes("w-20 text-right font-mono" + weight + sign_class(gap, _GAP_UNDER_CLASS))
            ui.label(cells[4]).classes("w-20 text-right font-mono" + weight + sign_class(overtime, ""))
        return row

    def _render_week_breakdown(self, start: date, end: date) -> None:
        """週のときだけ、アイテム別・カテゴリ別の見積り・実績・GAPと合計を表示する。"""
        self._week_breakdown_container.clear()
        self._week_breakdown_container.set_visibility(self._mode == _MODE_WEEK)
        if self._mode != _MODE_WEEK:
            return
        rows = self._service.work_breakdown(start, end, self._breakdown_by)
        with self._week_breakdown_container:
            with ui.row().classes("items-center gap-2 mt-2"):
                ui.toggle(_BY_LABELS, value=self._breakdown_by, on_change=self._on_breakdown_by_change).props(
                    "dense"
                ).mark("work-breakdown-by")
                with ui.icon("info", size="xs").classes("text-gray-400"):
                    ui.tooltip("GAPは、その行に見積りがあった日だけの 実績 − 見積り の和(日別のGAPの合計とは一致しないことがあります)")
            if not rows:
                ui.label("この週の記録はありません").classes("text-gray-400 italic")
                return
            self._daily_row(("名前", "見積り", "実績", "GAP", ""), header=True)
            for index, row in enumerate(rows):
                self._daily_row(
                    (
                        row.name,
                        "-" if row.estimate_seconds is None else format_hhmm(row.estimate_seconds),
                        format_hhmm(row.actual_seconds),
                        "-" if row.gap_seconds is None else format_signed_hhmm(row.gap_seconds),
                        "",
                    ),
                    gap=row.gap_seconds,
                ).mark(f"work-breakdown-row-{index}")
            estimated = [row for row in rows if row.estimate_seconds is not None]
            self._daily_row(
                (
                    "合計",
                    format_hhmm(sum(row.estimate_seconds or 0 for row in estimated)) if estimated else "-",
                    format_hhmm(sum(row.actual_seconds for row in rows)),
                    format_signed_hhmm(sum(row.gap_seconds or 0.0 for row in estimated)) if estimated else "-",
                    "",
                ),
                bold=True,
            ).mark("work-breakdown-total")

    def _on_breakdown_by_change(self, e: ValueChangeEventArguments[str]) -> None:
        self._breakdown_by = e.value
        self.refresh()

    def _render_breakdown(self, summary: WorkSummary) -> None:
        """期間指定のときだけ、月ごとの内訳と通算(通算の行は色を付けない)を表示する。"""
        self._breakdown_container.clear()
        self._breakdown_container.set_visibility(self._mode == _MODE_PERIOD)
        if self._mode != _MODE_PERIOD:
            return
        target_hours = self._get_overtime_target_hours()
        with self._breakdown_container:
            ui.label("月別の内訳").classes("text-sm font-bold text-gray-600 mt-2")
            self._breakdown_row(("月", "稼働日数", "合計", "実績", "残業時間"), header=True)
            for month in monthly_breakdown(summary):
                over = overtime_exceeds_target(month.overtime_seconds, target_hours)
                name = f"{month.year}年{month.month}月" + ("(途中)" if month.in_progress else "")
                value_label = self._breakdown_row(
                    (
                        name,
                        f"{month.workday_count}日",
                        format_hhmm(month.total_seconds),
                        format_hhmm(month.actual_seconds),
                        format_signed_hhmm(month.overtime_seconds),
                    ),
                    color_class=_OVER_CLASS if over else _UNDER_CLASS,
                )
                value_label.mark(f"work-month-{month.year}-{month.month:02d}")
                if month.in_progress:
                    with value_label:
                        ui.tooltip("過不足時間(今日までの稼働日の標準労働時間との差)")
            total_label = self._breakdown_row(
                (
                    "通算",
                    f"{summary.workday_count}日",
                    format_hhmm(summary.total_seconds),
                    format_hhmm(summary.actual_seconds),
                    format_signed_hhmm(summary.overtime_seconds),
                ),
                bold=True,
            )
            total_label.mark("work-month-total")

    def _render_recent_months(self, base: date) -> None:
        """`base`(表示中の月の末日、または期間の終了日)が属する月より前の直近3か月の稼働日数・実績・残業時間と、平均・最大・最小を表示する。"""
        months = recent_complete_months(base)
        start = month_bounds(*months[0])[0]
        end = month_bounds(*months[-1])[1]
        summary = self._service.work_summary(start, end, self._holidays, self._get_standard_work_hours())
        stats = recent_months_stats(monthly_breakdown(summary))
        target_hours = self._get_overtime_target_hours()

        def color(seconds: float) -> str:
            return _OVER_CLASS if overtime_exceeds_target(seconds, target_hours) else _UNDER_CLASS

        def overtime_text(seconds: float) -> str:
            return format_signed_hhmm(max(seconds, 0.0))  # マイナスは0として表示する

        def month_cells(name: str, month: MonthRow) -> tuple[str, str, str, str, str]:
            return (
                name,
                f"{month.workday_count}日",
                format_hhmm(month.total_seconds),
                format_hhmm(month.actual_seconds),
                overtime_text(month.overtime_seconds),
            )

        def month_row(name: str, month: MonthRow, marker: str, *, bold: bool = False) -> None:
            label = self._breakdown_row(
                month_cells(name, month),
                color_class=color(max(month.overtime_seconds, 0.0)),
                bold=bold,
            )
            label.mark(marker)
            if month.overtime_seconds < 0:  # 0として表示した実際の値はマウスオーバーで確認できる
                with label:
                    ui.tooltip(f"実際の値 {format_signed_hhmm(month.overtime_seconds)}")

        self._recent_container.clear()
        if stats is None:
            return
        with self._recent_container:
            ui.label("直近3か月の稼働").classes("text-sm font-bold text-gray-600 mt-2")
            self._breakdown_row(("月", "稼働日数", "合計", "実績", "残業時間"), header=True)
            for month in stats.months:
                name = f"{month.year}年{month.month}月" + ("(途中)" if month.in_progress else "")
                month_row(name, month, f"recent-month-{month.year}-{month.month:02d}")
            average = self._breakdown_row(
                (
                    "平均",
                    f"{stats.average_workday_count:.1f}日",
                    "-",
                    format_hhmm(stats.average_actual_seconds),
                    format_signed_hhmm(stats.average_overtime_seconds),
                ),
                color_class=color(stats.average_overtime_seconds),
                bold=True,
            )
            average.mark("recent-avg")
            if stats.has_negative:
                with average:
                    ui.tooltip(
                        "マイナスの月を0として平均。"
                        f"マイナスを含めた実際の平均 {format_signed_hhmm(stats.raw_average_overtime_seconds)}"
                    )
            month_row(f"最大({stats.max_month.month}月)", stats.max_month, "recent-max", bold=True)
            month_row(f"最小({stats.min_month.month}月)", stats.min_month, "recent-min", bold=True)

    @staticmethod
    def _breakdown_row(
        cells: tuple[str, str, str, str, str], *, color_class: str = "", bold: bool = False, header: bool = False
    ) -> ui.label:
        row_classes = "w-full items-center border-b py-1 px-1 no-wrap gap-1"
        if header:
            row_classes += " text-xs text-gray-500 font-bold"
        weight = " font-bold" if bold else ""
        with ui.row().classes(row_classes):
            ui.label(cells[0]).classes("col ellipsis" + weight)
            for cell in cells[1:4]:
                ui.label(cell).classes("w-20 text-right font-mono" + weight)
            return ui.label(cells[4]).classes(f"w-20 text-right font-mono{weight} {color_class}".rstrip())

    @staticmethod
    def _summary_row(name: str, value: str, color_class: str = "", title_marker: str | None = None) -> ui.label:
        with ui.row().classes("w-full justify-between items-center border-b py-1 px-1"):
            title = ui.label(name).classes(f"text-gray-600 {color_class}".strip())
            if title_marker:
                title.mark(title_marker)
            return ui.label(value).classes(f"font-mono font-medium {color_class}".strip())

    def _update_chart(self, summary: WorkSummary) -> None:
        has_data = any(row.actual_seconds > 0 or row.estimate_seconds for row in summary.rows)
        self._chart.options.update(work_chart_options(summary.rows))
        self._chart.update()
        self._chart.set_visibility(has_data)
        self._chart_empty_label.set_visibility(not has_data)
