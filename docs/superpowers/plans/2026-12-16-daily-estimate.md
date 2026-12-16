# 毎回の見積り(日ごとに戻る見積り) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 繰り返しアイテムに`毎回の見積り`を持たせ、対象日ごとに自動で`本日の見積り`(と`estimate_history`)へ入れる。

**Architecture:** `TodoItem.daily_estimate_hours`を追加し、`TodoService.apply_daily_estimates(today)`(冪等・Undo対象外)が今日の分が未設定の対象アイテムへ書き込む。メインパネルの描画と毎秒の`_tick`から呼ぶ。0で解除した日は`today_estimate_date`を今日のまま残して再適用を防ぐ。スキップで今日の履歴を外し、解除で戻す。

**Tech Stack:** Python 3.13, NiceGUI, pytest(`uv run pytest`)、mypy strict(`uv run mypy src test`)

**Spec:** `docs/superpowers/specs/2026-12-16-daily-estimate-design.md`

## Global Constraints

- 画面の表記は`毎回の見積り`
- `daily_estimate_hours`は0より大きいときだけ保存する。無い・不正な値は0として読む。スキーマの`version`は上げない(3のまま)
- 持てるのは繰り返し(`毎日`・`週次`・`月次`)の通常のアイテムだけ。`当日`・`未定`・区切りは0にする
- `set_item_daily_estimate()`はUndoの対象(`@undoable`)。`apply_daily_estimates()`は付けない
- キー操作は追加しない(ヘルプ・READMEのキー一覧は変えない)
- コミットメッセージは日本語、末尾に`Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
- 各タスクの最後に`uv run pytest -q`と`uv run mypy src test`が通ること

## Review Focus

- 編集フォームで何も触らずに保存しても、今日の分が「0で解除」扱いにならないこと(Task 4のテスト`test_saving_without_touching_today_applies_the_default`)
- 区切りをオンにして保存すると`毎回の見積り`が消え、翌日以降に自動で入らないこと(Task 2の`test_set_item_divider_clears_the_daily_estimate`)
- スキップ中は自動で入らず、解除した後の描画で入ること(Task 3の`test_unskipping_lets_the_daily_estimate_apply`)
- `稼働日だけ表示`の休日には入らないこと(Task 2の`test_apply_skips_non_workday_for_workdays_only`)
- 日付変更より前の操作をUndoして今日の分が消えても、次の`apply_daily_estimates()`で戻ること(Task 2の`test_apply_again_after_undo_restores_today`)

---

### Task 1: モデル(`daily_estimate_hours`・保存・`needs_estimate`)

**Files:**
- Modify: `src/todoapp/domain/models.py`(`TodoItem`・`to_dict`・`from_dict`・`needs_estimate`)
- Test: `test/domain/test_daily_estimate.py`(新規)

**Interfaces:**
- Produces: `TodoItem.daily_estimate_hours: float = 0.0`

- [ ] **Step 1: 失敗するテストを書く**

`test/domain/test_daily_estimate.py`:

```python
"""毎回の見積り(繰り返しアイテムの、対象日ごとに入る本日の見積り)。"""

from __future__ import annotations

from datetime import date

import pytest

from todoapp.domain.models import ScheduleType, TodoItem, needs_estimate

TODAY = date(2026, 8, 30)


def _item(**kwargs: object) -> TodoItem:
    base: dict[str, object] = {"name": "メール確認", "schedule_type": ScheduleType.DAILY, "anchor_date": TODAY}
    base.update(kwargs)
    return TodoItem(**base)  # type: ignore[arg-type]


# --- 保存 ---------------------------------------------------------------------------------


def test_daily_estimate_is_saved_only_when_positive() -> None:
    assert "daily_estimate_hours" not in _item().to_dict()
    assert _item(daily_estimate_hours=0.5).to_dict()["daily_estimate_hours"] == 0.5


def test_daily_estimate_round_trips() -> None:
    assert TodoItem.from_dict(_item(daily_estimate_hours=0.5).to_dict()).daily_estimate_hours == 0.5


@pytest.mark.parametrize("bad", [None, "0.5", True, -1, 0, float("nan"), float("inf")])
def test_missing_or_invalid_daily_estimate_is_read_as_zero(bad: object) -> None:
    data = _item().to_dict()
    if bad is not None:
        data["daily_estimate_hours"] = bad

    assert TodoItem.from_dict(data).daily_estimate_hours == 0.0


# --- 見積りなし -----------------------------------------------------------------------------


def test_item_with_daily_estimate_does_not_need_an_estimate() -> None:
    assert needs_estimate(_item(daily_estimate_hours=0.5), TODAY) is False


def test_cleared_today_with_daily_estimate_still_does_not_need_one() -> None:
    item = _item(daily_estimate_hours=0.5, today_estimate_hours=0.0, today_estimate_date=TODAY)

    assert needs_estimate(item, TODAY) is False
```

- [ ] **Step 2: 失敗を確認**

Run: `uv run pytest test/domain/test_daily_estimate.py -q`
Expected: FAIL(`TodoItem.__init__() got an unexpected keyword argument 'daily_estimate_hours'`)

- [ ] **Step 3: 実装**

`src/todoapp/domain/models.py`の先頭のimportに`import math`を足す(アルファベット順で`import calendar`の後)。

`_parse_interval()`の直後に足す:

```python
def _parse_daily_estimate(value: object) -> float:
    """保存値を毎回の見積り(時間)にする。無い・不正な値(数値以外・0以下・非有限)は0。"""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0:
        return float(value)
    return 0.0
```

`TodoItem`の`today_estimate_date`の行の直後にフィールドを足す:

```python
    daily_estimate_hours: float = 0.0  # 毎回の見積り(繰り返しのみ)。対象日ごとに本日の見積りへ入れる。0より大きいときだけ保存する
```

`to_dict()`の`if self.workdays_only:`の前に:

```python
        if self.daily_estimate_hours > 0:
            data["daily_estimate_hours"] = self.daily_estimate_hours
```

`from_dict()`の`today_estimate_date=...`の行の直後に:

```python
            daily_estimate_hours=_parse_daily_estimate(data.get("daily_estimate_hours")),
```

`needs_estimate()`の条件に、`and today_estimate_seconds(item, today) is None`の直後で足す:

```python
        and item.daily_estimate_hours <= 0
```

docstringも「見積り・本日の見積り・毎回の見積りとも未設定で、…」に直す。

- [ ] **Step 4: 通ることを確認**

Run: `uv run pytest test/domain/test_daily_estimate.py test/domain/test_needs_estimate.py test/domain/test_models.py -q`
Expected: PASS

- [ ] **Step 5: コミット**

```bash
git add src/todoapp/domain/models.py test/domain/test_daily_estimate.py
git commit -m "feat: アイテムに毎回の見積り(daily_estimate_hours)を持たせる

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: サービス(0で解除・設定・区切り・自動で入れる)

**Files:**
- Modify: `src/todoapp/domain/service.py`(`edit_item`の本日の見積りの部分・`set_item_divider`、新規`set_item_daily_estimate`・`apply_daily_estimates`)
- Modify: `test/domain/test_service.py:1098-1106`(0で解除のテストの期待値)
- Modify: `test/domain/test_divider.py:72`(同上)
- Test: `test/domain/test_daily_estimate_service.py`(新規)

**Interfaces:**
- Consumes: `TodoItem.daily_estimate_hours`(Task 1)
- Produces:
  - `TodoService.set_item_daily_estimate(item_id: str, hours: float) -> None`(`@undoable("毎回の見積りの設定")`)
  - `TodoService.apply_daily_estimates(today: date) -> bool`(何か入れたら`True`)

- [ ] **Step 1: 既存テストの期待値を新しい仕様に直す**

`test/domain/test_service.py`の`test_edit_item_with_zero_today_estimate_clears_it`を次に置き換える:

```python
def test_edit_item_with_zero_today_estimate_clears_it_but_keeps_the_day() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=1.0)

    service.edit_item(item.id, today_estimate_hours=0.0)

    assert item.today_estimate_hours == 0.0
    # 0で解除した日も「今日は設定済み」として残し、毎回の見積りが再び入らないようにする
    assert item.today_estimate_date == date(2026, 8, 30)
    assert today_estimate_seconds(item, date(2026, 8, 30)) is None
    assert service.estimate_history == []
```

(`today_estimate_seconds`が未importなら、ファイル先頭の`from todoapp.domain.models import ...`に足す。)

`test/domain/test_divider.py`の`assert item.today_estimate_date is None`(72行目)を次に置き換える:

```python
    assert item.today_estimate_date == date(2026, 8, 30)  # 0で解除した日として残る
```

- [ ] **Step 2: 新しいテストを書く**

`test/domain/test_daily_estimate_service.py`:

```python
"""毎回の見積り(サービス: 設定と、対象日ごとに本日の見積りへ入れる処理)。"""

from __future__ import annotations

from datetime import date, timedelta

from test.domain.test_service import _service
from todoapp.domain.models import DailyEstimate, ScheduleType, today_estimate_seconds

TODAY = date(2026, 8, 30)  # _service()の時計の日(日曜)
H = 3600


def test_apply_sets_today_estimate_and_history() -> None:
    service, repository, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)

    assert service.apply_daily_estimates(TODAY) is True

    assert today_estimate_seconds(item, TODAY) == 30 * 60
    assert service.estimate_history == [DailyEstimate(TODAY, item.id, 30 * 60)]
    assert repository.saved is not None


def test_apply_is_idempotent() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)

    assert service.apply_daily_estimates(TODAY) is False
    assert len(service.estimate_history) == 1


def test_apply_does_not_overwrite_a_value_set_today() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.edit_item(item.id, today_estimate_hours=1.0)

    assert service.apply_daily_estimates(TODAY) is False
    assert today_estimate_seconds(item, TODAY) == H


def test_apply_does_not_refill_a_value_cleared_today() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)
    service.edit_item(item.id, today_estimate_hours=0.0)

    assert service.apply_daily_estimates(TODAY) is False
    assert today_estimate_seconds(item, TODAY) is None
    assert service.estimate_history == []


def test_apply_runs_again_on_the_next_day() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)
    tomorrow = TODAY + timedelta(days=1)

    assert service.apply_daily_estimates(tomorrow) is True
    assert today_estimate_seconds(item, tomorrow) == 30 * 60
    assert [e.day for e in service.estimate_history] == [TODAY, tomorrow]


def test_apply_skips_items_that_are_not_due_today() -> None:
    service, _, _ = _service()
    weekly = service.add_item("週報", ScheduleType.WEEKLY, TODAY - timedelta(days=1))  # 土曜が対象日
    service.set_item_daily_estimate(weekly.id, 1.0)
    ended = service.add_item("終了済み", ScheduleType.DAILY, TODAY - timedelta(days=10))
    service.set_item_daily_estimate(ended.id, 1.0)
    service.set_item_end_date(ended.id, TODAY - timedelta(days=1))

    assert service.apply_daily_estimates(TODAY) is False


def test_apply_skips_non_workday_for_workdays_only() -> None:
    service, _, _ = _service()
    item = service.add_item("朝会", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.25)
    service.set_item_workdays_only(item.id, True)

    assert service.apply_daily_estimates(TODAY) is False  # TODAYは日曜
    monday = TODAY + timedelta(days=1)
    assert service.apply_daily_estimates(monday) is True


def test_apply_skips_done_and_skipped_items() -> None:
    service, _, _ = _service()
    done = service.add_item("済み", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(done.id, 1.0)
    service.set_done([done.id], True, TODAY)
    skipped = service.add_item("飛ばす", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(skipped.id, 1.0)
    service.set_skipped([skipped.id], True, TODAY)

    assert service.apply_daily_estimates(TODAY) is False


def test_apply_is_not_undoable() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)

    assert service.undo() == "毎回の見積りの設定"  # 自動の適用は履歴に積まない


def test_apply_again_after_undo_restores_today() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.edit_item(item.id, name="メール確認(朝)")  # 適用より前の操作
    service.apply_daily_estimates(TODAY)

    service.undo()  # 名前の変更を取り消すと、その時点のitemsに戻り今日の分も消える
    restored = service.items[0]
    assert today_estimate_seconds(restored, TODAY) is None

    assert service.apply_daily_estimates(TODAY) is True
    assert today_estimate_seconds(service.items[0], TODAY) == 30 * 60


def test_set_daily_estimate_is_undoable_and_only_for_repeating() -> None:
    service, _, _ = _service()
    daily = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    one_time = service.add_item("資料作成", ScheduleType.ONE_TIME, TODAY)

    service.set_item_daily_estimate(daily.id, 0.5)
    service.set_item_daily_estimate(one_time.id, 0.5)

    assert daily.daily_estimate_hours == 0.5
    assert one_time.daily_estimate_hours == 0.0
    service.undo()
    assert service.items[0].daily_estimate_hours == 0.0


def test_set_daily_estimate_is_zero_for_dividers() -> None:
    service, _, _ = _service()
    item = service.add_item("昼食", ScheduleType.DAILY, TODAY)
    service.set_item_divider(item.id, "#ffe082")

    service.set_item_daily_estimate(item.id, 1.0)

    assert item.daily_estimate_hours == 0.0


def test_set_item_divider_clears_the_daily_estimate() -> None:
    service, _, _ = _service()
    item = service.add_item("昼食", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 1.0)

    service.set_item_divider(item.id, "#ffe082")

    assert item.daily_estimate_hours == 0.0
    assert service.apply_daily_estimates(TODAY + timedelta(days=1)) is False


def test_clearing_the_daily_estimate_keeps_todays_value() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)

    service.set_item_daily_estimate(item.id, 0.0)

    assert today_estimate_seconds(item, TODAY) == 30 * 60
```

- [ ] **Step 3: 失敗を確認**

Run: `uv run pytest test/domain/test_daily_estimate_service.py test/domain/test_service.py test/domain/test_divider.py -q`
Expected: FAIL(`set_item_daily_estimate`が無い、`today_estimate_date`が`None`)

- [ ] **Step 4: 実装**

`edit_item()`の本日の見積りの部分を次に置き換える:

```python
        if today_estimate_hours is not None:
            # 限定見積りは設定した日だけ有効。0で解除した日も、その日は「設定済み」として日付を残す
            # (毎回の見積りが、解除した日に再び入らないようにするため)
            item.today_estimate_hours = today_estimate_hours
            today = self._clock().date()
            item.today_estimate_date = today
            self._record_daily_estimate(item_id, today, round(today_estimate_hours * 3600))
```

`set_item_divider()`の`if color is not None:`の中、`item.difficulty = None`の次に足す:

```python
            item.daily_estimate_hours = 0.0
```

docstringの「区切りは見積り・難易度を持たないため」を「区切りは見積り・毎回の見積り・難易度を持たないため」に直す。

`set_item_workdays_only()`の直後に足す:

```python
    @undoable("毎回の見積りの設定")
    def set_item_daily_estimate(self, item_id: str, hours: float) -> None:
        """毎回の見積り(時間)を設定する。繰り返しの通常のアイテムだけが持ち、それ以外は0にする。

        0にしても、既に入った今日の本日の見積りは変えない。
        """
        item = self._find_item(item_id)
        allowed = item.schedule_type in REPEATING_SCHEDULES and not is_divider(item)
        item.daily_estimate_hours = max(hours, 0.0) if allowed else 0.0
        self._save()

    def apply_daily_estimates(self, today: date) -> bool:
        """毎回の見積りを、今日の分が一度も設定されていない対象アイテムの本日の見積りへ入れる。

        自動の処理のためUndoの履歴には積まない。同じ日に何度呼んでも結果は変わらない。何か入れたら`True`。
        """
        workday = self.is_workday(today)
        changed = False
        for item in self._data.items:
            if (
                item.daily_estimate_hours <= 0
                or item.today_estimate_date == today
                or not is_due_today(item, today, workday)
                or is_done(item, today)
                or is_skipped(item, today)
            ):
                continue
            item.today_estimate_hours = item.daily_estimate_hours
            item.today_estimate_date = today
            self._record_daily_estimate(item.id, today, round(item.daily_estimate_hours * 3600))
            changed = True
        if changed:
            self._save()
        return changed
```

`is_divider`が`service.py`のimportに無ければ、`from todoapp.domain.models import (...)`へ足す(`is_done`・`is_skipped`・`is_due_today`・`REPEATING_SCHEDULES`は既にある)。

- [ ] **Step 5: 通ることを確認**

Run: `uv run pytest -q && uv run mypy src test`
Expected: PASS(他に`today_estimate_date is None`を前提にしたテストが落ちたら、Step 1と同じく「0で解除した日として残る」期待値へ直す)

- [ ] **Step 6: コミット**

```bash
git add src/todoapp/domain/service.py test/domain/test_daily_estimate_service.py test/domain/test_service.py test/domain/test_divider.py
git commit -m "feat: 毎回の見積りを対象日ごとに本日の見積りへ入れる処理を追加する

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: スキップで今日の見積り履歴を外す・戻す

**Files:**
- Modify: `src/todoapp/domain/service.py`(`set_skipped`)
- Test: `test/domain/test_daily_estimate_service.py`(追記)

**Interfaces:**
- Consumes: `apply_daily_estimates()`・`set_item_daily_estimate()`(Task 2)

- [ ] **Step 1: 失敗するテストを追記**

```python
def test_skipping_removes_today_from_history_and_unskipping_restores_it() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.edit_item(item.id, today_estimate_hours=1.0)  # 手で入れた値も同じ扱い

    service.set_skipped([item.id], True, TODAY)
    assert service.estimate_history == []

    service.set_skipped([item.id], False, TODAY)
    assert service.estimate_history == [DailyEstimate(TODAY, item.id, H)]


def test_skipping_is_undone_with_the_history() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.edit_item(item.id, today_estimate_hours=1.0)
    service.set_skipped([item.id], True, TODAY)

    service.undo()

    assert service.estimate_history == [DailyEstimate(TODAY, item.id, H)]


def test_unskipping_lets_the_daily_estimate_apply() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.set_skipped([item.id], True, TODAY)
    assert service.apply_daily_estimates(TODAY) is False

    service.set_skipped([item.id], False, TODAY)

    assert service.apply_daily_estimates(TODAY) is True
    assert service.estimate_history == [DailyEstimate(TODAY, item.id, 30 * 60)]


def test_unskipping_without_a_today_estimate_records_nothing() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_skipped([item.id], True, TODAY)

    service.set_skipped([item.id], False, TODAY)

    assert service.estimate_history == []
```

- [ ] **Step 2: 失敗を確認**

Run: `uv run pytest test/domain/test_daily_estimate_service.py -q`
Expected: FAIL(スキップしても履歴が残る)

- [ ] **Step 3: 実装**

`set_skipped()`のループを次に置き換える:

```python
        for item in self._data.items:
            if item.id in ids and item.schedule_type in REPEATING_SCHEDULES:
                item.skip_date = today if skipped else None
                if skipped:
                    item.done_date = None  # 完了とスキップは両立しない
                # 作業しない日の見積りを稼働集計に残さないよう、スキップ中は今日の履歴から外す(解除で戻す)
                seconds = None if skipped else today_estimate_seconds(item, today)
                self._record_daily_estimate(item.id, today, seconds or 0)
```

docstringに「今日の見積り履歴はスキップで外し、解除で戻す。」を足す。

- [ ] **Step 4: 通ることを確認**

Run: `uv run pytest -q && uv run mypy src test`
Expected: PASS

- [ ] **Step 5: コミット**

```bash
git add src/todoapp/domain/service.py test/domain/test_daily_estimate_service.py
git commit -m "feat: スキップした日の本日の見積りを稼働集計の履歴から外す

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: 編集フォームの`毎回の見積り`と保存の順序

**Files:**
- Modify: `src/todoapp/ui/edit_dialog.py`(行の追加・`open_for`・表示切り替え・`_save`)
- Test: `test/ui/test_daily_estimate_ui.py`(新規)

**Interfaces:**
- Consumes: `set_item_daily_estimate()`・`apply_daily_estimates()`(Task 2)
- Produces: マーカー`edit-daily-row`・`edit-daily-hours`・`edit-daily-minutes`

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_daily_estimate_ui.py`:

```python
"""毎回の見積り(編集フォーム)。"""

from datetime import date

from nicegui.testing import User

from test.ui.harness import AppEnv, click_displayed, click_row, make_item, press, select_toggle, set_value, shows
from todoapp.domain.models import ScheduleType, today_estimate_seconds


def _is_shown(user: User, marker: str) -> bool:
    try:
        return len(user.find(marker=marker).elements) == 1
    except AssertionError:
        return False


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


async def test_row_is_shown_only_for_repeating_non_divider(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)])
    await _open_edit(app_user, "メール確認")
    assert _is_shown(app_user, "edit-daily-row")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    assert not _is_shown(app_user, "edit-daily-row")

    set_value(app_user, "edit-schedule", ScheduleType.DAILY.value)
    set_value(app_user, "edit-divider", True)
    assert not _is_shown(app_user, "edit-daily-row")


async def test_saving_without_touching_today_applies_the_default(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)])
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-daily-minutes", 30)
    click_displayed(app_user, "保存")

    [item] = app_env.todos().items
    assert item.daily_estimate_hours == 0.5
    assert today_estimate_seconds(item, date.today()) == 30 * 60


async def test_existing_today_value_is_kept_when_the_default_changes(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY, today_estimate_hours=1.0, today_estimate_date=date.today())
    app_env.seed(items=[item])
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-daily-minutes", 30)
    click_displayed(app_user, "保存")

    [saved] = app_env.todos().items
    assert saved.daily_estimate_hours == 0.5
    assert today_estimate_seconds(saved, date.today()) == 3600


async def test_switching_to_one_time_clears_the_default(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY, daily_estimate_hours=0.5)])
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    click_displayed(app_user, "保存")

    assert app_env.todos().items[0].daily_estimate_hours == 0.0


async def test_save_is_one_undo(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)])
    await _open_edit(app_user, "メール確認")
    set_value(app_user, "edit-daily-minutes", 30)
    click_displayed(app_user, "保存")

    await press(app_user, "z", ctrl=True)

    [item] = app_env.todos().items
    assert item.daily_estimate_hours == 0.0
    assert today_estimate_seconds(item, date.today()) is None
```

注意: マーカー`edit-schedule`・`edit-divider`は既存。`press`は`shift`・`ctrl`・`meta`のキーワード引数(Undoは既存テストと同じ`ctrl=True`)。

- [ ] **Step 2: 失敗を確認**

Run: `uv run pytest test/ui/test_daily_estimate_ui.py -q`
Expected: FAIL(マーカー`edit-daily-row`が無い)

- [ ] **Step 3: 実装**

`edit_dialog.py`の`self._estimate_row`のブロックの直後(`self._today_estimate_row`の前)に足す:

```python
            self._daily_estimate_row = ui.row().classes("w-full items-center no-wrap gap-2").mark("edit-daily-row")
            with self._daily_estimate_row:
                ui.label("毎回の見積り").classes("text-gray-600").tooltip("対象日ごとに、本日の見積りへ自動で入れる")
                self._daily_estimate_hours_input = (
                    ui.number(label="時間", min=0, step=1).classes("flex-grow").mark("edit-daily-hours")
                )
                self._daily_estimate_minutes_input = (
                    ui.number(label="分", min=0, max=59, step=1, precision=0)
                    .classes("flex-grow")
                    .mark("edit-daily-minutes")
                )
```

`__init__`の属性の初期化(`self._item_id = None`などの近く)に`self._opened_today_estimate = 0.0`を足す。

`open_for()`の本日の見積りの読み込みの直後に足す:

```python
        # 本日の見積りは、開いた時点の値から変えたときだけ保存する(触らずに保存して「0で解除」扱いにしないため)
        self._opened_today_estimate = hours_minutes_to_estimate(today_hours, today_minutes)
        daily_hours, daily_minutes = estimate_to_hours_minutes(item.daily_estimate_hours)
        self._daily_estimate_hours_input.value = daily_hours
        self._daily_estimate_minutes_input.value = daily_minutes
```

表示切り替えのメソッドを足す:

```python
    def _update_daily_estimate_visibility(self) -> None:
        """毎回の見積りは、繰り返しで区切りでないときだけ出す。"""
        repeating = ScheduleType(self._schedule_select.value) in REPEATING_SCHEDULES
        self._daily_estimate_row.set_visibility(repeating and not self._divider_switch.value)
```

`_update_anchor_visibility()`の末尾と`_update_divider_visibility()`の末尾で`self._update_daily_estimate_visibility()`を呼ぶ。

`_save()`の`undo_group`の中を次のように変える(`edit_item`の`today_estimate_hours`と、末尾の2行):

```python
        today_estimate = hours_minutes_to_estimate(
            float(self._today_estimate_hours_input.value or 0),
            float(self._today_estimate_minutes_input.value or 0),
        )
        daily_estimate = (
            hours_minutes_to_estimate(
                float(self._daily_estimate_hours_input.value or 0),
                float(self._daily_estimate_minutes_input.value or 0),
            )
            if schedule_type in REPEATING_SCHEDULES and not divider
            else 0.0
        )
        # 1回の保存は、Undoでも1件として戻せるようにまとめる
        with self._service.undo_group("アイテムを編集"):
            self._service.edit_item(
                self._item_id,
                name=name,
                schedule_type=schedule_type,
                anchor_date=anchor_date,
                estimate_hours=hours_minutes_to_estimate(
                    float(self._estimate_hours_input.value or 0), float(self._estimate_minutes_input.value or 0)
                ),
                # 開いた時点から変えたときだけ反映する
                today_estimate_hours=today_estimate if today_estimate != self._opened_today_estimate else None,
            )
            ...(既存のset_item_recurrence〜set_item_linksはそのまま)...
            self._service.set_item_daily_estimate(self._item_id, daily_estimate)
            # 今日の分が未設定なら、今日にも入れる
            self._service.apply_daily_estimates(date.today())
```

- [ ] **Step 4: 通ることを確認**

Run: `uv run pytest -q && uv run mypy src test`
Expected: PASS(既存の編集フォームのテストで、本日の見積りを触らずに保存して`today_estimate_date is None`を見ているものがあれば、新しい仕様に合わせて直す)

- [ ] **Step 5: コミット**

```bash
git add src/todoapp/ui/edit_dialog.py test/ui/test_daily_estimate_ui.py
git commit -m "feat: 編集フォームで毎回の見積りを設定できるようにする

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: メインパネルから自動で入れる(描画・毎秒)

**Files:**
- Modify: `src/todoapp/ui/main_view.py`(`render`・`_tick`)
- Test: `test/ui/test_daily_estimate_ui.py`(追記)

**Interfaces:**
- Consumes: `apply_daily_estimates(today: date) -> bool`(Task 2)

- [ ] **Step 1: 失敗するテストを追記**

```python
from datetime import timedelta

from todoapp.domain.models import DailyEstimate


async def test_opening_the_main_panel_applies_the_default(app_user: User, app_env: AppEnv) -> None:
    yesterday = date.today() - timedelta(days=1)
    item = make_item(
        "メール確認",
        ScheduleType.DAILY,
        anchor_date=yesterday,
        daily_estimate_hours=0.5,
        today_estimate_hours=0.5,
        today_estimate_date=yesterday,
    )
    app_env.seed(items=[item], estimate_history=[DailyEstimate(yesterday, item.id, 30 * 60)])

    await app_user.open("/")

    await shows(app_user, "本日の見積り 30分")
    [saved] = app_env.todos().items
    assert today_estimate_seconds(saved, date.today()) == 30 * 60
    assert [e.day for e in app_env.todos().estimate_history] == [yesterday, date.today()]


async def test_unskipping_on_the_main_panel_applies_the_default(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY, daily_estimate_hours=0.5, skip_date=date.today())
    app_env.seed(items=[item])
    await app_user.open("/")
    select_toggle(app_user, "スキップのみ")
    click_row(app_user, "メール確認")

    await press(app_user, "S", shift=True)

    [saved] = app_env.todos().items
    assert today_estimate_seconds(saved, date.today()) == 30 * 60
```

注意: メインパネルの行は`本日の見積り {format_estimate(...)}`(`main_view.py:568`)。絞り込みは`select_toggle(app_user, "スキップのみ")`(`test_app_flows.py:144`と同じ)。

- [ ] **Step 2: 失敗を確認**

Run: `uv run pytest test/ui/test_daily_estimate_ui.py -q`
Expected: FAIL(今日の分が入らない)

- [ ] **Step 3: 実装**

`render()`の先頭(`self._elapsed_label = None`の前)に足す:

```python
        # 毎回の見積りを、今日の分が未設定の対象アイテムへ入れる(冪等。描画のたびに呼んでよい)
        self._service.apply_daily_estimates(date.today())
```

`_tick()`の`self._watch_running()`の直後に足す(0:00の日付変更・別の画面からの変更・Undoで消えた分を拾う):

```python
        if self._service.apply_daily_estimates(date.today()):
            self._refresh_all()
```

- [ ] **Step 4: 通ることを確認**

Run: `uv run pytest -q && uv run mypy src test`
Expected: PASS

- [ ] **Step 5: コミット**

```bash
git add src/todoapp/ui/main_view.py test/ui/test_daily_estimate_ui.py
git commit -m "feat: メインパネルの描画と毎秒の処理で毎回の見積りを入れる

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: 仕様書・README

**Files:**
- Modify: `CLAUDE.md`(`### 見積り`・`### スキップ`・`## データの保存先`)
- Modify: `README.md:28`

- [ ] **Step 1: `CLAUDE.md`の`### 見積り`に、`本日だけの限定見積り…`の項目の直後へ足す**

```markdown
- 繰り返し(`毎日`・`週次`・`月次`)のアイテムには、編集フォームの`毎回の見積り`(`時間`・`分`。見積りと同じ入力。`TodoItem.daily_estimate_hours`)を設定でき、対象日ごとに自動で`本日の見積り`(と`estimate_history`)へ入る。入れるのは、今日が実行対象(`is_due_today()`。間隔・終了日・`稼働日だけ表示`を含む)で、完了・スキップでなく、今日の分が一度も設定されていない(`today_estimate_date`が今日でない)アイテムだけ。手で入れた値・0で解除した日は上書きしない。処理は`TodoService.apply_daily_estimates()`(冪等・Undoの対象外)で、メインパネルの描画と毎秒の`_tick`から呼ぶ(起動・0:00の日付変更・Undoで消えた分・スキップの解除を拾う)。アプリを起動しなかった日は記録されない。編集フォームの行は繰り返しで区切りでないときだけ出し、`当日`・`未定`・区切りで保存すると0になる。保存すると、今日の分が未設定なら今日にも入る(既に設定済みなら翌日から)。`本日の見積り`の欄は、開いた時点から変えたときだけ保存する。設定は`TodoService.set_item_daily_estimate()`(Undoの対象。保存は名前などの変更と1件のUndoにまとめる)。0にしても今日の値は残る。`毎回の見積り`があるアイテムは`見積りなし`のバッジを出さない。0より大きいときだけ保存する任意項目のため、スキーマの`version`は上げない
```

同じ節の`本日の見積り`の項目の「(0で解除)」を「(0で解除。解除した日も`today_estimate_date`は残し、`毎回の見積り`が再び入らないようにする)」に直す。

- [ ] **Step 2: `### スキップ`の最後の項目の直後へ足す**

```markdown
- スキップすると、その日の`本日の見積り`を`estimate_history`から外し(稼働集計の`見積り`に作業しない日の分を残さないため)、解除すると、有効な`本日の見積り`があれば記録し直す
```

- [ ] **Step 3: `## データの保存先`の1行目の括弧内に`毎回の見積り`を足す**

`アイテム(完了日・リンク・所属グループ・難易度を含む)` → `アイテム(完了日・リンク・所属グループ・難易度・毎回の見積りを含む)`

- [ ] **Step 4: `README.md`28行目の`その日だけの\`本日の見積り\`も設定でき、`の直後に足す**

```markdown
繰り返しアイテムは`毎回の見積り`で対象日ごとに自動で入れられ、
```

- [ ] **Step 5: 確認してコミット**

Run: `uv run pytest -q && uv run mypy src test`
Expected: PASS

```bash
git add CLAUDE.md README.md
git commit -m "docs: 毎回の見積りを仕様書とREADMEに反映する

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
