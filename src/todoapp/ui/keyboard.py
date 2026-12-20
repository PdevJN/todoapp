from __future__ import annotations

from collections.abc import Callable

from nicegui import ui
from nicegui.events import KeyEventArguments

from todoapp.domain.service import TodoService
from todoapp.ui.app_state import AppState, Screen

# KeyboardControllerが処理するキー。ネイティブウィンドウ(WKWebView)では、フォーカス先が無い状態で
# 押されたキーを誰も処理しないとシステム警告音が鳴るため、main.pyがこれらをpreventDefault()する。
# キー操作を追加したら、ここにも追加すること(test_keyboard.pyが登録漏れを検出する)
SHORTCUT_KEYS = [
    "Escape", "Enter", "Backspace", "Delete", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
    "e", "c", "d", "S", "r", "R", "l", "L", "a", "g", "G", "T", "o", "u", "i", "j", "k", "w",
]  # fmt: skip


class KeyboardController:
    def __init__(
        self,
        service: TodoService,
        state: AppState,
        *,
        is_dialog_open: Callable[[], bool],
        is_log_open: Callable[[], bool],
        is_category_list_open: Callable[[], bool],
        is_group_list_open: Callable[[], bool],
        is_non_category_dialog_open: Callable[[], bool],
        open_edit_dialog: Callable[[str], None],
        open_log_dialog: Callable[[], None],
        open_calendar_view: Callable[[], None],
        open_record_edit_dialog: Callable[[str], None],
        open_category_list: Callable[[], None],
        open_group_list: Callable[[], None],
        open_group_pick: Callable[[], None],
        open_category_edit_dialog: Callable[[str], None],
        open_group_edit_dialog: Callable[[str], None],
        open_category_summary: Callable[[], None],
        open_settings: Callable[[], None],
        open_workday_settings: Callable[[], None],
        open_link_templates: Callable[[], None],
        toggle_interrupt: Callable[[], None],
        shift_view_date: Callable[[int], None],
        shift_log_date: Callable[[int], None],
        step_view_workday: Callable[[int], None],
        step_log_workday: Callable[[int], None],
        is_summary_date_active: Callable[[], bool],
        is_work_week_active: Callable[[], bool],
        toggle_work_off_days: Callable[[], None],
        is_edit_form_active: Callable[[], bool],
        toggle_estimate_unit: Callable[[], None],
        shift_summary_date: Callable[[int], None],
        step_summary_workday: Callable[[int], None],
        toggle_done_selected_items: Callable[[], None],
        skip_selected_items: Callable[[], None],
        carry_over_selected_items: Callable[[], None],
        open_carry_over_dialog: Callable[[], None],
        delete_selected_items: Callable[[], None],
        delete_selected_records: Callable[[], None],
        delete_selected_categories: Callable[[], None],
        delete_selected_groups: Callable[[], None],
        undo: Callable[[], None],
        redo: Callable[[], None],
        select_all_main_items: Callable[[], None],
        select_all_list_items: Callable[[], None],
        select_all_records: Callable[[], None],
        select_all_categories: Callable[[], None],
        select_all_groups: Callable[[], None],
        is_main_select_all_active: Callable[[], bool],
        clear_main_select_all: Callable[[], None],
        has_list_selection: Callable[[], bool],
        clear_list_selection: Callable[[], None],
        has_category_selection: Callable[[], bool],
        clear_category_selection: Callable[[], None],
        has_group_selection: Callable[[], bool],
        clear_group_selection: Callable[[], None],
        close_group_list: Callable[[], None],
        close_category_list: Callable[[], None],
        move_main_selection: Callable[[int], None],
        move_list_selection: Callable[[int], None],
        move_log_selection: Callable[[int], None],
        move_category_selection: Callable[[int], None],
        move_group_selection: Callable[[int], None],
        refresh_all: Callable[[], None],
    ) -> None:
        self._service = service
        self._state = state
        self._is_dialog_open = is_dialog_open
        self._is_log_open = is_log_open
        self._is_category_list_open = is_category_list_open
        self._is_group_list_open = is_group_list_open
        self._is_non_category_dialog_open = is_non_category_dialog_open
        self._open_edit_dialog = open_edit_dialog
        self._open_log_dialog = open_log_dialog
        self._open_calendar_view = open_calendar_view
        self._open_record_edit_dialog = open_record_edit_dialog
        self._open_category_list = open_category_list
        self._open_group_list = open_group_list
        self._open_group_pick = open_group_pick
        self._open_category_edit_dialog = open_category_edit_dialog
        self._open_group_edit_dialog = open_group_edit_dialog
        self._open_category_summary = open_category_summary
        self._open_settings = open_settings
        self._open_workday_settings = open_workday_settings
        self._open_link_templates = open_link_templates
        self._toggle_interrupt = toggle_interrupt
        self._shift_view_date = shift_view_date
        self._shift_log_date = shift_log_date
        self._step_view_workday = step_view_workday
        self._step_log_workday = step_log_workday
        self._is_summary_date_active = is_summary_date_active
        self._is_work_week_active = is_work_week_active
        self._toggle_work_off_days = toggle_work_off_days
        self._is_edit_form_active = is_edit_form_active
        self._toggle_estimate_unit = toggle_estimate_unit
        self._shift_summary_date = shift_summary_date
        self._step_summary_workday = step_summary_workday
        self._toggle_done_selected_items = toggle_done_selected_items
        self._skip_selected_items = skip_selected_items
        self._carry_over_selected_items = carry_over_selected_items
        self._open_carry_over_dialog = open_carry_over_dialog
        self._delete_selected_items = delete_selected_items
        self._delete_selected_records = delete_selected_records
        self._delete_selected_categories = delete_selected_categories
        self._delete_selected_groups = delete_selected_groups
        self._undo = undo
        self._redo = redo
        self._select_all_main_items = select_all_main_items
        self._select_all_list_items = select_all_list_items
        self._select_all_records = select_all_records
        self._select_all_categories = select_all_categories
        self._select_all_groups = select_all_groups
        self._is_main_select_all_active = is_main_select_all_active
        self._clear_main_select_all = clear_main_select_all
        self._has_list_selection = has_list_selection
        self._clear_list_selection = clear_list_selection
        self._has_category_selection = has_category_selection
        self._clear_category_selection = clear_category_selection
        self._has_group_selection = has_group_selection
        self._clear_group_selection = clear_group_selection
        self._close_group_list = close_group_list
        self._close_category_list = close_category_list
        self._move_main_selection = move_main_selection
        self._move_list_selection = move_list_selection
        self._move_log_selection = move_log_selection
        self._move_category_selection = move_category_selection
        self._move_group_selection = move_group_selection
        self._refresh_all = refresh_all

    def build(self) -> None:
        ui.keyboard(on_key=self._on_key)

    def _on_key(self, e: KeyEventArguments) -> None:
        if not e.action.keydown or e.action.repeat:
            return

        # option(Alt)だけを押すたびに、稼働集計の週表示で休みの日の行を表示/非表示にする(押している間だけではなく固定で切り替わる)。
        # 文字入力の修飾に使うoptionと区別するため、他の修飾キーが付いていないAlt単独のキーダウンだけを受ける
        # アイテムの編集フォームを開いている間は、見積りの単位(分・時間)を切り替える
        if e.key == "Alt":
            if not (e.modifiers.shift or e.modifiers.ctrl or e.modifiers.meta):
                if self._is_edit_form_active():
                    self._toggle_estimate_unit()
                elif self._is_work_week_active():
                    self._toggle_work_off_days()
            return

        if e.key.escape:
            if self._is_category_list_open():
                if self._has_category_selection():
                    self._clear_category_selection()
                    self._refresh_all()
                else:
                    self._close_category_list()
                return
            if self._is_group_list_open():
                if self._has_group_selection():
                    self._clear_group_selection()
                    self._refresh_all()
                else:
                    self._close_group_list()
                return
            if self._is_dialog_open():
                return
            if self._state.screen is Screen.MAIN:
                if self._is_main_select_all_active():
                    self._clear_main_select_all()
                    return
                if self._state.selected_item_id is not None or self._state.selected_item_ids:
                    self._state.select(None)
                    self._state.select_items(set())
                    self._refresh_all()
                    return
            elif self._state.screen is Screen.LIST:
                if self._has_list_selection():
                    self._clear_list_selection()
                    self._refresh_all()
                    return
            self._state.toggle_screen()
            self._refresh_all()
            return

        if e.key.arrow_up or e.key.arrow_down or e.key == "j" or e.key == "k":
            delta = 1 if (e.key.arrow_down or e.key == "j") else -1
            if self._is_category_list_open():
                self._move_category_selection(delta)
            elif self._is_group_list_open():
                self._move_group_selection(delta)
            elif self._is_log_open():
                self._move_log_selection(delta)
            elif self._is_dialog_open():
                return
            elif self._state.screen is Screen.LIST:
                self._move_list_selection(delta)
            else:
                self._move_main_selection(delta)
            return

        if e.key.arrow_left or e.key.arrow_right:
            direction = 1 if e.key.arrow_right else -1
            plain = not (e.modifiers.shift or e.modifiers.ctrl or e.modifiers.meta or e.modifiers.alt)
            # ←/→は未稼働日(土日祝・稼働日の格子でオフにした日)を飛ばし、Shiftを押しながらだと全日を1日ずつ移動する。
            # 作業ログ表示中は作業ログの表示日、集計画面で日付を持つタブ(カテゴリ別・アイテム別・割り込み別)の
            # 表示中は集計画面の表示日、そうでなければメイン画面の表示日を切り替える
            if self._is_summary_date_active():
                if plain:
                    self._step_summary_workday(direction)
                elif e.modifiers.shift:
                    self._shift_summary_date(direction)
            elif self._is_log_open():
                if plain:
                    self._step_log_workday(direction)
                elif e.modifiers.shift:
                    self._shift_log_date(direction)
            elif self._state.screen is Screen.MAIN and not self._is_dialog_open():
                if plain:
                    self._step_view_workday(direction)
                elif e.modifiers.shift:
                    self._shift_view_date(direction)
            return

        item_id = self._state.selected_item_id

        if e.key.enter:
            # ダイアログ(作業ログ等)にはフォーカス可能な入力欄が無い行もあり、
            # その場合はキーがどこにもフォーカスされずここまで届いてしまう。
            # ダイアログ表示中はメインパネルのアイテム実行トグルを抑制する
            if item_id is not None and not self._is_dialog_open() and not self._state.is_read_only_view:
                self._service.toggle_execution(item_id)
                self._refresh_all()
            return

        if e.key == "e":
            if self._is_category_list_open() and self._state.selected_category_id is not None:
                self._open_category_edit_dialog(self._state.selected_category_id)
            elif self._is_group_list_open() and self._state.selected_group_id is not None:
                self._open_group_edit_dialog(self._state.selected_group_id)
            elif self._is_log_open() and self._state.selected_record_id is not None:
                self._open_record_edit_dialog(self._state.selected_record_id)
            elif item_id is not None and not self._is_dialog_open():
                self._open_edit_dialog(item_id)
        elif e.key == "d" and not self._is_dialog_open() and not self._state.is_read_only_view:
            self._toggle_done_selected_items()
        elif e.key == "S" and not self._is_dialog_open() and not self._state.is_read_only_view:
            self._skip_selected_items()
        elif e.key == "r" and not self._is_dialog_open():
            self._carry_over_selected_items()
        elif e.key == "R" and not self._is_dialog_open():
            self._open_carry_over_dialog()
        elif e.key == "c" and item_id is not None and not self._is_dialog_open() and not self._state.is_read_only_view:
            self._service.cancel_running(item_id)
            self._refresh_all()
        elif e.key == "l":
            self._open_log_dialog()
        elif e.key == "L":
            self._open_calendar_view()
        elif e.key == "g" and self._state.screen is Screen.MAIN:
            self._open_category_list()
        elif e.key == "G" and self._state.screen is Screen.MAIN and not self._is_dialog_open():
            self._open_group_list()
        elif (
            e.key == "a"
            and not (e.modifiers.meta or e.modifiers.ctrl)
            and not self._is_dialog_open()
            and self._state.screen in (Screen.MAIN, Screen.LIST)
        ):
            self._open_group_pick()
        elif e.key == "T" and self._state.screen in (Screen.MAIN, Screen.LIST):
            self._open_category_summary()
        elif e.key == "o" and self._state.screen is Screen.MAIN and not self._is_dialog_open():
            self._open_settings()
        elif e.key == "w" and self._state.screen is Screen.MAIN and not self._is_dialog_open():
            self._open_workday_settings()
        elif e.key == "u" and self._state.screen is Screen.MAIN and not self._is_dialog_open():
            self._open_link_templates()
        elif (
            e.key == "i"
            and self._state.screen is Screen.MAIN
            and not self._is_dialog_open()
            and not self._state.is_read_only_view
        ):
            self._toggle_interrupt()
        elif e.key.delete or e.key.backspace:
            if self._is_category_list_open():
                self._delete_selected_categories()
            elif self._is_group_list_open():
                self._delete_selected_groups()
            elif self._is_log_open():
                self._delete_selected_records()
            else:
                self._delete_selected_items()
        elif e.key == "a" and (e.modifiers.meta or e.modifiers.ctrl):
            if self._is_category_list_open():
                self._select_all_categories()
            elif self._is_group_list_open():
                self._select_all_groups()
            elif self._is_log_open():
                self._select_all_records()
            elif self._state.screen is Screen.LIST:
                self._select_all_list_items()
            else:
                self._select_all_main_items()
        elif (e.key == "KeyZ" or e.key == "KeyY") and (e.modifiers.meta or e.modifiers.ctrl):
            # ダイアログ表示中は無効。ただしカテゴリ一覧だけが開いている間は、カテゴリの編集を戻せるよう有効にする
            # (その上に編集・種別入力・確認のダイアログが重なっている間は、開いたままのフォームと食い違うため無効)
            if self._is_non_category_dialog_open():
                return
            # Cmd/Ctrl+Zがundo、Shift付きとCtrl+Yがredo。Shiftを押すとkeyは"Z"になるが、codeは"KeyZ"のまま
            if e.key == "KeyY" or e.modifiers.shift:
                self._redo()
            else:
                self._undo()
