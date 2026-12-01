from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from todoapp.repository.config_repository import MAX_NEARBY_TASK_MINUTES, MAX_OVERTIME_TARGET_HOURS
from todoapp.ui.dialog_base import DialogMixin

_MAX_WORK_HOURS = 24.0


class SettingsDialog(DialogMixin):
    """アプリの設定ダイアログ。設定項目は`標準労働時間`・`残業時間の目標`・`スリープ検知`・`見積り超過の音`・`前後のタスクの表示範囲`。"""

    def __init__(
        self,
        get_standard_work_hours: Callable[[], float],
        get_overtime_target_hours: Callable[[], float],
        get_suspend_detection: Callable[[], bool],
        get_over_estimate_sound: Callable[[], bool],
        get_nearby_task_minutes: Callable[[], int],
        on_save: Callable[[float, float, bool, bool, int], None],
    ) -> None:
        self._get_standard_work_hours = get_standard_work_hours
        self._get_overtime_target_hours = get_overtime_target_hours
        self._get_suspend_detection = get_suspend_detection
        self._get_over_estimate_sound = get_over_estimate_sound
        self._get_nearby_task_minutes = get_nearby_task_minutes
        self._on_save = on_save

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-80 gap-2"):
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
            with ui.row().classes("w-full justify-end mt-2 gap-2"):
                ui.button("キャンセル", on_click=self.dialog.close).props("flat")
                ui.button("保存", on_click=self._save)

    def open(self) -> None:
        self._hours_input.value = self._get_standard_work_hours()
        self._overtime_input.value = self._get_overtime_target_hours()
        self._suspend_checkbox.value = self._get_suspend_detection()
        self._sound_checkbox.value = self._get_over_estimate_sound()
        self._nearby_input.value = self._get_nearby_task_minutes()
        self.dialog.open()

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
        self._on_save(
            float(value),
            float(overtime),
            bool(self._suspend_checkbox.value),
            bool(self._sound_checkbox.value),
            int(nearby),
        )
        self.dialog.close()
