from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx2
from nicegui import app, ui
from nicegui.events import ValueChangeEventArguments

from todoapp.domain.models import BreakRule, DoneFilter
from todoapp.domain.service import AliveStore, TodoService
from todoapp.repository.alive_repository import AliveRepository
from todoapp.repository.config_repository import (
    ConfigRepository,
    WeekStart,
    dark_mode_value_to_theme,
    theme_to_dark_mode_value,
)
from todoapp.repository.holiday_repository import HolidayRepository, fetch_holiday_csv, parse_holiday_csv
from todoapp.repository.json_repository import JsonTodoRepository
from todoapp.stderr_filter import install_stderr_filter
from todoapp.ui.app_state import AppState, Screen
from todoapp.ui.calendar_view import CalendarView
from todoapp.ui.category_edit_dialog import CategoryEditDialog
from todoapp.ui.category_kind_dialog import CategoryKindDialog
from todoapp.ui.category_list_dialog import CategoryListDialog
from todoapp.ui.category_pick_dialog import CategoryPickDialog
from todoapp.ui.carry_over_dialog import CarryOverDialog
from todoapp.ui.carry_over_proposal_dialog import CarryOverProposalDialog
from todoapp.ui.category_summary_dialog import CategorySummaryDialog
from todoapp.ui.confirm_dialog import ConfirmDialog
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.edit_dialog import EditDialog
from todoapp.ui.anchor_date_dialog import AnchorDateDialog
from todoapp.ui.end_date_dialog import EndDateDialog
from todoapp.ui.group_create_dialog import GroupCreateDialog
from todoapp.ui.group_edit_dialog import GroupEditDialog
from todoapp.ui.group_list_dialog import GroupListDialog
from todoapp.ui.group_pick_dialog import GroupPickDialog
from todoapp.ui.interrupt_dialog import InterruptDialog
from todoapp.ui.help_dialog import HelpDialog
from todoapp.ui.keyboard import SHORTCUT_KEYS, KeyboardController
from todoapp.ui.link_template_dialog import LinkTemplateDialog
from todoapp.ui.list_view import ListView
from todoapp.ui.log_view import LogView
from todoapp.ui.main_view import MainView
from todoapp.ui.manual_record_dialog import ManualRecordDialog
from todoapp.ui.record_edit_dialog import RecordEditDialog
from todoapp.ui.record_timeline_dialog import RecordTimelineDialog
from todoapp.ui import shift_seconds
from todoapp.ui.settings_dialog import SettingsDialog
from todoapp.ui.workday_dialog import WorkdayDialog


# 全ての画面(ウィンドウ・ブラウザのタブ)で共有するサービス。画面ごとに作ると、メモリ上のデータが
# 画面の数だけ別々になり、後から保存した画面が他の画面の変更を全量上書きで消してしまう
_shared_service: TodoService | None = None


@ui.page("/")
def build_app() -> None:
    build_app_ui(
        JsonTodoRepository(), ConfigRepository(), HolidayRepository(), AliveRepository(), service=_shared_service
    )


_NOTHING_TO_CARRY_OVER_MESSAGE = "繰越できるアイテムがありません(未完了で見積りが残っている当日のアイテムが対象です)"


def build_app_ui(
    repository: JsonTodoRepository,
    config_repository: ConfigRepository,
    holiday_repository: HolidayRepository,
    alive_store: AliveStore | None = None,
    service: TodoService | None = None,
) -> None:
    """画面を組み立てる。保存先を引数で受け取るのは、テストで`~/.todoapp`を汚さないため。

    `service`を渡すと、複数の画面でデータを共有する。省略した場合は、この画面専用に作る。
    """
    if service is None:
        service = TodoService(repository, alive_store=alive_store)
    state = AppState()

    config = config_repository.load()

    def _on_theme_change(e: ValueChangeEventArguments[bool | None]) -> None:
        # config全体を作り直すと他の設定(週の開始曜日等)を消してしまうため、
        # 読み込み済みのconfigを直接書き換えて保存する
        config.theme = dark_mode_value_to_theme(e.value)
        config_repository.save(config)

    def _on_week_start_change(week_start: WeekStart) -> None:
        config.week_start = week_start
        config_repository.save(config)

    def _on_settings_save(
        hours: float,
        overtime_target: float,
        suspend_detection: bool,
        over_estimate_sound: bool,
        carry_over_proposal: bool,
        nearby_task_minutes: int,
        break_rule: BreakRule,
        interrupt_kinds: list[str],
        interrupt_kind_renames: dict[str, str],
    ) -> None:
        service.rename_interrupt_kinds(interrupt_kind_renames)
        config.interrupt_kinds = interrupt_kinds
        config.standard_work_hours = hours
        config.overtime_target_hours = overtime_target
        config.suspend_detection = suspend_detection
        config.over_estimate_sound = over_estimate_sound
        config.carry_over_proposal = carry_over_proposal
        config.nearby_task_minutes = nearby_task_minutes
        config.break_rule = break_rule
        config_repository.save(config)
        refresh_all()

    holidays: dict[date, str] = holiday_repository.load()

    def _refresh_holidays() -> bool:
        try:
            fetched = parse_holiday_csv(fetch_holiday_csv())
        except (httpx2.HTTPError, ValueError):
            return False
        if not fetched:
            return False
        holidays.clear()
        holidays.update(fetched)
        holiday_repository.save(holidays)
        service.set_holidays(holidays)
        return True

    if not holidays:
        # キャッシュが無い初回起動時のみ自動取得を試みる(内閣府の祝日CSV)。
        # オフライン等で失敗しても起動は継続し、後から手動更新ボタンで再試行できる
        _refresh_holidays()
    service.set_holidays(holidays)

    # value=Noneでシステムのダーク/ライト設定に追従する「自動」がデフォルトになる
    dark_mode = ui.dark_mode(value=theme_to_dark_mode_value(config.theme), on_change=_on_theme_change)

    # `Shift`を押している間だけ秒まで表示する(作業ログの`実行順`・集計画面)
    shift_seconds.install()

    # 選択中の行のハイライト・淡色テキストはライトモード向けの固定色(Tailwind)のため、
    # ダークモードではデフォルトの明るい文字色と衝突して読めなくなる。
    # Quasarがダーク判定時に付与する`body--dark`を起点に、背景・文字色をダーク向けに反転する
    ui.add_css(
        """
        body.body--dark .bg-blue-50 { background-color: rgba(59, 130, 246, 0.28) !important; }
        body.body--dark .bg-blue-200 { background-color: rgba(59, 130, 246, 0.4) !important; }
        body.body--dark .bg-gray-100 { background-color: rgba(161, 161, 170, 0.2) !important; }
        body.body--dark .text-gray-400,
        body.body--dark .text-gray-500,
        body.body--dark .text-gray-600 { color: #a1a1aa !important; }
        """
    )

    # ネイティブブラウザのCmd/Ctrl+A(ページ全体のテキスト選択)を抑止し、
    # 独自の全選択キー操作と見た目が競合しないようにする。
    # また、pywebviewのネイティブウィンドウ(WKWebView)では、フォーカス先が無い状態で
    # ブラウザ側の既定の編集・移動コマンドに対応するキーを押すと、処理先が見つからず
    # OS側でシステム警告音が鳴ることがある。KeyboardController(keyboard.py)がグローバルに
    # 処理している全ショートカットキーを一元管理し、ui.keyboard(NiceGUI)がグローバルキーを
    # 無視する対象(input/select/button/textarea)と同じ判定で、フォーカスが無い間は
    # これらのキーをpreventDefault()して警告音を防ぐ
    ui.add_body_html(
        "<script>document.addEventListener('keydown', (e) => {"
        "if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'a') { e.preventDefault(); return; }"
        "const ignoreTags = ['input', 'select', 'button', 'textarea'];"
        "const focusedTag = document.activeElement && document.activeElement.tagName.toLowerCase();"
        "if (!ignoreTags.includes(focusedTag) && (e.metaKey || e.ctrlKey) && ['z', 'y'].includes(e.key.toLowerCase())) { e.preventDefault(); return; }"
        "if (ignoreTags.includes(focusedTag) || e.metaKey || e.ctrlKey || e.altKey) return;"
        f"const shortcutKeys = {json.dumps(SHORTCUT_KEYS)};"
        "if (shortcutKeys.includes(e.key)) e.preventDefault();"
        "});</script>"
    )

    def refresh_all() -> None:
        main_view.render.refresh()
        list_view.render.refresh()
        log_view.refresh()
        calendar_view.refresh()
        category_list_dialog.refresh()
        category_summary_dialog.refresh()
        group_list_dialog.refresh()
        link_template_dialog.refresh()

    def toggle_done_selected_items() -> None:
        ids = set(state.selected_item_ids) or ({state.selected_item_id} if state.selected_item_id else set())
        if not ids:
            return
        service.toggle_done(ids, date.today())
        # 完了状態で絞り込んでいる間は、切り替えたアイテムが表示から外れるため選択も解除する
        if state.screen is Screen.MAIN and state.done_filter is not DoneFilter.ALL:
            state.select(None)
            state.select_items(set())
        refresh_all()

    def skip_selected_items() -> None:
        ids = set(state.selected_item_ids) or ({state.selected_item_id} if state.selected_item_id else set())
        if not ids:
            return
        if not service.toggle_skipped(ids, date.today()):
            ui.notify("スキップできるのは、毎日・週次・月次のアイテムです", type="warning")
            return
        # 絞り込み中は、切り替えたアイテムが表示から外れるため選択も解除する
        if state.screen is Screen.MAIN and state.done_filter is not DoneFilter.ALL:
            state.select(None)
            state.select_items(set())
        refresh_all()

    def _selected_item_ids() -> set[str]:
        return set(state.selected_item_ids) or ({state.selected_item_id} if state.selected_item_id else set())

    def toggle_interrupt() -> None:
        if service.is_interrupt_running():
            record = service.stop_interrupt()
            refresh_all()
            if record is not None:
                interrupt_dialog.open_for(record.id)
        else:
            service.start_interrupt()
            refresh_all()

    def open_group_pick() -> None:
        ids = _selected_item_ids()
        if ids:
            group_pick_dialog.open_for(ids)

    def carry_over_selected_items(target: date | None = None) -> None:
        ids = _selected_item_ids()
        if not ids:
            return
        carried = service.carry_over(ids, date.today(), target)
        if not carried:
            ui.notify(_NOTHING_TO_CARRY_OVER_MESSAGE, type="warning")
            return
        ui.notify(f"{len(carried)}件を繰り越しました" if target is None else f"{len(carried)}件を{target.month}/{target.day}へ繰り越しました")
        # メインパネルでは繰り越したアイテムが表示日から外れるため、選択も解除する
        if state.screen is Screen.MAIN:
            state.select(None)
            state.select_items(set())
        refresh_all()

    def delete_selected_items() -> None:
        ids = set(state.selected_item_ids)
        if not ids:
            return

        def do_delete() -> None:
            service.delete_items(ids)
            # 削除したアイテムの選択が残ると、Undoで戻したときに編集一覧の行だけチェック済みになる
            state.select(None)
            state.select_items(set())
            list_view.clear_selection()
            refresh_all()

        if len(ids) >= 2:
            confirm_dialog.open(f"選択した{len(ids)}件のアイテムを削除します。よろしいですか?", do_delete)
        else:
            do_delete()

    def delete_selected_records() -> None:
        ids = set(state.selected_record_ids)
        if not ids:
            return

        def do_delete() -> None:
            service.delete_records(ids)
            state.select_records(set())
            refresh_all()

        if len(ids) >= 2:
            confirm_dialog.open(f"選択した{len(ids)}件の記録を削除します。よろしいですか?", do_delete)
        else:
            do_delete()

    def delete_selected_categories() -> None:
        ids = set(state.selected_category_ids)
        if not ids:
            return
        linked_count = service.linked_item_count(ids)

        def do_delete() -> None:
            service.delete_categories(ids)
            state.select_categories(set())
            refresh_all()

        if len(ids) >= 2 or linked_count > 0:
            message = f"選択した{len(ids)}件のカテゴリを削除します。"
            if linked_count > 0:
                message += f"紐づくアイテムが{linked_count}件あり、削除すると「未定」に戻ります。"
            message += "削除しますか?"
            confirm_dialog.open(message, do_delete)
        else:
            do_delete()

    def delete_selected_groups() -> None:
        ids = set(state.selected_group_ids)
        if not ids:
            return
        linked_count = service.group_item_count(ids)
        child_count = service.group_child_count(ids)

        def do_delete() -> None:
            service.delete_groups(ids)
            state.select_groups(set())
            refresh_all()

        if len(ids) >= 2 or linked_count > 0 or child_count > 0:
            message = f"選択した{len(ids)}件のグループを削除します。"
            if child_count > 0:
                message += f"子グループ{child_count}件は1つ上の階層へ移ります。"
            if linked_count > 0:
                message += f"アイテム{linked_count}件はグループなしに戻ります。"
            message += "削除しますか?"
            confirm_dialog.open(message, do_delete)
        else:
            do_delete()

    confirm_dialog = ConfirmDialog()
    link_template_dialog = LinkTemplateDialog(service, refresh_all=refresh_all, confirm_dialog=confirm_dialog)
    category_kind_dialog = CategoryKindDialog(service, refresh_all=refresh_all)
    category_list_dialog = CategoryListDialog(
        service,
        state,
        refresh_all=refresh_all,
        open_category_kind=category_kind_dialog.open_for,
    )
    category_edit_dialog = CategoryEditDialog(service, refresh_all=refresh_all, confirm_dialog=confirm_dialog)
    workday_dialog = WorkdayDialog(service, holidays, refresh_all=refresh_all)
    category_summary_dialog = CategorySummaryDialog(
        service,
        lambda: config.standard_work_hours,
        lambda: config.overtime_target_hours,
        holidays,
        lambda: config.interrupt_kinds,
        open_workday_settings=workday_dialog.open,
        next_workday=lambda day, step: service.next_workday(day, step, holidays),
        get_week_start=lambda: config.week_start,
    )
    category_pick_dialog = CategoryPickDialog(service, refresh_all=refresh_all)
    group_list_dialog = GroupListDialog(service, state, refresh_all=refresh_all)
    group_edit_dialog = GroupEditDialog(service, refresh_all=refresh_all, confirm_dialog=confirm_dialog)
    group_pick_dialog = GroupPickDialog(service, refresh_all=refresh_all)
    group_create_dialog = GroupCreateDialog(service, refresh_all=refresh_all)
    interrupt_dialog = InterruptDialog(service, refresh_all=refresh_all, get_kinds=lambda: config.interrupt_kinds)
    help_dialog = HelpDialog()

    main_view = MainView(
        service,
        state,
        refresh_all=refresh_all,
        open_category_pick=category_pick_dialog.open_for,
        open_group_pick=lambda item_id: group_pick_dialog.open_for({item_id}),
        dark_mode=dark_mode,
        initial_theme=config.theme,
        open_help=help_dialog.open,
        get_standard_work_hours=lambda: config.standard_work_hours,
        get_suspend_detection=lambda: config.suspend_detection,
        get_over_estimate_sound=lambda: config.over_estimate_sound,
        get_break_rule=lambda: config.break_rule,
        next_workday=lambda day, step: service.next_workday(day, step, holidays),
        propose_carry_over=lambda: propose_carry_over(),
    )
    end_date_dialog = EndDateDialog(service, refresh_all=refresh_all)
    anchor_date_dialog = AnchorDateDialog(service, refresh_all=refresh_all)
    list_view = ListView(
        service,
        state,
        refresh_all=refresh_all,
        open_end_date_dialog=end_date_dialog.open_for,
        open_anchor_date_dialog=anchor_date_dialog.open_for,
    )
    edit_dialog = EditDialog(
        service,
        refresh_all=refresh_all,
        get_standard_work_hours=lambda: config.standard_work_hours,
        open_group_create=group_create_dialog.open,
        is_read_only_view=lambda: state.is_read_only_view,
    )
    carry_over_proposal_dialog = CarryOverProposalDialog(service, refresh_all=refresh_all)

    def propose_carry_over() -> None:
        """起動時・日付変更時に、前日までの未完了の繰越を提案する(今日のメイン画面で、他のダイアログが無い時だけ)。"""
        today = date.today()
        if not config.carry_over_proposal:
            # オフの間も今日を提案済みにし、オンへ戻した直後(起動・日付変更ではない時)には出さない
            service.mark_carry_over_proposed(today)
            return
        if (
            state.screen is not Screen.MAIN
            or state.view_date != today
            or any(dialog.is_open() for dialog in all_dialogs)
        ):
            return
        ids = service.take_carry_over_proposal(today)
        if ids:
            carry_over_proposal_dialog.open_for(ids)

    carry_over_dialog = CarryOverDialog(on_confirm=lambda target: carry_over_selected_items(target))

    def open_carry_over_dialog() -> None:
        ids = _selected_item_ids()
        if not ids:
            return
        candidates = service.carry_over_candidates(ids, date.today())
        if not candidates:
            ui.notify(_NOTHING_TO_CARRY_OVER_MESSAGE, type="warning")
            return
        carry_over_dialog.open_for(len(candidates), service.carry_over_next_day(date.today()))

    settings_dialog = SettingsDialog(
        lambda: config.standard_work_hours,
        lambda: config.overtime_target_hours,
        lambda: config.suspend_detection,
        lambda: config.over_estimate_sound,
        lambda: config.carry_over_proposal,
        lambda: config.nearby_task_minutes,
        lambda: config.interrupt_kinds,
        lambda: config.break_rule,
        _on_settings_save,
    )
    record_timeline_dialog = RecordTimelineDialog(service, refresh_all=refresh_all)
    log_view = LogView(
        service,
        state,
        open_timeline_edit=record_timeline_dialog.open_for,
        next_workday=lambda day, step: service.next_workday(day, step, holidays),
        open_interrupt_assign=interrupt_dialog.open_for,
    )
    record_edit_dialog = RecordEditDialog(service, refresh_all=refresh_all)
    manual_record_dialog = ManualRecordDialog(
        service, refresh_all=refresh_all, get_nearby_task_minutes=lambda: config.nearby_task_minutes
    )
    calendar_view = CalendarView(
        service,
        open_record_edit_dialog=record_edit_dialog.open_for,
        open_manual_record_dialog=manual_record_dialog.open_for,
        initial_week_start=config.week_start,
        on_week_start_change=_on_week_start_change,
        holidays=holidays,
        refresh_holidays=_refresh_holidays,
    )

    main_root = main_view.build()
    list_root = list_view.build()
    edit_dialog.build()
    end_date_dialog.build()
    anchor_date_dialog.build()
    log_view.build()
    record_edit_dialog.build()
    manual_record_dialog.build()
    record_timeline_dialog.build()
    calendar_view.build()
    category_list_dialog.build()
    category_edit_dialog.build()
    category_summary_dialog.build()
    category_pick_dialog.build()
    category_kind_dialog.build()
    group_list_dialog.build()
    group_edit_dialog.build()
    group_pick_dialog.build()
    group_create_dialog.build()
    interrupt_dialog.build()
    confirm_dialog.build()
    help_dialog.build()
    settings_dialog.build()
    workday_dialog.build()
    carry_over_dialog.build()
    carry_over_proposal_dialog.build()
    link_template_dialog.build()

    main_root.bind_visibility_from(state, "screen", backward=lambda s: s is Screen.MAIN)
    list_root.bind_visibility_from(state, "screen", backward=lambda s: s is Screen.LIST)

    all_dialogs: list[DialogMixin] = [
        edit_dialog,
        end_date_dialog,
        anchor_date_dialog,
        log_view,
        record_edit_dialog,
        record_timeline_dialog,
        calendar_view,
        category_list_dialog,
        category_edit_dialog,
        category_summary_dialog,
        category_pick_dialog,
        category_kind_dialog,
        group_list_dialog,
        group_edit_dialog,
        group_pick_dialog,
        group_create_dialog,
        interrupt_dialog,
        confirm_dialog,
        help_dialog,
        settings_dialog,
        workday_dialog,
        carry_over_dialog,
        carry_over_proposal_dialog,
        link_template_dialog,
    ]

    def apply_history(action: Callable[[], str | None], done_message: str, empty_message: str) -> None:
        label = action()
        if label is None:
            ui.notify(empty_message, type="warning")
            return
        state.prune_selection(
            {item.id for item in service.items},
            {category.id for category in service.categories},
            {group.id for group in service.groups},
        )
        refresh_all()
        ui.notify(f"{done_message}: {label}")

    def undo_last_change() -> None:
        apply_history(service.undo, "元に戻しました", "元に戻す操作がありません")

    def redo_last_change() -> None:
        apply_history(service.redo, "やり直しました", "やり直す操作がありません")

    keyboard = KeyboardController(
        service,
        state,
        is_dialog_open=lambda: any(dialog.is_open() for dialog in all_dialogs),
        is_log_open=log_view.is_open,
        is_category_list_open=category_list_dialog.is_open,
        is_group_list_open=group_list_dialog.is_open,
        is_non_category_dialog_open=lambda: any(
            dialog.is_open()
            for dialog in all_dialogs
            if dialog is not category_list_dialog and dialog is not group_list_dialog
        ),
        open_edit_dialog=edit_dialog.open_for,
        open_log_dialog=log_view.open,
        open_calendar_view=calendar_view.open,
        open_record_edit_dialog=record_edit_dialog.open_for,
        open_category_list=category_list_dialog.open,
        open_group_list=group_list_dialog.open,
        open_group_pick=open_group_pick,
        open_category_edit_dialog=category_edit_dialog.open_for,
        open_group_edit_dialog=group_edit_dialog.open_for,
        open_category_summary=category_summary_dialog.open,
        open_settings=settings_dialog.open,
        open_workday_settings=workday_dialog.open,
        open_link_templates=link_template_dialog.open,
        toggle_interrupt=toggle_interrupt,
        shift_view_date=main_view.shift_view_date,
        shift_log_date=log_view.shift_view_date,
        step_view_workday=main_view.step_view_workday,
        step_log_workday=log_view.step_view_workday,
        # 集計画面の上に稼働日の設定画面が重なっている間は、集計画面の表示日を動かさない
        is_summary_date_active=lambda: category_summary_dialog.accepts_date_keys() and not workday_dialog.is_open(),
        is_work_week_active=lambda: category_summary_dialog.accepts_off_days_key() and not workday_dialog.is_open(),
        toggle_work_off_days=category_summary_dialog.toggle_work_off_days,
        is_edit_form_active=edit_dialog.is_open,
        toggle_estimate_unit=edit_dialog.toggle_estimate_unit,
        shift_summary_date=category_summary_dialog.shift_view_date,
        step_summary_workday=category_summary_dialog.step_view_workday,
        toggle_done_selected_items=toggle_done_selected_items,
        skip_selected_items=skip_selected_items,
        carry_over_selected_items=carry_over_selected_items,
        open_carry_over_dialog=open_carry_over_dialog,
        delete_selected_items=delete_selected_items,
        delete_selected_records=delete_selected_records,
        delete_selected_categories=delete_selected_categories,
        delete_selected_groups=delete_selected_groups,
        undo=undo_last_change,
        redo=redo_last_change,
        select_all_main_items=main_view.select_all,
        select_all_list_items=list_view.select_all,
        select_all_records=log_view.select_all,
        select_all_categories=category_list_dialog.select_all,
        select_all_groups=group_list_dialog.select_all,
        is_main_select_all_active=main_view.is_select_all_active,
        clear_main_select_all=main_view.clear_select_all,
        has_list_selection=list_view.has_selection,
        clear_list_selection=list_view.clear_selection,
        has_category_selection=category_list_dialog.has_selection,
        clear_category_selection=category_list_dialog.clear_selection,
        has_group_selection=group_list_dialog.has_selection,
        clear_group_selection=group_list_dialog.clear_selection,
        close_group_list=group_list_dialog.close,
        close_category_list=category_list_dialog.close,
        move_main_selection=main_view.move_selection,
        move_list_selection=list_view.move_selection,
        move_log_selection=log_view.move_selection,
        move_category_selection=category_list_dialog.move_selection,
        move_group_selection=group_list_dialog.move_selection,
        refresh_all=refresh_all,
    )
    keyboard.build()


def recover_interrupted_run(repository: JsonTodoRepository, alive_store: AliveStore) -> TodoService:
    """前回の終了時に実行中のまま残った記録を、最後に動作していた時刻で停止する。

    画面(ページ)を開くたびではなく、アプリの起動時に1回だけ行う(ブラウザの再読み込みで実行中を止めないため)。
    """
    service = TodoService(repository, alive_store=alive_store)
    service.recover_interrupted()
    return service


def shutdown_app(service: TodoService, alive_store: AliveStore) -> None:
    """正常終了時に、実行中の記録を停止し、終了の直前まで動作していたものとして生存時刻を保存する。"""
    service.stop_on_shutdown()
    alive_store.save(datetime.now())


LAUNCH_MODES = ("native", "web")
DEFAULT_LAUNCH_MODE = "native"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="todoapp", description="TODOアプリ")
    parser.add_argument(
        "--mode",
        choices=LAUNCH_MODES,
        default=DEFAULT_LAUNCH_MODE,
        help="起動方法: native=ネイティブウィンドウ(既定)、web=ブラウザ",
    )
    parser.add_argument("--port", type=int, default=None, help="サーバーのポート(省略時はwebが8080、nativeは空きポート)")
    return parser.parse_args(argv)


FAVICON_PATH = Path(__file__).parent / "ui" / "static" / "favicon.svg"


def run_options(mode: str, port: int | None) -> dict[str, Any]:
    """起動方法ごとの`ui.run()`の引数を返す。"""
    options: dict[str, Any] = {
        "title": "TODO",
        "language": "ja",
        "favicon": FAVICON_PATH,
        "reload": False,
        "port": port,
    }
    if mode == "web":
        options.update(native=False, show=True)
    else:
        options.update(native=True, window_size=(620, 720))
    return options


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    install_stderr_filter()
    alive_store = AliveRepository()
    global _shared_service
    _shared_service = recover_interrupted_run(JsonTodoRepository(), alive_store)
    service = _shared_service
    app.on_shutdown(lambda: shutdown_app(service, alive_store))
    ui.run(**run_options(args.mode, args.port))


if __name__ == "__main__":
    main()
