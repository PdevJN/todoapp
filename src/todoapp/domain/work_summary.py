from __future__ import annotations

import calendar
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

MAX_PERIOD_DAYS = 366
DEFAULT_WORKWEEK: frozenset[int] = frozenset({0, 1, 2, 3, 4})  # 稼働する曜日の既定(月〜金。date.weekday()の番号)


def parse_workweek(raw: object) -> frozenset[int]:
    """保存データの`workweek`を読む。無い・リストでない・0〜6以外を含む・空は既定(月〜金)とする。"""
    if not isinstance(raw, list) or not raw:
        return DEFAULT_WORKWEEK
    if not all(isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 6 for value in raw):
        return DEFAULT_WORKWEEK
    return frozenset(raw)


@dataclass(frozen=True)
class WorkDayRow:
    day: date
    is_workday: bool
    estimate_seconds: int | None  # 履歴に1件も無い日は`None`
    actual_seconds: float


@dataclass(frozen=True)
class WorkSummary:
    start: date
    end: date
    rows: list[WorkDayRow]
    workday_count: int  # 期間全体の稼働日数
    total_seconds: float  # 稼働日数 × 標準労働時間
    actual_seconds: float  # 期間内の実績の合計
    overtime_seconds: float  # 実績 − (今日以前の稼働日数 × 標準労働時間)。マイナスあり
    estimate_seconds: int  # 期間内の見積りの合計
    estimate_day_count: int  # 見積りが記録された日の数(0なら見積り・GAPは`-`表示)
    gap_seconds: float  # 見積りのある日の (実績 − 見積り) の合計
    today: date  # 残業時間の基準にした今日(月別の内訳でも同じ日を使う)
    standard_seconds: int  # 1日の標準労働時間(秒)
    in_progress: bool  # 終了日が今日より後(まだ終わっていない期間)。残業ではなく過不足時間として扱う


@dataclass(frozen=True)
class MonthRow:
    """期間を月で分けた1行。期間の端の月は、期間に含まれる日だけで集計する。"""

    year: int
    month: int
    workday_count: int
    total_seconds: float
    actual_seconds: float
    overtime_seconds: float  # 実績 − (今日以前の稼働日数 × 標準労働時間)
    in_progress: bool  # その月の集計範囲の最終日が今日より後


@dataclass(frozen=True)
class RecentMonthsStats:
    """直近の月の平均・最大・最小。残業時間がマイナスの月は0として扱う。最大・最小が同値のときは古い月を採る。"""

    months: list[MonthRow]
    average_workday_count: float
    average_actual_seconds: float
    average_overtime_seconds: float  # マイナスの月は0として平均する
    raw_average_overtime_seconds: float  # マイナスを含めた実際の平均(ツールチップ用)
    has_negative: bool  # 残業時間がマイナスの月があるか
    max_month: MonthRow  # 残業時間(マイナスは0)が最大の月
    min_month: MonthRow  # 残業時間(マイナスは0)が最小の月


def is_workday(
    day: date,
    overrides: Mapping[date, bool],
    holidays: Mapping[date, str],
    workweek: frozenset[int] = DEFAULT_WORKWEEK,
) -> bool:
    """稼働日か。上書きがあればその値、無ければ曜日の既定に含まれ、かつ祝日でない日。"""
    if day in overrides:
        return overrides[day]
    return day.weekday() in workweek and day not in holidays


MAX_WORKDAY_SEARCH_DAYS = 366


def next_workday(
    start: date,
    step: int,
    overrides: Mapping[date, bool],
    holidays: Mapping[date, str],
    workweek: frozenset[int] = DEFAULT_WORKWEEK,
) -> date | None:
    """`start`の翌日(`step`が正)または前日(負)から1日ずつ進み、最初の稼働日を返す。1年以内に無ければ`None`。"""
    direction = 1 if step > 0 else -1
    for offset in range(1, MAX_WORKDAY_SEARCH_DAYS + 1):
        day = start + timedelta(days=direction * offset)
        if is_workday(day, overrides, holidays, workweek):
            return day
    return None


def validate_period(start: date, end: date) -> str | None:
    """期間の問題を警告文言で返す。問題が無ければ`None`。"""
    if start > end:
        return "開始日は終了日以前にしてください"
    if (end - start).days + 1 > MAX_PERIOD_DAYS:
        return f"期間は{MAX_PERIOD_DAYS}日以内にしてください"
    return None


def month_bounds(year: int, month: int) -> tuple[date, date]:
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def build_work_summary(
    *,
    start: date,
    end: date,
    today: date,
    standard_seconds: int,
    overrides: Mapping[date, bool],
    holidays: Mapping[date, str],
    estimates: Mapping[date, int],
    actuals: Mapping[date, float],
    workweek: frozenset[int] = DEFAULT_WORKWEEK,
) -> WorkSummary:
    message = validate_period(start, end)
    if message is not None:
        raise ValueError(message)
    rows = [
        WorkDayRow(
            day=day,
            is_workday=is_workday(day, overrides, holidays, workweek),
            estimate_seconds=estimates.get(day),
            actual_seconds=actuals.get(day, 0.0),
        )
        for day in (start + timedelta(days=offset) for offset in range((end - start).days + 1))
    ]
    workday_count = sum(row.is_workday for row in rows)
    # 月の途中でも目標と比べられるよう、残業時間は今日までの稼働日で計算する(未来の稼働日分は引かない)
    elapsed_workdays = sum(row.is_workday and row.day <= today for row in rows)
    actual_seconds = sum(row.actual_seconds for row in rows)
    estimated = [row for row in rows if row.estimate_seconds is not None]
    return WorkSummary(
        start=start,
        end=end,
        rows=rows,
        workday_count=workday_count,
        total_seconds=workday_count * standard_seconds,
        actual_seconds=actual_seconds,
        overtime_seconds=actual_seconds - elapsed_workdays * standard_seconds,
        estimate_seconds=sum(row.estimate_seconds or 0 for row in rows),
        estimate_day_count=len(estimated),
        gap_seconds=sum(row.actual_seconds - (row.estimate_seconds or 0) for row in estimated),
        today=today,
        standard_seconds=standard_seconds,
        in_progress=end > today,
    )


def monthly_breakdown(summary: WorkSummary) -> list[MonthRow]:
    """期間を月で分けて、稼働日数・合計・実績・残業時間を返す。月ごとの残業時間の和は、期間全体の残業時間と一致する。"""
    months: dict[tuple[int, int], list[WorkDayRow]] = {}
    for row in summary.rows:
        months.setdefault((row.day.year, row.day.month), []).append(row)
    result = []
    for (year, month), rows in months.items():
        workday_count = sum(row.is_workday for row in rows)
        elapsed_workdays = sum(row.is_workday and row.day <= summary.today for row in rows)
        actual_seconds = sum(row.actual_seconds for row in rows)
        result.append(
            MonthRow(
                year=year,
                month=month,
                workday_count=workday_count,
                total_seconds=workday_count * summary.standard_seconds,
                actual_seconds=actual_seconds,
                overtime_seconds=actual_seconds - elapsed_workdays * summary.standard_seconds,
                in_progress=rows[-1].day > summary.today,
            )
        )
    return result


@dataclass(frozen=True)
class OvertimeForecast:
    """今月ここまでのペースで月末まで続けた場合の残業時間の予測。"""

    elapsed_workdays: int  # 今日までの稼働日数
    remaining_workdays: int  # 今日より後の稼働日数
    actual_to_date_seconds: float  # 今日までの実績(休みの日の実績を含む)
    pace_seconds: float  # 1稼働日あたりの実績 = 今日までの実績 ÷ 今日までの稼働日数
    forecast_actual_seconds: float  # 月末の実績の予測 = 今日までの実績 + ペース × 残りの稼働日数
    total_seconds: float  # 月の合計(稼働日数 × 標準労働時間)
    overtime_seconds: float  # 月末の残業時間の予測 = 月末の実績の予測 − 合計


def forecast_month_overtime(month: WorkSummary) -> OvertimeForecast | None:
    """月の集計から、月末の残業時間を今月ここまでのペースで予測する。

    月が終わっている(まだ終わっていない月でない)・今日までの稼働日が無くペースが出せない場合は`None`。
    """
    if not month.in_progress:
        return None
    elapsed = sum(row.is_workday and row.day <= month.today for row in month.rows)
    if elapsed == 0:
        return None
    remaining = sum(row.is_workday and row.day > month.today for row in month.rows)
    actual_to_date = sum(row.actual_seconds for row in month.rows if row.day <= month.today)
    pace = actual_to_date / elapsed
    forecast_actual = actual_to_date + pace * remaining
    return OvertimeForecast(
        elapsed_workdays=elapsed,
        remaining_workdays=remaining,
        actual_to_date_seconds=actual_to_date,
        pace_seconds=pace,
        forecast_actual_seconds=forecast_actual,
        total_seconds=month.total_seconds,
        overtime_seconds=forecast_actual - month.total_seconds,
    )


def week_bounds(day: date, first_weekday: int) -> tuple[date, date]:
    """`day`を含む週の初日と最終日。`first_weekday`は週の始まりの曜日(`date.weekday()`の番号。月曜=0・日曜=6)。"""
    start = day - timedelta(days=(day.weekday() - first_weekday) % 7)
    return start, start + timedelta(days=6)


def weekly_overtime_target_seconds(
    target_hours: float, *, month_workday_count: int, week_workday_count: int
) -> float | None:
    """週の残業時間の目安。月の目標を、その月の稼働日数で日割りして週の稼働日数を掛ける。月に稼働日が無ければ`None`。"""
    if month_workday_count <= 0:
        return None
    return target_hours * 3600 / month_workday_count * week_workday_count


def day_overtime_seconds(row: WorkDayRow, standard_seconds: int, today: date) -> float | None:
    """その日の残業。稼働日は実績 − 標準労働時間、休みの日は実績そのもの。今日より後の日は`None`(まだ数えない)。"""
    if row.day > today:
        return None
    return row.actual_seconds - (standard_seconds if row.is_workday else 0)


def overtime_exceeds_target(overtime_seconds: float, target_hours: float) -> bool:
    """残業時間が目標を上回ったか(秒に丸めて比べ、ちょうどは上回りにしない)。"""
    return round(overtime_seconds) > round(target_hours * 3600)


def recent_complete_months(base: date, count: int = 3) -> list[tuple[int, int]]:
    """`base`が属する月より前の直近`count`か月の(年, 月)を古い順に返す(`base`の月は含めない)。"""
    index = base.year * 12 + (base.month - 1)
    result = []
    for offset in range(count, 0, -1):
        year, month_index = divmod(index - offset, 12)
        result.append((year, month_index + 1))
    return result


def recent_months_stats(months: list[MonthRow]) -> RecentMonthsStats | None:
    """月ごとの行から、稼働日数・実績・残業時間の平均と、残業時間の最大・最小の月を求める。"""
    if not months:
        return None
    count = len(months)

    def clamped(month: MonthRow) -> float:
        return max(month.overtime_seconds, 0.0)

    return RecentMonthsStats(
        months=months,
        average_workday_count=sum(m.workday_count for m in months) / count,
        average_actual_seconds=sum(m.actual_seconds for m in months) / count,
        average_overtime_seconds=sum(clamped(m) for m in months) / count,
        raw_average_overtime_seconds=sum(m.overtime_seconds for m in months) / count,
        has_negative=any(m.overtime_seconds < 0 for m in months),
        max_month=max(months, key=clamped),
        min_month=min(months, key=clamped),
    )


@dataclass(frozen=True)
class BreakdownRow:
    """週のアイテム別・カテゴリ別の1行。見積りの無い行は`estimate_seconds`・`gap_seconds`が`None`。"""

    key: str
    name: str
    estimate_seconds: int | None
    actual_seconds: float
    gap_seconds: float | None  # 見積りがあった日だけの (実績 − 見積り) の和


def build_breakdown(
    names: Mapping[str, str],
    estimates: Mapping[str, Mapping[date, int]],
    actuals: Mapping[str, Mapping[date, float]],
) -> list[BreakdownRow]:
    """キーごとの日別の見積り・実績から行を作る(実績の大きい順。同値は名前順)。"""
    rows: list[BreakdownRow] = []
    for key in {*estimates, *actuals}:
        key_estimates = estimates.get(key, {})
        key_actuals = actuals.get(key, {})
        rows.append(
            BreakdownRow(
                key=key,
                name=names.get(key, key),
                estimate_seconds=sum(key_estimates.values()) if key_estimates else None,
                actual_seconds=sum(key_actuals.values()),
                gap_seconds=(
                    sum(key_actuals.get(day, 0.0) - seconds for day, seconds in key_estimates.items())
                    if key_estimates
                    else None
                ),
            )
        )
    return sorted(rows, key=lambda row: (-row.actual_seconds, row.name))
