from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from nicegui import ui

from todoapp.domain.models import (
    INTERRUPT_KIND_MAX_LENGTH,
    INTERRUPT_KINDS_MAX_COUNT,
    BreakRule,
    validate_break_rule,
    validate_interrupt_kinds,
)
from todoapp.repository.config_repository import MAX_NEARBY_TASK_MINUTES, MAX_OVERTIME_TARGET_HOURS
from todoapp.ui.dialog_base import DialogMixin

_MAX_WORK_HOURS = 24.0


@dataclass
class _KindRow:
    """割り込みの種類の1行。`original`は開いたときの名前(追加した行は`None`)で、名前の変更を記録へ反映するのに使う。"""

    original: str | None
    value: str


class SettingsDialog(DialogMixin):
    """アプリの設定ダイアログ。設定項目は`標準労働時間`・`残業時間の目標`・`スリープ検知`・`見積り超過の音`・
    `繰越の提案`・`前後のタスクの表示範囲`・`割り込みの種類`。"""

    def __init__(
        self,
        get_standard_work_hours: Callable[[], float],
        get_overtime_target_hours: Callable[[], float],
        get_suspend_detection: Callable[[], bool],
        get_over_estimate_sound: Callable[[], bool],
        get_carry_over_proposal: Callable[[], bool],
        get_nearby_task_minutes: Callable[[], int],
        get_interrupt_kinds: Callable[[], list[str]],
        get_break_rule: Callable[[], BreakRule],
        on_save: Callable[[float, float, bool, bool, bool, int, BreakRule, list[str], dict[str, str]], None],
    ) -> None:
        self._get_standard_work_hours = get_standard_work_hours
        self._get_overtime_target_hours = get_overtime_target_hours
        self._get_suspend_detection = get_suspend_detection
        self._get_over_estimate_sound = get_over_estimate_sound
        self._get_carry_over_proposal = get_carry_over_proposal
        self._get_nearby_task_minutes = get_nearby_task_minutes
        self._get_interrupt_kinds = get_interrupt_kinds
        self._get_break_rule = get_break_rule
        self._on_save = on_save
        self._kind_rows: list[_KindRow] = []

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("設定").classes("text-lg font-bold")
            self._hours_input = ui.number(
                label="標準労働時間(時間)", min=0.1, max=_MAX_WORK_HOURS, step=0.1, format="%.1f"
            ).classes("w-full")
            self._overtime_input = (
                ui.number(label="残業時間の目標(時間)", min=0, max=MAX_OVERTIME_TARGET_HOURS, step=1, format="%.1f")
                .classes("w-full")
                .mark("settings-overtime")
            )
            self._suspend_checkbox = ui.checkbox("スリープ検知(処理が長く止まったら実行を停止)").mark("settings-suspend")
            self._sound_checkbox = ui.checkbox("見積り超過のとき音を鳴らす").mark("settings-sound")
            self._proposal_checkbox = ui.checkbox("前日までの未完了を繰越として提案する").mark("settings-proposal")
            self._nearby_input = (
                ui.number(
                    label="実行記録の追加で前後のタスクを表示する範囲(分。0で非表示)",
                    min=0,
                    max=MAX_NEARBY_TASK_MINUTES,
                    step=5,
                    precision=0,
                )
                .classes("w-full")
                .mark("settings-nearby")
            )
            ui.label("休憩").classes("text-sm font-bold text-gray-600 mt-2")
            ui.label("作業時間が基準を超えたら、終了予定にそのぶんの休憩を見込みます").classes("text-xs text-gray-500")
            with ui.row().classes("w-full no-wrap gap-2"):
                self._break_short_hours = self._break_input("基準1(時間)", 0.5, "settings-break-short-hours", 1)
                self._break_short_minutes = self._break_input("基準1を超えたら休む(分)", 5, "settings-break-short-minutes", 0)
            with ui.row().classes("w-full no-wrap gap-2"):
                self._break_long_hours = self._break_input("基準2(時間)", 0.5, "settings-break-long-hours", 1)
                self._break_long_minutes = self._break_input("基準2を超えたら休む(分)", 5, "settings-break-long-minutes", 0)
            ui.label("割り込みの種類").classes("text-sm font-bold text-gray-600 mt-2")
            ui.label("並び順は割り振りのボタン・集計の順。名前を変えると、その種類の記録も揃えます").classes(
                "text-xs text-gray-500"
            )
            self._kinds_column = ui.column().classes("w-full gap-0")
            self._add_kind_button = (
                ui.button("種類を追加", icon="add", on_click=self._add_kind)
                .props("flat dense")
                .classes("self-start")
                .mark("settings-kind-add")
            )
            with ui.row().classes("w-full justify-end mt-2 gap-2"):
                ui.button("キャンセル", on_click=self.dialog.close).props("flat")
                ui.button("保存", on_click=self._save)

    @staticmethod
    def _break_input(label: str, step: float, mark: str, precision: int) -> ui.number:
        return ui.number(label=label, min=0, step=step, precision=precision).classes("grow w-0").mark(mark)

    def open(self) -> None:
        rule = self._get_break_rule()
        self._break_short_hours.value = rule.short_threshold_hours
        self._break_long_hours.value = rule.long_threshold_hours
        self._break_short_minutes.value = rule.short_break_minutes
        self._break_long_minutes.value = rule.long_break_minutes
        self._hours_input.value = self._get_standard_work_hours()
        self._overtime_input.value = self._get_overtime_target_hours()
        self._suspend_checkbox.value = self._get_suspend_detection()
        self._sound_checkbox.value = self._get_over_estimate_sound()
        self._proposal_checkbox.value = self._get_carry_over_proposal()
        self._nearby_input.value = self._get_nearby_task_minutes()
        self._kind_rows = [_KindRow(kind, kind) for kind in self._get_interrupt_kinds()]
        self._render_kinds()
        self.dialog.open()

    def _render_kinds(self) -> None:
        self._kinds_column.clear()
        last = len(self._kind_rows) - 1
        with self._kinds_column:
            for index, row in enumerate(self._kind_rows):
                with ui.row().classes("w-full items-center no-wrap gap-0"):
                    ui.input(
                        value=row.value, on_change=lambda e, r=row: setattr(r, "value", e.value or "")
                    ).props(f"dense maxlength={INTERRUPT_KIND_MAX_LENGTH}").classes("grow").mark(f"settings-kind-{index}")
                    ui.button(icon="arrow_upward", on_click=lambda i=index: self._move_kind(i, -1)).props(
                        f"flat dense round size=sm {'disable' if index == 0 else ''}"
                    ).mark(f"settings-kind-up-{index}")
                    ui.button(icon="arrow_downward", on_click=lambda i=index: self._move_kind(i, 1)).props(
                        f"flat dense round size=sm {'disable' if index == last else ''}"
                    ).mark(f"settings-kind-down-{index}")
                    ui.button(icon="delete", on_click=lambda i=index: self._delete_kind(i)).props(
                        f"flat dense round size=sm {'disable' if last == 0 else ''}"
                    ).mark(f"settings-kind-delete-{index}").tooltip("削除(記録は名前のまま残ります)")
        self._add_kind_button.set_enabled(len(self._kind_rows) < INTERRUPT_KINDS_MAX_COUNT)

    def _add_kind(self) -> None:
        self._kind_rows.append(_KindRow(None, ""))
        self._render_kinds()

    def _move_kind(self, index: int, step: int) -> None:
        target = index + step
        if 0 <= target < len(self._kind_rows):
            rows = self._kind_rows
            rows[index], rows[target] = rows[target], rows[index]
            self._render_kinds()

    def _delete_kind(self, index: int) -> None:
        if len(self._kind_rows) > 1:
            del self._kind_rows[index]
            self._render_kinds()

    def _save(self) -> None:
        value = self._hours_input.value
        if value is None or not 0 < value <= _MAX_WORK_HOURS:
            ui.notify(f"0より大きく{_MAX_WORK_HOURS:g}以下で入力してください", type="warning")
            return
        overtime = self._overtime_input.value
        if overtime is None or not 0 <= overtime <= MAX_OVERTIME_TARGET_HOURS:
            ui.notify(f"0以上{MAX_OVERTIME_TARGET_HOURS:g}以下で入力してください", type="warning")
            return
        nearby = self._nearby_input.value
        if nearby is None or not 0 <= nearby <= MAX_NEARBY_TASK_MINUTES:
            ui.notify(f"前後のタスクの範囲は0以上{MAX_NEARBY_TASK_MINUTES}以下で入力してください", type="warning")
            return
        fields = (self._break_short_hours, self._break_long_hours, self._break_short_minutes, self._break_long_minutes)
        if any(field.value is None for field in fields):
            ui.notify("休憩の欄に数字を入れてください", type="warning")
            return
        break_rule = BreakRule(
            float(self._break_short_hours.value),
            float(self._break_long_hours.value),
            int(self._break_short_minutes.value),
            int(self._break_long_minutes.value),
        )
        break_error = validate_break_rule(break_rule)
        if break_error is not None:
            ui.notify(break_error, type="warning")
            return
        kinds = [row.value.strip() for row in self._kind_rows]
        error = validate_interrupt_kinds(kinds)
        if error is not None:
            ui.notify(error, type="warning")
            return
        renames = {
            row.original: kind
            for row, kind in zip(self._kind_rows, kinds, strict=True)
            if row.original is not None and row.original != kind
        }
        self._on_save(
            float(value),
            float(overtime),
            bool(self._suspend_checkbox.value),
            bool(self._sound_checkbox.value),
            bool(self._proposal_checkbox.value),
            int(nearby),
            break_rule,
            kinds,
            renames,
        )
        self.dialog.close()
