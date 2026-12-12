# 割り込みタスクの簡易スタート Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `i`キーで割り込みの計測を始め・終え、終了時に「割り込みの種類」か「予定タスク」へ割り振れるようにし、集計画面の`割り込み別`タブ(表・円グラフ)で割り込みと予定タスクの割合を見られるようにする。

**Architecture:** 割り込みは、アイテムを持たない実行記録(既存の手動記録の仕組み: `manual=True`・`item_id="manual:<記録ID>"`)に`interrupt_kind`を足して表す。開始・終了・割り振りは`TodoService`のメソッドに集約し、UIは割り振りダイアログ(`ui/interrupt_dialog.py`)・キー`i`・作業ログのバッジとボタン・集計タブを足す。種類の一覧は`config.json`の`interrupt_kinds`(編集画面は対象外)。

**Tech Stack:** Python 3.13、NiceGUI(Quasar・ECharts)、pytest、mypy(strict)、uv

**Spec:** `docs/superpowers/specs/2026-12-12-interrupt-task-design.md`

## Global Constraints

- 保存データのスキーマ`version`は3のまま。`interrupt_kind`は`None`でないときだけ保存し、無ければ`None`として読む
- `interrupt_kind`: `None`=割り込みでない、`""`=未分類の割り込み、それ以外=種類の名前。種類の既定は`会議`・`仕事`・`調整`・`会話`(`DEFAULT_INTERRUPT_KINDS`)
- 割り込みの記録名(`item_name`)は、開始時は`割り込み`、種類を付けたら種類の名前(未分類は`割り込み`)
- キー`i`は`SHORTCUT_KEYS`・ヘルプ(`ui/help_dialog.py`)・`README.md`のキー一覧にも追加する(`test/ui/test_keyboard.py`が登録漏れを検出する)
- 種類の付与・予定タスクへの付け替えはUndoの対象外(`@undoable`を付けない)
- 実行中の割り込みは、Undo・見積り超過の判定・メインパネルの行・フローティング表示で落ちない・止まらない
- 型ヒントは全ての関数に付け、`uv run mypy src test`を通す(strict)。コメントは多くても3行以内
- テストは`uv run pytest -q -n 4`。コミットはユーザーに確認してから行う(このプロジェクトの決まり)。画面の確認はユーザーが手動で行う

## Review Focus

- 割り込み中に0:00を跨ぐと、分割後の記録も`manual`・`interrupt_kind`を持つ → Task 2のテスト
- 割り込み中にUndo/Redoしても、割り込みが停止されない(アイテムが無いため止める既存処理の対象外にする) → Task 2のテスト
- 割り込み中にアイテムを実行すると、割り込みは停止して未分類のまま残る → Task 2のテスト
- 実行中の割り込みに対して見積り超過の判定でKeyErrorにならない → Task 4のテスト(1秒タイマーの処理)
- 割り振りダイアログを閉じても記録が消えず、未分類として残り、作業ログから開き直せる → Task 3・5のテスト
- `config.json`の`interrupt_kinds`が無い・不正(文字列・空配列・空文字を含む)でも既定値で起動する → Task 1のテスト
- 一覧に無い種類名の記録(将来の編集で消えた種類)も`割り込み別`に出る → Task 2・6のテスト

---

## File Structure

| ファイル | 役割 |
|---|---|
| `src/todoapp/domain/models.py` | `ExecutionRecord.interrupt_kind`・読み書き・`DEFAULT_INTERRUPT_KINDS` |
| `src/todoapp/repository/config_repository.py` | `AppConfig.interrupt_kinds`(読み書き・不正値は既定) |
| `src/todoapp/domain/service.py` | 開始・終了・種類の付与・付け替え・日またぎの引き継ぎ・Undo時の保護・`interrupt_today_totals()` |
| `src/todoapp/ui/interrupt_dialog.py` (新規) | 割り振りダイアログ |
| `src/todoapp/ui/keyboard.py`・`src/todoapp/main.py`・`src/todoapp/ui/main_view.py` | キー`i`・配線・実行中の割り込みで落ちない対策 |
| `src/todoapp/ui/log_view.py`・`src/todoapp/ui/calendar_view.py` | 種類のバッジ・`割り振り`ボタン・カレンダーのツールチップ |
| `src/todoapp/ui/category_summary_dialog.py` | `割り込み別`タブ・円グラフ |
| `src/todoapp/ui/help_dialog.py`・`README.md`・`CLAUDE.md` | キー一覧・仕様 |

---

### Task 1: データモデルと設定

**Files:**
- Modify: `src/todoapp/domain/models.py`(`ExecutionRecord`)
- Modify: `src/todoapp/repository/config_repository.py`
- Test: `test/domain/test_interrupt.py`(新規)、`test/repository/test_config_repository.py`(追記)

**Interfaces:**
- Produces:
  - `DEFAULT_INTERRUPT_KINDS: tuple[str, ...] = ("会議", "仕事", "調整", "会話")`、`INTERRUPT_NAME = "割り込み"`、`INTERRUPT_UNCLASSIFIED_LABEL = "未分類"`(`domain/models.py`)
  - `ExecutionRecord.interrupt_kind: str | None = None`
  - `AppConfig.interrupt_kinds: list[str]`(既定は`list(DEFAULT_INTERRUPT_KINDS)`)

- [ ] **Step 1: 失敗するテストを書く**

`test/domain/test_interrupt.py`:

```python
from datetime import datetime

from todoapp.domain.models import DEFAULT_INTERRUPT_KINDS, ExecutionRecord

START = datetime(2026, 12, 12, 9, 0, 0)


def test_default_kinds() -> None:
    assert DEFAULT_INTERRUPT_KINDS == ("会議", "仕事", "調整", "会話")


def test_interrupt_kind_round_trips() -> None:
    record = ExecutionRecord(item_id="manual:x", item_name="会議", start_time=START, manual=True, interrupt_kind="会議")

    data = record.to_dict()

    assert data["interrupt_kind"] == "会議"
    assert ExecutionRecord.from_dict(data).interrupt_kind == "会議"


def test_unclassified_kind_is_kept_and_none_is_not_written() -> None:
    unclassified = ExecutionRecord(item_id="manual:x", item_name="割り込み", start_time=START, manual=True, interrupt_kind="")
    plain = ExecutionRecord(item_id="a", item_name="a", start_time=START)

    assert ExecutionRecord.from_dict(unclassified.to_dict()).interrupt_kind == ""
    assert "interrupt_kind" not in plain.to_dict()


def test_legacy_record_reads_as_not_an_interrupt() -> None:
    data = ExecutionRecord(item_id="a", item_name="a", start_time=START).to_dict()

    assert ExecutionRecord.from_dict(data).interrupt_kind is None


def test_non_string_kind_reads_as_not_an_interrupt() -> None:
    data = ExecutionRecord(item_id="a", item_name="a", start_time=START).to_dict()
    for invalid in (3, [], {}, True):
        data["interrupt_kind"] = invalid
        assert ExecutionRecord.from_dict(data).interrupt_kind is None
```

`test/repository/test_config_repository.py`に追記(ファイル先頭のimportとフィクスチャの書き方は既存テストに合わせる。`ConfigRepository(path=path)`・`tmp_path`を使う):

```python
def test_interrupt_kinds_default_and_round_trip(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    assert repository.load().interrupt_kinds == ["会議", "仕事", "調整", "会話"]

    repository.save(AppConfig(interrupt_kinds=["会議", "電話"]))

    assert repository.load().interrupt_kinds == ["会議", "電話"]


def test_invalid_interrupt_kinds_fall_back_to_default(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    invalid: object
    for invalid in ("会議", [], [""], ["a", 3], ["a", "a"], None, 5):
        path.write_text(json.dumps({"interrupt_kinds": invalid}), encoding="utf-8")
        assert ConfigRepository(path=path).load().interrupt_kinds == ["会議", "仕事", "調整", "会話"]
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_interrupt.py test/repository/test_config_repository.py -q 2>&1 | tail -5`
Expected: FAIL(`ImportError: ... DEFAULT_INTERRUPT_KINDS`)

- [ ] **Step 3: 実装する**

`domain/models.py`の定数群(`UNCATEGORIZED_NAME`の近く)に追加:

```python
DEFAULT_INTERRUPT_KINDS = ("会議", "仕事", "調整", "会話")
INTERRUPT_NAME = "割り込み"  # 割り込みの記録の名前(種類を付ける前)
INTERRUPT_UNCLASSIFIED_LABEL = "未分類"  # 種類を付けていない割り込みの表示名
```

`ExecutionRecord`の`category_id`の次に追加:

```python
    interrupt_kind: str | None = None  # 割り込みの種類。Noneは割り込みでない、""は未分類の割り込み
```

`to_dict`の`if self.manual:`ブロックの後ろに:

```python
        if self.interrupt_kind is not None:
            data["interrupt_kind"] = self.interrupt_kind
```

`from_dict`の`category_id=...`の次に:

```python
            interrupt_kind=kind if isinstance(kind := data.get("interrupt_kind"), str) else None,
```

(`bool`は`str`ではないので`True`は`None`になる。)

`config_repository.py`: `from todoapp.domain.models import DEFAULT_INTERRUPT_KINDS`を足し、`from dataclasses import dataclass, field`に直して:

```python
def _parse_interrupt_kinds(value: Any) -> list[str]:
    # 空配列・空文字・文字列以外・重複を含む場合は、設定が壊れているとみなして既定に戻す
    valid = (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(kind, str) and kind.strip() for kind in value)
        and len(set(value)) == len(value)
    )
    return [kind.strip() for kind in value] if valid else list(DEFAULT_INTERRUPT_KINDS)
```

`AppConfig`に`interrupt_kinds: list[str] = field(default_factory=lambda: list(DEFAULT_INTERRUPT_KINDS))  # 割り込みの種類(編集画面は別途)`、`load`の`AppConfig(...)`に`interrupt_kinds=_parse_interrupt_kinds(raw.get("interrupt_kinds")),`、`save`の`payload`に`"interrupt_kinds": config.interrupt_kinds,`を足す。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain/test_interrupt.py test/repository/test_config_repository.py -q 2>&1 | tail -3; uv run mypy src test | tail -1`
Expected: 全て通る、`Success`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp/domain/models.py src/todoapp/repository/config_repository.py test/domain/test_interrupt.py test/repository/test_config_repository.py
git commit -m "feat: 実行記録に割り込みの種類を持たせ、種類の一覧を設定に加える"
```

---

### Task 2: サービス(開始・終了・割り振り・日またぎ・Undo・集計)

**Files:**
- Modify: `src/todoapp/domain/service.py`
- Test: `test/domain/test_interrupt.py`(追記)

**Interfaces:**
- Consumes: Task 1の`interrupt_kind`・`INTERRUPT_NAME`・`INTERRUPT_UNCLASSIFIED_LABEL`・`MANUAL_ITEM_ID_PREFIX`
- Produces:
  - `TodoService.start_interrupt() -> ExecutionRecord`
  - `TodoService.stop_interrupt() -> ExecutionRecord | None`(実行中が割り込みでなければ`None`で何もしない)
  - `TodoService.set_interrupt_kind(record_id: str, kind: str) -> None`
  - `TodoService.assign_interrupt_to_item(record_id: str, item_id: str) -> None`
  - `TodoService.is_interrupt_running() -> bool`
  - `class InterruptTotals(NamedTuple)`: `rows: list[tuple[str, int, float]]`(種類名・件数・秒。`""`が未分類)・`planned_seconds: float`
  - `TodoService.interrupt_today_totals(today: date, kinds: Sequence[str]) -> InterruptTotals`

- [ ] **Step 1: 失敗するテストを書く**

`test/domain/test_interrupt.py`に追記(importに`date, timedelta`・`AppData`・`ScheduleType`・`TodoService`を足す):

```python
import pytest

from todoapp.domain.models import AppData, ScheduleType
from todoapp.domain.service import TodoService

TODAY = date(2026, 12, 12)


class _Repository:
    def load(self) -> AppData:
        return AppData(items=[], records=[])

    def save(self, data: AppData) -> None:
        pass


class _Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _service(now: datetime = datetime(2026, 12, 12, 10, 0, 0)) -> tuple[TodoService, _Clock]:
    clock = _Clock(now)
    return TodoService(_Repository(), clock=clock), clock


def test_start_interrupt_creates_a_running_manual_record() -> None:
    service, _ = _service()

    record = service.start_interrupt()

    assert service.running_record() is record
    assert (record.manual, record.interrupt_kind, record.item_name) == (True, "", "割り込み")
    assert record.item_id == f"manual:{record.id}"
    assert service.is_interrupt_running()


def test_start_interrupt_stops_the_running_item() -> None:
    service, clock = _service()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start(item.id)
    clock.now = datetime(2026, 12, 12, 10, 30, 0)

    service.start_interrupt()

    stopped = next(r for r in service.records if r.item_id == item.id)
    assert stopped.end_time == datetime(2026, 12, 12, 10, 30, 0)


def test_stop_interrupt_stops_and_returns_the_record() -> None:
    service, clock = _service()
    started = service.start_interrupt()
    clock.now = datetime(2026, 12, 12, 10, 20, 0)

    stopped = service.stop_interrupt()

    assert stopped is started
    assert started.end_time == datetime(2026, 12, 12, 10, 20, 0)
    assert service.running_record() is None
    assert not service.is_interrupt_running()


def test_stop_interrupt_does_nothing_for_a_running_item() -> None:
    service, _ = _service()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start(item.id)

    assert service.stop_interrupt() is None
    assert service.running_record() is not None


def test_starting_an_item_stops_the_interrupt_and_leaves_it_unclassified() -> None:
    service, _ = _service()
    interrupt = service.start_interrupt()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)

    service.start(item.id)

    assert interrupt.end_time is not None
    assert interrupt.interrupt_kind == ""


def test_set_interrupt_kind_renames_the_record() -> None:
    service, _ = _service()
    record = service.start_interrupt()
    service.stop_interrupt()

    service.set_interrupt_kind(record.id, "会議")

    assert (record.interrupt_kind, record.item_name) == ("会議", "会議")


def test_set_interrupt_kind_rejects_running_and_non_interrupt_records() -> None:
    service, _ = _service()
    running = service.start_interrupt()
    with pytest.raises(ValueError):
        service.set_interrupt_kind(running.id, "会議")
    service.stop_interrupt()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start(item.id)
    service.stop_running()
    normal = next(r for r in service.records if r.item_id == item.id)
    with pytest.raises(ValueError):
        service.set_interrupt_kind(normal.id, "会議")


def test_assign_interrupt_to_item_moves_the_time_into_the_item() -> None:
    service, clock = _service()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    record = service.start_interrupt()
    clock.now = datetime(2026, 12, 12, 11, 0, 0)
    service.stop_interrupt()

    service.assign_interrupt_to_item(record.id, item.id)

    assert (record.item_id, record.item_name, record.manual, record.interrupt_kind, record.category_id) == (
        item.id,
        "設計",
        False,
        None,
        None,
    )
    assert service.cumulative_seconds(item.id) == 3600


def test_assign_interrupt_to_item_rejects_running_records() -> None:
    service, _ = _service()
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    record = service.start_interrupt()

    with pytest.raises(ValueError):
        service.assign_interrupt_to_item(record.id, item.id)


def test_midnight_split_keeps_the_interrupt_flags() -> None:
    service, clock = _service(datetime(2026, 12, 12, 23, 50, 0))
    service.start_interrupt()
    clock.now = datetime(2026, 12, 13, 0, 10, 0)

    service.keep_alive(detect_suspend=False)

    first, second = service.records
    assert first.end_time == datetime(2026, 12, 13, 0, 0, 0)
    assert (second.manual, second.interrupt_kind, second.item_id) == (True, "", first.item_id)
    assert service.running_record() is second


def test_undo_does_not_stop_a_running_interrupt() -> None:
    service, _ = _service()
    service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    service.start_interrupt()

    service.undo()

    assert service.is_interrupt_running()


def test_interrupt_today_totals() -> None:
    service, clock = _service(datetime(2026, 12, 12, 9, 0, 0))
    item = service.add_item("設計", ScheduleType.ONE_TIME, TODAY)
    # 会議 30分、会議 15分、未分類 10分、予定タスク 1時間、昨日の会議(対象外)
    for minutes, kind in ((30, "会議"), (15, "会議"), (10, "")):
        record = service.start_interrupt()
        clock.now += timedelta(minutes=minutes)
        service.stop_interrupt()
        if kind:
            service.set_interrupt_kind(record.id, kind)
    service.start(item.id)
    clock.now += timedelta(hours=1)
    service.stop_running()
    service.records.append(
        ExecutionRecord(
            item_id="manual:old",
            item_name="会議",
            start_time=datetime(2026, 12, 11, 9, 0, 0),
            end_time=datetime(2026, 12, 11, 10, 0, 0),
            manual=True,
            interrupt_kind="会議",
        )
    )
    # 割り込みでない手動記録は予定タスクに含めない
    service.add_manual_record(None, "手動", datetime(2026, 12, 12, 8, 0, 0), datetime(2026, 12, 12, 8, 30, 0))

    totals = service.interrupt_today_totals(TODAY, ["会議", "仕事"])

    assert totals.rows == [("会議", 2, 45 * 60.0), ("仕事", 0, 0.0), ("", 1, 10 * 60.0)]
    assert totals.planned_seconds == 3600.0


def test_interrupt_today_totals_lists_unknown_kinds_after_unclassified() -> None:
    service, clock = _service(datetime(2026, 12, 12, 9, 0, 0))
    record = service.start_interrupt()
    clock.now += timedelta(minutes=5)
    service.stop_interrupt()
    record.interrupt_kind = "電話"  # 一覧から消えた種類

    totals = service.interrupt_today_totals(TODAY, ["会議"])

    assert totals.rows == [("会議", 0, 0.0), ("", 0, 0.0), ("電話", 1, 300.0)]
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_interrupt.py -q 2>&1 | tail -4`
Expected: FAIL(`AttributeError: ... start_interrupt`)

- [ ] **Step 3: 実装する**

`domain/service.py`:

1. importに`INTERRUPT_NAME`・`INTERRUPT_UNCLASSIFIED_LABEL`(使うなら)を足す(`from collections.abc import ... Sequence`も)。`GroupTotals`の近くに:

```python
class InterruptTotals(NamedTuple):
    """本日の割り込みの集計。`rows`は(種類名・件数・秒)で、`""`は未分類。`planned_seconds`は予定タスク(アイテムに紐づく記録)の秒。"""

    rows: list[tuple[str, int, float]]
    planned_seconds: float
```

2. `_split_at_midnights`の`rest = ExecutionRecord(...)`を、引き継ぐ形に変える:

```python
            rest = ExecutionRecord(
                item_id=record.item_id,
                item_name=record.item_name,
                start_time=boundary,
                manual=record.manual,
                category_id=record.category_id,
                interrupt_kind=record.interrupt_kind,
            )
```

3. `_restore`の`running = self.running_record()`の次を、割り込みを除く形にする:

```python
        running = self.running_record()
        if running is not None and running.interrupt_kind is None:
```

(既存の`if running is not None:`を差し替える。ブロックの中身は変えない。)

4. `start`の後ろに追加:

```python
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
        if record.interrupt_kind is None:
            raise ValueError("割り込みの記録ではありません")
        if record.is_running:
            raise ValueError("実行中の割り込みは割り振れません")
        return record

    def set_interrupt_kind(self, record_id: str, kind: str) -> None:
        """終了した割り込みに種類を付ける。名前も種類の名前にする(未分類は`割り込み`)。Undoの対象外。"""
        record = self._find_finished_interrupt(record_id)
        record.interrupt_kind = kind
        record.item_name = kind or INTERRUPT_NAME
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
        self._save()
```

5. `category_today_totals`の近くに:

```python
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
```

(辞書の挿入順が`kinds`→`""`→未知の種類になる。`kinds`に`""`が含まれる場合は設定の検証で弾かれている。)

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain -q 2>&1 | tail -3; uv run mypy src test | tail -1`
Expected: 全て通る、`Success`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp/domain/service.py test/domain/test_interrupt.py
git commit -m "feat: 割り込みの開始・終了・割り振りと本日の集計をサービスに加える"
```

---

### Task 3: 割り振りダイアログ

**Files:**
- Create: `src/todoapp/ui/interrupt_dialog.py`
- Test: `test/ui/test_interrupt_ui.py`(新規。Task 4・5でも追記する)

**Interfaces:**
- Consumes: Task 2の`set_interrupt_kind`・`assign_interrupt_to_item`、`TodoService.items_due_today(today)`、`is_done`・`is_skipped`
- Produces: `class InterruptDialog(DialogMixin)`: `__init__(self, service: TodoService, refresh_all: Callable[[], None], get_kinds: Callable[[], list[str]])`、`build()`、`open_for(record_id: str)`。マーカー: 種類のボタン`interrupt-kind-<種類名>`、予定タスクの行`interrupt-item-<アイテムID>`、検索欄`interrupt-search`

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_interrupt_ui.py`:

```python
"""割り込みタスク(`i`・割り振りダイアログ・作業ログ・集計タブ)。"""

from datetime import datetime, timedelta

from nicegui import ui
from nicegui.testing import User

from test.ui.harness import AppEnv, _wait_until, hides, make_item, press, set_value, shows
from todoapp.domain.models import ExecutionRecord, ScheduleType


def _interrupt_record(**kwargs: object) -> ExecutionRecord:
    start = datetime.now().replace(microsecond=0) - timedelta(minutes=10)
    record = ExecutionRecord(
        item_id="", item_name="割り込み", start_time=start, end_time=start + timedelta(minutes=5), manual=True, interrupt_kind=""
    )
    record.item_id = f"manual:{record.id}"
    for key, value in kwargs.items():
        setattr(record, key, value)
    return record


def _click(user: User, marker: str) -> None:
    user.find(marker=marker).click()
```

Task 3では、ダイアログの候補作成を純粋関数`interrupt_candidates()`に切り出して検証する(ダイアログ本体のUI操作は、`i`で開くTask 4のテストで確かめる)。

`test/ui/test_interrupt_ui.py`の末尾に追記する(`interrupt_candidates(service, today, query) -> list[TodoItem]`は、本日の実行対象で、完了済み・スキップ中を除き、名前が`query`を含むもの):

```python
from datetime import date

from todoapp.ui.interrupt_dialog import interrupt_candidates


def test_interrupt_candidates_are_todays_open_items_filtered_by_name() -> None:
    from test.domain.test_interrupt import _service

    service, _ = _service()
    today = date(2026, 12, 12)
    a = service.add_item("設計レビュー", ScheduleType.ONE_TIME, today)
    b = service.add_item("実装", ScheduleType.ONE_TIME, today)
    done = service.add_item("完了済み", ScheduleType.ONE_TIME, today)
    service.add_item("明日の分", ScheduleType.ONE_TIME, date(2026, 12, 13))
    service.toggle_done([done.id], today)

    assert [i.id for i in interrupt_candidates(service, today, "")] == [a.id, b.id]
    assert [i.id for i in interrupt_candidates(service, today, "レビュー")] == [a.id]
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_interrupt_ui.py -q 2>&1 | tail -4`
Expected: FAIL(`ModuleNotFoundError: todoapp.ui.interrupt_dialog`)

- [ ] **Step 3: 実装する**

`src/todoapp/ui/interrupt_dialog.py`:

```python
from __future__ import annotations

from collections.abc import Callable
from datetime import date

from nicegui import ui

from todoapp.domain.models import TodoItem, is_done, is_skipped
from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER

_CURSOR_CLASS = "ring-2 ring-offset-1 ring-black"


def interrupt_candidates(service: TodoService, today: date, query: str) -> list[TodoItem]:
    """割り振り先の予定タスク。本日の実行対象で、完了済み・スキップ中を除き、名前が`query`を含むもの。"""
    needle = query.strip()
    return [
        item
        for item in service.items_due_today(today)
        if not is_done(item, today) and not is_skipped(item, today) and needle in item.name
    ]


class InterruptDialog(DialogMixin):
    """割り込みの記録を、種類か予定タスクへ割り振る。閉じると未分類のまま残る。"""

    def __init__(
        self, service: TodoService, refresh_all: Callable[[], None], get_kinds: Callable[[], list[str]]
    ) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._get_kinds = get_kinds
        self._record_id: str | None = None
        self._candidates: list[str] = []
        self._cursor: int | None = None
        self._rows: list[ui.label] = []

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("割り込みの割り振り").classes("text-lg font-bold")
            self._info = ui.label("").classes("text-sm text-gray-500")
            ui.label("割り込みの種類").classes("text-xs text-gray-500")
            self._kinds_row = ui.row().classes("w-full gap-2")
            ui.label("予定タスク(割り込みの時間をそのアイテムの累積に入れる)").classes("text-xs text-gray-500 mt-1")
            self._search = (
                ui.input(placeholder="検索(↑↓で選んでEnter)")
                .props("dense clearable")
                .classes("w-full")
                .mark("interrupt-search")
            )
            self._search.on_value_change(self._render_items)
            self._search.on("keydown.enter.exact", self._on_enter, js_handler=IME_SAFE_ENTER_HANDLER)
            self._search.on("keydown.down", lambda: self._move(1))
            self._search.on("keydown.up", lambda: self._move(-1))
            self._container = ui.column().classes("w-full gap-1").style("max-height: 40vh; overflow-y: auto")
            ui.button("閉じる(未分類のまま残す)", on_click=self.dialog.close).props("flat").classes("self-end")

    def open_for(self, record_id: str) -> None:
        record = next((r for r in self._service.records if r.id == record_id), None)
        if record is None or record.interrupt_kind is None or record.is_running:
            return
        self._record_id = record_id
        elapsed = int((record.end_time - record.start_time).total_seconds()) if record.end_time else 0
        self._info.set_text(f"{record.start_time.strftime('%H:%M')} から {elapsed // 60}分")
        self._kinds_row.clear()
        with self._kinds_row:
            for kind in self._get_kinds():
                button = ui.button(kind, on_click=lambda k=kind: self._set_kind(k)).props("dense")
                button.mark(f"interrupt-kind-{kind}")
        self._search.value = ""
        self._render_items()
        self.dialog.open()
        self._search.run_method("focus")

    def _render_items(self) -> None:
        items = interrupt_candidates(self._service, date.today(), str(self._search.value or ""))
        self._candidates = [item.id for item in items]
        self._cursor = 0 if self._candidates and str(self._search.value or "").strip() else None
        self._rows = []
        self._container.clear()
        with self._container:
            if not items:
                ui.label("該当する予定タスクがありません").classes("text-gray-400 italic px-3")
            for item in items:
                label = ui.label(item.name).classes("w-full px-3 py-1 rounded cursor-pointer bg-grey-2 ellipsis")
                label.mark(f"interrupt-item-{item.id}")
                label.on("click", lambda iid=item.id: self._assign(iid))
                self._rows.append(label)
        self._mark_cursor()

    def _mark_cursor(self) -> None:
        for index, label in enumerate(self._rows):
            if index == self._cursor:
                label.classes(add=_CURSOR_CLASS)
            else:
                label.classes(remove=_CURSOR_CLASS)

    def _move(self, delta: int) -> None:
        if not self._candidates:
            return
        last = len(self._candidates) - 1
        self._cursor = (0 if delta > 0 else last) if self._cursor is None else max(0, min(last, self._cursor + delta))
        self._mark_cursor()

    def _on_enter(self) -> None:
        if self._cursor is not None and self._candidates:
            self._assign(self._candidates[self._cursor])

    def _set_kind(self, kind: str) -> None:
        if self._record_id is None:
            return
        self._service.set_interrupt_kind(self._record_id, kind)
        self._finish()

    def _assign(self, item_id: str) -> None:
        if self._record_id is None:
            return
        self._service.assign_interrupt_to_item(self._record_id, item_id)
        self._finish()

    def _finish(self) -> None:
        self.dialog.close()
        self._refresh_all()
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_interrupt_ui.py -q 2>&1 | tail -3; uv run mypy src test | tail -1`
Expected: 1 passed、`Success`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp/ui/interrupt_dialog.py test/ui/test_interrupt_ui.py
git commit -m "feat: 割り込みの割り振りダイアログを加える"
```

---

### Task 4: キー`i`・配線・実行中の割り込みで落ちない対策

**Files:**
- Modify: `src/todoapp/ui/keyboard.py`(`SHORTCUT_KEYS`・`toggle_interrupt`)
- Modify: `src/todoapp/main.py`(ダイアログの生成・build・`all_dialogs`・`toggle_interrupt`・`KeyboardController`への配線)
- Modify: `src/todoapp/ui/main_view.py`(`_tick`の見積り超過判定)
- Modify: `src/todoapp/ui/help_dialog.py`・`README.md`(キー一覧)
- Test: `test/ui/test_keyboard_controller.py`(追記)、`test/ui/test_interrupt_ui.py`(追記)

**Interfaces:**
- Consumes: Task 2のサービス、Task 3の`InterruptDialog`
- Produces: `KeyboardController(..., toggle_interrupt: Callable[[], None], ...)`。メイン画面・ダイアログ無し・当日表示のときだけ`i`で呼ぶ

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_keyboard_controller.py`に追記(既存のテストの書き方に合わせる。`h`はフィクスチャ、`h.press("i")`、`h.called("toggle_interrupt")`、`h.set_true("is_dialog_open")`、`h.state.screen = Screen.LIST`):

```python
def test_i_toggles_the_interrupt_on_the_main_screen(h: Harness) -> None:
    h.press("i")

    assert h.called("toggle_interrupt")


def test_i_is_ignored_while_a_dialog_is_open_or_off_the_main_screen(h: Harness) -> None:
    h.set_true("is_dialog_open")
    h.press("i")
    assert not h.called("toggle_interrupt")


def test_i_is_ignored_on_the_list_screen(h: Harness) -> None:
    h.state.screen = Screen.LIST
    h.press("i")
    assert not h.called("toggle_interrupt")


def test_i_is_ignored_while_viewing_another_day(h: Harness) -> None:
    h.state.view_date = date.today() - timedelta(days=1)
    h.press("i")
    assert not h.called("toggle_interrupt")
```

`test/ui/test_interrupt_ui.py`に追記:

```python
async def test_i_starts_and_stops_an_interrupt_and_opens_the_dialog(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A", ScheduleType.ONE_TIME)])
    await app_user.open("/")

    await press(app_user, "i")

    await _wait_until(lambda: any(r.interrupt_kind == "" and r.end_time is None for r in app_env.todos().records), "開始されません")
    await shows(app_user, "割り込み")  # フローティング表示

    await press(app_user, "i")

    await shows(app_user, "割り込みの割り振り")
    assert all(r.end_time is not None for r in app_env.todos().records)


async def test_dialog_sets_the_kind(app_user: User, app_env: AppEnv) -> None:
    await app_user.open("/")
    await press(app_user, "i")
    await _wait_until(lambda: bool(app_env.todos().records), "開始されません")
    await press(app_user, "i")
    await shows(app_user, "割り込みの割り振り")

    _click(app_user, "interrupt-kind-会議")

    await hides(app_user, "割り込みの割り振り")
    [record] = app_env.todos().records
    assert (record.interrupt_kind, record.item_name) == ("会議", "会議")


async def test_dialog_assigns_the_time_to_a_planned_item(app_user: User, app_env: AppEnv) -> None:
    item = make_item("画面A", ScheduleType.ONE_TIME)
    app_env.seed(items=[item])
    await app_user.open("/")
    await press(app_user, "i")
    await _wait_until(lambda: bool(app_env.todos().records), "開始されません")
    await press(app_user, "i")
    await shows(app_user, "割り込みの割り振り")

    _click(app_user, f"interrupt-item-{item.id}")

    await hides(app_user, "割り込みの割り振り")
    [record] = app_env.todos().records
    assert (record.item_id, record.manual, record.interrupt_kind) == (item.id, False, None)


async def test_closing_the_dialog_keeps_the_record_unclassified(app_user: User, app_env: AppEnv) -> None:
    await app_user.open("/")
    await press(app_user, "i")
    await _wait_until(lambda: bool(app_env.todos().records), "開始されません")
    await press(app_user, "i")
    await shows(app_user, "割り込みの割り振り")

    await press(app_user, "Escape")

    await hides(app_user, "割り込みの割り振り")
    [record] = app_env.todos().records
    assert record.interrupt_kind == ""


async def test_the_timer_tick_does_not_fail_while_an_interrupt_runs(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A", ScheduleType.ONE_TIME, estimate_hours=1.0)])
    await app_user.open("/")
    await press(app_user, "i")
    await _wait_until(lambda: bool(app_env.todos().records), "開始されません")

    import asyncio

    await asyncio.sleep(1.5)  # 1秒タイマーが数回回る(見積り超過の判定でKeyErrorにならない)

    assert app_env.todos().records[0].end_time is None
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_keyboard_controller.py test/ui/test_interrupt_ui.py -q 2>&1 | tail -8`
Expected: FAIL(`toggle_interrupt`が無い・`i`が効かない)

- [ ] **Step 3: 実装する**

`ui/keyboard.py`: `SHORTCUT_KEYS`の最後の行に`"i"`を追加(`"u", "j", "k", "i",`)。`__init__`の引数に`toggle_interrupt: Callable[[], None],`(`open_link_templates`の近く)と`self._toggle_interrupt = toggle_interrupt`を足し、`elif e.key == "u" ...`の次に:

```python
        elif (
            e.key == "i"
            and self._state.screen is Screen.MAIN
            and not self._is_dialog_open()
            and not self._state.is_read_only_view
        ):
            self._toggle_interrupt()
```

`main.py`:
1. `from todoapp.ui.interrupt_dialog import InterruptDialog`
2. `group_create_dialog = ...`の次に: `interrupt_dialog = InterruptDialog(service, refresh_all=refresh_all, get_kinds=lambda: config.interrupt_kinds)`
3. `group_create_dialog.build()`の次に`interrupt_dialog.build()`、`all_dialogs`に`interrupt_dialog,`
4. `open_group_pick`の近く(`refresh_all`の後)に:

```python
    def toggle_interrupt() -> None:
        if service.is_interrupt_running():
            record = service.stop_interrupt()
            refresh_all()
            if record is not None:
                interrupt_dialog.open_for(record.id)
        else:
            service.start_interrupt()
            refresh_all()
```

5. `KeyboardController(...)`に`toggle_interrupt=toggle_interrupt,`を足す。

`ui/main_view.py`の`_tick`: `self._check_over_estimate_alert(running.item_id if running is not None else None)`を次に差し替える(割り込みは見積り超過の対象外):

```python
        alert_target = running.item_id if running is not None and running.interrupt_kind is None else None
        self._check_over_estimate_alert(alert_target)
```

`ui/help_dialog.py`のキー一覧(`u`の行の近く)に`("i", "割り込みの開始/終了(メイン画面。終了時に割り込みの種類か予定タスクへ割り振る。今日の表示のみ)"),`を足し、`README.md`のキー一覧表にも同じ内容の行を足す。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest -q -n 4 2>&1 | tail -4; uv run mypy src test | tail -1`
Expected: 全て通る(`test_keyboard.py`の登録漏れ検出も通る)、`Success`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp test README.md
git commit -m "feat: iキーで割り込みを開始・終了し、割り振りダイアログを開く"
```

---

### Task 5: 作業ログのバッジ・割り振りボタン・カレンダーのツールチップ

**Files:**
- Modify: `src/todoapp/ui/log_view.py`(`__init__`に`open_interrupt_assign`、`_render_row`)
- Modify: `src/todoapp/ui/calendar_view.py`(`_build_events`)
- Modify: `src/todoapp/main.py`(`LogView(...)`に`open_interrupt_assign=interrupt_dialog.open_for`)
- Test: `test/ui/test_interrupt_ui.py`(追記)

**Interfaces:**
- Consumes: Task 3の`InterruptDialog.open_for`、Task 1の`INTERRUPT_UNCLASSIFIED_LABEL`
- Produces: 作業ログの行のマーカー`log-interrupt-badge-<記録ID>`・`log-interrupt-assign-<記録ID>`

- [ ] **Step 1: 失敗するテストを書く**

```python
async def _open_log(user: User) -> None:
    await user.open("/")
    await press(user, "l")
    await shows(user, "作業ログ")


async def test_log_shows_the_kind_badge_and_an_assign_button(app_user: User, app_env: AppEnv) -> None:
    classified = _interrupt_record(interrupt_kind="会議", item_name="会議")
    unclassified = _interrupt_record()
    app_env.seed(records=[classified, unclassified])
    await _open_log(app_user)

    [badge] = app_user.find(marker=f"log-interrupt-badge-{classified.id}").elements
    assert badge.text == "会議"
    [badge2] = app_user.find(marker=f"log-interrupt-badge-{unclassified.id}").elements
    assert badge2.text == "未分類"
    assert len(app_user.find(marker=f"log-interrupt-assign-{classified.id}").elements) == 1


async def test_log_assign_button_reopens_the_dialog_and_reassigns(app_user: User, app_env: AppEnv) -> None:
    record = _interrupt_record()
    app_env.seed(records=[record])
    await _open_log(app_user)

    _click(app_user, f"log-interrupt-assign-{record.id}")
    await shows(app_user, "割り込みの割り振り")
    _click(app_user, "interrupt-kind-仕事")

    await _wait_until(lambda: app_env.todos().records[0].interrupt_kind == "仕事", "種類が付きません")


async def test_running_interrupt_has_no_assign_button(app_user: User, app_env: AppEnv) -> None:
    record = _interrupt_record(end_time=None)
    app_env.seed(records=[record])
    await _open_log(app_user)

    [button] = app_user.find(marker=f"log-interrupt-assign-{record.id}").elements
    assert not button.enabled
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_interrupt_ui.py -q 2>&1 | tail -5`
Expected: FAIL(マーカーが見つからない)

- [ ] **Step 3: 実装する**

`ui/log_view.py`: `__init__`の引数に`open_interrupt_assign: Callable[[str], None],`を足して`self._open_interrupt_assign = open_interrupt_assign`。importに`INTERRUPT_UNCLASSIFIED_LABEL`。`_render_row`の`if record.manual:`ブロック(`手動`バッジ)の直後に:

```python
                if record.interrupt_kind is not None:
                    kind_text = record.interrupt_kind or INTERRUPT_UNCLASSIFIED_LABEL
                    ui.badge(kind_text).props("color=orange-2 text-color=orange-10").classes("shrink-0").mark(
                        f"log-interrupt-badge-{record.id}"
                    )
```

カレンダーボタン(`edit_button`)の次に:

```python
                if record.interrupt_kind is not None:
                    assign_button = ui.button(icon="call_split").props("flat dense round size=sm")
                    assign_button.on("click.stop", lambda rid=record.id: self._open_interrupt_assign(rid))
                    assign_button.set_enabled(record.end_time is not None)
                    assign_button.tooltip("割り振り(種類・予定タスク)")
                    assign_button.mark(f"log-interrupt-assign-{record.id}")
```

`main.py`の`LogView(...)`に`open_interrupt_assign=interrupt_dialog.open_for,`を足す(`interrupt_dialog`の生成が`log_view`より前にあること。Task 4で`group_create_dialog`の次に置いたので満たす)。

`ui/calendar_view.py`の`_build_events`の`if record.manual:`ブロックの中の`tooltip`の行の次に:

```python
                if record.interrupt_kind is not None:
                    kind_text = record.interrupt_kind or "未分類"
                    event["extendedProps"]["tooltip"] = f"割り込み: {kind_text} / {event['extendedProps']['tooltip']}"
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest -q -n 4 2>&1 | tail -3; uv run mypy src test | tail -1`
Expected: 全て通る、`Success`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp test
git commit -m "feat: 作業ログに割り込みの種類のバッジと割り振りボタンを加える"
```

---

### Task 6: 集計画面の`割り込み別`タブ

**Files:**
- Modify: `src/todoapp/ui/category_summary_dialog.py`
- Modify: `src/todoapp/main.py`(`CategorySummaryDialog(...)`に`get_interrupt_kinds`)
- Test: `test/ui/test_category_summary_dialog.py`(追記)

**Interfaces:**
- Consumes: Task 2の`InterruptTotals`・`interrupt_today_totals`、Task 1の`INTERRUPT_UNCLASSIFIED_LABEL`、`UNCATEGORIZED_COLOR`・`format_duration`
- Produces: `interrupt_pie_data(totals: InterruptTotals) -> list[dict[str, Any]]`、タブ`割り込み別`、`CategorySummaryDialog.__init__`の末尾に`get_interrupt_kinds: Callable[[], list[str]]`

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_category_summary_dialog.py`のimportに`InterruptTotals`・`interrupt_pie_data`を足して追記:

```python
def test_interrupt_pie_data_has_kind_slices_and_a_planned_slice() -> None:
    totals = InterruptTotals([("会議", 2, 2700.0), ("仕事", 0, 0.0), ("", 1, 600.0), ("電話", 1, 300.0)], 3600.0)

    data = interrupt_pie_data(totals)

    assert [d["name"] for d in data] == ["会議", "未分類", "電話", "予定タスク"]  # 0秒は含めない
    assert [d["value"] for d in data] == [2700.0, 600.0, 300.0, 3600.0]
    assert data[1]["itemStyle"] == {"color": UNCATEGORIZED_COLOR}
    assert data[3]["itemStyle"] == {"color": "#1976d2"}


def test_interrupt_pie_data_is_empty_without_any_time() -> None:
    assert interrupt_pie_data(InterruptTotals([("会議", 0, 0.0)], 0.0)) == []


async def test_interrupt_tab_lists_kinds_and_totals(app_user: User, app_env: AppEnv) -> None:
    from datetime import datetime, timedelta

    from todoapp.domain.models import ExecutionRecord

    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    record = ExecutionRecord(
        item_id="manual:x",
        item_name="会議",
        start_time=start,
        end_time=start + timedelta(minutes=30),
        manual=True,
        interrupt_kind="会議",
    )
    app_env.seed(records=[record])
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")

    select_tab(app_user, "割り込み別")

    await shows(app_user, "割り込み合計")
    await shows(app_user, "00:30:00")
    await shows(app_user, "未分類")
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_category_summary_dialog.py -q 2>&1 | tail -4`
Expected: FAIL(collection error: `interrupt_pie_data`が無い)

- [ ] **Step 3: 実装する**

`ui/category_summary_dialog.py`:

1. import: `from todoapp.domain.models import ..., INTERRUPT_UNCLASSIFIED_LABEL`、`from todoapp.domain.service import ..., InterruptTotals`。定数`_TAB_INTERRUPT = "割り込み別"`を`_TAB_GROUP`の次に追加(`難易度別`がある場合はその次)。

2. 関数を追加(`group_pie_data`の近く):

```python
_PLANNED_COLOR = "#1976d2"
_KIND_COLORS = ["#ef6c00", "#8e24aa", "#00897b", "#c0ca33", "#6d4c41", "#5c6bc0"]


def interrupt_pie_data(totals: InterruptTotals) -> list[dict[str, Any]]:
    """割り込みの種類ごとの時間(秒)と、予定タスクの時間を円グラフの系列データにする。0秒の扇は除外し、未分類はグレー。"""
    data: list[dict[str, Any]] = []
    for index, (kind, _count, seconds) in enumerate(totals.rows):
        if seconds <= 0:
            continue
        color = UNCATEGORIZED_COLOR if kind == "" else _KIND_COLORS[index % len(_KIND_COLORS)]
        data.append({"name": kind or INTERRUPT_UNCLASSIFIED_LABEL, "value": seconds, "itemStyle": {"color": color}})
    if totals.planned_seconds > 0:
        data.append({"name": "予定タスク", "value": totals.planned_seconds, "itemStyle": {"color": _PLANNED_COLOR}})
    return data
```

3. `__init__`の引数の最後に`get_interrupt_kinds: Callable[[], list[str]]`を足して`self._get_interrupt_kinds = get_interrupt_kinds`。`_pie_visible`の辞書(`__init__`と`open`)に`_TAB_INTERRUPT: False`。

4. `build()`: タブ`self.interrupt_tab = ui.tab(_TAB_INTERRUPT)`を`group_tab`の次(`稼働集計`の前)、パネルを同じ位置に:

```python
                with ui.tab_panel(self.interrupt_tab).classes("p-0 gap-2"):
                    self.interrupt_pie_container, self.interrupt_pie_chart, self.interrupt_pie_empty_label = self._build_pie(
                        _CATEGORY_TOOLTIP_FORMATTER, "本日の割り込みの記録はまだありません"
                    )
                    self.interrupt_container = ui.column().classes("w-full gap-0")
```

5. `refresh()`の`self._refresh_groups(...)`の次に`self._refresh_interrupts(date.today())`。`_apply_pie_visibility`に`self.interrupt_pie_container.set_visibility(self._pie_visible[_TAB_INTERRUPT])`。

6. メソッド:

```python
    def _refresh_interrupts(self, today: date) -> None:
        totals = self._service.interrupt_today_totals(today, self._get_interrupt_kinds())
        self._update_pie(self.interrupt_pie_chart, self.interrupt_pie_empty_label, interrupt_pie_data(totals))
        self.interrupt_container.clear()
        with self.interrupt_container:
            with ui.row().classes(f"{_ITEM_ROW_CLASSES} text-xs text-gray-500 font-bold"):
                ui.label("種類").classes("col")
                ui.label("件数").classes(_ITEM_NUMBER_CLASSES)
                ui.label("合計時間").classes(_ITEM_NUMBER_CLASSES)
            for kind, count, seconds in totals.rows:
                with ui.row().classes(_ITEM_ROW_CLASSES):
                    ui.label(kind or INTERRUPT_UNCLASSIFIED_LABEL).classes(
                        "col font-medium ellipsis" + (" text-gray-500" if kind == "" else "")
                    )
                    ui.label(str(count)).classes(_ITEM_NUMBER_CLASSES)
                    ui.label(format_duration(seconds)).classes(_ITEM_NUMBER_CLASSES)
            with ui.row().classes(f"{_ITEM_ROW_CLASSES} font-bold"):
                ui.label("割り込み合計").classes("col")
                ui.label(str(sum(count for _, count, _ in totals.rows))).classes(_ITEM_NUMBER_CLASSES)
                ui.label(format_duration(sum(seconds for _, _, seconds in totals.rows))).classes(_ITEM_NUMBER_CLASSES)
```

7. `main.py`の`CategorySummaryDialog(...)`に末尾引数`lambda: config.interrupt_kinds,`を足す。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest -q -n 4 2>&1 | tail -3; uv run mypy src test | tail -1`
Expected: 全て通る、`Success`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp test
git commit -m "feat: 集計画面に割り込み別タブ(表・円グラフ)を加える"
```

---

### Task 7: 仕様の反映と最終確認

**Files:**
- Modify: `CLAUDE.md`・`README.md`

- [ ] **Step 1: `CLAUDE.md`に`## 割り込みタスク`の節を足す**

`## 難易度`の節(無ければ`## グループ機能`の後ろ)の次に、`docs/superpowers/specs/2026-12-12-interrupt-task-design.md`の「目的と使い方」「データ」「操作」「付け替え」「実行中の表示」「表示」「`割り込み別`タブ」の要点を、他の節と同じ文体で書く。`## 設定`の末尾に`interrupt_kinds`(`config.json`。編集画面は別途)を一文で足し、`## データの保存先`のレコードの記述に`interrupt_kind`(任意項目・スキーマ`version`は3のまま)を足す。`## 実装上の注意`に、「実行中の記録のアイテムが無い場合(割り込み)に`item_id`で引く処理は`interrupt_kind`で除外する」旨を足す。

- [ ] **Step 2: `README.md`の機能一覧に項目を足す**

`**割り込み**: i キーで割り込みの計測を始め、もう一度 i で終える。終了時に、割り込みの種類(会議・仕事・調整・会話)か予定タスクへ割り振る(予定タスクへ付け替えた時間はそのアイテムの累積に入る)。作業ログに種類のバッジが付き、集計画面の割り込み別タブで、種類ごとの時間と予定タスクとの割合を円グラフで見られる`。キー一覧への`i`はTask 4で追加済みであることを確認する。

- [ ] **Step 3: 全体の確認**

Run: `uv run pytest -q -n 4 2>&1 | tail -2; uv run mypy src test | tail -1`
Expected: 全て通る、`Success`

- [ ] **Step 4: 手動確認をユーザーに依頼する**

確認項目: ①`i`で開始(フローティング表示が`割り込み`)・もう一度`i`で終了して割り振りダイアログが開く ②種類を選ぶ/予定タスクを選ぶ/`ESC`で閉じて未分類 ③割り込み中にアイテムをEnterで実行すると割り込みが止まる ④作業ログのバッジ・`割り振り`ボタン(実行中は無効)・カレンダーのツールチップ ⑤集計画面の`割り込み別`タブ(表・円グラフ・予定タスクの扇) ⑥割り込み中にUndo(`Cmd+Z`)しても止まらない ⑦過去日を表示中は`i`が効かない

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add CLAUDE.md README.md
git commit -m "docs: 割り込みタスクを仕様・READMEに反映する"
```
