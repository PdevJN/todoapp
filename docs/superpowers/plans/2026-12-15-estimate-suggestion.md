# 実績からの本日の見積りの提案 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** アイテム編集フォームの`本日の見積り`の下に、そのアイテムの過去の実績(直近最大5回の日ごとの合計の中央値を5分単位に丸めた値)を`実績からの推奨 45分(直近5回の中央値)`と`反映`ボタンで提案する。

**Architecture:** 推奨値の計算は純粋関数の新モジュール`domain/estimate_suggestion.py`に置く。`TodoService`は記録を日ごとに集める`daily_actuals_before()`と、区切り・`未定`を除いて組み合わせる`today_estimate_suggestion()`を持つ(読み取りのみ。Undoの対象外)。文言は`ui/formatting.py`、表示は`ui/edit_dialog.py`でフォームを開くときに1回だけ求める。

**Tech Stack:** Python 3.13、NiceGUI 4.0.0、pytest(`nicegui.testing.User`)、mypy(strict)

**Spec:** `docs/superpowers/specs/2026-12-13-estimate-suggestion-design.md`

## Global Constraints

- 実績は**同じアイテムの記録だけ**(`ExecutionRecord.item_id`が一致)。同名の別アイテム・削除済みアイテムの記録は使わない。`from_interrupt`の記録は含める
- 「1回」は、そのアイテムの実績が0秒より大きい日。日ごとに、その日に**開始した**記録の経過時間を合計する。**今日は除く**。期間の制限なし、新しい順に最大**5回**(`SUGGESTION_SAMPLE_COUNT = 5`)
- 推奨値は中央値(`statistics.median`。偶数件は真ん中2つの平均)を**5分単位に四捨五入**(ちょうど半分=2分30秒は切り上げ。Pythonの`round()`は偶数丸めなので使わない)、最低5分(`SUGGESTION_ROUND_SECONDS = 5 * 60`)
- 出さない: 今日より前の実績が無い / 区切り(フォームで`区切り`をオンにしている間も) / `未定`(フォームでスケジュールを`未定`にしている間も)
- 文言: `実績からの推奨 45分(直近5回の中央値)`。1回は`(前回の実績)`、2〜4回は`(直近N回の中央値)`。時間の表記は`format_estimate()`(`1時間30分`)。ツールチップは新しい順に1行ずつ`12/10(水) 50分`(実績は分に四捨五入)。ボタンは`反映`
- `反映`は推奨値を`本日の見積り`の`時間`・`分`へ入れるだけ。保存は従来どおり`保存`。既に`本日の見積り`が入っていても提案は出す。フォームを開いている間は再計算しない
- 変えないもの: 保存データ(スキーマ`version`は3のまま)、キー操作(`SHORTCUT_KEYS`・ヘルプ・READMEのキー一覧)、メインパネル・編集一覧・集計画面、通常の見積り
- テストは`uv run pytest`、型チェックは`uv run mypy src test`(strict)。**コミット前にユーザーへ確認する**(プロジェクトのルール)

## Review Focus

- **今日しか実績が無い**アイテム(新規に作って今日だけ実行した)で、提案が出ないこと(途中の今日を1回と数えない)→ Task 2のテストで固定
- **区切りをオンにしてからオフに戻す**、**スケジュールを`未定`にしてから戻す**と提案の行が再び出ること。逆に実績の無いアイテムでは、区切りをオフにしても行が出ないこと(表示条件を3つまとめて判定しないと漏れる)→ Task 4のテストで固定
- **推奨値が1時間以上**(例: 1時間30分)のとき`反映`で`時間`=1・`分`=30に分かれて入り、残り時間のラベルも変わること → Task 4のテストで固定
- **ちょうど半分の丸め**(47分30秒→50分、中央値が2つの平均で半端になる場合)で、`round()`の偶数丸めにならないこと → Task 1のテストで固定
- **同じ名前の別アイテム**の記録が混ざらないこと(タスク名ではなく`item_id`で集める)→ Task 2のテストで固定

---

### Task 1: 推奨値の計算(`domain/estimate_suggestion.py`)

**Files:**
- Create: `src/todoapp/domain/estimate_suggestion.py`
- Test: `test/domain/test_estimate_suggestion.py`(新規)

**Interfaces:**
- Produces:
  - `SUGGESTION_SAMPLE_COUNT: int = 5`
  - `SUGGESTION_ROUND_SECONDS: int = 300`
  - `class EstimateSuggestion(NamedTuple)`: `seconds: int`(丸めた推奨値)、`samples: list[tuple[date, float]]`(使った日と実績。新しい順)
  - `suggest_today_estimate(daily_actuals: Sequence[tuple[date, float]]) -> EstimateSuggestion | None`

- [ ] **Step 1: Write the failing test**

`test/domain/test_estimate_suggestion.py`を作る。

```python
"""実績からの本日の見積りの提案(推奨値の計算)。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from todoapp.domain.estimate_suggestion import EstimateSuggestion, suggest_today_estimate

M = 60
BASE = date(2026, 12, 14)


def _days(*minutes: float) -> list[tuple[date, float]]:
    """新しい順の(日付, 実績秒)。先頭がBASE、以降1日ずつ前。"""
    return [(BASE - timedelta(days=i), m * M) for i, m in enumerate(minutes)]


def test_no_actuals_gives_none() -> None:
    assert suggest_today_estimate([]) is None


def test_only_zero_days_gives_none() -> None:
    assert suggest_today_estimate(_days(0, 0)) is None


def test_odd_count_uses_the_middle_value() -> None:
    result = suggest_today_estimate(_days(40, 50, 45))

    assert result == EstimateSuggestion(45 * M, _days(40, 50, 45))


def test_even_count_averages_the_two_middle_values() -> None:
    # 中央値 (40 + 50) / 2 = 45分
    result = suggest_today_estimate(_days(30, 40, 50, 60))

    assert result is not None
    assert result.seconds == 45 * M


def test_uses_only_the_newest_five_days() -> None:
    result = suggest_today_estimate(_days(10, 10, 10, 10, 10, 90, 90, 90))

    assert result is not None
    assert result.seconds == 10 * M
    assert result.samples == _days(10, 10, 10, 10, 10)


def test_zero_days_are_skipped_before_taking_five() -> None:
    result = suggest_today_estimate(_days(20, 0, 20, 0, 20, 20, 20, 90))

    assert result is not None
    assert [m for _, m in result.samples] == [20 * M] * 5
    assert all(seconds > 0 for _, seconds in result.samples)


@pytest.mark.parametrize(
    ("minutes", "expected_minutes"),
    [
        (47, 45),
        (48, 50),
        (47.5, 50),  # ちょうど半分(2分30秒)は切り上げ
        (52.5, 55),  # 偶数丸めなら50になる
        (2, 5),  # 最低5分
        (0.1, 5),
        (90, 90),
    ],
)
def test_rounds_to_five_minutes_half_up_with_a_minimum(minutes: float, expected_minutes: int) -> None:
    result = suggest_today_estimate(_days(minutes))

    assert result is not None
    assert result.seconds == expected_minutes * M
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/domain/test_estimate_suggestion.py -v`
Expected: FAIL(`ModuleNotFoundError: No module named 'todoapp.domain.estimate_suggestion'`)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/domain/estimate_suggestion.py`を作る。

```python
"""実績からの本日の見積りの提案。アイテムの日ごとの実績(新しい順)から推奨値を求める純粋関数。"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

SUGGESTION_SAMPLE_COUNT = 5  # 直近何回の実績を使うか
SUGGESTION_ROUND_SECONDS = 5 * 60  # 推奨値の丸めの単位(最低値も兼ねる)


class EstimateSuggestion(NamedTuple):
    seconds: int  # 5分単位に丸めた推奨値
    samples: list[tuple[date, float]]  # 使った日と実績(秒)。新しい順


def suggest_today_estimate(daily_actuals: Sequence[tuple[date, float]]) -> EstimateSuggestion | None:
    """新しい順の日ごとの実績から、0秒の日を除いた直近5回の中央値を5分単位に四捨五入して返す。

    ちょうど半分は切り上げ(`round()`の偶数丸めは使わない)、最低5分。実績が1回も無ければ`None`。
    """
    samples = [(day, seconds) for day, seconds in daily_actuals if seconds > 0][:SUGGESTION_SAMPLE_COUNT]
    if not samples:
        return None
    median = statistics.median(seconds for _, seconds in samples)
    rounded = math.floor(median / SUGGESTION_ROUND_SECONDS + 0.5) * SUGGESTION_ROUND_SECONDS
    return EstimateSuggestion(max(int(rounded), SUGGESTION_ROUND_SECONDS), samples)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/domain/test_estimate_suggestion.py -v && uv run mypy src test`
Expected: PASS、mypyはエラーなし

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/domain/estimate_suggestion.py test/domain/test_estimate_suggestion.py
git commit -m "feat: 日ごとの実績から本日の見積りの推奨値を求める関数を追加する"
```

---

### Task 2: 実績の集め方(`TodoService`)

**Files:**
- Modify: `src/todoapp/domain/service.py`(`today_remaining_seconds()`の近く、`cumulative_seconds()`の並び)
- Test: `test/domain/test_estimate_suggestion_service.py`(新規)

**Interfaces:**
- Consumes: `suggest_today_estimate()`・`EstimateSuggestion`(Task 1)
- Produces:
  - `TodoService.daily_actuals_before(item_id: str, today: date) -> list[tuple[date, float]]`: `today`より前の日を新しい順。0秒の日は含めない
  - `TodoService.today_estimate_suggestion(item_id: str, today: date) -> EstimateSuggestion | None`: 区切り・`未定`・存在しないアイテムは`None`

- [ ] **Step 1: Write the failing test**

`test/domain/test_estimate_suggestion_service.py`を作る。`_service()`の時計は`2026-08-30 09:00`。

```python
"""実績からの本日の見積りの提案(サービス: 実績の集め方)。"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from test.domain.test_service import _service
from todoapp.domain.models import ExecutionRecord, ScheduleType, TodoItem
from todoapp.domain.service import TodoService

TODAY = date(2026, 8, 30)
M = 60


def _record(
    service: TodoService, item: TodoItem, day: date, start: time, minutes: float, **kwargs: object
) -> ExecutionRecord:
    begin = datetime.combine(day, start)
    record = ExecutionRecord(
        item_id=item.id, item_name=item.name, start_time=begin, end_time=begin + timedelta(minutes=minutes), **kwargs  # type: ignore[arg-type]
    )
    service.records.append(record)
    return record


def _ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def test_sums_each_day_and_returns_newest_first() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(3), time(9), 30)
    _record(service, item, _ago(1), time(9), 20)
    _record(service, item, _ago(1), time(15), 25)  # 同じ日の2つ目の記録は足す

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(1), 45 * M), (_ago(3), 30 * M)]


def test_excludes_today_and_the_running_record() -> None:
    service, _, clock = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, TODAY, time(7), 60)
    service.start(item.id)
    clock.advance(600)

    assert service.daily_actuals_before(item.id, TODAY) == []
    assert service.today_estimate_suggestion(item.id, TODAY) is None  # 今日しか実績が無い


def test_does_not_mix_another_item_with_the_same_name() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    other = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(1), time(9), 10)
    _record(service, other, _ago(1), time(10), 50)
    _record(service, other, _ago(2), time(10), 50)

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(1), 10 * M)]


def test_split_records_at_midnight_go_to_each_day() -> None:
    service, _, _ = _service()
    item = service.add_item("夜間作業", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(2), time(23, 30), 30)  # 0:00で分割済みの前半
    _record(service, item, _ago(1), time(0), 15)  # 後半

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(1), 15 * M), (_ago(2), 30 * M)]


def test_includes_records_reassigned_from_an_interrupt() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(1), time(9), 40, from_interrupt=True)

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(1), 40 * M)]


def test_zero_second_days_are_not_counted() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(1), time(9), 0)
    _record(service, item, _ago(2), time(9), 30)

    assert service.daily_actuals_before(item.id, TODAY) == [(_ago(2), 30 * M)]


def test_suggestion_combines_the_actuals() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))
    for days, minutes in ((1, 40), (2, 50), (3, 47)):
        _record(service, item, _ago(days), time(9), minutes)

    suggestion = service.today_estimate_suggestion(item.id, TODAY)

    assert suggestion is not None
    assert suggestion.seconds == 45 * M  # 中央値47分 → 45分
    assert [day for day, _ in suggestion.samples] == [_ago(1), _ago(2), _ago(3)]


def test_no_suggestion_without_actuals() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, _ago(10))

    assert service.today_estimate_suggestion(item.id, TODAY) is None


def test_no_suggestion_for_a_divider() -> None:
    service, _, _ = _service()
    item = service.add_item("昼食", ScheduleType.DAILY, _ago(10))
    _record(service, item, _ago(1), time(12), 60)
    service.set_item_divider(item.id, "#ff9800")

    assert service.today_estimate_suggestion(item.id, TODAY) is None


def test_no_suggestion_for_an_undecided_item() -> None:
    service, _, _ = _service()
    item = service.add_item("いつか", ScheduleType.UNDECIDED, _ago(10))
    _record(service, item, _ago(1), time(9), 30)

    assert service.today_estimate_suggestion(item.id, TODAY) is None


def test_one_time_item_carried_over_gets_a_suggestion() -> None:
    service, _, _ = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, _ago(2))
    _record(service, item, _ago(2), time(9), 60)

    suggestion = service.today_estimate_suggestion(item.id, TODAY)

    assert suggestion is not None
    assert suggestion.seconds == 60 * M


def test_unknown_item_gives_none() -> None:
    service, _, _ = _service()

    assert service.today_estimate_suggestion("missing", TODAY) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/domain/test_estimate_suggestion_service.py -v`
Expected: FAIL(`AttributeError: 'TodoService' object has no attribute 'daily_actuals_before'`)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/domain/service.py`の先頭のimportに追加する。

```python
from todoapp.domain.estimate_suggestion import EstimateSuggestion, suggest_today_estimate
```

`todoapp.domain.models`のimportに`is_divider`を足す(`ScheduleType`は既にimport済み。`is_divider`は未import)。

`today_remaining_seconds()`の直後にメソッドを2つ足す(読み取りのみなので`@undoable`は付けない)。

```python
    def daily_actuals_before(self, item_id: str, today: date) -> list[tuple[date, float]]:
        """そのアイテムの記録を開始日ごとに合計し、`today`より前の日を新しい順に返す(0秒の日は含めない)。"""
        now = self._clock()
        totals: dict[date, float] = {}
        for record in self._data.records:
            day = record.start_time.date()
            if record.item_id != item_id or day >= today:
                continue
            totals[day] = totals.get(day, 0.0) + record.elapsed_seconds(now)
        return sorted(((day, total) for day, total in totals.items() if total > 0), reverse=True)

    def today_estimate_suggestion(self, item_id: str, today: date) -> EstimateSuggestion | None:
        """実績からの本日の見積りの推奨値。区切り・未定・存在しないアイテム・今日より前の実績が無いときは`None`。"""
        item = next((i for i in self._data.items if i.id == item_id), None)
        if item is None or is_divider(item) or item.schedule_type is ScheduleType.UNDECIDED:
            return None
        return suggest_today_estimate(self.daily_actuals_before(item_id, today))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/domain/test_estimate_suggestion_service.py test/domain/test_estimate_suggestion.py -v && uv run mypy src test`
Expected: PASS、mypyはエラーなし(テストの`# type: ignore[arg-type]`が「unused ignore」になる場合は外す)

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/domain/service.py test/domain/test_estimate_suggestion_service.py
git commit -m "feat: アイテムの日ごとの実績を集めて本日の見積りの推奨値を返す"
```

---

### Task 3: 文言の整形(`ui/formatting.py`)

**Files:**
- Modify: `src/todoapp/ui/formatting.py`(`format_work_balance()`の近く)
- Test: `test/ui/test_estimate_suggestion_format.py`(新規)

**Interfaces:**
- Consumes: `EstimateSuggestion`(Task 1)
- Produces:
  - `format_suggestion(suggestion: EstimateSuggestion) -> str`: `実績からの推奨 45分(直近5回の中央値)`
  - `format_suggestion_tip(suggestion: EstimateSuggestion) -> str`: 新しい順に`12/10(水) 50分`を`\n`でつなぐ

- [ ] **Step 1: Write the failing test**

`test/ui/test_estimate_suggestion_format.py`を作る。

```python
"""実績からの本日の見積りの提案(文言)。"""

from __future__ import annotations

from datetime import date

import pytest

from todoapp.domain.estimate_suggestion import EstimateSuggestion
from todoapp.ui.formatting import format_suggestion, format_suggestion_tip

M = 60
DAY = date(2026, 12, 10)  # 水曜


def _suggestion(seconds: int, count: int) -> EstimateSuggestion:
    return EstimateSuggestion(seconds, [(DAY, 50 * M)] * count)


@pytest.mark.parametrize(
    ("count", "note"),
    [(1, "(前回の実績)"), (2, "(直近2回の中央値)"), (3, "(直近3回の中央値)"), (5, "(直近5回の中央値)")],
)
def test_label_names_how_many_days_were_used(count: int, note: str) -> None:
    assert format_suggestion(_suggestion(45 * M, count)) == f"実績からの推奨 45分{note}"


def test_label_uses_hours_and_minutes() -> None:
    assert format_suggestion(_suggestion(90 * M, 5)) == "実績からの推奨 1時間30分(直近5回の中央値)"


def test_tip_lists_each_day_newest_first() -> None:
    suggestion = EstimateSuggestion(45 * M, [(date(2026, 12, 11), 40 * M), (DAY, 50 * M)])

    assert format_suggestion_tip(suggestion) == "12/11(木) 40分\n12/10(水) 50分"


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(50 * M + 29, "50分"), (50 * M + 30, "51分"), (90 * M, "1時間30分")],  # 分に四捨五入(半分は切り上げ)
)
def test_tip_rounds_each_actual_to_minutes(seconds: float, text: str) -> None:
    assert format_suggestion_tip(EstimateSuggestion(45 * M, [(DAY, seconds)])) == f"12/10(水) {text}"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/ui/test_estimate_suggestion_format.py -v`
Expected: FAIL(`ImportError: cannot import name 'format_suggestion'`)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/ui/formatting.py`のimportに足す。

```python
from todoapp.domain.estimate_suggestion import EstimateSuggestion
```

`format_work_balance()`の直後に足す。`format_weekday()`はこのファイルの後ろで定義されているが、関数の中で呼ぶだけなので定義順は問題ない。

```python
def format_suggestion(suggestion: EstimateSuggestion) -> str:
    """編集フォームの`実績からの推奨 45分(直近5回の中央値)`。1回のときは`(前回の実績)`。"""
    count = len(suggestion.samples)
    note = "前回の実績" if count == 1 else f"直近{count}回の中央値"
    return f"実績からの推奨 {format_estimate(suggestion.seconds / 3600)}({note})"


def format_suggestion_tip(suggestion: EstimateSuggestion) -> str:
    """推奨値に使った日と実績を、新しい順に`12/10(水) 50分`の形で1行ずつ(実績は分に四捨五入。半分は切り上げ)。"""
    lines = []
    for day, seconds in suggestion.samples:
        minutes = int(seconds + 30) // 60
        lines.append(f"{day.strftime('%m/%d')}{format_weekday(day)} {format_estimate(minutes / 60)}")
    return "\n".join(lines)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/ui/test_estimate_suggestion_format.py test/ui/test_formatting.py -v && uv run mypy src test`
Expected: PASS、mypyはエラーなし

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/ui/formatting.py test/ui/test_estimate_suggestion_format.py
git commit -m "feat: 本日の見積りの推奨値の文言とツールチップを整形する"
```

---

### Task 4: 編集フォームへの表示とドキュメント

**Files:**
- Modify: `src/todoapp/ui/edit_dialog.py`(`__init__`・`build()`の本日の見積りの行の直後・`open_for()`・`_update_divider_visibility()`・`_update_anchor_visibility()`)
- Modify: `CLAUDE.md`(`### 見積り`の節)、`README.md`(機能一覧)、`docs/development.md`(モジュール構成)
- Test: `test/ui/test_estimate_suggestion_ui.py`(新規)

**Interfaces:**
- Consumes: `TodoService.today_estimate_suggestion()`(Task 2)、`format_suggestion()`・`format_suggestion_tip()`(Task 3)、`estimate_to_hours_minutes()`(既存)
- Produces(テストが使うマーカー):
  - `edit-suggestion`: 提案のラベル(`ui.label`)
  - `edit-suggestion-apply`: `反映`ボタン
  - `edit-today-hours`・`edit-today-minutes`: `本日の見積り`の`時間`・`分`の入力欄(既存の要素にマーカーを足す)

- [ ] **Step 1: Write the failing test**

`test/ui/test_estimate_suggestion_ui.py`を作る。記録は過去の日に置く(今日は除かれるため)。

```python
"""実績からの本日の見積りの提案(編集フォーム)。"""

from datetime import date, datetime, time, timedelta

from nicegui import ui
from nicegui.testing import User

from test.ui.harness import AppEnv, click_row, make_item, make_record, press, set_value, shows
from todoapp.domain.models import ExecutionRecord, ScheduleType, TodoItem


def _past_record(item: TodoItem, days_ago: int, minutes: int) -> ExecutionRecord:
    start = datetime.combine(date.today() - timedelta(days=days_ago), time(9))
    return make_record(item, start, start + timedelta(minutes=minutes))


def _is_shown(user: User, marker: str) -> bool:
    try:
        return len(user.find(marker=marker).elements) == 1
    except AssertionError:
        return False


def _text(user: User, marker: str) -> str:
    [element] = user.find(marker=marker).elements
    return str(getattr(element, "text", ""))


def _value(user: User, marker: str) -> object:
    [element] = user.find(marker=marker).elements
    return getattr(element, "value", None)


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


async def test_shows_the_suggestion_from_past_actuals(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY)
    app_env.seed(items=[item], records=[_past_record(item, 1, 40), _past_record(item, 2, 50), _past_record(item, 3, 47)])
    await _open_edit(app_user, "メール確認")

    assert _text(app_user, "edit-suggestion") == "実績からの推奨 45分(直近3回の中央値)"
    tooltips = [t.text for t in app_user.find(kind=ui.tooltip).elements]
    yesterday = date.today() - timedelta(days=1)
    assert any(text.startswith(f"{yesterday.strftime('%m/%d')}(") and " 40分\n" in text for text in tooltips)


async def test_apply_fills_hours_and_minutes(app_user: User, app_env: AppEnv) -> None:
    item = make_item("資料作成", ScheduleType.DAILY)
    app_env.seed(items=[item], records=[_past_record(item, 1, 90)])
    await _open_edit(app_user, "資料作成")
    balance_before = _text(app_user, "edit-work-balance")

    app_user.find(marker="edit-suggestion-apply").click()

    assert _value(app_user, "edit-today-hours") == 1
    assert _value(app_user, "edit-today-minutes") == 30
    assert _text(app_user, "edit-work-balance") != balance_before  # 残り時間のラベルも再計算される


async def test_no_row_without_past_actuals(app_user: User, app_env: AppEnv) -> None:
    item = make_item("新しい作業", ScheduleType.DAILY)
    start = datetime.combine(date.today(), time(0, 1))
    app_env.seed(items=[item], records=[make_record(item, start, start + timedelta(minutes=1))])  # 今日だけ
    await _open_edit(app_user, "新しい作業")

    assert not _is_shown(app_user, "edit-suggestion")

    set_value(app_user, "edit-divider", True)
    set_value(app_user, "edit-divider", False)

    assert not _is_shown(app_user, "edit-suggestion")  # 区切りを戻しても、提案が無ければ出さない


async def test_divider_switch_hides_and_restores_the_row(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY)
    app_env.seed(items=[item], records=[_past_record(item, 1, 30)])
    await _open_edit(app_user, "メール確認")
    assert _is_shown(app_user, "edit-suggestion")

    set_value(app_user, "edit-divider", True)
    assert not _is_shown(app_user, "edit-suggestion")

    set_value(app_user, "edit-divider", False)
    assert _is_shown(app_user, "edit-suggestion")


async def test_undecided_schedule_hides_and_restores_the_row(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY)
    app_env.seed(items=[item], records=[_past_record(item, 1, 30)])
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-schedule", ScheduleType.UNDECIDED.value)
    assert not _is_shown(app_user, "edit-suggestion")

    set_value(app_user, "edit-schedule", ScheduleType.WEEKLY.value)
    assert _is_shown(app_user, "edit-suggestion")


async def test_switching_items_updates_the_suggestion(app_user: User, app_env: AppEnv) -> None:
    first = make_item("メール確認", ScheduleType.DAILY)
    second = make_item("日報", ScheduleType.DAILY)
    app_env.seed(items=[first, second], records=[_past_record(first, 1, 30)])
    await _open_edit(app_user, "メール確認")
    assert _is_shown(app_user, "edit-suggestion")
    await press(app_user, "Escape")

    click_row(app_user, "日報")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    assert not _is_shown(app_user, "edit-suggestion")  # 前のアイテムの提案が残らない
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/ui/test_estimate_suggestion_ui.py -v`
Expected: FAIL(マーカー`edit-suggestion`が見つからない)。編集フォームを`Escape`で閉じるのは既存の`test/ui/test_divider_ui.py`と同じ

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/ui/edit_dialog.py`のimportを足す。

```python
from todoapp.domain.estimate_suggestion import EstimateSuggestion
```

`todoapp.ui.formatting`のimportに`format_suggestion`・`format_suggestion_tip`を足す。

`__init__`の末尾に足す(`open_for()`でスケジュールを入れたときの`on_value_change`が、提案を設定する前に表示の判定を呼ぶため、先に`None`で用意する)。

```python
        self._suggestion: EstimateSuggestion | None = None
```

`build()`で、本日の見積りの入力欄にマーカーを足し、行の直後(`self._work_balance_label`の前)に提案の行を置く。

```python
            self._today_estimate_row = ui.row().classes("w-full items-center no-wrap gap-2")
            with self._today_estimate_row:
                ui.label("本日の見積り").classes("text-gray-600")
                self._today_estimate_hours_input = (
                    ui.number(label="時間", min=0, step=1).classes("flex-grow").mark("edit-today-hours")
                )
                self._today_estimate_minutes_input = (
                    ui.number(label="分", min=0, max=59, step=1, precision=0)
                    .classes("flex-grow")
                    .mark("edit-today-minutes")
                )
            self._suggestion_row = ui.row().classes("w-full items-center no-wrap gap-2")
            with self._suggestion_row:
                self._suggestion_label = ui.label("").classes("text-sm text-gray-600").mark("edit-suggestion")
                with self._suggestion_label:
                    self._suggestion_tooltip = ui.tooltip("").style("white-space: pre-line")
                ui.button("反映", on_click=self._apply_suggestion).props("flat dense").mark("edit-suggestion-apply")
            self._work_balance_label = ui.label("").classes("text-sm").mark("edit-work-balance")
```

(`self._work_balance_label`に既にマーカーがある場合はそれに合わせ、テストの`edit-work-balance`も揃える。)

`open_for()`で、`self._item_id = item_id`の直後(スケジュールの値を入れる前)に提案を求める。

```python
        self._suggestion = self._service.today_estimate_suggestion(item_id, date.today())
        if self._suggestion is not None:
            self._suggestion_label.set_text(format_suggestion(self._suggestion))
            self._suggestion_tooltip.set_text(format_suggestion_tip(self._suggestion))
```

表示の判定をまとめるメソッドを足し、`_update_divider_visibility()`と`_update_anchor_visibility()`の末尾から呼ぶ。

```python
    def _update_suggestion_visibility(self) -> None:
        """提案は、提案がある・区切りでない・スケジュールが未定でない、のすべてを満たすときだけ出す。"""
        visible = (
            self._suggestion is not None
            and not self._divider_switch.value
            and self._schedule_select.value != ScheduleType.UNDECIDED.value
        )
        self._suggestion_row.set_visibility(visible)

    def _apply_suggestion(self) -> None:
        """推奨値を本日の見積りの時間・分へ入れる(保存はしない。残り時間のラベルは入力欄の変更で再計算される)。"""
        if self._suggestion is None:
            return
        hours, minutes = estimate_to_hours_minutes(self._suggestion.seconds / 3600)
        self._today_estimate_hours_input.value = hours
        self._today_estimate_minutes_input.value = minutes
```

```python
    def _update_divider_visibility(self) -> None:
        divider = bool(self._divider_switch.value)
        self._divider_color_input.set_visibility(divider)
        for element in (self._estimate_row, self._today_estimate_row, self._work_balance_label, self._difficulty_select):
            element.set_visibility(not divider)
        self._update_suggestion_visibility()
```

`_update_anchor_visibility()`は末尾の`self._update_next_dates()`の後に`self._update_suggestion_visibility()`を足す。`build()`の中では`on_value_change`を登録するだけで、表示の判定を呼ぶのは`open_for()`(提案の行を作った後)なので、作る前に呼ばれることはない。

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/ui/test_estimate_suggestion_ui.py -v`
Expected: PASS

- [ ] **Step 5: 全体のテストと型チェック**

Run: `uv run pytest && uv run mypy src test`
Expected: 全てPASS。`反映`・`実績からの推奨`の文言が既存の画面テストの文字検索に当たって失敗したものが無いことを確認する(失敗があれば、そのテストの検索を`marker`に寄せる)

- [ ] **Step 6: ドキュメント**

`CLAUDE.md`の`### 見積り`の節、`本日の見積り`の段落(`- 本日だけの限定見積りを、…`)の直後に追記する。

```markdown
- 編集フォームの`本日の見積り`の下に、そのアイテムの過去の実績からの推奨値を`実績からの推奨 45分(直近5回の中央値)`の形で表示し、`反映`ボタンで`時間`・`分`の欄へ入れられる(保存は`保存`で行う。既に`本日の見積り`が入っていても出す)。実績は同じアイテム(`item_id`)の記録だけで、今日を除き、実績が0秒より大きい日を新しい順に最大5回、日ごとに開始した記録を合計する(`from_interrupt`の記録を含む)。推奨値はその中央値を5分単位に四捨五入(半分は切り上げ・最低5分)し、1回のときは`(前回の実績)`と出す。マウスオーバーで使った日と実績を`12/10(水) 50分`の形で新しい順に列挙する。実績が無い・区切り・`未定`(フォームで切り替えている間も)は出さない。フォームを開いた時点の実績で決め、開いている間は再計算しない。計算は`domain/estimate_suggestion.py`の`suggest_today_estimate()`、実績の集計は`TodoService.daily_actuals_before()`・`today_estimate_suggestion()`、文言は`format_suggestion()`・`format_suggestion_tip()`。保存データは変えない
```

`README.md`の機能一覧の`**時間計測と見積り**`の段落(1行の長い箇条。`grep -n "時間計測と見積り" README.md`)の末尾、`…残り(超過は赤字)を表示する`の後に1文足す(新しい箇条にはしない)。

```markdown
。編集フォームでは、過去の実績(直近5回の中央値)から`本日の見積り`の推奨値を表示し、`反映`で入力できる
```

`docs/development.md`のモジュール構成の`domain/`の並び(`grep -n "work_summary.py\|record_layout.py" docs/development.md`で位置を確認)に1行足す。

```markdown
- `domain/estimate_suggestion.py`: 日ごとの実績から`本日の見積り`の推奨値(直近5回の中央値を5分単位に丸める)を求める純粋関数
```

- [ ] **Step 7: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/ui/edit_dialog.py test/ui/test_estimate_suggestion_ui.py CLAUDE.md README.md docs/development.md
git commit -m "feat: 編集フォームに実績からの本日の見積りの推奨値と反映ボタンを表示する"
```

- [ ] **Step 8: 手動確認(ユーザー)**

ユーザーにアプリで確認してもらう(GUIの確認は手動を優先するルール)。確認点: 過去に実行したアイテムの編集フォームで提案が出る/ツールチップの日付と実績/`反映`で時間・分と残り時間のラベルが変わる/区切り・`未定`の切り替えで隠れて戻る/ライト・ダークの両方で読める。
