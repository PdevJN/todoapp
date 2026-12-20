from __future__ import annotations

import copy
import functools
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from typing import Concatenate, NamedTuple, Protocol

from todoapp.domain.models import (
    INTERRUPT_NAME,
    MANUAL_ITEM_ID_PREFIX,
    REPEATING_SCHEDULES,
    NthWeekday,
    UNCATEGORIZED_NAME,
    AppData,
    Category,
    DailyEstimate,
    Difficulty,
    DoneFilter,
    ExecutionRecord,
    Group,
    group_descendant_ids,
    group_parent_id,
    ItemLink,
    LinkTemplate,
    ScheduleType,
    TodoItem,
    ordered_groups,
    can_carry_over,
    can_propose_carry_over,
    carry_over_target,
    is_category_expired,
    is_break_item,
    is_divider,
    is_done,
    is_finished,
    is_due_today,
    is_skipped,
    DEFAULT_BREAK_RULE,
    BreakRule,
    required_break_seconds,
    matches_done_filter,
    resolve_link_url,
    today_estimate_seconds,
)
from todoapp.domain.estimate_suggestion import EstimateSuggestion, suggest_today_estimate
from todoapp.domain.undo import Snapshot, UndoHistory
from todoapp.domain.work_summary import (
    BreakdownRow,
    WorkSummary,
    build_breakdown,
    build_work_summary,
    is_workday,
    next_workday,
)


def undoable[**P, R](
    label: str,
) -> Callable[[Callable[Concatenate[TodoService, P], R]], Callable[Concatenate[TodoService, P], R]]:
    """編集系のメソッドをUndoの対象にする。呼び出しの前後で状態が変わった場合だけ、履歴へ積む。

    メソッド同士が呼び合う場合(例: `delete_category`→`delete_categories`)は、一番外側の呼び出しだけを1操作として扱う。
    """

    def decorator(method: Callable[Concatenate[TodoService, P], R]) -> Callable[Concatenate[TodoService, P], R]:
        @functools.wraps(method)
        def wrapper(self: TodoService, /, *args: P.args, **kwargs: P.kwargs) -> R:
            with self.undo_group(label):
                return method(self, *args, **kwargs)

        return wrapper

    return decorator


class TodoRepository(Protocol):
    def load(self) -> AppData: ...
    def save(self, data: AppData) -> None: ...


class AliveStore(Protocol):
    """実行中の「最後に動作していた時刻」の保存先。アプリの終了後に、実行を止める時刻として使う。"""

    def load(self) -> datetime | None: ...
    def save(self, value: datetime) -> None: ...


# 実行中は、この間隔で生存時刻を保存する(強制終了しても、記録のずれがこの秒数程度に収まる)
ALIVE_SAVE_INTERVAL_SECONDS = 2
# 1秒タイマーの呼び出しがこの秒数より空いたら、スリープ等で処理が止まっていたとみなす
SUSPEND_GAP_SECONDS = 60


class ItemGapRow(NamedTuple):
    """アイテムごとの集計1行分。累積・見積り・GAPは、削除済みアイテムや見積り未設定の場合`None`。"""

    name: str
    today_seconds: float
    cumulative_seconds: float | None
    estimate_seconds: int | None
    gap_seconds: float | None  # 累積経過時間 - 見積り(超過が正)
    done: bool = False
    today_estimate_seconds: int | None = None  # 本日だけの限定見積り(未設定は`None`)
    difficulty: Difficulty | None = None


class DifficultySummary(NamedTuple):
    """難易度ごとの集計1行分。`gap_seconds`は見積りがあるアイテムだけの累積−見積り(1件も無ければ`None`)。"""

    difficulty: Difficulty | None
    item_count: int
    estimate_seconds: int | None
    cumulative_seconds: float
    gap_seconds: float | None
    estimated_count: int


class InterruptTotals(NamedTuple):
    """本日の割り込みの集計。`rows`は(種類名・件数・秒)で、`""`は未分類。`planned_seconds`は予定タスク(アイテムに紐づく記録)の秒。"""

    rows: list[tuple[str, int, float]]
    planned_seconds: float


class GroupTotals(NamedTuple):
    item_count: int
    estimate_seconds: int | None  # 見積りが設定されたアイテムの見積りの和。1件も無ければNone
    cumulative_seconds: float  # 全アイテム(見積り未設定を含む)の累積経過時間の和
    over_count: int  # 累積が見積りを超えているアイテムの数
    estimated_cumulative_seconds: float = 0.0  # 見積りが設定されたアイテムだけの累積経過時間の和
    estimated_count: int = 0  # 見積りが設定されたアイテムの数
    unfinished_count: int = 0  # 終わっていないアイテムの数(`is_finished()`。集計画面の`進行中のみ`の絞り込み用)

    @property
    def remaining_seconds(self) -> float | None:
        """見積りのあるアイテムだけの 見積り合計 − 累積合計(マイナスは超過)。見積りが無ければNone。"""
        return None if self.estimate_seconds is None else self.estimate_seconds - self.estimated_cumulative_seconds


class GroupSummary(NamedTuple):
    """グループの合計。先頭の5項目は、子孫のグループのアイテムを含む。`direct`は直接入れたアイテムだけ。"""

    group: Group
    item_count: int
    estimate_seconds: int | None
    cumulative_seconds: float
    over_count: int
    parent_id: str | None = None
    depth: int = 1
    direct: GroupTotals = GroupTotals(0, None, 0.0, 0)
    estimated_cumulative_seconds: float = 0.0  # 見積りが設定されたアイテムだけの累積経過時間の和
    estimated_count: int = 0  # 見積りが設定されたアイテムの数
    unfinished_count: int = 0  # 終わっていないアイテムの数(子孫を含む。`is_finished()`)

    @property
    def remaining_seconds(self) -> float | None:
        """見積りのあるアイテムだけの 見積り合計 − 累積合計(マイナスは超過)。見積りが無ければNone。

        見積りの無いアイテムの累積まで引くと、見積りを付けていないだけで超過に見えるため除く(難易度別のGAPと同じアイテムで数える)。
        """
        return None if self.estimate_seconds is None else self.estimate_seconds - self.estimated_cumulative_seconds

    def as_direct(self) -> GroupSummary:
        """直接入れたアイテムだけの合計に置き換えたコピー(表示の整形に同じ関数を使うため)。"""
        d = self.direct
        return self._replace(
            item_count=d.item_count,
            estimate_seconds=d.estimate_seconds,
            cumulative_seconds=d.cumulative_seconds,
            over_count=d.over_count,
            estimated_cumulative_seconds=d.estimated_cumulative_seconds,
            estimated_count=d.estimated_count,
            unfinished_count=d.unfinished_count,
        )


def _group_totals(members: list[TodoItem], cumulative: dict[str, float], today: date) -> GroupTotals:
    # 見積りは10分=0.1666…時間のような小数で保存されるため、秒に丸める(`is_over_estimate`と同じ)
    estimates = {item.id: round(item.estimate_hours * 3600) for item in members}
    with_estimate = [seconds for seconds in estimates.values() if seconds > 0]
    estimated = [item for item in members if estimates[item.id] > 0]
    over = sum(1 for item in members if 0 < estimates[item.id] < cumulative.get(item.id, 0.0))
    return GroupTotals(
        item_count=len(members),
        estimate_seconds=sum(with_estimate) if with_estimate else None,
        cumulative_seconds=sum(cumulative.get(item.id, 0.0) for item in members),
        over_count=over,
        estimated_cumulative_seconds=sum(cumulative.get(item.id, 0.0) for item in estimated),
        estimated_count=len(estimated),
        unfinished_count=sum(1 for item in members if not is_finished(item, today)),
    )


class ProjectedEnd(NamedTuple):
    """`TodoService.projected_end()`の結果(秒)。"""

    work_remaining: float
    break_remaining: float
    break_shortfall: float
    work_total: float
    pending_items: int = 0  # 見積りの有無に関わらず、未完了・未スキップの休憩以外のアイテム数

    @property
    def total_remaining(self) -> float:
        return self.work_remaining + self.break_remaining + self.break_shortfall


class TodoService:
    def __init__(
        self,
        repository: TodoRepository,
        clock: Callable[[], datetime] = datetime.now,
        alive_store: AliveStore | None = None,
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._alive_store = alive_store
        self._last_tick: datetime | None = None
        self._alive_saved_at: datetime | None = None
        self._data = repository.load()
        self._history = UndoHistory()
        self._recent_group_ids: list[str] = []  # 最近割り当てたグループ(メモリのみ)
        self._proposed_date: date | None = None  # 繰越を提案した日(メモリのみ。全画面で共有)
        self._undo_depth = 0
        self._holidays: Mapping[date, str] = {}  # 稼働日の判定に使う祝日データ。未設定の間は土日だけを除く

    @property
    def items(self) -> list[TodoItem]:
        return self._data.items

    @property
    def records(self) -> list[ExecutionRecord]:
        return self._data.records

    @property
    def categories(self) -> list[Category]:
        return self._data.categories

    @property
    def groups(self) -> list[Group]:
        return self._data.groups

    @property
    def link_templates(self) -> list[LinkTemplate]:
        return self._data.link_templates

    @property
    def estimate_history(self) -> list[DailyEstimate]:
        return self._data.estimate_history

    @property
    def workday_overrides(self) -> dict[date, bool]:
        return self._data.workday_overrides

    @property
    def workweek(self) -> frozenset[int]:
        """稼働する曜日の既定(date.weekday()の番号)。"""
        return self._data.workweek

    def _save(self) -> None:
        self._repository.save(self._data)

    def _snapshot(self) -> Snapshot:
        return Snapshot(
            items=copy.deepcopy(self._data.items),
            categories=copy.deepcopy(self._data.categories),
            link_templates=copy.deepcopy(self._data.link_templates),
            groups=copy.deepcopy(self._data.groups),
            estimate_history=copy.deepcopy(self._data.estimate_history),
        )

    def _restore(self, snapshot: Snapshot) -> None:
        # 履歴側のスナップショットを後から書き換えないよう、コピーを戻す
        self._data.items = copy.deepcopy(snapshot.items)
        self._data.categories = copy.deepcopy(snapshot.categories)
        self._data.link_templates = copy.deepcopy(snapshot.link_templates)
        self._data.groups = copy.deepcopy(snapshot.groups)
        self._data.estimate_history = copy.deepcopy(snapshot.estimate_history)
        items_by_id = {item.id: item for item in self._data.items}
        for record in self._data.records:
            item = items_by_id.get(record.item_id)
            if item is not None:
                record.item_name = item.name  # 名前変更は既存の記録の名前も揃える仕様なので、復元後も揃え直す
        running = self.running_record()
        if running is not None and running.interrupt_kind is None:
            item = items_by_id.get(running.item_id)
            today = self._clock().date()
            # アイテムが無い、または完了・スキップ・未定になった場合は、削除・完了・スキップと同じく記録を残して停止する
            if (
                item is None
                or is_done(item, today)
                or is_skipped(item, today)
                or item.schedule_type is ScheduleType.UNDECIDED
            ):
                self.stop_running()
                return
        self._save()

    @contextmanager
    def undo_group(self, label: str) -> Iterator[None]:
        """ブロック内の編集操作を、Undoの1件にまとめる(入れ子の場合は一番外側だけ)。状態が変わらなければ積まない。"""
        if self._undo_depth > 0:
            yield
            return
        before = self._snapshot()
        self._undo_depth += 1
        try:
            yield
        finally:
            self._undo_depth -= 1
        if self._snapshot() != before:
            self._history.push(label, before)

    def undo(self) -> str | None:
        """直前の編集操作を取り消し、その操作名を返す。履歴が空なら`None`。"""
        entry = self._history.undo(self._snapshot())
        if entry is None:
            return None
        label, snapshot = entry
        self._restore(snapshot)
        return label

    def redo(self) -> str | None:
        """取り消した操作をやり直し、その操作名を返す。やり直す操作が無ければ`None`。"""
        entry = self._history.redo(self._snapshot())
        if entry is None:
            return None
        label, snapshot = entry
        self._restore(snapshot)
        return label

    def _find_item(self, item_id: str) -> TodoItem:
        for item in self._data.items:
            if item.id == item_id:
                return item
        raise KeyError(item_id)

    def _find_record(self, record_id: str) -> ExecutionRecord:
        for record in self._data.records:
            if record.id == record_id:
                return record
        raise KeyError(record_id)

    def _find_category(self, category_id: str) -> Category:
        for category in self._data.categories:
            if category.id == category_id:
                return category
        raise KeyError(category_id)

    def _find_group(self, group_id: str) -> Group:
        for group in self._data.groups:
            if group.id == group_id:
                return group
        raise KeyError(group_id)

    def _find_link_template(self, template_id: str) -> LinkTemplate:
        for template in self._data.link_templates:
            if template.id == template_id:
                return template
        raise KeyError(template_id)

    @undoable("アイテムを追加")
    def add_item(
        self,
        name: str,
        schedule_type: ScheduleType,
        anchor_date: date,
        estimate_hours: float = 0.0,
    ) -> TodoItem:
        item = TodoItem(
            name=name,
            schedule_type=schedule_type,
            anchor_date=anchor_date,
            estimate_hours=estimate_hours,
        )
        self._data.items.append(item)
        self._save()
        return item

    @undoable("アイテムを編集")
    def edit_item(
        self,
        item_id: str,
        *,
        name: str | None = None,
        schedule_type: ScheduleType | None = None,
        anchor_date: date | None = None,
        estimate_hours: float | None = None,
        today_estimate_hours: float | None = None,
    ) -> None:
        item = self._find_item(item_id)
        if name is not None:
            item.name = name
            # 実行記録は開始時点のアイテム名を保持しているため、リネーム後も同じタスクとして
            # 見えるよう、このアイテムの既存の記録の名前も揃える
            for record in self._data.records:
                if record.item_id == item_id:
                    record.item_name = name
        if schedule_type is not None:
            item.schedule_type = schedule_type
        if anchor_date is not None:
            item.anchor_date = anchor_date
        if estimate_hours is not None:
            item.estimate_hours = estimate_hours
        if today_estimate_hours is not None:
            # 限定見積りは設定した日だけ有効。0で解除した日も、その日は「設定済み」として日付を残す
            # (毎回の見積りが、解除した日に再び入らないようにするため)
            item.today_estimate_hours = today_estimate_hours
            today = self._clock().date()
            item.today_estimate_date = today
            item.today_estimate_auto = False  # 手で入れた値は、対象日でなくなっても取り消さない
            # スキップ中は稼働集計の履歴に残さない(解除したときに記録する)
            seconds = 0 if is_skipped(item, today) else round(today_estimate_hours * 3600)
            self._record_daily_estimate(item_id, today, seconds)
        self._save()

    def _record_daily_estimate(self, item_id: str, day: date, seconds: int) -> None:
        """日ごとの見積り履歴を更新する(同じ日・アイテムは1件だけ。0秒は削除)。

        既存の1件は同じ位置で置き換える(付け直すと順序だけが変わり、変更の無い保存がUndoの履歴に積まれるため)。
        """
        history = self._data.estimate_history
        for index, entry in enumerate(history):
            if entry.day == day and entry.item_id == item_id:
                if seconds > 0:
                    entry.seconds = seconds
                else:
                    del history[index]
                return
        if seconds > 0:
            history.append(DailyEstimate(day, item_id, seconds))

    def running_record(self) -> ExecutionRecord | None:
        for record in self._data.records:
            if record.is_running:
                return record
        return None

    def start(self, item_id: str) -> None:
        item = self._find_item(item_id)
        self.stop_running()
        now = self._clock()
        self._data.records.append(ExecutionRecord(item_id=item.id, item_name=item.name, start_time=now))
        self._save()
        # 停止中の空白(スリープ等)を中断と取り違えないよう、開始時点から数え直す
        self._touch_alive(now, force=True)

    def is_interrupt_running(self) -> bool:
        running = self.running_record()
        return running is not None and running.interrupt_kind is not None

    def start_interrupt(self) -> ExecutionRecord:
        """割り込みの計測を始める(実行中のアイテム・割り込みは先に停止する)。アイテムを持たない未分類の記録を作る。"""
        self.stop_running()
        now = self._clock()
        record = ExecutionRecord(item_id="", item_name=INTERRUPT_NAME, start_time=now, manual=True, interrupt_kind="")
        record.item_id = f"{MANUAL_ITEM_ID_PREFIX}{record.id}"
        self._data.records.append(record)
        self._save()
        self._touch_alive(now, force=True)
        return record

    def stop_interrupt(self) -> ExecutionRecord | None:
        """実行中の割り込みを停止して返す。実行中が割り込みでなければ何もしない。"""
        running = self.running_record()
        if running is None or running.interrupt_kind is None:
            return None
        self.stop_running()
        return running

    def _find_finished_interrupt(self, record_id: str) -> ExecutionRecord:
        record = self._find_record(record_id)
        if record.interrupt_kind is None and not record.from_interrupt:
            raise ValueError("割り込みの記録ではありません")
        if record.is_running:
            raise ValueError("実行中の割り込みは割り振れません")
        return record

    def set_interrupt_kind(self, record_id: str, kind: str, category_id: str | None = None) -> None:
        """終了した割り込みに種類とカテゴリ(未指定は`未定`)を付ける。名前も種類の名前にする(未分類は`割り込み`)。Undoの対象外。"""
        record = self._find_finished_interrupt(record_id)
        if category_id is not None:
            self._find_category(category_id)  # 存在しなければ、何も変えずにKeyError
        # 予定タスクへ付け替え済みの記録は、割り込みの記録へ戻す(アイテムの累積から外れる)
        record.item_id = f"{MANUAL_ITEM_ID_PREFIX}{record.id}"
        record.manual = True
        record.from_interrupt = False
        record.category_id = category_id
        record.interrupt_kind = kind
        record.item_name = kind or INTERRUPT_NAME
        self._save()

    def rename_interrupt_kinds(self, renames: Mapping[str, str]) -> None:
        """種類の名前の変更(元の名前→新しい名前)を記録へ一度に反映する。入れ替えても混ざらない。

        記録の名前が元の種類名のままなら、名前も新しい種類名にする。未分類(`""`)は対象外。Undoの対象外。
        """
        changed = False
        for record in self._data.records:
            old = record.interrupt_kind
            if not old or old not in renames or renames[old] == old:
                continue
            new = renames[old]
            record.interrupt_kind = new
            if record.item_name == old:
                record.item_name = new
            changed = True
        if changed:
            self._save()

    def assign_interrupt_to_item(self, record_id: str, item_id: str) -> None:
        """終了した割り込みを、アイテムの通常の記録へ付け替える(以後はそのアイテムの累積に入る)。Undoの対象外。"""
        record = self._find_finished_interrupt(record_id)
        item = self._find_item(item_id)
        record.item_id = item.id
        record.item_name = item.name
        record.manual = False
        record.interrupt_kind = None
        record.category_id = None
        record.from_interrupt = True  # 付け替え後も、割り込みから来た記録だと分かるように残す
        self._save()

    def recover_interrupted(self) -> None:
        """前回の終了時に実行中のまま残った記録を、最後に動作していた時刻で停止する(起動時に1回呼ぶ)。"""
        running = self.running_record()
        if running is None:
            return
        alive = self._alive_store.load() if self._alive_store is not None else None
        # 生存時刻が無い・開始より前の場合は開始時刻で、未来の場合は現在で閉じる
        end = running.start_time if alive is None else max(min(alive, self._clock()), running.start_time)
        self._close_at(running, end)
        self._save()

    def stop_on_shutdown(self) -> None:
        """アプリの正常終了時に、実行中の記録を現在時刻で停止する(0:00を跨ぐ場合は日ごとに分割する)。"""
        running = self.running_record()
        if running is None:
            return
        self._close_at(running, self._clock())
        self._save()

    def keep_alive(self, *, detect_suspend: bool) -> bool:
        """実行中の見守り(1秒タイマーから呼ぶ)。0:00を跨いだ記録を分割して継続し、生存時刻を保存する。

        `detect_suspend`が真で、スリープ等により呼び出しが長く空いていた場合は、最後に動作していた時刻で
        停止して`True`を返す。偽の場合は、空いていても停止せず計測を続ける。
        """
        now = self._clock()
        running = self.running_record()
        if running is None:
            self._last_tick = now
            return False
        last = self._last_tick
        if detect_suspend and last is not None and (now - last).total_seconds() > SUSPEND_GAP_SECONDS:
            self._close_at(running, last)
            self._save()
            return True
        if self._split_at_midnights(running, now) is not running:
            self._save()
        self._touch_alive(now)
        return False

    def _touch_alive(self, now: datetime, *, force: bool = False) -> None:
        self._last_tick = now
        if self._alive_store is None:
            return
        saved_at = self._alive_saved_at
        if force or saved_at is None or (now - saved_at).total_seconds() >= ALIVE_SAVE_INTERVAL_SECONDS:
            self._alive_store.save(now)
            self._alive_saved_at = now

    def _close_at(self, record: ExecutionRecord, end: datetime) -> None:
        """記録を`end`で閉じる。0:00を跨ぐ場合は日ごとに分割する。"""
        end = max(end, record.start_time)
        self._split_at_midnights(record, end).end_time = end

    def _split_at_midnights(self, record: ExecutionRecord, until: datetime) -> ExecutionRecord:
        """`until`より前の0:00で記録を日ごとに分割し、`until`と同じ日の最後の記録を返す(終了時刻は未設定)。"""
        while True:
            boundary = datetime.combine(record.start_time.date() + timedelta(days=1), time.min)
            if boundary >= until:
                return record
            rest = ExecutionRecord(
                item_id=record.item_id,
                item_name=record.item_name,
                start_time=boundary,
                manual=record.manual,
                category_id=record.category_id,
                interrupt_kind=record.interrupt_kind,
                from_interrupt=record.from_interrupt,
            )
            record.end_time = boundary
            self._data.records.insert(self._data.records.index(record) + 1, rest)
            record = rest

    def stop_running(self) -> None:
        record = self.running_record()
        if record is not None:
            record.end_time = self._clock()
            self._save()

    def toggle_execution(self, item_id: str) -> None:
        running = self.running_record()
        if running is not None and running.item_id == item_id:
            self.stop_running()
        else:
            self.start(item_id)

    def cancel_running(self, item_id: str) -> None:
        record = self.running_record()
        if record is not None and record.item_id == item_id:
            self._data.records.remove(record)
            self._save()

    @undoable("アイテムを削除")
    def delete_item(self, item_id: str) -> None:
        running = self.running_record()
        if running is not None and running.item_id == item_id:
            self.stop_running()
        self._data.items = [item for item in self._data.items if item.id != item_id]
        self._save()

    @undoable("アイテムを削除")
    def delete_items(self, item_ids: Iterable[str]) -> None:
        ids = set(item_ids)
        running = self.running_record()
        if running is not None and running.item_id in ids:
            running.end_time = self._clock()
        self._data.items = [item for item in self._data.items if item.id not in ids]
        self._save()

    @undoable("アイテムの並び替え")
    def reorder(self, old_index: int, new_index: int) -> None:
        item = self._data.items.pop(old_index)
        self._data.items.insert(new_index, item)
        self._save()

    @undoable("アイテムの並び替え")
    def move_item_to(self, item_id: str, target_id: str) -> None:
        """アイテムを、対象アイテムのいま居る位置へ移動する(表示を絞っていても全体の並びを正しく更新するため)。"""
        item = self._find_item(item_id)
        target_index = next(i for i, other in enumerate(self._data.items) if other.id == target_id)
        self._data.items.remove(item)
        self._data.items.insert(target_index, item)
        self._save()

    def items_due_today(self, today: date, done_filter: DoneFilter = DoneFilter.ALL) -> list[TodoItem]:
        workday = self.is_workday(today)
        return [
            item
            for item in self._data.items
            if is_due_today(item, today, workday) and matches_done_filter(item, today, done_filter)
        ]

    def item_name_candidates(self) -> list[str]:
        """新規アイテム名の入力補完の候補。既存アイテム(新しい登録順)、実行記録(新しい順)の名前を重複なしで返す。"""
        names = [item.name for item in reversed(self._data.items)]
        names += [record.item_name for record in sorted(self._data.records, key=lambda r: r.start_time, reverse=True)]
        # dict.fromkeysは最初に現れた順を保って重複を除く。空の名前は候補にしない
        return [name for name in dict.fromkeys(names) if name]

    @undoable("完了の切り替え")
    def set_done(self, item_ids: Iterable[str], done: bool, today: date) -> None:
        ids = set(item_ids)
        for item in self._data.items:
            if item.id in ids:
                item.done_date = today if done else None
                if done:
                    item.skip_date = None  # 完了とスキップは両立しない
        running = self.running_record()
        if done and running is not None and running.item_id in ids:
            self.stop_running()
            return
        self._save()

    def toggle_done(self, item_ids: Iterable[str], today: date) -> None:
        """1件でも未完了があれば全て完了に、全て完了済みなら全て未完了に戻す。"""
        ids = set(item_ids)
        items = [item for item in self._data.items if item.id in ids]
        all_done = bool(items) and all(is_done(item, today) for item in items)
        self.set_done(ids, not all_done, today)

    @undoable("スキップの切り替え")
    def set_skipped(self, item_ids: Iterable[str], skipped: bool, today: date) -> None:
        """繰り返し(毎日・週次・月次)のアイテムを、その日だけスキップ(または解除)する。実行中なら停止する。

        今日の見積り履歴は、スキップで外し、解除で戻す。
        """
        ids = set(item_ids)
        for item in self._data.items:
            if item.id in ids and item.schedule_type in REPEATING_SCHEDULES:
                item.skip_date = today if skipped else None
                if skipped:
                    item.done_date = None  # 完了とスキップは両立しない
                # 作業しない日の見積りを稼働集計に残さないよう、スキップ中は今日の履歴から外す(解除で戻す)
                seconds = None if skipped else today_estimate_seconds(item, today)
                self._record_daily_estimate(item.id, today, seconds or 0)
        running = self.running_record()
        if skipped and running is not None and running.item_id in ids:
            self.stop_running()
            return
        self._save()

    def toggle_skipped(self, item_ids: Iterable[str], today: date) -> bool:
        """1件でも未スキップがあれば全てスキップに、全てスキップ済みなら全て解除する。対象(繰り返し)が無ければ何もせず`False`。"""
        ids = set(item_ids)
        items = [item for item in self._data.items if item.id in ids and item.schedule_type in REPEATING_SCHEDULES]
        if not items:
            return False
        all_skipped = all(is_skipped(item, today) for item in items)
        self.set_skipped({item.id for item in items}, not all_skipped, today)
        return True

    def carry_over_candidates(self, item_ids: Iterable[str], today: date) -> list[str]:
        """選択のうち、繰越できる(`can_carry_over()`を満たす)アイテムのidを返す。"""
        ids = set(item_ids)
        return [
            item.id
            for item in self._data.items
            if item.id in ids and can_carry_over(item, today, self.remaining_seconds(item.id))
        ]

    def carry_over_proposals(self, today: date) -> list[str]:
        """前日以前に終わらなかった当日のアイテムのid(`can_propose_carry_over()`)。見積りの有無は問わない。"""
        return [item.id for item in self._data.items if can_propose_carry_over(item, today)]

    def take_carry_over_proposal(self, today: date) -> list[str]:
        """今日まだ提案していなければ、提案する対象のidを返して今日を提案済みにする。対象が無ければ消費しない。"""
        if self._proposed_date == today:
            return []
        ids = self.carry_over_proposals(today)
        if ids:
            self._proposed_date = today
        return ids

    def mark_carry_over_proposed(self, today: date) -> None:
        """今日を提案済みにする(提案をオフにしている間に使い、オンへ戻した直後に提案が出ないようにする)。"""
        self._proposed_date = today

    def carry_over_next_day(self, today: date) -> date:
        """基準日が今日のアイテムの繰越先: 今日より後の最初の稼働日。1年以内に無ければ翌日。"""
        return self.next_workday(today, 1, self._holidays) or today + timedelta(days=1)

    @undoable("繰越")
    def carry_over(
        self, item_ids: Iterable[str], today: date, target: date | None = None, *, proposal: bool = False
    ) -> list[str]:
        """未完了で見積りが残っている当日のアイテムを次の日へ繰り越し、繰り越したidを返す(対象外は変更しない)。

        `target`を指定すると、その日へ繰り越す(基準日が`target`以降のアイテムは対象外)。
        省略すると、基準日が過去なら今日、今日なら次の稼働日(`carry_over_next_day()`)へ繰り越す。
        見積りと累積はそのままなので、残り時間は繰越先でも続く。実行中なら停止する(記録は残す)。
        `proposal`なら、見積りの有無を問わない提案の対象(`can_propose_carry_over()`)を繰り越す。
        """
        ids = set(item_ids)
        carried: list[str] = []
        next_day = self.carry_over_next_day(today)
        for item in self._data.items:
            if item.id not in ids:
                continue
            if proposal:
                if not can_propose_carry_over(item, today):
                    continue
            elif not can_carry_over(item, today, self.remaining_seconds(item.id)):
                continue
            destination = carry_over_target(item, today, next_day) if target is None else target
            if destination <= item.anchor_date:
                continue
            if item.carried_from is None:
                item.carried_from = item.anchor_date
            item.anchor_date = destination
            carried.append(item.id)
        if not carried:
            return []
        running = self.running_record()
        if running is not None and running.item_id in carried:
            self.stop_running()
        else:
            self._save()
        return carried

    def cumulative_seconds(self, item_id: str) -> float:
        now = self._clock()
        return sum(r.elapsed_seconds(now) for r in self._data.records if r.item_id == item_id)

    def today_total_seconds(self, item_id: str, today: date) -> float:
        now = self._clock()
        return sum(
            r.elapsed_seconds(now)
            for r in self._data.records
            if r.item_id == item_id and r.start_time.date() == today
        )

    def remaining_seconds(self, item_id: str) -> float:
        item = self._find_item(item_id)
        estimate_seconds = item.estimate_hours * 3600
        return max(estimate_seconds - self.cumulative_seconds(item_id), 0.0)

    def today_remaining_seconds(self, item_id: str, today: date) -> float | None:
        """限定見積りから本日の実行時間を引いた残り。限定見積りが無効なら`None`。"""
        estimate = today_estimate_seconds(self._find_item(item_id), today)
        if estimate is None:
            return None
        return max(estimate - self.today_total_seconds(item_id, today), 0.0)

    def daily_actuals_before(self, item_id: str, today: date) -> list[tuple[date, float]]:
        """そのアイテムの記録を開始日ごとに合計し、`today`より前の日を新しい順に返す(0秒の日は含めない)。

        0:00の分割より前に呼ばれても日を跨いだ分が前日に入らないよう、各記録は開始日の終わりまでで数える。
        """
        now = self._clock()
        totals: dict[date, float] = {}
        for record in self._data.records:
            day = record.start_time.date()
            if record.item_id != item_id or day >= today:
                continue
            end = min(record.end_time or now, datetime.combine(day + timedelta(days=1), time.min))
            totals[day] = totals.get(day, 0.0) + (end - record.start_time).total_seconds()
        return sorted(((day, total) for day, total in totals.items() if total > 0), reverse=True)

    def today_estimate_suggestion(self, item_id: str, today: date) -> EstimateSuggestion | None:
        """実績からの本日の見積りの推奨値。存在しないアイテム・今日より前の実績が無いときは`None`。

        区切り・未定でも返す(フォームで通常に戻したときに出せるよう、隠すのは入力中の状態を見るフォーム側)。
        """
        if not any(i.id == item_id for i in self._data.items):
            return None
        return suggest_today_estimate(self.daily_actuals_before(item_id, today))

    def today_estimate_total_seconds(self, today: date, exclude_item_id: str | None = None) -> int:
        """本日の実行対象アイテムの、有効な限定見積り(完了済みも含む。スキップ中は除く)の合計。編集中のアイテムは除外できる。"""
        total = 0
        for item in self.items_due_today(today):
            if item.id == exclude_item_id or is_skipped(item, today):
                continue
            total += today_estimate_seconds(item, today) or 0
        return total

    def projected_end(self, now: datetime, break_rule: BreakRule = DEFAULT_BREAK_RULE) -> ProjectedEnd:
        """今日の残りを全部行った場合に必要な時間。残りの作業・見積り済みの休憩の残り・休憩の不足分。

        休憩(区切り、またはコピー除外カテゴリ)は、今日の実績と見積り済みの残りの合計が、作業時間の合計から決まる
        必要最低時間に足りない分だけを足す。作業時間の合計は、今日の実績(休憩を除く)と残りの作業の和。
        """
        today = now.date()
        actual_work = 0.0
        actual_break = 0.0
        for record in self._data.records:
            if record.start_time.date() != today:
                continue
            item = next((i for i in self._data.items if i.id == record.item_id), None)
            elapsed = record.elapsed_seconds(now)
            if is_break_item(item, self.category_for_record(record)):
                actual_break += elapsed
            else:
                actual_work += elapsed
        work_remaining = 0.0
        break_remaining = 0.0
        pending_items = 0
        running = self.running_record()
        for item in self.items_due_today(today):
            if is_done(item, today) or is_skipped(item, today):
                continue
            # 通常の見積りは全期間の累積と比べる値で、今日中に終わる量とは限らないため使わない。
            # 今日の分として入力された本日の見積りから、本日の実行時間を引いた残りだけを数える。
            # 今日すでに実行して止めたアイテムは、実績を優先して残り0とする(実行中のものだけ見積りの残りを数える)
            today_estimate = today_estimate_seconds(item, today)
            executed_today = self.today_total_seconds(item.id, today) > 0
            is_running_item = running is not None and running.item_id == item.id
            if executed_today and not is_running_item:
                remaining = 0.0
            else:
                remaining = self.today_remaining_seconds(item.id, today) or 0.0
            if is_break_item(item, self.category_for_item(item.id)):
                break_remaining += remaining
            else:
                work_remaining += remaining
                if today_estimate is None and not executed_today:
                    pending_items += 1
        work_total = actual_work + work_remaining
        shortfall = max(required_break_seconds(work_total, break_rule) - (actual_break + break_remaining), 0)
        return ProjectedEnd(work_remaining, break_remaining, float(shortfall), work_total, pending_items)

    def work_summary(
        self, start: date, end: date, holidays: Mapping[date, str], standard_hours: float
    ) -> WorkSummary:
        """期間の稼働集計。実績は実行記録を開始日ごとに合計する(実行中の記録は現在時刻まで)。"""
        now = self._clock()
        estimates: dict[date, int] = {}
        for entry in self._data.estimate_history:
            if start <= entry.day <= end:
                estimates[entry.day] = estimates.get(entry.day, 0) + entry.seconds
        actuals: dict[date, float] = {}
        for record in self._data.records:
            day = record.start_time.date()
            if start <= day <= end:
                actuals[day] = actuals.get(day, 0.0) + record.elapsed_seconds(now)
        return build_work_summary(
            start=start,
            end=end,
            today=now.date(),
            standard_seconds=round(standard_hours * 3600),
            overrides=self._data.workday_overrides,
            holidays=holidays,
            estimates=estimates,
            actuals=actuals,
            workweek=self._data.workweek,
        )

    def work_breakdown(self, start: date, end: date, by: str) -> list[BreakdownRow]:
        """期間のアイテム別(`by="item"`)・カテゴリ別(`"category"`)の見積り・実績。手動記録・割り込みはアイテム別では1行にまとめる。"""
        now = self._clock()
        items = {item.id: item for item in self._data.items}
        categories = {c.id: c.name for c in self._data.categories}
        names: dict[str, str] = {}
        estimates: dict[str, dict[date, int]] = {}
        actuals: dict[str, dict[date, float]] = {}

        def category_key(category_id: str | None) -> str:
            key = category_id if category_id in categories else ""
            names[key] = categories.get(key, "未定")
            return key

        for entry in self._data.estimate_history:
            if not start <= entry.day <= end:
                continue
            item = items.get(entry.item_id)
            if by == "category":
                key = category_key(item.category_id if item is not None else None)
            else:
                key = entry.item_id
                names.setdefault(key, item.name if item is not None else "(削除済み)")
            days = estimates.setdefault(key, {})
            days[entry.day] = days.get(entry.day, 0) + entry.seconds
        for record in self._data.records:
            day = record.start_time.date()
            if not start <= day <= end:
                continue
            if by == "category":
                category = self.category_for_record(record)
                key = category_key(category.id if category is not None else None)
            elif record.manual:
                key = "manual"
                names[key] = "手動・割り込み"
            else:
                key = record.item_id
                item = items.get(key)
                names[key] = item.name if item is not None else f"{record.item_name}(削除済み)"
            days_actual = actuals.setdefault(key, {})
            days_actual[day] = days_actual.get(day, 0.0) + record.elapsed_seconds(now)
        return build_breakdown(names, estimates, actuals)

    def set_holidays(self, holidays: Mapping[date, str]) -> None:
        """稼働日の判定に使う祝日データを持たせる。画面を開くときと、祝日の手動更新の後に渡す。"""
        self._holidays = holidays

    def is_workday(self, day: date) -> bool:
        """稼働日か(上書き・祝日・曜日の既定)。祝日データが無ければ曜日の既定だけで判定する。"""
        return is_workday(day, self._data.workday_overrides, self._holidays, self._data.workweek)

    def next_workday(self, start: date, step: int, holidays: Mapping[date, str]) -> date | None:
        """`start`の前後で最も近い稼働日(土日祝・稼働日の格子でオフにした日を飛ばす)。"""
        return next_workday(start, step, self._data.workday_overrides, holidays, self._data.workweek)

    def _default_workday(self, day: date) -> bool:
        """上書きが無い場合の稼働日の判定(曜日の既定・祝日)。"""
        return is_workday(day, {}, self._holidays, self._data.workweek)

    def _apply_workday(self, day: date, workday: bool) -> None:
        """日ごとの稼働日の指定。既定と同じ値なら上書きを削除する(保存はしない)。"""
        if workday == self._default_workday(day):
            self._data.workday_overrides.pop(day, None)
        else:
            self._data.workday_overrides[day] = workday

    def set_workday(self, day: date, workday: bool) -> None:
        """日ごとの稼働日の指定を保存する。既定と同じ値なら上書きを削除する。

        Undoの対象外(編集系ではなく、カレンダーでの頻繁な切り替えのため)なので`@undoable`は付けない。
        """
        self._apply_workday(day, workday)
        self._save()

    def reset_workday(self, day: date) -> None:
        """日ごとの上書きを消して既定(曜日の既定・祝日)に戻す。

        上書きの値の反対を指定すると、後から祝日が増えて既定と同じになった上書きを、既定の反対へ変えてしまうため、消すだけにする。
        """
        self._data.workday_overrides.pop(day, None)
        self._save()

    def set_workday_range(self, start: date, end: date, workday: bool) -> None:
        """期間の各日をまとめて稼働日/休みにする(期間の検証は画面側で`validate_period()`を通す)。"""
        for offset in range((end - start).days + 1):
            self._apply_workday(start + timedelta(days=offset), workday)
        self._save()

    def set_workweek(self, workweek: frozenset[int]) -> None:
        """稼働する曜日の既定を保存する。新しい既定と同じ値になった上書きは削除する。"""
        if not workweek:
            raise ValueError("稼働する曜日を1つ以上残してください")
        self._data.workweek = frozenset(workweek)
        self._data.workday_overrides = {
            day: workday for day, workday in self._data.workday_overrides.items() if workday != self._default_workday(day)
        }
        self._save()

    def is_over_estimate(self, item_id: str) -> bool:
        item = self._find_item(item_id)
        # 見積りは10分=0.1666…時間のような小数で保存されるため、秒に丸めてから比べる
        estimate_seconds = round(item.estimate_hours * 3600)
        return estimate_seconds > 0 and self.cumulative_seconds(item_id) > estimate_seconds

    def is_over_today_estimate(self, item_id: str, today: date) -> bool:
        """本日の限定見積りが有効で、本日の実行時間がそれを超えているか(ちょうどは超過にしない)。"""
        estimate = today_estimate_seconds(self._find_item(item_id), today)
        return estimate is not None and self.today_total_seconds(item_id, today) > estimate

    def remaining_hours(self, item_id: str) -> float:
        return self.remaining_seconds(item_id) / 3600

    def today_records(self, today: date) -> list[ExecutionRecord]:
        todays = [r for r in self._data.records if r.start_time.date() == today]
        return sorted(todays, key=lambda r: r.start_time)

    def executed_task_names(self, day: date) -> list[str]:
        """`day`に開始した記録のタスク名を、重複を除いて開始の早い順に返す(実行中・手動追加の記録を含む。割り込みは名前を持たないため除く)。"""
        names: list[str] = []
        for record in self.today_records(day):
            if record.interrupt_kind is None and record.item_name not in names:
                names.append(record.item_name)
        return names

    def record_before(self, moment: datetime, window_minutes: int) -> ExecutionRecord | None:
        """`moment`より前に終わった同じ日の記録のうち、終了が最も近く、`window_minutes`分以内のもの(実行中は現在までとみなす。割り込みは除く)。"""
        now = self._clock()
        window = timedelta(minutes=window_minutes)
        candidates = [
            r
            for r in self.today_records(moment.date())
            if r.interrupt_kind is None and (r.end_time or now) <= moment and moment - (r.end_time or now) <= window
        ]
        return max(candidates, key=lambda r: r.end_time or now, default=None)

    def record_after(self, moment: datetime, window_minutes: int) -> ExecutionRecord | None:
        """`moment`より後に始まる同じ日の記録のうち、開始が最も近く、`window_minutes`分以内のもの(割り込みは除く)。"""
        window = timedelta(minutes=window_minutes)
        candidates = [
            r
            for r in self.today_records(moment.date())
            if r.interrupt_kind is None and r.start_time >= moment and r.start_time - moment <= window
        ]
        return min(candidates, key=lambda r: r.start_time, default=None)

    def edit_record(self, record_id: str, *, start_time: datetime, end_time: datetime | None) -> None:
        record = self._find_record(record_id)
        record.start_time = start_time
        record.end_time = end_time
        self._save()

    def delete_record(self, record_id: str) -> None:
        self._data.records = [r for r in self._data.records if r.id != record_id]
        self._save()

    def delete_records(self, record_ids: Iterable[str]) -> None:
        ids = set(record_ids)
        self._data.records = [r for r in self._data.records if r.id not in ids]
        self._save()

    def add_manual_record(
        self, category_id: str | None, name: str, start: datetime, end: datetime
    ) -> ExecutionRecord:
        """アイテムを持たない記録を手動で追加する。名前が空ならカテゴリ名(未設定は`未定`)にする。

        記録の編集はUndoの対象外なので`@undoable`は付けない。検証は画面側で行う。
        """
        category = self._find_category(category_id) if category_id is not None else None
        record = ExecutionRecord(
            item_id="",
            item_name=name or (category.name if category is not None else UNCATEGORIZED_NAME),
            start_time=start,
            end_time=end,
            manual=True,
            category_id=category_id,
        )
        record.item_id = f"{MANUAL_ITEM_ID_PREFIX}{record.id}"
        self._data.records.append(record)
        self._save()
        return record

    def set_record_category(self, record_id: str, category_id: str | None) -> None:
        """手動記録のカテゴリを変更する。名前がこれまでのカテゴリ名のままなら、新しいカテゴリ名へ揃える。"""
        record = self._find_record(record_id)
        if not record.manual:
            raise ValueError("手動で追加した記録のみカテゴリを変更できます")
        new_category = self._find_category(category_id) if category_id is not None else None
        old_category = self.category_for_record(record)
        old_name = old_category.name if old_category is not None else UNCATEGORIZED_NAME
        if record.item_name == old_name:
            record.item_name = new_category.name if new_category is not None else UNCATEGORIZED_NAME
        record.category_id = category_id
        self._save()

    def is_category_name_taken(self, name: str, exclude_id: str | None = None) -> bool:
        """同名のカテゴリ(または予約名「未定」)が既にあるか。編集中のカテゴリは`exclude_id`で除く。"""
        if name == UNCATEGORIZED_NAME:
            return True
        return any(c.name == name and c.id != exclude_id for c in self._data.categories)

    @undoable("カテゴリを追加")
    def add_category(self, name: str, kind: str = "", expiry_date: date | None = None) -> Category:
        category = Category(name=name, kind=kind, expiry_date=expiry_date)
        self._data.categories.append(category)
        self._save()
        return category

    @undoable("カテゴリの並び替え")
    def move_category_to(self, category_id: str, target_id: str) -> None:
        """カテゴリを、対象カテゴリのいま居る位置へ移動する(`move_item_to`と同じ考え方)。"""
        category = self._find_category(category_id)
        target = self._find_category(target_id)
        target_index = self._data.categories.index(target)
        self._data.categories.remove(category)
        self._data.categories.insert(target_index, category)
        self._save()

    @undoable("カテゴリを編集")
    def edit_category(
        self,
        category_id: str,
        *,
        name: str,
        kind: str,
        expiry_date: date | None,
        color: str,
        prj_code: str,
        exclude_from_copy: bool | None = None,
    ) -> None:
        category = self._find_category(category_id)
        category.name = name
        category.kind = kind
        category.expiry_date = expiry_date
        category.color = color
        category.prj_code = prj_code
        if exclude_from_copy is not None:  # 指定が無ければ変えない
            category.exclude_from_copy = exclude_from_copy
        self._save()

    def delete_category(self, category_id: str) -> None:
        self.delete_categories([category_id])

    def linked_item_count(self, category_ids: Iterable[str]) -> int:
        ids = set(category_ids)
        return sum(1 for item in self._data.items if item.category_id in ids)

    @undoable("カテゴリを削除")
    def delete_categories(self, category_ids: Iterable[str]) -> None:
        ids = set(category_ids)
        self._data.categories = [c for c in self._data.categories if c.id not in ids]
        for item in self._data.items:
            if item.category_id in ids:
                item.category_id = None
        self._save()

    @undoable("終了日を変更")
    def set_item_end_date(self, item_id: str, end_date: date | None) -> None:
        item = self._find_item(item_id)
        item.end_date = end_date
        self._save()

    @undoable("繰り返しの設定")
    def set_item_recurrence(self, item_id: str, interval: int, nth_weekday: NthWeekday | None) -> None:
        """繰り返しの間隔と第N曜日を設定する。スケジュールに合わない値は持たせない。"""
        item = self._find_item(item_id)
        item.interval = interval if item.schedule_type in REPEATING_SCHEDULES else 1
        item.nth_weekday = nth_weekday if item.schedule_type is ScheduleType.MONTHLY else None
        self._save()

    @undoable("基準日の変更")
    def set_item_anchor_date(self, item_id: str, anchor_date: date) -> None:
        """基準日を変更する(編集一覧の`基準日`列から)。検証は画面側で行う。"""
        item = self._find_item(item_id)
        item.anchor_date = anchor_date
        self._save()

    @undoable("稼働日だけ表示の設定")
    def set_item_workdays_only(self, item_id: str, workdays_only: bool) -> None:
        """稼働日だけ表示するかを設定する。繰り返し以外のアイテムは持たない(Falseにする)。"""
        item = self._find_item(item_id)
        item.workdays_only = workdays_only and item.schedule_type in REPEATING_SCHEDULES
        self._save()

    @undoable("毎回の見積りの設定")
    def set_item_daily_estimate(self, item_id: str, hours: float) -> None:
        """毎回の見積り(時間)を設定する。繰り返しの通常のアイテムだけが持ち、それ以外は0にする。

        0にしても、既に入った今日の本日の見積りは変えない。
        """
        item = self._find_item(item_id)
        allowed = item.schedule_type in REPEATING_SCHEDULES and not is_divider(item)
        item.daily_estimate_hours = max(hours, 0.0) if allowed else 0.0
        self._save()

    def apply_daily_estimates(self, today: date, item_ids: Collection[str] | None = None) -> bool:
        """毎回の見積りを、今日の分が一度も設定されていない対象アイテムの本日の見積りへ入れる。

        自動で入れた値は、今日が実行対象でなくなったら(後から取得した祝日・稼働日の設定・終了日など)取り消し、
        対象に戻れば入れ直す。手で入れた値には触れない。`item_ids`を渡すと、そのアイテムだけを扱う。
        自動の処理のためUndoの履歴には積まない。同じ状態で何度呼んでも結果は変わらない。何か変えたら`True`。
        """
        workday = self.is_workday(today)
        changed = False
        for item in self._data.items:
            if item_ids is not None and item.id not in item_ids:
                continue
            due = is_due_today(item, today, workday)
            if item.today_estimate_auto and item.today_estimate_date == today and not due:
                item.today_estimate_hours = 0.0
                item.today_estimate_date = None
                item.today_estimate_auto = False
                self._record_daily_estimate(item.id, today, 0)
                changed = True
                continue
            if (
                item.daily_estimate_hours <= 0
                or item.schedule_type not in REPEATING_SCHEDULES
                or is_divider(item)
                or item.today_estimate_date == today
                or not due
                or is_done(item, today)
                or is_skipped(item, today)
            ):
                continue
            item.today_estimate_hours = item.daily_estimate_hours
            item.today_estimate_date = today
            item.today_estimate_auto = True
            self._record_daily_estimate(item.id, today, round(item.daily_estimate_hours * 3600))
            changed = True
        if changed:
            self._save()
        return changed

    @undoable("カテゴリの設定")
    def set_item_category(self, item_id: str, category_id: str | None) -> None:
        item = self._find_item(item_id)
        item.category_id = category_id
        self._save()

    def is_group_name_taken(self, name: str, parent_id: str | None = None, exclude_id: str | None = None) -> bool:
        """同じ親の中に同名のグループが既にあるか。編集中のグループは`exclude_id`で除く。存在しない親は最上位として扱う。"""
        by_id = {g.id: g for g in self._data.groups}
        parent = parent_id if parent_id in by_id else None
        return any(
            g.name == name and g.id != exclude_id and group_parent_id(by_id, g) == parent for g in self._data.groups
        )

    @undoable("グループを追加")
    def add_group(self, name: str, parent_id: str | None = None) -> Group:
        if parent_id is not None:
            self._find_group(parent_id)
        group = Group(name=name, parent_id=parent_id)
        self._data.groups.append(group)
        self._save()
        return group

    def find_group_by_path(self, names: list[str]) -> Group | None:
        """最上位から`names`の順に名前を辿った先のグループ(無ければNone)。"""
        by_id = {g.id: g for g in self._data.groups}
        parent_id: str | None = None
        found: Group | None = None
        for name in names:
            found = next(
                (g for g in self._data.groups if g.name == name and group_parent_id(by_id, g) == parent_id), None
            )
            if found is None:
                return None
            parent_id = found.id
        return found

    @undoable("グループを追加")
    def add_group_path(self, names: list[str]) -> Group:
        """`names`の階層を最上位から作る。既にある段は再利用し、最下位のグループを返す(全体で1件のUndo)。"""
        parent_id: str | None = None
        group: Group | None = None
        for index, name in enumerate(names):
            group = self.find_group_by_path(names[: index + 1]) or self.add_group(name, parent_id)
            parent_id = group.id
        if group is None:
            raise ValueError("names is empty")
        return group

    @undoable("グループを編集")
    def edit_group(self, group_id: str, *, name: str, color: str, parent_id: str | None) -> None:
        group = self._find_group(group_id)
        if parent_id is not None:
            self._find_group(parent_id)
        group.name = name
        group.color = color
        by_id = {g.id: g for g in self._data.groups}
        if group_parent_id(by_id, group) != parent_id:  # 存在しない親は最上位と同じ扱い(並び順を動かさない)
            group.parent_id = parent_id
            self._data.groups.remove(group)
            self._data.groups.append(group)  # 新しい兄弟の末尾(リストの末尾は、どの親の兄弟の末尾でもある)
        self._save()

    @undoable("グループの並び替え")
    def move_group_to(self, group_id: str, target_id: str) -> None:
        """同じ親の兄弟の間で、グループを対象グループのいま居る位置へ移動する。親が違えば`ValueError`。"""
        group = self._find_group(group_id)
        target = self._find_group(target_id)
        by_id = {g.id: g for g in self._data.groups}
        if group_parent_id(by_id, group) != group_parent_id(by_id, target):
            raise ValueError("親の違うグループの間では並び替えできません")
        target_index = self._data.groups.index(target)
        self._data.groups.remove(group)
        self._data.groups.insert(target_index, group)
        self._save()

    def group_item_count(self, group_ids: Iterable[str]) -> int:
        ids = set(group_ids)
        return sum(1 for item in self._data.items if item.group_id in ids)

    def group_child_count(self, group_ids: Iterable[str]) -> int:
        """削除したとき、1つ上の階層へ繰り上がる子グループの数(削除するグループ自身は数えない)。"""
        ids = set(group_ids)
        return sum(1 for g in self._data.groups if g.id not in ids and g.parent_id in ids)

    @undoable("グループを削除")
    def delete_groups(self, group_ids: Iterable[str]) -> None:
        ids = set(group_ids)
        by_id = {g.id: g for g in self._data.groups}
        for group in self._data.groups:
            if group.id in ids:
                continue
            parent = group.parent_id
            seen: set[str] = set()
            while parent in ids and parent not in seen:  # 残るグループのうち、最も近い祖先へ繰り上げる
                seen.add(parent)
                ancestor = by_id.get(parent)
                parent = ancestor.parent_id if ancestor is not None else None
            group.parent_id = None if parent in ids else parent
        self._data.groups = [g for g in self._data.groups if g.id not in ids]
        for item in self._data.items:
            if item.group_id in ids:
                item.group_id = None
        self._save()

    @undoable("グループの設定")
    def set_items_group(self, item_ids: Iterable[str], group_id: str | None) -> None:
        if group_id is not None:
            self._find_group(group_id)
        ids = set(item_ids)
        changed = False
        for item in self._data.items:
            if item.id in ids:
                changed = changed or item.group_id != group_id
                item.group_id = group_id
        if group_id is not None and changed:
            # 最近使ったグループ(メモリのみ。Undoの対象にしない)
            self._recent_group_ids = [group_id] + [g for g in self._recent_group_ids if g != group_id]
            del self._recent_group_ids[10:]
        self._save()

    def recent_groups(self, limit: int = 5) -> list[Group]:
        """直近に割り当てたグループ(新しい順・重複なし)。削除されたグループは出さない。"""
        by_id = {g.id: g for g in self._data.groups}
        return [by_id[gid] for gid in self._recent_group_ids if gid in by_id][:limit]

    def group_exists(self, group_id: str) -> bool:
        return any(g.id == group_id for g in self._data.groups)

    def group_for_item(self, item_id: str) -> Group | None:
        item = next((i for i in self._data.items if i.id == item_id), None)
        if item is None or item.group_id is None:
            return None
        return next((g for g in self._data.groups if g.id == item.group_id), None)

    def _cumulative_by_item(self) -> dict[str, float]:
        """アイテムごとの累積経過時間(全期間。実行中の分を含む)。"""
        now = self._clock()
        cumulative: dict[str, float] = {}
        for record in self._data.records:
            cumulative[record.item_id] = cumulative.get(record.item_id, 0.0) + record.elapsed_seconds(now)
        return cumulative

    def group_summaries(self) -> list[GroupSummary]:
        """全グループの合計(深さ優先の順)。記録は1回だけ走査する。親は子孫のアイテムを足し上げる。"""
        cumulative = self._cumulative_by_item()
        today = self._clock().date()
        groups = self._data.groups
        by_id = {g.id: g for g in groups}
        members_by_group: dict[str, list[TodoItem]] = {}
        for item in self._data.items:
            if item.group_id is not None and item.group_id in by_id:
                members_by_group.setdefault(item.group_id, []).append(item)
        summaries: list[GroupSummary] = []
        for group, depth in ordered_groups(groups):
            own = members_by_group.get(group.id, [])
            # 循環で最上位へ回されたグループ(親は有効なのに深さ1)は、互いを足して二重計上しないよう子孫を含めない
            orphan = depth == 1 and group_parent_id(by_id, group) is not None
            descendants = set() if orphan else group_descendant_ids(groups, group.id)
            members = own + [m for gid in descendants for m in members_by_group.get(gid, [])]
            total = _group_totals(members, cumulative, today)
            summaries.append(
                GroupSummary(
                    group=group,
                    item_count=total.item_count,
                    estimate_seconds=total.estimate_seconds,
                    cumulative_seconds=total.cumulative_seconds,
                    over_count=total.over_count,
                    estimated_cumulative_seconds=total.estimated_cumulative_seconds,
                    estimated_count=total.estimated_count,
                    unfinished_count=total.unfinished_count,
                    parent_id=group_parent_id(by_id, group),
                    depth=depth,
                    direct=_group_totals(own, cumulative, today),
                )
            )
        return summaries

    def group_summary(self, group_id: str) -> GroupSummary:
        for summary in self.group_summaries():
            if summary.group.id == group_id:
                return summary
        raise KeyError(group_id)

    @undoable("難易度の設定")
    def set_items_difficulty(self, item_ids: Iterable[str], difficulty: Difficulty | None) -> None:
        ids = set(item_ids)
        for item in self._data.items:
            if item.id in ids:
                item.difficulty = difficulty
        self._save()

    @undoable("区切りの設定")
    def set_item_divider(self, item_id: str, color: str | None) -> None:
        """アイテムを区切り行にする(`color`は`#RRGGBB`)。`None`で通常のアイテムへ戻す。

        区切りは見積り・毎回の見積り・難易度を持たないため、区切りにするときは消す。
        """
        item = self._find_item(item_id)
        item.divider_color = color
        if color is not None:
            item.difficulty = None
            item.daily_estimate_hours = 0.0
            # 本日の見積りは有効なときだけ解除する(0で解除すると今日の日付が付き、変化の無い保存がUndoの履歴に積まれるため)
            has_today = today_estimate_seconds(item, self._clock().date()) is not None
            self.edit_item(item_id, estimate_hours=0.0, today_estimate_hours=0.0 if has_today else None)
        self._save()

    def difficulty_summaries(self, *, finished_only: bool = False) -> list[DifficultySummary]:
        """難易度(易・中・難・未設定)ごとの合計。累積は全アイテム、GAPは見積りがあるアイテムだけで数える。

        `finished_only`なら終わったアイテム(`is_finished()`)だけで数える(作業途中のGAPを振り返りに混ぜないため)。
        """
        cumulative = self._cumulative_by_item()
        today = self._clock().date()
        items = [item for item in self._data.items if not finished_only or is_finished(item, today)]
        summaries: list[DifficultySummary] = []
        for difficulty in (Difficulty.EASY, Difficulty.NORMAL, Difficulty.HARD, None):
            members = [item for item in items if item.difficulty is difficulty]
            # 見積りは10分=0.1666…時間のような小数で保存されるため、秒に丸める
            estimates = {item.id: round(item.estimate_hours * 3600) for item in members}
            estimated = [item for item in members if estimates[item.id] > 0]
            estimate_total = sum(estimates[item.id] for item in estimated)
            estimated_cumulative = sum(cumulative.get(item.id, 0.0) for item in estimated)
            summaries.append(
                DifficultySummary(
                    difficulty=difficulty,
                    item_count=len(members),
                    estimate_seconds=estimate_total if estimated else None,
                    cumulative_seconds=sum(cumulative.get(item.id, 0.0) for item in members),
                    gap_seconds=estimated_cumulative - estimate_total if estimated else None,
                    estimated_count=len(estimated),
                )
            )
        return summaries

    @undoable("リンクテンプレートを追加")
    def add_link_template(self, name: str, url_template: str) -> LinkTemplate:
        template = LinkTemplate(name=name, url_template=url_template)
        self._data.link_templates.append(template)
        self._save()
        return template

    @undoable("リンクテンプレートを編集")
    def edit_link_template(self, template_id: str, *, name: str, url_template: str) -> None:
        template = self._find_link_template(template_id)
        template.name = name
        template.url_template = url_template
        self._save()

    def linked_link_count(self, template_ids: Iterable[str]) -> int:
        ids = set(template_ids)
        return sum(1 for item in self._data.items for link in item.links if link.template_id in ids)

    @undoable("リンクテンプレートを削除")
    def delete_link_templates(self, template_ids: Iterable[str]) -> None:
        """テンプレートを削除する。それを使うリンクも、値だけでは開けないためアイテムから削除する。"""
        ids = set(template_ids)
        self._data.link_templates = [t for t in self._data.link_templates if t.id not in ids]
        for item in self._data.items:
            item.links = [link for link in item.links if link.template_id not in ids]
        self._save()

    @undoable("リンクの設定")
    def set_item_links(self, item_id: str, links: list[ItemLink]) -> None:
        self._find_item(item_id).links = links
        self._save()

    def link_url(self, link: ItemLink) -> str | None:
        return resolve_link_url(link, self._data.link_templates)

    def category_for_item(self, item_id: str) -> Category | None:
        item = next((i for i in self._data.items if i.id == item_id), None)
        if item is None or item.category_id is None:
            return None
        for category in self._data.categories:
            if category.id == item.category_id:
                return category
        return None

    def category_for_record(self, record: ExecutionRecord) -> Category | None:
        """記録のカテゴリ。手動記録は記録自身の、通常の記録はアイテムのカテゴリ(未設定・削除済みはNone)。"""
        if not record.manual:
            return self.category_for_item(record.item_id)
        return next((c for c in self._data.categories if c.id == record.category_id), None)

    def selectable_categories(self, keep_id: str | None = None) -> list[Category]:
        """新しく割り当てられるカテゴリ(登録順)。有効期限切れは除き、`keep_id`(現在の割り当て)だけは残す。"""
        today = self._clock().date()
        return [c for c in self._data.categories if c.id == keep_id or not is_category_expired(c, today)]

    def interrupt_today_totals(self, today: date, kinds: Sequence[str]) -> InterruptTotals:
        """本日の割り込みを種類ごとに集計する(`kinds`の順→未分類→一覧に無い種類の順)。予定タスクはアイテムに紐づく記録の合計。"""
        now = self._clock()
        counts: dict[str, int] = {kind: 0 for kind in kinds}
        seconds: dict[str, float] = {kind: 0.0 for kind in kinds}
        counts[""] = 0
        seconds[""] = 0.0
        planned = 0.0
        for record in self._data.records:
            if record.start_time.date() != today:
                continue
            if record.interrupt_kind is not None:
                counts[record.interrupt_kind] = counts.get(record.interrupt_kind, 0) + 1
                seconds[record.interrupt_kind] = seconds.get(record.interrupt_kind, 0.0) + record.elapsed_seconds(now)
            elif not record.manual:
                planned += record.elapsed_seconds(now)
        return InterruptTotals([(kind, counts[kind], seconds[kind]) for kind in counts], planned)

    def category_today_totals(self, today: date) -> dict[str | None, float]:
        now = self._clock()
        totals: dict[str | None, float] = {}
        items_by_id = {item.id: item for item in self._data.items}
        for record in self._data.records:
            if record.start_time.date() != today:
                continue
            if record.manual:
                category_id = record.category_id
            else:
                item = items_by_id.get(record.item_id)
                category_id = item.category_id if item is not None else None
            totals[category_id] = totals.get(category_id, 0.0) + record.elapsed_seconds(now)
        return totals

    def category_today_all_totals(self, today: date) -> list[tuple[Category | None, float]]:
        # 登録済みの全カテゴリを登録順に並べ、最後に「未定」(None)を置く
        totals = self.category_today_totals(today)
        result: list[tuple[Category | None, float]] = []
        uncategorized = 0.0
        known_ids = {category.id for category in self._data.categories}
        today_date = self._clock().date()
        for category in self._data.categories:
            # 有効期限が切れたカテゴリは、その日に1度も実行されていなければ出さない
            if category.id not in totals and is_category_expired(category, today_date):
                continue
            result.append((category, totals.get(category.id, 0.0)))
        for category_id, seconds in totals.items():
            if category_id not in known_ids:
                uncategorized += seconds
        result.append((None, uncategorized))
        return result

    def _today_item_order(self, today: date) -> tuple[list[str], dict[str, float], dict[str, str]]:
        # 本日の実行対象アイテム(一覧順)の後ろに、対象外だが本日実行したアイテムを初回実行順に並べる
        now = self._clock()
        seconds_by_item: dict[str, float] = {}
        names: dict[str, str] = {}
        for record in self.today_records(today):
            elapsed = record.elapsed_seconds(now)
            seconds_by_item[record.item_id] = seconds_by_item.get(record.item_id, 0.0) + elapsed
            names.setdefault(record.item_id, record.item_name)

        order = [item.id for item in self.items_due_today(today)]
        order += [item_id for item_id in seconds_by_item if item_id not in order]
        return order, seconds_by_item, names

    def category_today_item_totals(self, today: date) -> dict[str | None, list[tuple[str, float, bool]]]:
        known_ids = {category.id for category in self._data.categories}
        items_by_id = {item.id: item for item in self._data.items}
        order, seconds_by_item, names = self._today_item_order(today)
        manual_category_ids = {r.item_id: r.category_id for r in self.today_records(today) if r.manual}

        result: dict[str | None, list[tuple[str, float, bool]]] = {}
        for item_id in order:
            item = items_by_id.get(item_id)
            category_id = item.category_id if item is not None else manual_category_ids.get(item_id)
            key = category_id if category_id in known_ids else None
            name = item.name if item is not None else names[item_id]
            done = item is not None and is_done(item, today)
            result.setdefault(key, []).append((name, seconds_by_item.get(item_id, 0.0), done))
        return result

    def item_gap_rows(self, today: date) -> list[ItemGapRow]:
        """本日の対象または本日実行したアイテムごとに、実行時間と見積りとのズレ(GAP)を返す。"""
        items_by_id = {item.id: item for item in self._data.items}
        order, seconds_by_item, names = self._today_item_order(today)

        rows: list[ItemGapRow] = []
        for item_id in order:
            item = items_by_id.get(item_id)
            today_seconds = seconds_by_item.get(item_id, 0.0)
            if item is None:
                rows.append(ItemGapRow(names[item_id], today_seconds, None, None, None))
                continue
            cumulative = self.cumulative_seconds(item_id)
            done = is_done(item, today)
            # 見積りは10分=0.1666…時間のような小数で保存されるため、秒に丸める
            estimate = round(item.estimate_hours * 3600)
            today_estimate = today_estimate_seconds(item, today)
            if estimate > 0:
                rows.append(
                    ItemGapRow(
                        item.name,
                        today_seconds,
                        cumulative,
                        estimate,
                        cumulative - estimate,
                        done,
                        today_estimate,
                        item.difficulty,
                    )
                )
            else:
                rows.append(ItemGapRow(item.name, today_seconds, cumulative, None, None, done, today_estimate, item.difficulty)
                )
        return rows

    def kind_today_totals(self, today: date) -> dict[str, float]:
        categories_by_id = {category.id: category for category in self._data.categories}
        totals: dict[str, float] = {}
        for category_id, seconds in self.category_today_totals(today).items():
            if category_id is None:
                kind = "未定"
            else:
                category = categories_by_id.get(category_id)
                kind = (category.kind if category and category.kind else "未設定")
            totals[kind] = totals.get(kind, 0.0) + seconds
        return totals
