from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta

from nicegui import ui
from nicegui.elements.dark_mode import DarkMode
from nicegui.elements.fab import FabAction
from nicegui.events import GenericEventArguments, SortableEventArguments, ValueChangeEventArguments

from todoapp.domain.models import DIFFICULTY_COLORS, DIFFICULTY_LABELS, ITEM_NAME_MAX_LENGTH, DoneFilter, ScheduleType, TodoItem, divider_rgb, divider_text_color, expired_category_tooltip, group_path, is_category_expired, is_done, is_skipped, matches_done_filter, needs_estimate, required_break_seconds, today_estimate_seconds, validate_item_name
from todoapp.domain.service import GroupSummary, TodoService
from todoapp.repository.config_repository import Theme
from todoapp.ui.alert_sound import play_alert_sound
from todoapp.ui.app_state import AppState
from todoapp.ui.formatting import DONE_FILTER_LABELS, DONE_TEXT_CLASSES, SCHEDULE_LABELS, SKIPPED_TEXT_CLASSES, carried_badge_text, format_duration, format_estimate, format_group_tooltip, format_projected_end, format_weekday, format_work_balance, schedule_label, schedule_tip
from todoapp.ui.item_links import build_link_entries, render_link_button
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER

# 区切り行(背景色つき)は、選んだ色をライトでは明るめ・ダークでは暗めの半透明にし、文字色もテーマに合わせる。
# 灰色の文字・枠だけのバッジにも行の文字色を使う
_DIVIDER_CSS = """
.todo-divider { background-color: rgba(var(--divider-rgb), 0.6); color: var(--divider-text-light); }
body.body--dark .todo-divider {
    background-color: rgba(var(--divider-rgb), 0.85);
    color: var(--divider-text-dark);
    outline: 1px solid rgba(255, 255, 255, 0.35);
}
/* ダークの選択色(main.pyの`body.body--dark .bg-blue-50`、!important)が区切りの色を青で上書きしないよう、区切りの色を保つ。
   選択は背景ではなく、明るい青の太い枠で示す(1pxの枠(primary)は薄い白枠に紛れるため) */
body.body--dark .todo-divider.bg-blue-50 { background-color: rgba(var(--divider-rgb), 0.85) !important; }
body.body--dark .todo-divider.border-primary { outline: 2px solid #90caf9; outline-offset: 1px; }
.todo-divider > .text-gray-400, .todo-divider > .text-gray-500, .todo-divider > .text-gray-600,
.todo-divider > .text-primary, .todo-divider .q-badge--outline { color: inherit !important; }
"""

_THEME_ACTIVE_COLOR = "primary"
_THEME_INACTIVE_COLOR = "grey-7"


class MainView:
    def __init__(
        self,
        service: TodoService,
        state: AppState,
        refresh_all: Callable[[], None],
        open_category_pick: Callable[[str], None],
        open_group_pick: Callable[[str], None],
        dark_mode: DarkMode,
        initial_theme: Theme,
        open_help: Callable[[], None],
        get_standard_work_hours: Callable[[], float],
        get_suspend_detection: Callable[[], bool],
        get_over_estimate_sound: Callable[[], bool],
        next_workday: Callable[[date, int], date | None],
    ) -> None:
        self._service = service
        self._state = state
        self._refresh_all = refresh_all
        self._open_category_pick = open_category_pick
        self._open_group_pick = open_group_pick
        self._dark_mode = dark_mode
        self._current_theme: Theme = initial_theme
        self._theme_actions: dict[Theme, FabAction] = {}
        self._open_help = open_help
        self._get_standard_work_hours = get_standard_work_hours
        self._get_suspend_detection = get_suspend_detection
        self._get_over_estimate_sound = get_over_estimate_sound
        self._next_workday = next_workday
        # 見積り超過の通知用: 見守り中のアイテムと、前回の超過状態(通常の見積り, 本日の見積り)
        self._alert_item_id: str | None = None
        self._alert_over: tuple[bool, bool] = (False, False)
        self._new_item_input: ui.input | None = None
        self._running_indicator: ui.row | None = None
        self._running_name_label: ui.label | None = None
        self._running_remaining_label: ui.label | None = None
        self._work_balance_label: ui.label | None = None
        self._work_balance_tooltip: ui.tooltip | None = None
        self._projected_end_label: ui.label | None = None
        self._projected_end_tooltip: ui.tooltip | None = None
        self._elapsed_label: ui.label | None = None
        self._elapsed_item_id: str | None = None
        self._rendered_item_ids: list[str] = []
        self._group_summaries: dict[str, GroupSummary] = {}
        self._row_elements: dict[str, ui.row] = {}
        self._select_anchor_index: int | None = None
        self._select_all_active = False

    def build(self) -> ui.column:
        ui.add_css(_DIVIDER_CSS)
        root = ui.column().classes("w-full gap-2 p-4")
        with root:
            # position: absoluteだとrootの高さ(コンテンツ量やNiceGUI既定のページ余白の影響を
            # 受け、実際のウィンドウの縦幅とは一致しない)を基準にしてしまう。ウィンドウそのもの
            # (ビューポート)の四隅に固定するため、fixedを使う
            with ui.fab("palette", color="grey-7").props("direction=left").classes("fixed top-4 right-4 z-10"):
                self._theme_actions["dark"] = ui.fab_action(
                    "dark_mode", label="ダーク", on_click=lambda: self._select_theme("dark")
                ).tooltip("テーマ切り替え(ダーク)")
                self._theme_actions["light"] = ui.fab_action(
                    "light_mode", label="ライト", on_click=lambda: self._select_theme("light")
                ).tooltip("テーマ切り替え(ライト)")
                self._theme_actions["auto"] = ui.fab_action(
                    "brightness_auto", label="自動", on_click=lambda: self._select_theme("auto")
                ).tooltip("テーマ切り替え(自動)")
            self._update_theme_highlight()
            ui.button(icon="help", on_click=self._open_help).props("fab color=grey-7").classes(
                "fixed bottom-4 right-4 z-10"
            ).tooltip("キー操作ヘルプ")
            # 実行中アイテムを常に把握できるよう、最下部にウィンドウ基準で浮かせて表示する。
            # 背景は透過(30%)にして、下にあるアイテム一覧が透けて見えるようにする
            with ui.row().classes(
                "fixed bottom-20 left-1/2 -translate-x-1/2 items-center gap-2 "
                "bg-black/30 text-white px-4 py-2 rounded-full z-10 pointer-events-none"
            ) as self._running_indicator:
                ui.spinner("hourglass", color="primary")
                self._running_name_label = ui.label().classes("font-medium text-lg")
                self._running_remaining_label = ui.label().classes("font-mono text-lg")
            # 表示する日を前後の日・日付入力で切り替える(今日以外は閲覧用)
            with ui.row().classes("items-center gap-1"):
                self._nav_button("chevron_left", -1)
                self._date_input = ui.input(
                    value=self._state.view_date.isoformat(), on_change=self._on_view_date_change
                ).props("type=date dense")
                self._weekday_label = ui.label(format_weekday(self._state.view_date))
                self._nav_button("chevron_right", 1)
                self._work_balance_label = ui.label("").classes("text-sm ml-2")
                with self._work_balance_label:
                    self._work_balance_tooltip = ui.tooltip("")
                self._work_balance_label.set_visibility(False)
                self._projected_end_label = ui.label("").classes("text-sm ml-2 text-gray-600")
                with self._projected_end_label:
                    self._projected_end_tooltip = ui.tooltip("").style("white-space: pre-line")
                self._projected_end_label.set_visibility(False)
            # 完了アイテムの表示は、未完了のみ(既定)・すべて・完了のみを切り替える
            self._done_filter_toggle = ui.toggle(
                DONE_FILTER_LABELS, value=self._state.done_filter.value, on_change=self._on_done_filter_change
            ).props("dense")
            self.list_container = ui.column().classes("w-full gap-1")
            # delayを設定しないと、素早いクリック(特にダブルクリック)時のわずかなカーソルの
            # ブレでSortableJSがドラッグ開始と誤判定し、click/dblclickイベントが失われることがある。
            # 一方でdelay中(150ms)に許容量を超えて動くと、ドラッグ開始が取り消される。許容量は
            # touchStartThresholdだが、SafariとWKWebView(ネイティブウィンドウ)では、通常のドラッグ方式だと
            # 値が4へ上書きされ、さらにdevicePixelRatioで割られる(Retinaで実質2px)ため、指定が効かない。
            # forceFallbackで上書きと割り算を避け、約10pxのブレを許容する
            self.list_container.make_sortable(
                on_end=self._on_reorder,
                options={"delay": 150, "touchStartThreshold": 10, "forceFallback": True},
            )
            self.render()
            # 既存アイテム・過去の実行記録の名前を、前方一致で薄く表示し、Tabで確定する
            self._new_item_input = ui.input(
                placeholder="新しいアイテムを入力してEnter(Shift+Enterでカテゴリ選択、Alt+Enterでグループ選択)",
                autocomplete=self._service.item_name_candidates(),
            ).props(f"maxlength={ITEM_NAME_MAX_LENGTH}").classes("w-full")
            self._new_item_input.on("keydown.enter.exact", self._add_item, js_handler=IME_SAFE_ENTER_HANDLER)
            self._new_item_input.on(
                "keydown.enter.shift", self._add_item_and_pick_category, js_handler=IME_SAFE_ENTER_HANDLER
            )
            self._new_item_input.on(
                "keydown.enter.alt", self._add_item_and_pick_group, js_handler=IME_SAFE_ENTER_HANDLER
            )
        ui.timer(1.0, self._tick)
        return root

    def _select_theme(self, theme: Theme) -> None:
        if theme == "dark":
            self._dark_mode.enable()
        elif theme == "light":
            self._dark_mode.disable()
        else:
            self._dark_mode.auto()
        self._current_theme = theme
        self._update_theme_highlight()

    def _update_theme_highlight(self) -> None:
        for theme, action in self._theme_actions.items():
            is_active = theme == self._current_theme
            action.set_background_color(_THEME_ACTIVE_COLOR if is_active else _THEME_INACTIVE_COLOR)

    def _add_item(self) -> TodoItem | None:
        assert self._new_item_input is not None
        name = self._new_item_input.value.strip()
        if not name:
            return None
        error = validate_item_name(name)
        if error is not None:
            ui.notify(error, type="warning")
            return None
        item = self._service.add_item(name, ScheduleType.ONE_TIME, self._state.view_date)
        self._new_item_input.value = ""
        self._state.select(item.id)
        self._refresh_all()
        return item

    def _add_item_and_pick_category(self) -> None:
        item = self._add_item()
        if item is not None:
            self._open_category_pick(item.id)

    def _add_item_and_pick_group(self) -> None:
        item = self._add_item()
        if item is not None:
            self._open_group_pick(item.id)

    def select_all(self) -> None:
        self._state.select_items(set(self._rendered_item_ids))
        self._select_all_active = True
        self.render.refresh()

    def is_select_all_active(self) -> bool:
        return self._select_all_active

    def clear_select_all(self) -> None:
        self._state.select_items(set())
        self._select_all_active = False
        self.render.refresh()

    def _on_row_click(self, item_id: str, e: GenericEventArguments) -> None:
        self._select_all_active = False
        modifiers = e.args
        ctrl = bool(modifiers["ctrlKey"] or modifiers["metaKey"])
        shift = bool(modifiers["shiftKey"])
        index = self._rendered_item_ids.index(item_id) if item_id in self._rendered_item_ids else None
        previous_selection = set(self._state.selected_item_ids)

        if shift and self._select_anchor_index is not None and index is not None:
            lo, hi = sorted((self._select_anchor_index, index))
            self._state.select_items(set(self._rendered_item_ids[lo : hi + 1]))
        elif ctrl:
            selected = set(self._state.selected_item_ids)
            if item_id in selected:
                selected.discard(item_id)
            else:
                selected.add(item_id)
            self._state.select_items(selected)
            self._select_anchor_index = index
        else:
            self._state.select_items({item_id})
            self._select_anchor_index = index

        self._state.select(item_id)
        # 選択のたびにrender.refresh()で全行を作り直すと、ダブルクリックの1回目のクリックで
        # 対象行のDOM要素自体が入れ替わってしまい、2回目のクリックとの間でdblclickが
        # 成立しないことがある。選択に伴う見た目の変化はCSSクラスの差分更新に留め、
        # 行のDOM要素をダブルクリック中も維持する
        self._update_selection_classes(previous_selection)

    def move_selection(self, delta: int) -> None:
        if not self._rendered_item_ids:
            return
        self._select_all_active = False
        current = self._state.selected_item_id
        if current in self._rendered_item_ids:
            index = self._rendered_item_ids.index(current) + delta
            index = max(0, min(len(self._rendered_item_ids) - 1, index))
        else:
            index = 0 if delta > 0 else len(self._rendered_item_ids) - 1
        new_id = self._rendered_item_ids[index]
        previous_selection = set(self._state.selected_item_ids)
        self._state.select(new_id)
        self._state.select_items({new_id})
        self._select_anchor_index = index
        self._update_selection_classes(previous_selection)

    def _update_selection_classes(self, previous_selection: set[str]) -> None:
        changed_ids = previous_selection ^ self._state.selected_item_ids
        for changed_id in changed_ids:
            row = self._row_elements.get(changed_id)
            if row is None:
                continue
            if changed_id in self._state.selected_item_ids:
                row.classes(add="border-primary bg-blue-50", remove="border-transparent")
            else:
                row.classes(add="border-transparent", remove="border-primary bg-blue-50")

    def _toggle(self, item_id: str) -> None:
        if self._state.is_read_only_view:
            return
        self._select_all_active = False
        self._state.select(item_id)
        self._state.select_items({item_id})
        self._service.toggle_execution(item_id)
        self._refresh_all()

    def shift_view_date(self, days: int) -> None:
        self._date_input.value = (self._state.view_date + timedelta(days=days)).isoformat()

    def step_view_workday(self, direction: int) -> None:
        """前後の稼働日へ表示日を切り替える(未稼働日は飛ばす)。無ければ警告する。"""
        target = self._next_workday(self._state.view_date, direction)
        if target is None:
            ui.notify("移動できる稼働日がありません", type="warning")
            return
        self._date_input.value = target.isoformat()

    def _nav_button(self, icon: str, direction: int) -> ui.button:
        """`◀`/`▶`。通常は稼働日へ、Shiftを押しながらクリックすると1日ずつ(全日)移動する。"""
        button = ui.button(icon=icon).props("flat dense round")
        button.on("click", lambda e: self._on_nav_click(direction, e), args=["shiftKey"])
        return button

    def _on_nav_click(self, direction: int, e: GenericEventArguments) -> None:
        if isinstance(e.args, dict) and e.args.get("shiftKey"):
            self.shift_view_date(direction)
        else:
            self.step_view_workday(direction)

    def _on_view_date_change(self, e: ValueChangeEventArguments[str]) -> None:
        if not e.value:
            return
        self._state.view_date = date.fromisoformat(e.value)
        self._weekday_label.set_text(format_weekday(self._state.view_date))
        # 表示が切り替わると見えなくなるアイテムが選択されたままにならないよう、選択を解除する
        self._select_all_active = False
        self._state.select(None)
        self._state.select_items(set())
        self.render.refresh()

    def _on_done_filter_change(self, e: ValueChangeEventArguments[str]) -> None:
        self._state.done_filter = DoneFilter(e.value)
        # 絞り込みで見えなくなったアイテムが選択されたままにならないよう、選択を解除する
        self._select_all_active = False
        self._state.select(None)
        self._state.select_items(set())
        self.render.refresh()

    def _on_reorder(self, e: SortableEventArguments) -> None:
        # 完了アイテムを非表示にしていると、表示上の位置と全アイテムの中での位置がずれるため、
        # 移動したアイテムを、移動先に居たアイテムの位置へ動かす形で全体の並びを更新する
        ids = self._rendered_item_ids
        moved_id = ids[e.old_index]
        target_id = ids[e.new_index]
        if moved_id != target_id:
            self._service.move_item_to(moved_id, target_id)
        self._refresh_all()

    def _tick(self) -> None:
        self._watch_running()
        self._update_running_indicator()
        self._update_projected_end()
        running = self._service.running_record()
        # 割り込みはアイテムを持たないため、見積り超過の判定の対象外
        alert_target = running.item_id if running is not None and running.interrupt_kind is None else None
        self._check_over_estimate_alert(alert_target)
        if running is None or self._elapsed_label is None:
            return
        if self._elapsed_item_id == running.item_id:
            self._elapsed_label.set_text(format_duration(running.elapsed_seconds(datetime.now())))
            self._apply_over_estimate_color(self._elapsed_label, running.item_id)

    def _check_over_estimate_alert(self, running_item_id: str | None) -> None:
        """実行中のアイテムが見積り(通常・本日の限定)を超えた瞬間に、1回だけ通知する(設定で有効なら音も鳴らす)。

        超過した状態で実行を始めた場合や、別のアイテムへ切り替わった場合は通知しない(超えた瞬間だけが対象)。
        """
        if running_item_id is None:
            self._alert_item_id = None
            return
        today = date.today()
        over = (
            self._service.is_over_estimate(running_item_id),
            self._service.is_over_today_estimate(running_item_id, today),
        )
        previous = self._alert_over
        was_watching = self._alert_item_id == running_item_id
        self._alert_item_id = running_item_id
        self._alert_over = over
        if not was_watching:
            return
        newly = [label for label, now, before in zip(("見積り", "本日の見積り"), over, previous) if now and not before]
        if not newly:
            return
        name = next((i.name for i in self._service.items if i.id == running_item_id), "")
        ui.notify(f"「{name}」が{'・'.join(newly)}を超過しました", type="warning", position="top")
        if self._get_over_estimate_sound():
            play_alert_sound()

    def _watch_running(self) -> None:
        """実行中の見守り: 0:00を跨いだ記録の分割、スリープ等で止まっていた場合の停止(設定で有効な場合)、表示日の追従。"""
        suspended = self._service.keep_alive(detect_suspend=self._get_suspend_detection())
        rolled = self._state.roll_over(date.today())
        if rolled:
            # 日付入力も新しい表示日に揃える(変更ハンドラが選択解除と再描画を行う)
            self._date_input.value = self._state.view_date.isoformat()
        if suspended:
            ui.notify("処理が長く止まっていたため、最後に動作していた時刻で実行を停止しました", type="warning")
        if suspended or rolled:
            self._refresh_all()

    def _apply_over_estimate_color(self, label: ui.label, item_id: str) -> None:
        # 累積経過時間が見積りを超えたら赤、それ以外は通常の強調色で表示する
        if self._service.is_over_estimate(item_id):
            label.classes(add="text-negative", remove="text-primary")
        else:
            label.classes(add="text-primary", remove="text-negative")

    def _update_running_indicator(self) -> None:
        assert self._running_indicator is not None
        assert self._running_name_label is not None
        assert self._running_remaining_label is not None
        running = self._service.running_record()
        if running is None:
            self._running_indicator.set_visibility(False)
            return
        self._running_indicator.set_visibility(True)
        self._running_name_label.set_text(running.item_name)
        self._running_remaining_label.set_text(self._remaining_display(running.item_id))

    def _remaining_display(self, item_id: str) -> str:
        item = next((i for i in self._service.items if i.id == item_id), None)
        if item is None:
            return "-"
        # 本日だけの限定見積りがあれば、本日の実行時間を引いた残りを優先して表示する
        today_remaining = self._service.today_remaining_seconds(item_id, date.today())
        if today_remaining is not None:
            return format_duration(today_remaining)
        if item.estimate_hours <= 0:
            return "-"
        return format_duration(self._service.remaining_seconds(item_id))

    @ui.refreshable_method
    def render(self) -> None:
        self._elapsed_label = None
        self._elapsed_item_id = None
        self._row_elements = {}
        self.list_container.clear()
        with self.list_container:
            today = date.today()
            view_date = self._state.view_date
            # 実行中のアイテムは、絞り込み(完了状態・対象日。稼働日だけ表示の休日や0:00を越えた後を含む)に
            # 関わらず元の並びの位置で表示する。行が消えると止められないため
            running = self._service.running_record()
            running_item_id = running.item_id if running is not None else None
            self._group_summaries = {s.group.id: s for s in self._service.group_summaries()}  # 1回の描画で1度だけ計算する
            due = self._service.items_due_today(view_date)
            shown_ids = {item.id for item in due if matches_done_filter(item, view_date, self._state.done_filter)}
            # 対象日でない実行中のアイテムは、今日の表示のときだけ足す(過去・未来の日の閲覧には出さない)
            if running_item_id is not None and (view_date == today or any(i.id == running_item_id for i in due)):
                shown_ids.add(running_item_id)
            items = [item for item in self._service.items if item.id in shown_ids]
            self._rendered_item_ids = [item.id for item in items]
            if not items:
                ui.label("").classes("text-gray-400 italic h-8")
            else:
                for item in items:
                    self._render_row(item, today, view_date)
        if self._new_item_input is not None:
            self._new_item_input.set_autocomplete(self._service.item_name_candidates())
        self._update_work_balance()
        self._update_projected_end()
        self._update_running_indicator()

    def _update_projected_end(self) -> None:
        """今日の残りを全部行った場合の終了予定時刻を、残り時間ラベルの隣に表示する(今日の表示中だけ。未完了があっても本日の見積りが無く残りが0なら`-(本日の見積りなし)`、未完了が無ければ隠す)。"""
        label = self._projected_end_label
        if label is None:
            return
        now = datetime.now()
        projected = self._service.projected_end(now)
        has_remaining = projected.total_remaining > 0
        visible = self._state.view_date == now.date() and (has_remaining or projected.pending_items > 0)
        label.set_visibility(visible)
        if not visible:
            return
        if not has_remaining:
            # 未完了のアイテムはあるが見積りが無く、残りを計算できない
            label.set_text("終了予定 -(本日の見積りなし)")
            if self._projected_end_tooltip is not None:
                self._projected_end_tooltip.set_text("未完了のアイテムに本日の見積りが無いため、終了予定を計算できません")
            return
        label.set_text(format_projected_end(now, projected.total_remaining))
        if self._projected_end_tooltip is not None:
            lines = [f"残り作業 {format_estimate(projected.work_remaining / 3600)}"]
            if projected.break_remaining > 0:
                lines.append(f"休憩(見積り) {format_estimate(projected.break_remaining / 3600)}")
            if projected.break_shortfall > 0:
                lines.append(
                    f"休憩の不足 {format_estimate(projected.break_shortfall / 3600)}"
                    f"(作業 {format_estimate(projected.work_total / 3600)} → {format_estimate(required_break_seconds(projected.work_total) / 3600)}以上)"
                )
            self._projected_end_tooltip.set_text("\n".join(lines))

    def _update_work_balance(self) -> None:
        """標準労働時間から表示日の本日の見積り合計を引いた残りを、日付切り替えの隣に表示する。"""
        label = self._work_balance_label
        if label is None:
            return
        view_date = self._state.view_date
        has_estimate = any(
            today_estimate_seconds(item, view_date) is not None and not is_skipped(item, view_date)
            for item in self._service.items_due_today(view_date)
        )
        label.set_visibility(has_estimate)
        if not has_estimate:
            return
        standard_hours = self._get_standard_work_hours()
        text, over = format_work_balance(standard_hours, self._service.today_estimate_total_seconds(view_date))
        label.set_text(text)
        if self._work_balance_tooltip is not None:
            self._work_balance_tooltip.set_text(f"標準労働時間 {standard_hours:g}時間 − 本日の見積り合計")
        if over:
            label.classes(add="text-negative", remove="text-gray-600")
        else:
            label.classes(add="text-gray-600", remove="text-negative")

    def _render_row(self, item: TodoItem, today: date, view_date: date) -> None:
        running = self._service.running_record()
        is_running = running is not None and running.item_id == item.id
        is_selected = item.id in self._state.selected_item_ids

        # 区切りは帯らしく上下の余白を詰め、名前と時間だけを小さめの文字で出す
        divider = item.divider_color is not None
        classes = "w-full items-center gap-3 rounded cursor-pointer border"
        classes += " px-2 py-0.5 text-sm" if divider else " p-2"
        classes += " border-primary bg-blue-50" if is_selected else " border-transparent"

        with ui.row().classes(classes) as row:
            self._row_elements[item.id] = row
            if item.divider_color is not None:
                # 区切りは選んだ色を半透明の背景にする。濃さと文字色はテーマ別に_DIVIDER_CSSで切り替える
                row.classes("todo-divider").style(
                    f"--divider-rgb: {divider_rgb(item.divider_color)};"
                    f" --divider-text-light: {divider_text_color(item.divider_color, 0.6)};"
                    f" --divider-text-dark: {divider_text_color(item.divider_color, 0.85, (30, 30, 30))}"
                )
            row.on("click", lambda e, i=item.id: self._on_row_click(i, e), args=["ctrlKey", "metaKey", "shiftKey"])
            row.on("dblclick", lambda i=item.id: self._toggle(i))
            if not divider:
                category = self._service.category_for_item(item.id)
                expired_mark = "❗️" if category is not None and is_category_expired(category, today) else ""
                category_label = f"{expired_mark}{category.name}" if category is not None else "未定"
                category_color = category.color if category is not None else "grey"
                with ui.badge(category_label).props(f"outline color={category_color}"):
                    if expired_mark and category is not None:
                        ui.tooltip(expired_category_tooltip(category))
                summary = self._group_summaries.get(item.group_id) if item.group_id else None
                if summary is not None:
                    group = summary.group
                    path = [self._group_summaries[g.id] for g in group_path(self._service.groups, group.id) if g.id in self._group_summaries]
                    with ui.badge(group.name).props(f"color={group.color}").classes("ellipsis").style("max-width: 12rem"):
                        ui.tooltip(format_group_tooltip(path)).style("white-space: pre-line")
                if item.difficulty is not None:
                    with ui.badge(DIFFICULTY_LABELS[item.difficulty]).props(f"color={DIFFICULTY_COLORS[item.difficulty]}"):
                        ui.tooltip(f"難易度: {DIFFICULTY_LABELS[item.difficulty]}")
            skipped = is_skipped(item, view_date)
            name_classes = "font-medium"
            if is_done(item, view_date):
                name_classes += f" {DONE_TEXT_CLASSES}"
            elif skipped:
                name_classes += f" {SKIPPED_TEXT_CLASSES}"
            ui.label(item.name).classes(name_classes)
            if not divider:
                render_link_button(build_link_entries(item, self._service.link_templates))
            if skipped:
                ui.badge("スキップ").props("outline color=grey")
            if not divider:
                carried_text = carried_badge_text(item)
                if carried_text is not None:
                    ui.badge(carried_text).props("outline color=orange")
                # 稼働日だけ表示はバッジに付けず(表示が長くなるため)、チップで次の対象日と一緒に示す
                with ui.badge(schedule_label(item, mark_workdays=False)).props("outline"):
                    tip = schedule_tip(item, today, self._service.is_workday)
                    if tip is not None:
                        ui.tooltip(tip).style("white-space: pre-line")
            if is_running:
                assert running is not None
                label = ui.label(format_duration(running.elapsed_seconds(datetime.now())))
                label.classes("font-mono")
                self._apply_over_estimate_color(label, item.id)
                self._elapsed_label = label
                self._elapsed_item_id = item.id
            else:
                total = self._service.today_total_seconds(item.id, view_date)
                if total > 0:
                    over = self._service.is_over_estimate(item.id)
                    ui.label(f"{'本日' if view_date == today else ''}合計 {format_duration(total)}").classes(
                        "font-mono " + ("text-negative" if over else "text-gray-500")
                    )
            if item.estimate_hours > 0:
                ui.label(f"見積り {format_estimate(item.estimate_hours)}").classes("text-gray-400 text-sm")
            elif needs_estimate(item, view_date) and today_estimate_seconds(item, today) is None:
                # 本日の見積りは実際の今日だけ有効なので、別の日の表示中でも、設定済みなら出さない
                with ui.badge("見積りなし").props("outline color=orange"):
                    ui.tooltip("見積り未設定(編集で設定できます)")
            today_estimate = today_estimate_seconds(item, today)
            if today_estimate is not None:
                ui.label(f"本日の見積り {format_estimate(today_estimate / 3600)}").classes("text-gray-400 text-sm")
