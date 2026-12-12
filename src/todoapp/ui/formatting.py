from __future__ import annotations

from datetime import date, datetime, timedelta

from todoapp.domain.models import REPEATING_SCHEDULES, NthWeekday, ScheduleType, TodoItem, next_due_dates
from todoapp.domain.service import GroupSummary

SCHEDULE_LABELS = {
    "daily": "毎日",
    "weekly": "週次",
    "monthly": "月次",
    "one_time": "当日",
    "undecided": "未定",
}


# 完了したアイテムの表示(取り消し線とグレーのフォント)。画面をまたいで共通にする
DONE_TEXT_CLASSES = "line-through text-gray-400"
DONE_FILTER_LABELS = {"active": "未完了のみ", "all": "すべて", "done": "完了のみ", "skipped": "スキップのみ"}
# スキップしたアイテムの表示(グレーのフォント。完了の取り消し線とは区別する)
SKIPPED_TEXT_CLASSES = "text-gray-400"


def format_duration(seconds: float) -> str:
    total_seconds = max(int(seconds), 0)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_hhmm(seconds: float) -> str:
    """時分(HH:MM)で表す。秒は四捨五入(30秒で繰り上げ)して分にする。"""
    total_minutes = (max(int(seconds), 0) + 30) // 60
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours:02d}:{minutes:02d}"


def format_signed_hhmm(seconds: float) -> str:
    """符号付きの時分(`+01:30`/`-00:45`)。分に丸めて0なら符号を付けない。"""
    total_minutes = (abs(round(seconds)) + 30) // 60
    if total_minutes == 0:
        return "00:00"
    hours, minutes = divmod(total_minutes, 60)
    return f"{'+' if seconds > 0 else '-'}{hours:02d}:{minutes:02d}"


def estimate_to_hours_minutes(estimate_hours: float) -> tuple[int, int]:
    """見積り(時間の小数)を、分単位に丸めた(時間, 分)に分ける。"""
    total_minutes = max(round(estimate_hours * 60), 0)
    hours, minutes = divmod(total_minutes, 60)
    return hours, minutes


def hours_minutes_to_estimate(hours: float, minutes: float) -> float:
    """時間(小数可)と分を、分単位に丸めた見積り(時間の小数)に変換する。"""
    total_minutes = max(round(hours * 60 + minutes), 0)
    return total_minutes / 60


def format_estimate(estimate_hours: float) -> str:
    hours, minutes = estimate_to_hours_minutes(estimate_hours)
    if hours and minutes:
        return f"{hours}時間{minutes}分"
    if hours:
        return f"{hours}時間"
    return f"{minutes}分"


def format_estimate_cell(estimate_seconds: float | None, today_estimate_seconds: float | None) -> str:
    """集計画面の見積り欄。本日だけの限定見積りがあれば括弧書きで併記する。"""
    text = format_duration(estimate_seconds) if estimate_seconds is not None else "-"
    if today_estimate_seconds is None:
        return text
    return f"{text} ({format_duration(today_estimate_seconds)})"


def format_work_balance(standard_work_hours: float, planned_seconds: float) -> tuple[str, bool]:
    """標準労働時間から本日の見積り合計を引いた残りの表示と、超過したか(ちょうどは超過にしない)を返す。"""
    balance_seconds = round(standard_work_hours * 3600) - round(planned_seconds)
    text = format_estimate(abs(balance_seconds) / 3600)
    if balance_seconds < 0:
        return f"超過 {text}", True
    return f"残り {text}", False


def format_projected_end(now: datetime, remaining_seconds: float) -> str:
    """今日の残りを全部行った場合の終了予定時刻の表示。日をまたぐ場合は`翌`を付ける(分未満は四捨五入)。"""
    end = now + timedelta(seconds=round(remaining_seconds / 60) * 60)
    prefix = "" if end.date() == now.date() else "翌" if (end.date() - now.date()).days == 1 else f"{(end.date() - now.date()).days}日後 "
    return f"終了予定 {prefix}{end:%H:%M}"


def format_gap(gap_seconds: float | None) -> str:
    """見積りとのズレ(累積経過時間 - 見積り)を符号付きのHH:MM:SSにする。ズレが無ければ`-`。"""
    if gap_seconds is None:
        return "-"
    rounded = round(gap_seconds)
    if rounded == 0:
        return format_duration(0)
    return f"{'+' if rounded > 0 else '-'}{format_duration(abs(rounded))}"


_GAP_OVER_RGB = "229, 57, 53"
_GAP_UNDER_RGB = "30, 136, 229"
_GAP_MIN_ALPHA = 0.08
_GAP_ALPHA_RANGE = 0.52


def gap_background(gap_seconds: float | None, estimate_seconds: float | None) -> str | None:
    """GAPの背景色。超過は赤、余りは青で、見積りに対するズレの比率が大きいほど濃い(±100%で最大)。"""
    if gap_seconds is None or not estimate_seconds or round(gap_seconds) == 0:
        return None
    ratio = min(abs(gap_seconds) / estimate_seconds, 1.0)
    alpha = round(_GAP_MIN_ALPHA + _GAP_ALPHA_RANGE * ratio, 3)
    rgb = _GAP_OVER_RGB if gap_seconds > 0 else _GAP_UNDER_RGB
    return f"rgba({rgb}, {alpha})"


WEEKDAY_LABELS = ("月", "火", "水", "木", "金", "土", "日")


def format_weekday(day: date) -> str:
    """日付の曜日を`(月)`の形式で返す。"""
    return f"({WEEKDAY_LABELS[day.weekday()]})"


WEEKDAY_NAMES = "月火水木金土日"


def nth_weekday_label(nth_weekday: NthWeekday) -> str:
    nth = "最終" if nth_weekday.nth == -1 else f"第{nth_weekday.nth}"
    return f"{nth}{WEEKDAY_NAMES[nth_weekday.weekday]}曜"


def schedule_label(item: TodoItem) -> str:
    """スケジュールのバッジ・列の文言。間隔1・日付指定は従来どおり(毎日・週次・月次)。"""
    base = SCHEDULE_LABELS[item.schedule_type.value]
    interval = item.interval
    if item.schedule_type is ScheduleType.DAILY and interval > 1:
        return "隔日" if interval == 2 else f"{interval}日おき"
    if item.schedule_type is ScheduleType.WEEKLY and interval > 1:
        return "隔週" if interval == 2 else f"{interval}週おき"
    if item.schedule_type is ScheduleType.MONTHLY:
        parts = []
        if interval > 1:
            parts.append(f"{interval}か月おき")
        if item.nth_weekday is not None:
            parts.append(nth_weekday_label(item.nth_weekday))
        return " ".join(parts) if parts else base
    return base


def format_next_dates(days: list[date]) -> str:
    """次の対象日の表示文言。無ければ`なし`。"""
    text = "・".join(f"{day.strftime('%m/%d')}{format_weekday(day)}" for day in days)
    return f"次の対象日: {text}" if days else "次の対象日: なし"


def next_due_text(item: TodoItem, today: date) -> str | None:
    """スケジュールのバッジのマウスオーバー用。繰り返し以外と、間隔1の毎日(常に対象)は出さない。"""
    if item.schedule_type not in REPEATING_SCHEDULES or (item.schedule_type is ScheduleType.DAILY and item.interval < 2):
        return None
    return format_next_dates(next_due_dates(item, today, 3))


def carried_badge_text(item: TodoItem) -> str | None:
    """繰り越したアイテムのバッジ文言。当日以外(繰越後にスケジュールを変えた場合)は表示しない。"""
    if item.carried_from is None or item.schedule_type is not ScheduleType.ONE_TIME:
        return None
    return f"繰越 {item.carried_from.strftime('%m/%d')}〜"


def end_date_text(item: TodoItem) -> str:
    """編集一覧の`終了日`列の文言。繰り返し以外・未設定は`-`。"""
    if item.end_date is None or item.schedule_type not in REPEATING_SCHEDULES:
        return "-"
    return item.end_date.strftime("%m/%d")


def format_group_remaining(summary: GroupSummary) -> tuple[str, bool]:
    """グループの`残り`の表示文言と、超過しているか(ちょうどは超過にしない)。見積りが無ければ`-`。"""
    remaining = summary.remaining_seconds
    if remaining is None:
        return "-", False
    over = round(remaining) < 0
    text = f"超過 {format_duration(abs(remaining))}" if over else format_duration(remaining)
    if summary.over_count > 0:
        text += f"(超過 {summary.over_count}件)"
    return text, over


def format_group_summary(summary: GroupSummary) -> str:
    """グループの合計を1行にする(バッジのツールチップ・編集一覧の合計行用)。"""
    estimate = format_duration(summary.estimate_seconds) if summary.estimate_seconds is not None else "-"
    remaining, _ = format_group_remaining(summary)
    return f"見積り {estimate} / 累積 {format_duration(summary.cumulative_seconds)} / 残り {remaining}"


def format_group_tooltip(path_summaries: list[GroupSummary]) -> str:
    """バッジのツールチップ。1段ならグループ名と合計、2段以上ならパスと各段の合計。"""
    if len(path_summaries) == 1:
        only = path_summaries[0]
        return f"{only.group.name}\n{format_group_summary(only)}"
    lines = [" / ".join(s.group.name for s in path_summaries)]
    lines.extend(f"{s.group.name}: {format_group_summary(s)}" for s in path_summaries)
    return "\n".join(lines)
