from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from todoapp.domain.models import DEFAULT_BREAK_RULE, DEFAULT_INTERRUPT_KINDS, BreakRule, validate_break_rule
from todoapp.repository.safe_io import atomic_write_text, quarantine

Theme = Literal["auto", "light", "dark"]
WeekStart = Literal["sunday", "monday"]

DEFAULT_CONFIG_PATH = Path.home() / ".todoapp" / "config.json"
DEFAULT_STANDARD_WORK_HOURS = 8.0
DEFAULT_OVERTIME_TARGET_HOURS = 20.0
MAX_OVERTIME_TARGET_HOURS = 744.0  # 31日×24時間
DEFAULT_NEARBY_TASK_MINUTES = 30
MAX_NEARBY_TASK_MINUTES = 1440  # 1日
_BREAK_RULE_KEYS = ("break_short_threshold_hours", "break_long_threshold_hours", "break_short_minutes", "break_long_minutes")

def _parse_theme(value: Any) -> Theme:
    if value == "light":
        return "light"
    if value == "dark":
        return "dark"
    return "auto"


def _parse_week_start(value: Any) -> WeekStart:
    if value == "monday":
        return "monday"
    return "sunday"


def _parse_standard_work_hours(value: Any) -> float:
    # boolはintのサブクラスのため、数値として扱わないよう先に除外する
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        return DEFAULT_STANDARD_WORK_HOURS
    return float(value)


def _parse_overtime_target_hours(value: Any) -> float:
    # boolはintのサブクラスのため、数値として扱わないよう先に除外する。0は有効(残業なしを目標にする)
    if isinstance(value, bool) or not isinstance(value, int | float):
        return DEFAULT_OVERTIME_TARGET_HOURS
    if not 0 <= value <= MAX_OVERTIME_TARGET_HOURS:
        return DEFAULT_OVERTIME_TARGET_HOURS
    return float(value)


def _parse_break_rule(raw: dict[str, Any]) -> BreakRule:
    """休憩の決まり。4項目のどれかが無い・不正、または組み合わせが不正なときは全て既定に戻す。"""
    values: list[float] = []
    for key in _BREAK_RULE_KEYS:
        value = raw.get(key)
        if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
            return DEFAULT_BREAK_RULE
        values.append(float(value))
    if values[2] != int(values[2]) or values[3] != int(values[3]):
        return DEFAULT_BREAK_RULE
    rule = BreakRule(values[0], values[1], int(values[2]), int(values[3]))
    return DEFAULT_BREAK_RULE if validate_break_rule(rule) is not None else rule


def _parse_suspend_detection(value: Any) -> bool:
    return value is True


def _parse_over_estimate_sound(value: Any) -> bool:
    # 既定は有効。明示的にFalseのときだけ無効にする
    return value is not False


def _parse_carry_over_proposal(value: Any) -> bool:
    # 既定は有効。明示的にFalseのときだけ無効にする
    return value is not False


def _parse_nearby_task_minutes(value: Any) -> int:
    # boolはintのサブクラスのため除外する。0は有効(前後のタスクを表示しない)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_NEARBY_TASK_MINUTES:
        return DEFAULT_NEARBY_TASK_MINUTES
    return value


def _parse_interrupt_kinds(value: Any) -> list[str]:
    # 空配列・空文字・文字列以外・重複を含む場合は、設定が壊れているとみなして既定に戻す
    valid = (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(kind, str) and kind.strip() for kind in value)
        and len(set(value)) == len(value)
    )
    return [kind.strip() for kind in value] if valid else list(DEFAULT_INTERRUPT_KINDS)


def theme_to_dark_mode_value(theme: Theme) -> bool | None:
    if theme == "light":
        return False
    if theme == "dark":
        return True
    return None


def dark_mode_value_to_theme(value: bool | None) -> Theme:
    if value is False:
        return "light"
    if value is True:
        return "dark"
    return "auto"


@dataclass
class AppConfig:
    theme: Theme = "auto"
    week_start: WeekStart = "sunday"
    standard_work_hours: float = DEFAULT_STANDARD_WORK_HOURS  # 1日の標準労働時間(時間)
    overtime_target_hours: float = DEFAULT_OVERTIME_TARGET_HOURS  # 月の残業時間の目標(時間)
    suspend_detection: bool = False  # スリープ等で処理が止まった場合に実行を停止するか
    over_estimate_sound: bool = True  # 見積り超過の通知で音を鳴らすか
    carry_over_proposal: bool = True  # 前日までの未完了を、起動時・日付変更時に繰越として提案するか
    nearby_task_minutes: int = DEFAULT_NEARBY_TASK_MINUTES  # 実行記録の追加で、前後に表示するタスクの範囲(分。0で表示しない)
    break_rule: BreakRule = DEFAULT_BREAK_RULE  # 休憩の必要最低時間の決まり(終了予定の計算に使う)
    interrupt_kinds: list[str] = field(default_factory=lambda: list(DEFAULT_INTERRUPT_KINDS))  # 割り込みの種類(編集画面は別途)


class ConfigRepository:
    def __init__(self, path: Path = DEFAULT_CONFIG_PATH) -> None:
        self._path = path

    def load(self) -> AppConfig:
        if not self._path.exists():
            return AppConfig()
        try:
            raw: dict[str, Any] = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("config must be an object")
        except ValueError:
            quarantine(self._path)
            return AppConfig()
        return AppConfig(
            theme=_parse_theme(raw.get("theme")),
            week_start=_parse_week_start(raw.get("week_start")),
            standard_work_hours=_parse_standard_work_hours(raw.get("standard_work_hours")),
            overtime_target_hours=_parse_overtime_target_hours(raw.get("overtime_target_hours")),
            suspend_detection=_parse_suspend_detection(raw.get("suspend_detection")),
            over_estimate_sound=_parse_over_estimate_sound(raw.get("over_estimate_sound")),
            carry_over_proposal=_parse_carry_over_proposal(raw.get("carry_over_proposal")),
            nearby_task_minutes=_parse_nearby_task_minutes(raw.get("nearby_task_minutes")),
            break_rule=_parse_break_rule(raw),
            interrupt_kinds=_parse_interrupt_kinds(raw.get("interrupt_kinds")),
        )

    def save(self, config: AppConfig) -> None:
        payload = {
            "theme": config.theme,
            "week_start": config.week_start,
            "standard_work_hours": config.standard_work_hours,
            "overtime_target_hours": config.overtime_target_hours,
            "suspend_detection": config.suspend_detection,
            "over_estimate_sound": config.over_estimate_sound,
            "carry_over_proposal": config.carry_over_proposal,
            "nearby_task_minutes": config.nearby_task_minutes,
            "break_short_threshold_hours": config.break_rule.short_threshold_hours,
            "break_long_threshold_hours": config.break_rule.long_threshold_hours,
            "break_short_minutes": config.break_rule.short_break_minutes,
            "break_long_minutes": config.break_rule.long_break_minutes,
            "interrupt_kinds": config.interrupt_kinds,
        }
        atomic_write_text(self._path, json.dumps(payload, ensure_ascii=False, indent=2))
