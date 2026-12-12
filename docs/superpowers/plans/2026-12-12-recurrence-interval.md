# 繰り返しの間隔 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 繰り返し(`毎日`・`週次`・`月次`)のアイテムに、N日/N週/Nか月おきの間隔と、`月次`の第N曜日指定を持たせる。

**Architecture:** `TodoItem`に任意項目`interval`・`nth_weekday`を足し、判定は`domain/models.py`の`is_due_today()`(と補助関数)に集約する。設定は`TodoService.set_item_recurrence()`(Undo対象)で行い、編集フォームに入力欄を足す。バッジの表記は`ui/formatting.py`の`schedule_label()`に集約する。

**Tech Stack:** Python 3.13、NiceGUI、pytest、mypy strict

**Spec:** `docs/superpowers/specs/2026-12-12-recurrence-interval-design.md`

## Global Constraints

- スキーマ`version`は3のまま(任意項目。無い・不正な値は間隔1・日付指定として読む)
- `interval`は1〜99の整数。1のときは保存しない。`nth_weekday`は`月次`だけ。`nth`は`1`〜`4`か`-1`(最終)、`weekday`は`0`(月)〜`6`(日)
- 間隔1・日付指定の判定結果は、従来と完全に同じにする(`test/domain/test_models.py`・`test_models_equivalence.py`が無修正で通ること)
- 基準日より前の日は常に対象外。`毎日`で間隔1は基準日を使わない
- キー操作は追加しない(`SHORTCUT_KEYS`・ヘルプは変更なし)
- 文言は日本語。`uv run pytest -q -n 4`・`uv run mypy src test`を通す
- コミットは、ユーザーの確認後に行う(各タスクの「Commit」はユーザー確認が取れてから)

## Review Focus

- 月末調整(31日基準の`月次`がうるう年2月・30日の月で月末になる)と、`月次`の間隔2以上での月またぎ・年またぎ
- 基準日の月で、第N曜日が基準日より前になる場合は、その月は対象外(翌々月以降から)
- 5回ある曜日の月の`最終`と`第4`が別の日になること
- 保存済みの不正な`interval`(0・100・文字列)・`nth_weekday`(範囲外)は、間隔1・未設定として読み、落ちない
- スケジュールを`当日`・`未定`・`週次`へ変えたとき、間隔・第N曜日が残らない

---

### Task 1: ドメインの判定とデータ

**Files:**
- Modify: `src/todoapp/domain/models.py`(`TodoItem`・`is_due_today`付近)
- Test: `test/domain/test_recurrence.py`(新規)

**Interfaces:**
- Produces:
  - `NthWeekday(nth: int, weekday: int)`(`@dataclass(frozen=True)`、`to_dict()`・`from_dict(data: object) -> NthWeekday | None`)
  - `TodoItem.interval: int = 1`、`TodoItem.nth_weekday: NthWeekday | None = None`
  - `nth_weekday_of_month(year: int, month: int, nth: int, weekday: int) -> date`
  - `validate_schedule_interval(schedule_type: ScheduleType, interval: int, nth_weekday: NthWeekday | None) -> str | None`
  - `is_due_today(item, today)`が間隔・第N曜日に対応

- [ ] **Step 1: Write the failing tests**

`test/domain/test_recurrence.py`:

```python
from __future__ import annotations

from datetime import date

import pytest

from todoapp.domain.models import (
    NthWeekday,
    ScheduleType,
    TodoItem,
    is_due_today,
    nth_weekday_of_month,
    validate_schedule_interval,
)

MON, WED, FRI = 0, 2, 4


def _item(
    schedule_type: ScheduleType,
    anchor: date,
    interval: int = 1,
    nth_weekday: NthWeekday | None = None,
) -> TodoItem:
    return TodoItem(
        name="x", schedule_type=schedule_type, anchor_date=anchor, interval=interval, nth_weekday=nth_weekday
    )


# --- データ ---------------------------------------------------------------------------


def test_defaults_are_not_saved() -> None:
    data = _item(ScheduleType.WEEKLY, date(2026, 12, 7)).to_dict()

    assert "interval" not in data
    assert "nth_weekday" not in data


def test_interval_and_nth_weekday_round_trip() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 1), 2, NthWeekday(2, WED))

    restored = TodoItem.from_dict(item.to_dict())

    assert restored.interval == 2
    assert restored.nth_weekday == NthWeekday(2, WED)


@pytest.mark.parametrize("bad", [0, 100, -1, "2", 2.5, True, None])
def test_invalid_saved_interval_is_read_as_one(bad: object) -> None:
    data = _item(ScheduleType.WEEKLY, date(2026, 12, 7)).to_dict()
    data["interval"] = bad

    assert TodoItem.from_dict(data).interval == 1


@pytest.mark.parametrize(
    "bad",
    [{"nth": 0, "weekday": 1}, {"nth": 5, "weekday": 1}, {"nth": 2, "weekday": 7}, {"nth": "2", "weekday": 1}, "x", {}],
)
def test_invalid_saved_nth_weekday_is_read_as_unset(bad: object) -> None:
    data = _item(ScheduleType.MONTHLY, date(2026, 12, 1)).to_dict()
    data["nth_weekday"] = bad

    assert TodoItem.from_dict(data).nth_weekday is None


# --- nth_weekday_of_month ---------------------------------------------------------------


def test_nth_weekday_of_month() -> None:
    assert nth_weekday_of_month(2026, 12, 2, WED) == date(2026, 12, 9)
    assert nth_weekday_of_month(2026, 12, 1, MON) == date(2026, 12, 7)
    assert nth_weekday_of_month(2026, 12, 4, WED) == date(2026, 12, 23)


def test_last_weekday_differs_from_fourth_when_the_month_has_five() -> None:
    # 2026年12月は水曜が2・9・16・23・30日の5回
    assert nth_weekday_of_month(2026, 12, 4, WED) == date(2026, 12, 23)
    assert nth_weekday_of_month(2026, 12, -1, WED) == date(2026, 12, 30)
    # 2026年2月は金曜が6・13・20・27日の4回
    assert nth_weekday_of_month(2026, 2, -1, FRI) == date(2026, 2, 27)


# --- 毎日 ---------------------------------------------------------------------------------


def test_daily_interval_one_ignores_the_anchor() -> None:
    item = _item(ScheduleType.DAILY, date(2026, 12, 20))

    assert is_due_today(item, date(2026, 12, 1))


def test_every_other_day_counts_from_the_anchor() -> None:
    item = _item(ScheduleType.DAILY, date(2026, 12, 10), 2)

    assert is_due_today(item, date(2026, 12, 10))
    assert not is_due_today(item, date(2026, 12, 11))
    assert is_due_today(item, date(2026, 12, 12))
    assert is_due_today(item, date(2027, 1, 1))  # 年をまたいでも数える(22日後)
    assert not is_due_today(item, date(2026, 12, 8))  # 基準日より前


# --- 週次 ---------------------------------------------------------------------------------


def test_every_other_week_is_due_on_the_anchor_weekday_every_second_week() -> None:
    item = _item(ScheduleType.WEEKLY, date(2026, 12, 7), 2)  # 月曜

    assert is_due_today(item, date(2026, 12, 7))
    assert not is_due_today(item, date(2026, 12, 14))
    assert is_due_today(item, date(2026, 12, 21))
    assert not is_due_today(item, date(2026, 12, 22))  # 曜日が違う
    assert not is_due_today(item, date(2026, 11, 23))  # 基準日より前


def test_every_third_week() -> None:
    item = _item(ScheduleType.WEEKLY, date(2026, 12, 7), 3)

    assert is_due_today(item, date(2026, 12, 28))
    assert not is_due_today(item, date(2026, 12, 21))


# --- 月次(日付指定) ---------------------------------------------------------------------


def test_every_other_month_skips_the_months_between() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 10, 15), 2)

    assert is_due_today(item, date(2026, 10, 15))
    assert not is_due_today(item, date(2026, 11, 15))
    assert is_due_today(item, date(2026, 12, 15))
    assert is_due_today(item, date(2027, 2, 15))  # 年をまたぐ


def test_monthly_interval_clamps_to_the_end_of_short_months() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 31), 2)

    assert is_due_today(item, date(2027, 2, 28))
    assert not is_due_today(item, date(2027, 2, 27))
    leap = _item(ScheduleType.MONTHLY, date(2027, 12, 31), 2)
    assert is_due_today(leap, date(2028, 2, 29))  # うるう年


# --- 月次(第N曜日) -----------------------------------------------------------------------


def test_second_wednesday_every_month() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 1), 1, NthWeekday(2, WED))

    assert is_due_today(item, date(2026, 12, 9))
    assert not is_due_today(item, date(2026, 12, 16))
    assert is_due_today(item, date(2027, 1, 13))


def test_nth_weekday_in_the_anchor_month_before_the_anchor_is_skipped() -> None:
    # 基準日が12/10なので、その月の第2水曜(12/9)は対象外。翌月から数える
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 10), 1, NthWeekday(2, WED))

    assert not is_due_today(item, date(2026, 12, 9))
    assert is_due_today(item, date(2027, 1, 13))


def test_last_friday_with_a_two_month_interval() -> None:
    item = _item(ScheduleType.MONTHLY, date(2026, 12, 1), 2, NthWeekday(-1, FRI))

    assert is_due_today(item, date(2026, 12, 25))
    assert not is_due_today(item, date(2027, 1, 29))
    assert is_due_today(item, date(2027, 2, 26))


def test_end_date_and_undecided_still_apply() -> None:
    item = _item(ScheduleType.WEEKLY, date(2026, 12, 7), 2)
    item.end_date = date(2026, 12, 20)

    assert is_due_today(item, date(2026, 12, 7))
    assert not is_due_today(item, date(2027, 1, 4))
    undecided = _item(ScheduleType.UNDECIDED, date(2026, 12, 7))
    assert not is_due_today(undecided, date(2026, 12, 7))


# --- 検証 ---------------------------------------------------------------------------------


def test_validate_schedule_interval() -> None:
    weekly = ScheduleType.WEEKLY
    assert validate_schedule_interval(weekly, 2, None) is None
    assert validate_schedule_interval(weekly, 0, None) is not None
    assert validate_schedule_interval(weekly, 100, None) is not None
    assert validate_schedule_interval(ScheduleType.ONE_TIME, 2, None) is not None
    assert validate_schedule_interval(ScheduleType.UNDECIDED, 2, None) is not None
    assert validate_schedule_interval(ScheduleType.ONE_TIME, 1, None) is None


def test_validate_nth_weekday_only_for_monthly() -> None:
    nth = NthWeekday(2, WED)
    assert validate_schedule_interval(ScheduleType.MONTHLY, 1, nth) is None
    assert validate_schedule_interval(ScheduleType.WEEKLY, 1, nth) is not None
    assert validate_schedule_interval(ScheduleType.MONTHLY, 1, NthWeekday(5, WED)) is not None
    assert validate_schedule_interval(ScheduleType.MONTHLY, 1, NthWeekday(2, 7)) is not None
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest -q test/domain/test_recurrence.py`
Expected: collection ERROR(`NthWeekday`等がimportできない)

- [ ] **Step 3: Implement**

`domain/models.py`に追加・変更する。

```python
MAX_SCHEDULE_INTERVAL = 99


@dataclass(frozen=True)
class NthWeekday:
    """`月次`の「第N曜日」指定。`nth`は1〜4か-1(最終)、`weekday`は0(月)〜6(日)。"""

    nth: int
    weekday: int

    def to_dict(self) -> dict[str, int]:
        return {"nth": self.nth, "weekday": self.weekday}

    @staticmethod
    def from_dict(data: object) -> NthWeekday | None:
        """保存値を読む。不正な値は未設定(`None`)。"""
        if not isinstance(data, dict):
            return None
        nth, weekday = data.get("nth"), data.get("weekday")
        if not _is_int(nth) or not _is_int(weekday):
            return None
        candidate = NthWeekday(nth, weekday)
        return candidate if _nth_weekday_is_valid(candidate) else None


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _nth_weekday_is_valid(value: NthWeekday) -> bool:
    return (value.nth in (1, 2, 3, 4, -1)) and 0 <= value.weekday <= 6


def _parse_interval(value: object) -> int:
    """保存値を間隔にする。無い・不正な値(範囲外・整数以外)は1。"""
    if _is_int(value) and 1 <= int(value) <= MAX_SCHEDULE_INTERVAL:  # type: ignore[call-overload]
        return int(value)  # type: ignore[call-overload]
    return 1


def nth_weekday_of_month(year: int, month: int, nth: int, weekday: int) -> date:
    """その月の第`nth`(`-1`は最終)の`weekday`の日付。"""
    if nth == -1:
        last_day = calendar.monthrange(year, month)[1]
        last = date(year, month, last_day)
        return last - timedelta(days=(last.weekday() - weekday) % 7)
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (nth - 1))


def _month_diff(anchor: date, today: date) -> int:
    return (today.year - anchor.year) * 12 + today.month - anchor.month
```

`TodoItem`に項目を足す(`divider_color`の後)。

```python
    interval: int = 1  # 繰り返しの間隔(毎日=N日おき・週次=N週おき・月次=Nか月おき)。1のときは保存しない
    nth_weekday: NthWeekday | None = None  # 月次の「第N曜日」指定。未設定は基準日と同じ日付
```

`to_dict`(`divider_color`の後):

```python
        if self.interval != 1:
            data["interval"] = self.interval
        if self.nth_weekday is not None:
            data["nth_weekday"] = self.nth_weekday.to_dict()
```

`from_dict`の`TodoItem(...)`:

```python
            interval=_parse_interval(data.get("interval")),
            nth_weekday=NthWeekday.from_dict(data.get("nth_weekday")),
```

`is_due_today`を置き換える:

```python
def is_due_today(item: TodoItem, today: date) -> bool:
    if item.schedule_type is ScheduleType.UNDECIDED or has_ended(item, today):
        return False
    if item.schedule_type is ScheduleType.ONE_TIME:
        return today == item.anchor_date
    if item.schedule_type is ScheduleType.DAILY and item.interval == 1:
        return True  # 間隔1の毎日は基準日を使わない
    # それ以外は基準日から数える。基準日より前の日は対象外とする
    if today < item.anchor_date:
        return False
    days = (today - item.anchor_date).days
    if item.schedule_type is ScheduleType.DAILY:
        return days % item.interval == 0
    if item.schedule_type is ScheduleType.WEEKLY:
        return days % (7 * item.interval) == 0
    if _month_diff(item.anchor_date, today) % item.interval != 0:
        return False
    if item.nth_weekday is not None:
        return today == nth_weekday_of_month(today.year, today.month, item.nth_weekday.nth, item.nth_weekday.weekday)
    return today.day == _clamped_day(item.anchor_date.day, today)


def validate_schedule_interval(
    schedule_type: ScheduleType, interval: int, nth_weekday: NthWeekday | None
) -> str | None:
    """繰り返しの間隔・第N曜日を検証する。問題があれば警告文、無ければ`None`。"""
    if not 1 <= interval <= MAX_SCHEDULE_INTERVAL:
        return f"間隔は1〜{MAX_SCHEDULE_INTERVAL}の整数にしてください"
    if interval != 1 and schedule_type not in REPEATING_SCHEDULES:
        return "間隔は繰り返し(毎日・週次・月次)のアイテムだけに設定できます"
    if nth_weekday is not None:
        if schedule_type is not ScheduleType.MONTHLY:
            return "第N曜日は月次のアイテムだけに設定できます"
        if not _nth_weekday_is_valid(nth_weekday):
            return "第N曜日の指定が正しくありません"
    return None
```

- [ ] **Step 4: Run to verify it passes (and nothing regressed)**

Run: `uv run pytest -q test/domain/test_recurrence.py test/domain/test_models.py test/domain/test_models_equivalence.py`
Expected: PASS(既存テストは無修正で通る)

- [ ] **Step 5: mypy**

Run: `uv run mypy src test`
Expected: Success。`_parse_interval`の`type: ignore`が不要と言われたら、`isinstance(value, int)`の絞り込みに書き換えて外す

- [ ] **Step 6: Commit**(ユーザー確認後)

```bash
git add src/todoapp/domain/models.py test/domain/test_recurrence.py
git commit -m "feat: 繰り返しの間隔と第N曜日の判定をドメインに追加する"
```

---

### Task 2: サービス(`set_item_recurrence`)

**Files:**
- Modify: `src/todoapp/domain/service.py`(`set_item_end_date`の近く)
- Test: `test/domain/test_recurrence.py`(追記)

**Interfaces:**
- Consumes: `NthWeekday`、`TodoItem.interval`・`nth_weekday`
- Produces: `TodoService.set_item_recurrence(item_id: str, interval: int, nth_weekday: NthWeekday | None) -> None`(`@undoable("繰り返しの設定")`)。設定は対象のスケジュールに合わせて正規化する(`月次`以外は`nth_weekday`を消し、`当日`・`未定`は`interval`を1にする)

- [ ] **Step 1: Write the failing tests**

```python
def test_set_item_recurrence_saves_and_undoes() -> None:
    from test.domain.test_service import _service

    service, _, _ = _service()
    item = service.add_item("定例", ScheduleType.MONTHLY, date(2026, 12, 1))

    service.set_item_recurrence(item.id, 2, NthWeekday(2, WED))

    assert (item.interval, item.nth_weekday) == (2, NthWeekday(2, WED))
    service.undo()
    assert (service.items[0].interval, service.items[0].nth_weekday) == (1, None)


def test_set_item_recurrence_normalizes_for_the_schedule() -> None:
    from test.domain.test_service import _service

    service, _, _ = _service()
    weekly = service.add_item("週", ScheduleType.WEEKLY, date(2026, 12, 7))
    one_time = service.add_item("当日", ScheduleType.ONE_TIME, date(2026, 12, 7))

    service.set_item_recurrence(weekly.id, 2, NthWeekday(2, WED))  # 月次以外は第N曜日を持たない
    service.set_item_recurrence(one_time.id, 3, None)  # 当日は間隔を持たない

    assert (weekly.interval, weekly.nth_weekday) == (2, None)
    assert one_time.interval == 1
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest -q test/domain/test_recurrence.py -k set_item_recurrence`
Expected: FAIL(`set_item_recurrence`が無い)

- [ ] **Step 3: Implement**

```python
    @undoable("繰り返しの設定")
    def set_item_recurrence(self, item_id: str, interval: int, nth_weekday: NthWeekday | None) -> None:
        """繰り返しの間隔と第N曜日を設定する。スケジュールに合わない値は持たせない。"""
        item = self._find_item(item_id)
        item.interval = interval if item.schedule_type in REPEATING_SCHEDULES else 1
        item.nth_weekday = nth_weekday if item.schedule_type is ScheduleType.MONTHLY else None
        self._save()
```

`NthWeekday`をimportに足す。

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest -q test/domain/test_recurrence.py`
Expected: PASS

- [ ] **Step 5: Commit**(ユーザー確認後)

```bash
git add src/todoapp/domain/service.py test/domain/test_recurrence.py
git commit -m "feat: 繰り返しの間隔と第N曜日を設定するサービスを追加する"
```

---

### Task 3: スケジュールのバッジ表記

**Files:**
- Modify: `src/todoapp/ui/formatting.py`(`schedule_label`)・`src/todoapp/ui/main_view.py:511`・`src/todoapp/ui/list_view.py:293`
- Test: `test/ui/test_recurrence_ui.py`(新規)

**Interfaces:**
- Consumes: `TodoItem.interval`・`nth_weekday`
- Produces: `schedule_label(item: TodoItem) -> str`

表記: `毎日`(間隔1)/`隔日`/`3日おき`、`週次`/`隔週`/`3週おき`、`月次`/`2か月おき`、第N曜日は間隔1で`第2水曜`・`最終金曜`、2以上で`2か月おき 第2水曜`。`当日`・`未定`は従来どおり。

- [ ] **Step 1: Write the failing tests**

```python
"""繰り返しの間隔・第N曜日の表示と編集フォーム。"""

from datetime import date

import pytest

from todoapp.domain.models import NthWeekday, ScheduleType, TodoItem
from todoapp.ui.formatting import schedule_label


def _item(schedule_type: ScheduleType, interval: int = 1, nth: NthWeekday | None = None) -> TodoItem:
    return TodoItem(
        name="x", schedule_type=schedule_type, anchor_date=date(2026, 12, 1), interval=interval, nth_weekday=nth
    )


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        (_item(ScheduleType.DAILY), "毎日"),
        (_item(ScheduleType.DAILY, 2), "隔日"),
        (_item(ScheduleType.DAILY, 3), "3日おき"),
        (_item(ScheduleType.WEEKLY), "週次"),
        (_item(ScheduleType.WEEKLY, 2), "隔週"),
        (_item(ScheduleType.WEEKLY, 4), "4週おき"),
        (_item(ScheduleType.MONTHLY), "月次"),
        (_item(ScheduleType.MONTHLY, 2), "2か月おき"),
        (_item(ScheduleType.MONTHLY, 1, NthWeekday(2, 2)), "第2水曜"),
        (_item(ScheduleType.MONTHLY, 1, NthWeekday(-1, 4)), "最終金曜"),
        (_item(ScheduleType.MONTHLY, 2, NthWeekday(2, 2)), "2か月おき 第2水曜"),
        (_item(ScheduleType.ONE_TIME), "当日"),
        (_item(ScheduleType.UNDECIDED), "未定"),
    ],
)
def test_schedule_label(item: TodoItem, expected: str) -> None:
    assert schedule_label(item) == expected
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest -q test/ui/test_recurrence_ui.py`
Expected: FAIL(`schedule_label`が無い)

- [ ] **Step 3: Implement**

`ui/formatting.py`:

```python
WEEKDAY_NAMES = "月火水木金土日"


def nth_weekday_label(nth_weekday: NthWeekday) -> str:
    nth = "最終" if nth_weekday.nth == -1 else f"第{nth_weekday.nth}"
    return f"{nth}{WEEKDAY_NAMES[nth_weekday.weekday]}曜"


def schedule_label(item: TodoItem) -> str:
    """スケジュールのバッジ・列の文言。間隔1・日付指定は従来どおり(毎日・週次・月次)。"""
    base = SCHEDULE_LABELS[item.schedule_type.value]
    interval = item.interval
    if item.schedule_type is ScheduleType.DAILY and interval > 1:
        return "隔日" if interval == 2 else f"{interval}日おき"
    if item.schedule_type is ScheduleType.WEEKLY and interval > 1:
        return "隔週" if interval == 2 else f"{interval}週おき"
    if item.schedule_type is ScheduleType.MONTHLY:
        parts = []
        if interval > 1:
            parts.append(f"{interval}か月おき")
        if item.nth_weekday is not None:
            parts.append(nth_weekday_label(item.nth_weekday))
        return " ".join(parts) if parts else base
    return base
```

`NthWeekday`をimportに足す。`main_view.py`の`ui.badge(SCHEDULE_LABELS[item.schedule_type.value])`と`list_view.py`の`"schedule": SCHEDULE_LABELS[item.schedule_type.value]`を`schedule_label(item)`へ替える(importも)。

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest -q test/ui/test_recurrence_ui.py && uv run pytest -q -n 4`
Expected: PASS(既存の表記テストが変わらない)

- [ ] **Step 5: Commit**(ユーザー確認後)

```bash
git add src test
git commit -m "feat: スケジュールのバッジを間隔・第N曜日の表記にする"
```

---

### Task 4: 編集フォーム

**Files:**
- Modify: `src/todoapp/ui/edit_dialog.py`
- Test: `test/ui/test_recurrence_ui.py`(追記)

**Interfaces:**
- Consumes: `set_item_recurrence`・`validate_schedule_interval`・`NthWeekday`・`nth_weekday_label`
- Produces: マーカー`edit-interval`(数値)・`edit-month-mode`(セレクト: `day`/`nth`)・`edit-nth`(セレクト: `1`〜`4`・`-1`)・`edit-nth-weekday`(セレクト: `0`〜`6`)

動作:
- `間隔`は`毎日`・`週次`・`月次`で表示。ラベルは`間隔(日おき)`・`間隔(週おき)`・`間隔(か月おき)`で切り替える
- `指定方法`・`第N`・`曜日`は`月次`のときだけ表示(`第N`・`曜日`は指定方法が`nth`のときだけ)
- 基準日は、`_NO_ANCHOR_SCHEDULES`(`毎日`・`未定`)から`毎日`を外し、`毎日`は間隔が2以上のときだけ表示する(`未定`は常に隠す)。`月次`・`nth`のとき、基準日のラベルは`基準日(この日以降の対象月から)`
- 保存: `validate_schedule_interval`を`set_item_end_date`の前の検証に足し、`set_item_recurrence`を`undo_group`内で呼ぶ

- [ ] **Step 1: Write the failing tests**(`test_difficulty_ui.py`の`_open_edit`と同じ流れ)

```python
from test.ui.harness import AppEnv, click_displayed, click_row, hides, make_item, press, set_value, shows
from nicegui.testing import User
from todoapp.domain.models import NthWeekday


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


def _is_shown(user: User, marker: str) -> bool:
    try:
        return len(user.find(marker=marker).elements) == 1
    except AssertionError:
        return False


async def test_edit_form_sets_a_weekly_interval(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("定例", ScheduleType.WEEKLY)])
    await _open_edit(app_user, "定例")

    set_value(app_user, "edit-interval", 2)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].interval == 2


async def test_edit_form_sets_the_second_wednesday_of_a_month(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("月例", ScheduleType.MONTHLY)])
    await _open_edit(app_user, "月例")
    assert _is_shown(app_user, "edit-month-mode")
    assert not _is_shown(app_user, "edit-nth")

    set_value(app_user, "edit-month-mode", "nth")
    assert _is_shown(app_user, "edit-nth") and _is_shown(app_user, "edit-nth-weekday")
    set_value(app_user, "edit-nth", 2)
    set_value(app_user, "edit-nth-weekday", 2)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].nth_weekday == NthWeekday(2, 2)


async def test_interval_and_month_mode_are_shown_only_for_the_right_schedule(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("毎日の作業", ScheduleType.DAILY)])
    await _open_edit(app_user, "毎日の作業")

    assert _is_shown(app_user, "edit-interval")
    assert not _is_shown(app_user, "edit-month-mode")
    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    assert not _is_shown(app_user, "edit-interval")


async def test_daily_anchor_is_shown_only_when_the_interval_is_two_or_more(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("毎日の作業", ScheduleType.DAILY)])
    await _open_edit(app_user, "毎日の作業")
    anchor_visible = lambda: any("基準日" in str(getattr(e, "props", {}).get("label", "")) for e in app_user.find(kind=ui.input).elements)  # noqa: E731

    assert not anchor_visible()
    set_value(app_user, "edit-interval", 2)
    assert anchor_visible()


async def test_switching_to_one_time_clears_the_interval_on_save(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("定例", ScheduleType.WEEKLY, interval=3)])
    await _open_edit(app_user, "定例")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].interval == 1


async def test_saving_the_recurrence_is_one_undo_step(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("定例", ScheduleType.WEEKLY)])
    await _open_edit(app_user, "定例")
    set_value(app_user, "edit-interval", 2)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    await press(app_user, "z", ctrl=True)

    await _wait_until(lambda: app_env.todos().items[0].interval == 1, "取り消されません")
```

(`ui`・`_wait_until`・`ScheduleType`のimportを足す。`anchor_visible`の判定がハーネスで取りにくい場合は、基準日入力に`.mark("edit-anchor")`を付けて`_is_shown`で判定する形に直す)

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest -q test/ui/test_recurrence_ui.py`
Expected: FAIL(マーカーが無い)

- [ ] **Step 3: Implement**

`build()`のスケジュール選択の直後(基準日入力の前)に追加する。

```python
            self._interval_input = (
                ui.number(label="間隔", min=1, max=MAX_SCHEDULE_INTERVAL, step=1, precision=0, value=1)
                .classes("w-full")
                .mark("edit-interval")
            )
            self._interval_input.on_value_change(self._update_anchor_visibility)
            self._month_mode_select = (
                ui.select({"day": "日付(基準日と同じ日)", "nth": "第N曜日"}, label="指定方法", value="day")
                .classes("w-full")
                .mark("edit-month-mode")
            )
            self._month_mode_select.on_value_change(self._update_anchor_visibility)
            with ui.row().classes("w-full no-wrap gap-2") as self._nth_row:
                self._nth_select = (
                    ui.select({1: "第1", 2: "第2", 3: "第3", 4: "第4", -1: "最終"}, label="第N", value=1)
                    .classes("flex-grow")
                    .mark("edit-nth")
                )
                self._nth_weekday_select = (
                    ui.select({i: f"{name}曜" for i, name in enumerate(WEEKDAY_NAMES)}, label="曜日", value=0)
                    .classes("flex-grow")
                    .mark("edit-nth-weekday")
                )
```

`_NO_ANCHOR_SCHEDULES`は`{ScheduleType.UNDECIDED.value}`に変える。`_update_anchor_visibility`を置き換える:

```python
    def _interval_value(self) -> int:
        return int(self._interval_input.value or 1)

    def _update_anchor_visibility(self) -> None:
        schedule = ScheduleType(self._schedule_select.value)
        repeating = schedule in REPEATING_SCHEDULES
        nth_mode = schedule is ScheduleType.MONTHLY and self._month_mode_select.value == "nth"
        needs_anchor = schedule not in (ScheduleType.UNDECIDED,) and not (
            schedule is ScheduleType.DAILY and self._interval_value() < 2
        )
        self._anchor_input.set_visibility(needs_anchor)
        self._anchor_input.props(f'label="{"基準日(この日以降の対象月から)" if nth_mode else "基準日"}"')
        self._end_date_input.set_visibility(repeating)
        self._interval_input.set_visibility(repeating)
        self._interval_input.props(f'label="間隔({_INTERVAL_UNITS.get(schedule, "")})"')
        self._month_mode_select.set_visibility(schedule is ScheduleType.MONTHLY)
        self._nth_row.set_visibility(nth_mode)
```

`_INTERVAL_UNITS = {ScheduleType.DAILY: "日おき", ScheduleType.WEEKLY: "週おき", ScheduleType.MONTHLY: "か月おき"}`をモジュールに置く。`open_for`で値を読み込む:

```python
        self._interval_input.value = item.interval
        self._month_mode_select.value = "nth" if item.nth_weekday is not None else "day"
        if item.nth_weekday is not None:
            self._nth_select.value = item.nth_weekday.nth
            self._nth_weekday_select.value = item.nth_weekday.weekday
```

`_save`の基準日の決め方は、`毎日`で間隔1のときだけ`date.today()`にする。

```python
        interval = self._interval_value() if schedule_type in REPEATING_SCHEDULES else 1
        nth_weekday = (
            NthWeekday(int(self._nth_select.value), int(self._nth_weekday_select.value))
            if schedule_type is ScheduleType.MONTHLY and self._month_mode_select.value == "nth"
            else None
        )
        uses_anchor = schedule_type is not ScheduleType.UNDECIDED and not (
            schedule_type is ScheduleType.DAILY and interval < 2
        )
        anchor_date = date.fromisoformat(self._anchor_input.value) if uses_anchor else date.today()
        error = validate_schedule_interval(schedule_type, interval, nth_weekday)
        if error is not None:
            ui.notify(error, type="warning")
            return
```

`undo_group`内の`set_item_end_date`の前に`self._service.set_item_recurrence(self._item_id, interval, nth_weekday)`を足す。`MAX_SCHEDULE_INTERVAL`・`NthWeekday`・`validate_schedule_interval`・`WEEKDAY_NAMES`をimportする。

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest -q -n 4 && uv run mypy src test`
Expected: PASS・Success(既存の編集フォームのテストが通ること。`毎日`の基準日が保存で`date.today()`になる既存の挙動を保つ)

- [ ] **Step 5: Commit**(ユーザー確認後)

```bash
git add src test
git commit -m "feat: 編集フォームで繰り返しの間隔と第N曜日を設定できるようにする"
```

---

### Task 5: 仕様書・README

**Files:**
- Modify: `CLAUDE.md`(`アイテムとスケジュール`の`週次`・`月次`の記述の後に`繰り返しの間隔`の項)、`README.md`(機能一覧に1行)

- [ ] **Step 1: 追記する**

`CLAUDE.md`の`未定`の項目の前に、次の1項を足す(スペックの「データ」「判定」「編集フォーム」「表示」を要約し、`is_due_today()`・`nth_weekday_of_month()`・`validate_schedule_interval()`・`set_item_recurrence()`・`schedule_label()`の名前を書く)。`README.md`には`繰り返しの間隔`の1行(隔日・隔週・第2水曜日など)を足す。

- [ ] **Step 2: 全体の検証**

Run: `uv run pytest -q -n 4 && uv run mypy src test`
Expected: 全て通過

- [ ] **Step 3: Commit**(ユーザー確認後)

```bash
git add CLAUDE.md README.md
git commit -m "docs: 繰り返しの間隔と第N曜日の仕様を追記する"
```
