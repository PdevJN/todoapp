# 稼働日の設定画面 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** メイン画面の`w`キーで開く稼働日の設定画面(曜日の既定・1か月/3か月のカレンダー・期間でまとめて設定・変更した日の一覧)を作り、集計画面の格子をその画面を開くボタンに置き換える。

**Architecture:** 稼働日の判定`is_workday()`に曜日の既定`workweek`を足し、`AppData.workweek`(任意項目)として保存する。`TodoService`が`workweek`と祝日データで判定・上書きの正規化(既定と同じ値は持たない)を行い、新しい`ui/workday_dialog.py`がそれを操作する。

**Tech Stack:** Python 3.13、NiceGUI 4.0.0、pytest(`nicegui.testing.User`)、mypy(strict)

**Spec:** `docs/superpowers/specs/2026-12-15-workday-settings-design.md`

## Global Constraints

- 判定の優先順は、日ごとの上書き(`workday_overrides`) → 祝日(休み) → 曜日の既定(`workweek`)。祝日は曜日に関わらず休み
- `DEFAULT_WORKWEEK = frozenset({0, 1, 2, 3, 4})`(月〜金。`date.weekday()`の番号)
- `todos.json`の`workweek`は曜日番号の昇順のリスト。既定(月〜金)のときは保存しない。スキーマの`version`は上げない(3のまま)。無い・リストでない・0〜6以外を含む・空は既定として読む
- 全ての曜日を休みにする設定は持たない(最後の1つは外せない。警告文言`稼働する曜日を1つ以上残してください`)
- 上書きは既定と違う日だけを持つ。曜日の既定を変えたら、新しい既定と同じ値になった上書きを削除する
- 稼働日の設定はUndoの対象外(`@undoable`を付けない)
- 期間の検証は既存の`validate_period()`(開始が終了以前・最大366日)
- キーは`w`(メイン画面のみ・ダイアログ表示中は無効)。`SHORTCUT_KEYS`・ヘルプ・`README.md`のキー一覧に足す
- 実行履歴カレンダーの背景色・繰越の行き先・祝日の取得・週の開始曜日は変えない
- テストは`uv run pytest`、型チェックは`uv run mypy src test`。コミット前にユーザーへ確認する(プロジェクトのルール)

## Review Focus

- **祝日に当たる土曜**: 曜日の既定に土曜を足しても、祝日の土曜は休みのまま(上書きが無い限り)→ Task 1のテストで固定
- **曜日の既定を変えた後の上書き**: 例えば土曜を稼働日に上書きしていた日は、既定に土曜を足すと上書きが消え、外すと(上書きが無いので)休みに戻る。既定と同じ上書きが残って一覧に出続けないこと → Task 2のテストで固定
- **期間に土日・祝日を含む一括設定**: `休みにする`で、既に休みの日(土日・祝日)には上書きを作らない(一覧が無駄な行で埋まらない)→ Task 2のテストで固定
- **集計画面から開いて閉じたとき**: 稼働集計の稼働日数がすぐ描き直される(`refresh_all()`が集計画面の`refresh()`を呼ぶ)→ Task 4のテストで固定
- **設定画面を閉じた後のメインパネル**: `稼働日だけ表示`のアイテムが、今日を休みにした直後に消える(前回見送った即時反映の解消)→ Task 3のテストで固定

---

### Task 1: 判定と保存(`domain/work_summary.py`・`domain/models.py`・`repository/json_repository.py`)

**Files:**
- Modify: `src/todoapp/domain/work_summary.py`(`DEFAULT_WORKWEEK`・`parse_workweek()`を足し、`is_workday()`・`next_workday()`・`build_work_summary()`に`workweek`を足す)
- Modify: `src/todoapp/domain/models.py`(`AppData.workweek`)
- Modify: `src/todoapp/repository/json_repository.py`(読み込み・保存)
- Modify: `test/ui/harness.py`(`AppEnv.seed()`に`workweek`)
- Test: `test/domain/test_workweek.py`(新規)

**Interfaces:**
- Produces:
  - `DEFAULT_WORKWEEK: frozenset[int]`(`domain/work_summary.py`)
  - `parse_workweek(raw: object) -> frozenset[int]`
  - `is_workday(day: date, overrides: Mapping[date, bool], holidays: Mapping[date, str], workweek: frozenset[int] = DEFAULT_WORKWEEK) -> bool`
  - `next_workday(start: date, step: int, overrides, holidays, workweek: frozenset[int] = DEFAULT_WORKWEEK) -> date | None`
  - `build_work_summary(..., workweek: frozenset[int] = DEFAULT_WORKWEEK)`(キーワード引数)
  - `AppData.workweek: frozenset[int] = DEFAULT_WORKWEEK`
  - `AppEnv.seed(..., workweek: frozenset[int] | None = None)`

- [ ] **Step 1: Write the failing test**

`test/domain/test_workweek.py`を作る。

```python
"""曜日の既定(workweek)による稼働日の判定と保存。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from todoapp.domain.models import AppData
from todoapp.domain.work_summary import (
    DEFAULT_WORKWEEK,
    build_work_summary,
    is_workday,
    next_workday,
    parse_workweek,
)
from todoapp.repository.json_repository import JsonTodoRepository

MON = date(2026, 9, 7)
SAT = date(2026, 9, 12)
WITH_SAT = DEFAULT_WORKWEEK | {5}


def test_default_workweek_is_monday_to_friday() -> None:
    assert DEFAULT_WORKWEEK == frozenset({0, 1, 2, 3, 4})
    assert is_workday(SAT, {}, {}) is False  # 省略すると従来どおり


def test_saturday_in_the_workweek_is_a_workday() -> None:
    assert is_workday(SAT, {}, {}, WITH_SAT) is True


def test_holiday_is_off_even_on_a_working_weekday() -> None:
    assert is_workday(SAT, {}, {SAT: "祝日"}, WITH_SAT) is False


def test_override_wins_over_the_workweek() -> None:
    assert is_workday(SAT, {SAT: False}, {}, WITH_SAT) is False
    assert is_workday(MON, {MON: True}, {}, frozenset({5})) is True


def test_next_workday_stops_on_a_working_saturday() -> None:
    friday = MON + timedelta(days=4)

    assert next_workday(friday, 1, {}, {}, WITH_SAT) == SAT
    assert next_workday(friday, 1, {}, {}) == MON + timedelta(days=7)


def test_work_summary_counts_working_saturdays() -> None:
    summary = build_work_summary(
        start=MON, end=SAT, today=SAT, standard_seconds=8 * 3600,
        overrides={}, holidays={}, estimates={}, actuals={}, workweek=WITH_SAT,
    )  # fmt: skip

    assert summary.workday_count == 6


@pytest.mark.parametrize("raw", [None, "0,1", [], [0, 7], [0, -1], [True], ["1"]])
def test_invalid_workweek_is_read_as_the_default(raw: object) -> None:
    assert parse_workweek(raw) == DEFAULT_WORKWEEK


def test_valid_workweek_is_parsed() -> None:
    assert parse_workweek([5, 0, 1]) == frozenset({0, 1, 5})


def test_default_workweek_is_not_saved_and_others_round_trip(tmp_path: Path) -> None:
    repository = JsonTodoRepository(tmp_path / "todos.json")
    repository.save(AppData(items=[], records=[]))
    assert '"workweek"' not in (tmp_path / "todos.json").read_text(encoding="utf-8")

    repository.save(AppData(items=[], records=[], workweek=WITH_SAT))

    assert '"workweek": [\n    0,\n    1,\n    2,\n    3,\n    4,\n    5\n  ]' in (tmp_path / "todos.json").read_text(encoding="utf-8")
    assert repository.load().workweek == WITH_SAT
```

(`WorkSummary.workday_count`は期間全体の稼働日数)

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/domain/test_workweek.py -q`
Expected: FAIL(`ImportError: cannot import name 'DEFAULT_WORKWEEK'`)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/domain/work_summary.py`の`MAX_PERIOD_DAYS`の次に足す。

```python
DEFAULT_WORKWEEK: frozenset[int] = frozenset({0, 1, 2, 3, 4})  # 稼働する曜日の既定(月〜金。date.weekday()の番号)


def parse_workweek(raw: object) -> frozenset[int]:
    """保存データの`workweek`を読む。無い・リストでない・0〜6以外を含む・空は既定(月〜金)とする。"""
    if not isinstance(raw, list) or not raw:
        return DEFAULT_WORKWEEK
    if not all(isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 6 for value in raw):
        return DEFAULT_WORKWEEK
    return frozenset(raw)
```

`is_workday()`・`next_workday()`を変える。

```python
def is_workday(
    day: date,
    overrides: Mapping[date, bool],
    holidays: Mapping[date, str],
    workweek: frozenset[int] = DEFAULT_WORKWEEK,
) -> bool:
    """稼働日か。上書きがあればその値、無ければ曜日の既定に含まれ、かつ祝日でない日。"""
    if day in overrides:
        return overrides[day]
    return day.weekday() in workweek and day not in holidays


def next_workday(
    start: date,
    step: int,
    overrides: Mapping[date, bool],
    holidays: Mapping[date, str],
    workweek: frozenset[int] = DEFAULT_WORKWEEK,
) -> date | None:
    """`start`の翌日(`step`が正)または前日(負)から1日ずつ進み、最初の稼働日を返す。1年以内に無ければ`None`。"""
    direction = 1 if step > 0 else -1
    for offset in range(1, MAX_WORKDAY_SEARCH_DAYS + 1):
        day = start + timedelta(days=direction * offset)
        if is_workday(day, overrides, holidays, workweek):
            return day
    return None
```

`build_work_summary()`のキーワード引数の最後に`workweek: frozenset[int] = DEFAULT_WORKWEEK,`を足し、行の判定を`is_workday=is_workday(day, overrides, holidays, workweek),`にする。

`src/todoapp/domain/models.py`の先頭の読み込みに`from todoapp.domain.work_summary import DEFAULT_WORKWEEK`を足し(`work_summary.py`は`models.py`を読み込まないので循環しない)、`AppData`の最後に足す。

```python
    workday_overrides: dict[date, bool] = field(default_factory=dict)  # 既定(曜日の既定・祝日以外)と違う稼働日の指定
    workweek: frozenset[int] = DEFAULT_WORKWEEK  # 稼働する曜日の既定(date.weekday()の番号)。既定のときは保存しない
```

`src/todoapp/repository/json_repository.py`の`load()`で、`AppData(...)`に`workweek=parse_workweek(raw.get("workweek")),`を足す(`from todoapp.domain.work_summary import DEFAULT_WORKWEEK, parse_workweek`を読み込む)。`save()`の`payload`を作った後、書き込みの前に足す。

```python
        if data.workweek != DEFAULT_WORKWEEK:
            payload["workweek"] = sorted(data.workweek)
```

(`payload`の型注釈が`dict[str, object]`などで無ければ、`dict[str, Any]`を付ける)

`test/ui/harness.py`の`AppEnv.seed()`に引数`workweek: frozenset[int] | None = None,`を足し、`AppData(...)`に`workweek=workweek or DEFAULT_WORKWEEK,`を渡す(`from todoapp.domain.work_summary import DEFAULT_WORKWEEK`)。

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/domain/test_workweek.py test/domain/test_work_summary.py test/repository -q`
Expected: PASS

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/domain/work_summary.py src/todoapp/domain/models.py src/todoapp/repository/json_repository.py test/ui/harness.py test/domain/test_workweek.py
git commit -m "feat: 稼働日の判定に曜日の既定(workweek)を足し、保存する"
```

---

### Task 2: サービス(`domain/service.py`)

**Files:**
- Modify: `src/todoapp/domain/service.py`(`is_workday()`・`next_workday()`・`work_summary()`・`set_workday()`、新規`workweek`・`set_workweek()`・`set_workday_range()`・`_default_workday()`・`_apply_workday()`)
- Modify: `src/todoapp/ui/work_summary_panel.py:403`(`set_workday()`の呼び出し。格子はTask 4で消すが、それまで動くように直す)
- Modify: `test/domain/test_service.py`(`set_workday(..., {})`の呼び出し)・`test/domain/test_workdays_only.py`(同上)
- Test: `test/domain/test_workweek.py`(追記)

**Interfaces:**
- Consumes: `is_workday(..., workweek)`・`next_workday(..., workweek)`・`build_work_summary(..., workweek=)`・`AppData.workweek`(Task 1)
- Produces:
  - `TodoService.workweek -> frozenset[int]`(プロパティ)
  - `TodoService.set_workweek(workweek: frozenset[int]) -> None`(空は`ValueError`)
  - `TodoService.set_workday(day: date, workday: bool) -> None`(`holidays`引数を削除)
  - `TodoService.set_workday_range(start: date, end: date, workday: bool) -> None`

- [ ] **Step 1: Write the failing test**

`test/domain/test_workweek.py`の末尾に足す。

```python
# --- サービス -----------------------------------------------------------------------------


def _service():  # type: ignore[no-untyped-def]
    from test.domain.test_service import _service as make

    service, _, _ = make()
    return service


def test_set_workweek_saves_and_applies_to_the_judgment() -> None:
    service = _service()

    service.set_workweek(WITH_SAT)

    assert service.workweek == WITH_SAT
    assert service.is_workday(SAT) is True


def test_set_workweek_rejects_an_empty_week() -> None:
    with pytest.raises(ValueError):
        _service().set_workweek(frozenset())


def test_set_workweek_drops_overrides_that_now_match_the_default() -> None:
    service = _service()
    service.set_workday(SAT, True)  # 土曜を稼働日に上書き
    assert service.workday_overrides == {SAT: True}

    service.set_workweek(WITH_SAT)  # 土曜が既定で稼働日になったので、上書きは不要

    assert service.workday_overrides == {}
    service.set_workweek(DEFAULT_WORKWEEK)
    assert service.is_workday(SAT) is False  # 上書きが無いので休みに戻る


def test_set_workday_uses_the_workweek_and_holidays_for_the_default() -> None:
    service = _service()
    service.set_workweek(WITH_SAT)
    service.set_holidays({MON: "祝日"})

    service.set_workday(SAT, True)  # 既定で稼働日なので上書きは持たない
    service.set_workday(MON, False)  # 祝日は既定で休みなので上書きは持たない

    assert service.workday_overrides == {}


def test_set_workday_range_sets_only_days_that_differ_from_the_default() -> None:
    service = _service()
    sunday = SAT + timedelta(days=1)

    service.set_workday_range(MON, sunday, False)  # 月〜日を休みに

    assert service.workday_overrides == {MON + timedelta(days=i): False for i in range(5)}
    assert not any(service.is_workday(MON + timedelta(days=i)) for i in range(7))


def test_work_summary_and_items_due_today_follow_the_workweek() -> None:
    from todoapp.domain.models import ScheduleType

    service = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, MON)
    service.set_item_workdays_only(item.id, True)
    assert service.items_due_today(SAT) == []

    service.set_workweek(WITH_SAT)

    assert service.items_due_today(SAT) == [item]
    assert service.work_summary(MON, SAT, {}, 8.0).workday_count == 6
```


- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/domain/test_workweek.py -q`
Expected: FAIL(`AttributeError: 'TodoService' object has no attribute 'set_workweek'`など)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/domain/service.py`の`workday_overrides`プロパティの次に足す。

```python
    @property
    def workweek(self) -> frozenset[int]:
        """稼働する曜日の既定(date.weekday()の番号)。"""
        return self._data.workweek
```

`work_summary()`の`build_work_summary(...)`に`workweek=self._data.workweek,`を足す。`is_workday()`・`next_workday()`・`set_workday()`を次のように変え、新しいメソッドを足す(いずれもUndoの対象外なので`@undoable`は付けない)。

```python
    def is_workday(self, day: date) -> bool:
        """稼働日か(上書き・祝日・曜日の既定)。祝日データが無ければ曜日の既定だけで判定する。"""
        return is_workday(day, self._data.workday_overrides, self._holidays, self._data.workweek)

    def next_workday(self, start: date, step: int, holidays: Mapping[date, str]) -> date | None:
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
```

(既存の`next_workday()`のdocstringは残す。`timedelta`が`service.py`で読み込まれていなければ足す)

呼び出し側を直す。

- `src/todoapp/ui/work_summary_panel.py`の`_toggle()`: `self._service.set_workday(day, workday)`
- `test/domain/test_service.py`の`set_workday(x, y, {})`は`set_workday(x, y)`に。祝日を渡している2行(`{holiday: "臨時休業"}`)は、その前に`service.set_holidays({holiday: "臨時休業"})`を1回呼び、`set_workday(holiday, True)`・`set_workday(holiday, False)`にする
- `test/domain/test_workdays_only.py`の`service.set_workday(SAT, True, {})`・`service.set_workday(MON, False, {})`も同様に`{}`を外す

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/domain -q && uv run mypy src test`
Expected: PASS

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/domain/service.py src/todoapp/ui/work_summary_panel.py test/domain
git commit -m "feat: 曜日の既定と期間での一括設定をサービスに足す"
```

---

### Task 3: 稼働日の設定画面と`w`キー(`ui/workday_dialog.py`)

**Files:**
- Create: `src/todoapp/ui/workday_dialog.py`
- Modify: `src/todoapp/ui/keyboard.py`(`SHORTCUT_KEYS`に`w`、引数`open_workday_settings`、`w`の分岐)
- Modify: `src/todoapp/main.py`(作成・`build()`・`all_dialogs`・`KeyboardController`への受け渡し)
- Modify: `src/todoapp/ui/help_dialog.py`・`README.md`(キー一覧)
- Test: `test/ui/test_workday_dialog.py`(新規)、`test/ui/test_keyboard_controller.py`(追記)

**Interfaces:**
- Consumes: `TodoService.workweek`・`set_workweek()`・`set_workday()`・`set_workday_range()`・`is_workday()`・`workday_overrides`(Task 2)、`validate_period()`(既存)
- Produces: `WorkdayDialog(service: TodoService, holidays: Mapping[date, str], refresh_all: Callable[[], None])`、`WorkdayDialog.open() -> None`。マーカー: `workweek-<0〜6>`、`workday-months`(`ui.toggle`、値`1`/`3`)、`workday-prev`・`workday-next`、`workday-day-<ISO日付>`、`workday-range-start`・`workday-range-end`、`workday-range-on`・`workday-range-off`、`workday-reset-<ISO日付>`

- [ ] **Step 1: Write the failing test**

`test/ui/test_workday_dialog.py`を作る。

```python
"""稼働日の設定画面(wキー)。"""

from datetime import date, timedelta

from nicegui.testing import User

from test.ui.harness import AppEnv, _wait_until, click_displayed, hides, make_item, press, set_value, shows
from todoapp.domain.models import ScheduleType
from todoapp.domain.work_summary import DEFAULT_WORKWEEK, is_workday

TODAY = date.today()
MONTH_START = TODAY.replace(day=1)
FIRST_SAT = MONTH_START + timedelta(days=(5 - MONTH_START.weekday()) % 7)


def _add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


async def _open(app_user: User) -> None:
    await app_user.open("/")
    await press(app_user, "w")
    await shows(app_user, "稼働日の設定")


async def test_w_opens_the_dialog_with_this_month(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    await shows(app_user, f"{TODAY.year}年{TODAY.month}月")


async def test_clicking_a_day_toggles_it_and_saves_the_override(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    app_user.find(marker=f"workday-day-{FIRST_SAT.isoformat()}").click()

    await _wait_until(lambda: app_env.todos().workday_overrides == {FIRST_SAT: True}, "上書きが保存されません")
    app_user.find(marker=f"workday-day-{FIRST_SAT.isoformat()}").click()  # 既定に戻すと上書きが消える
    await _wait_until(lambda: app_env.todos().workday_overrides == {}, "上書きが消えません")


async def test_weekday_toggle_saves_the_workweek(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    app_user.find(marker="workweek-5").click()

    await _wait_until(lambda: app_env.todos().workweek == DEFAULT_WORKWEEK | {5}, "曜日の既定が保存されません")


async def test_the_last_working_weekday_cannot_be_removed(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(workweek=frozenset({0}))
    await _open(app_user)

    app_user.find(marker="workweek-0").click()

    await app_user.should_see("稼働する曜日を1つ以上残してください")
    assert app_env.todos().workweek == frozenset({0})


async def test_three_month_view_and_navigation(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)
    third = _add_months(MONTH_START, 2)
    await hides(app_user, f"{third.year}年{third.month}月")

    set_value(app_user, "workday-months", 3)
    await shows(app_user, f"{third.year}年{third.month}月")

    app_user.find(marker="workday-next").click()
    fourth = _add_months(MONTH_START, 3)
    await shows(app_user, f"{fourth.year}年{fourth.month}月")


async def test_range_sets_days_off_and_reports_the_count(app_user: User, app_env: AppEnv) -> None:
    start = TODAY + timedelta(days=30)
    end = start + timedelta(days=5)
    await _open(app_user)

    set_value(app_user, "workday-range-start", start.isoformat())
    set_value(app_user, "workday-range-end", end.isoformat())
    app_user.find(marker="workday-range-off").click()

    await app_user.should_see("6日を休みにしました")
    overrides = app_env.todos().workday_overrides
    assert not any(is_workday(start + timedelta(days=i), overrides, {}) for i in range(6))
    assert all(value is False for value in overrides.values())  # 既に休みの日(土日)には上書きを作らない


async def test_range_with_the_start_after_the_end_is_rejected(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    set_value(app_user, "workday-range-start", (TODAY + timedelta(days=5)).isoformat())
    set_value(app_user, "workday-range-end", TODAY.isoformat())
    app_user.find(marker="workday-range-off").click()

    await app_user.should_see("開始日は終了日以前にしてください")
    assert app_env.todos().workday_overrides == {}


async def test_changed_days_are_listed_and_can_be_reset(app_user: User, app_env: AppEnv) -> None:
    day = TODAY + timedelta(days=40)
    app_env.seed(workday_overrides={day: not is_workday(day, {}, {})})
    await _open(app_user)

    app_user.find(marker=f"workday-reset-{day.isoformat()}").click()

    await shows(app_user, "既定から変えた日はありません")
    assert app_env.todos().workday_overrides == {}


async def test_closing_refreshes_the_main_panel(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[make_item("メール確認", ScheduleType.DAILY, workdays_only=True)],
        workday_overrides={TODAY: True},
    )
    await app_user.open("/")
    await shows(app_user, "メール確認")
    await press(app_user, "w")
    await shows(app_user, "稼働日の設定")

    app_user.find(marker=f"workday-day-{TODAY.isoformat()}").click()  # 今日を休みに
    click_displayed(app_user, "閉じる")

    await hides(app_user, "稼働日の設定")
    await hides(app_user, "メール確認")
```

`test/ui/test_keyboard_controller.py`の末尾に足す。

```python
def test_w_opens_workday_settings_on_main_screen(h: Harness) -> None:
    h.press("w")
    assert h.called("open_workday_settings")


def test_w_is_ignored_on_list_screen_or_with_dialog_open(h: Harness) -> None:
    h.state.screen = Screen.LIST
    h.press("w")
    h.state.screen = Screen.MAIN
    h.set_true("is_dialog_open")
    h.press("w")
    assert not h.called("open_workday_settings")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/ui/test_workday_dialog.py test/ui/test_keyboard_controller.py -q`
Expected: FAIL(`稼働日の設定`が出ない、`KeyError: 'open_workday_settings'`)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/ui/workday_dialog.py`を作る。

```python
from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, timedelta

from nicegui import ui

from todoapp.domain.service import TodoService
from todoapp.domain.work_summary import validate_period
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.formatting import WEEKDAY_LABELS

_LAST_WEEKDAY_MESSAGE = "稼働する曜日を1つ以上残してください"


def _add_months(day: date, months: int) -> date:
    """`day`の月から`months`か月後(負は前)の1日。"""
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def _month_days(first: date) -> list[date]:
    next_first = _add_months(first, 1)
    return [first + timedelta(days=offset) for offset in range((next_first - first).days)]


class WorkdayDialog(DialogMixin):
    """稼働日の設定画面(`w`キー・集計画面の`稼働日を設定`)。曜日の既定・カレンダー・期間でまとめて設定・変更した日の一覧。

    稼働日の設定はUndoの対象外。閉じたときに`refresh_all()`でメインパネル・集計画面へ反映する。
    """

    def __init__(self, service: TodoService, holidays: Mapping[date, str], refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._holidays = holidays
        self._refresh_all = refresh_all
        self._month_start = date.today().replace(day=1)
        self._months = 1

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-[44rem] max-w-full gap-3"):
            ui.label("稼働日の設定").classes("text-lg font-bold")
            ui.label("稼働する曜日の既定").classes("text-sm font-bold text-gray-600")
            self._weekday_row = ui.row().classes("gap-1")
            ui.label("祝日は曜日に関わらず休みです(日ごとの指定が優先されます)").classes("text-xs text-gray-500")
            with ui.row().classes("w-full items-center gap-2"):
                self._months_toggle = (
                    ui.toggle({1: "1か月", 3: "3か月"}, value=1, on_change=self._on_months_change)
                    .props("dense")
                    .mark("workday-months")
                )
                ui.button(icon="chevron_left", on_click=lambda: self._shift_month(-1)).props("flat dense").mark("workday-prev")
                ui.button(icon="chevron_right", on_click=lambda: self._shift_month(1)).props("flat dense").mark("workday-next")
            self._calendar_row = ui.row().classes("w-full gap-4 items-start")
            ui.label("期間でまとめて設定").classes("text-sm font-bold text-gray-600")
            with ui.row().classes("w-full items-center gap-2"):
                self._range_start = ui.input(label="開始日").props("type=date dense").mark("workday-range-start")
                self._range_end = ui.input(label="終了日").props("type=date dense").mark("workday-range-end")
                ui.button("稼働日にする", on_click=lambda: self._apply_range(True)).props("flat").mark("workday-range-on")
                ui.button("休みにする", on_click=lambda: self._apply_range(False)).props("flat").mark("workday-range-off")
            ui.label("既定から変えた日").classes("text-sm font-bold text-gray-600")
            self._overrides_column = ui.column().classes("w-full gap-1").style("max-height: 30vh; overflow-y: auto")
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end")
        # 閉じたら、メインパネル(稼働日だけ表示のアイテム)・集計画面へ反映する
        self.dialog.on_value_change(lambda e: None if e.value else self._refresh_all())

    def open(self) -> None:
        """開くたびに今月の1か月表示から始める(保存しない)。"""
        self._month_start = date.today().replace(day=1)
        self._months = 1
        self._months_toggle.value = 1
        self._range_start.value = ""
        self._range_end.value = ""
        self._render()
        self.dialog.open()

    def _on_months_change(self) -> None:
        self._months = int(self._months_toggle.value or 1)
        self._render()

    def _shift_month(self, delta: int) -> None:
        self._month_start = _add_months(self._month_start, delta)
        self._render()

    def _render(self) -> None:
        self._render_weekdays()
        self._render_calendar()
        self._render_overrides()

    def _render_weekdays(self) -> None:
        workweek = self._service.workweek
        self._weekday_row.clear()
        with self._weekday_row:
            for weekday, label in enumerate(WEEKDAY_LABELS):
                on = weekday in workweek
                ui.button(label, on_click=lambda w=weekday: self._toggle_weekday(w)).props(
                    f"dense unelevated size=sm {'color=primary' if on else 'color=grey-4 text-color=grey-8'}"
                ).classes("w-9").mark(f"workweek-{weekday}")

    def _toggle_weekday(self, weekday: int) -> None:
        workweek = set(self._service.workweek)
        if weekday in workweek:
            if len(workweek) == 1:
                ui.notify(_LAST_WEEKDAY_MESSAGE, type="warning")
                return
            workweek.discard(weekday)
        else:
            workweek.add(weekday)
        self._service.set_workweek(frozenset(workweek))
        self._render()

    def _render_calendar(self) -> None:
        self._calendar_row.clear()
        with self._calendar_row:
            for index in range(self._months):
                first = _add_months(self._month_start, index)
                with ui.column().classes("gap-1"):
                    ui.label(f"{first.year}年{first.month}月").classes("text-sm font-bold text-gray-600")
                    with ui.grid(columns=7).classes("gap-1"):
                        for label in WEEKDAY_LABELS:
                            ui.label(label).classes("text-xs text-center text-gray-500")
                        for _ in range(first.weekday()):  # 月曜始まりで、月初の曜日まで空ける
                            ui.label("")
                        for day in _month_days(first):
                            self._render_day(day)

    def _render_day(self, day: date) -> None:
        workday = self._service.is_workday(day)
        holiday_name = self._holidays.get(day)
        if workday:
            props = "color=primary"
        elif holiday_name:
            props = "color=green-2 text-color=green-9"
        else:
            props = "color=grey-4 text-color=grey-8"
        button = (
            ui.button(str(day.day), on_click=lambda d=day, w=workday: self._toggle_day(d, not w))
            .props(f"dense unelevated size=sm {props}")
            .classes("w-8")
            .mark(f"workday-day-{day.isoformat()}")
        )
        if day in self._service.workday_overrides:
            button.classes("outline outline-2 outline-orange-400")  # 既定から変更した日
        state = "稼働日" if workday else "非稼働日"
        with button:
            ui.tooltip(f"{holiday_name}・{state}" if holiday_name else state)

    def _toggle_day(self, day: date, workday: bool) -> None:
        self._service.set_workday(day, workday)
        self._render()

    def _apply_range(self, workday: bool) -> None:
        try:
            start = date.fromisoformat(self._range_start.value)
            end = date.fromisoformat(self._range_end.value)
        except (TypeError, ValueError):
            ui.notify("開始日と終了日を選択してください", type="warning")
            return
        message = validate_period(start, end)
        if message is not None:
            ui.notify(message, type="warning")
            return
        self._service.set_workday_range(start, end, workday)
        days = (end - start).days + 1
        ui.notify(f"{start:%m/%d}〜{end:%m/%d}の{days}日を{'稼働日' if workday else '休み'}にしました")
        self._render()

    def _render_overrides(self) -> None:
        overrides = self._service.workday_overrides
        self._overrides_column.clear()
        with self._overrides_column:
            if not overrides:
                ui.label("既定から変えた日はありません").classes("text-gray-400 italic")
                return
            for day in sorted(overrides):
                with ui.row().classes("w-full items-center gap-3 no-wrap"):
                    ui.label(f"{day:%Y/%m/%d}({WEEKDAY_LABELS[day.weekday()]})").classes("font-mono w-36")
                    ui.label(self._holidays.get(day, "")).classes("text-sm text-gray-500 w-28 ellipsis")
                    ui.label("稼働日" if overrides[day] else "休み").classes("w-12")
                    ui.button(
                        "既定に戻す", on_click=lambda d=day, w=overrides[day]: self._toggle_day(d, not w)
                    ).props("flat dense").mark(f"workday-reset-{day.isoformat()}")
```

(`WEEKDAY_LABELS`は`ui/formatting.py`の`("月", "火", "水", "木", "金", "土", "日")`。上書きは既定と違う値だけなので、`既定に戻す`は上書きの逆の値を`set_workday()`に渡せば削除される)

`src/todoapp/ui/keyboard.py`:

- `SHORTCUT_KEYS`の1文字キーの並びの末尾に`"w"`を足す
- `__init__`の引数`open_settings: Callable[[], None],`の次に`open_workday_settings: Callable[[], None],`を足し、`self._open_workday_settings = open_workday_settings`を保存する
- `elif e.key == "o" ...`の分岐の次に足す

```python
        elif e.key == "w" and self._state.screen is Screen.MAIN and not self._is_dialog_open():
            self._open_workday_settings()
```

`src/todoapp/main.py`:

- `from todoapp.ui.workday_dialog import WorkdayDialog`を読み込む
- `category_summary_dialog = CategorySummaryDialog(...)`の前に`workday_dialog = WorkdayDialog(service, holidays, refresh_all=refresh_all)`を作る
- `settings_dialog.build()`の近くで`workday_dialog.build()`を呼ぶ
- `all_dialogs`に`workday_dialog,`を足す
- `KeyboardController(...)`に`open_workday_settings=workday_dialog.open,`を足す

`src/todoapp/ui/help_dialog.py`の`("o", ...)`の次に足す。

```python
    ("w", "稼働日の設定画面表示(メイン画面のみ。稼働する曜日の既定・日ごとの稼働日/休み・期間でまとめて設定・変更した日の一覧)"),
```

`README.md`のキー一覧の`| \`o\` |`の行の次に足す。

```markdown
| `w` | 稼働日の設定画面表示(メイン画面のみ。稼働する曜日の既定・日ごとの稼働日/休み・期間でまとめて設定・変更した日の一覧) |
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/ui/test_workday_dialog.py test/ui/test_keyboard_controller.py test/ui/test_keyboard.py test/ui/test_help_dialog.py -q`
Expected: PASS

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/ui/workday_dialog.py src/todoapp/ui/keyboard.py src/todoapp/main.py src/todoapp/ui/help_dialog.py README.md test/ui/test_workday_dialog.py test/ui/test_keyboard_controller.py
git commit -m "feat: wキーで開く稼働日の設定画面を足す"
```

---

### Task 4: 集計画面の格子をボタンに置き換える(`ui/work_summary_panel.py`)

**Files:**
- Modify: `src/todoapp/ui/work_summary_panel.py`(引数`open_workday_settings`、格子の削除、ボタン)
- Modify: `src/todoapp/ui/category_summary_dialog.py`(引数の受け渡し)
- Modify: `src/todoapp/main.py`(`CategorySummaryDialog`へ`open_workday_settings=workday_dialog.open`)
- Modify: `test/ui/test_work_summary.py`(`test_clicking_a_day_toggles_workday_and_saves_override`を置き換え)

**Interfaces:**
- Consumes: `WorkdayDialog.open()`(Task 3)
- Produces: `WorkSummaryPanel(service, get_standard_work_hours, get_overtime_target_hours, holidays, open_workday_settings: Callable[[], None])`、`CategorySummaryDialog(..., get_interrupt_kinds, open_workday_settings: Callable[[], None])`。マーカー`open-workday-settings`

- [ ] **Step 1: Write the failing test**

`test/ui/test_work_summary.py`の`test_clicking_a_day_toggles_workday_and_saves_override`を、次のテストに置き換える。

```python
async def test_workday_settings_button_opens_the_dialog_and_closing_refreshes_the_count(
    app_user: User, app_env: AppEnv
) -> None:
    saturday = MON + timedelta(days=5)
    await _open_period(app_user, MON, MON + timedelta(days=6))
    await shows(app_user, "5日")
    assert not _marked(app_user, f"work-day-{saturday.isoformat()}")  # 格子はボタンに置き換えた

    app_user.find(marker="open-workday-settings").click()
    await shows(app_user, "稼働日の設定")
    app_user.find(marker="workweek-5").click()  # 土曜を稼働する曜日に
    click_displayed(app_user, "閉じる")

    await hides(app_user, "稼働日の設定")
    await shows(app_user, "6日")
```

(`click_displayed`・`hides`が`test/ui/test_work_summary.py`の読み込みに無ければ`test.ui.harness`から足す。`_marked`は要素が無いと空のリストを返す既存の補助関数)

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/ui/test_work_summary.py -q -k workday_settings_button`
Expected: FAIL(格子の要素がある、または`open-workday-settings`が見つからない)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/ui/work_summary_panel.py`:

- `__init__`に引数`open_workday_settings: Callable[[], None],`を足して`self._open_workday_settings`に保存する
- `build()`の次の2行を

```python
            with ui.expansion("稼働日を選ぶ").classes("w-full"):
                self._calendar_container = ui.column().classes("w-full gap-2")
```

次に置き換える。

```python
            # 稼働日は専用の設定画面で変える(閉じるとrefresh_all()で集計も描き直す)
            ui.button("稼働日を設定", icon="event", on_click=self._open_workday_settings).props("flat").mark(
                "open-workday-settings"
            )
```

- `refresh()`(166行目付近)の`self._render_calendar(summary)`を削除し、`_render_calendar()`・`_render_day_button()`・`_toggle()`の3つのメソッドを削除する(使わなくなった読み込み`WEEKDAY_LABELS`・`WorkDayRow`などは、mypy・ruffの指摘に合わせて外す)

`src/todoapp/ui/category_summary_dialog.py`の`__init__`に引数`open_workday_settings: Callable[[], None],`を足し、`WorkSummaryPanel(service, get_standard_work_hours, get_overtime_target_hours, holidays, open_workday_settings)`に渡す。

`src/todoapp/main.py`の`CategorySummaryDialog(...)`に`open_workday_settings=workday_dialog.open,`を足す(Task 3で`workday_dialog`を先に作っている)。

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/ui/test_work_summary.py test/ui/test_category_summary_dialog.py test/ui/test_work_summary_panel.py -q`
続けて全体: `uv run pytest -q -n auto` と `uv run mypy src test`
Expected: 全て PASS。新しい文言(`稼働日の設定`・`既定から変えた日`・`休みにしました`など)が既存の画面テストの文字検索に当たって落ちるものが無いこと

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/ui/work_summary_panel.py src/todoapp/ui/category_summary_dialog.py src/todoapp/main.py test/ui/test_work_summary.py
git commit -m "feat: 集計画面の稼働日の格子を、稼働日の設定画面を開くボタンに置き換える"
```

---

### Task 5: ドキュメント

**Files:**
- Modify: `CLAUDE.md`(`### 稼働集計`の`稼働日`の項目、`## データの保存先`)
- Modify: `README.md`(機能一覧)
- Modify: `docs/development.md`(モジュール構成)

- [ ] **Step 1: `CLAUDE.md`を直す**

`### 稼働集計`の、`- \`稼働日\`は既定が平日(土日・祝日を除く)。\`稼働日を選ぶ\`の格子(日のボタン)で日ごとに切り替えられ、...`で始まる項目を、次に置き換える。

```markdown
- `稼働日`は、日ごとの上書き(`workday_overrides`) → 祝日(休み) → 稼働する曜日の既定(`workweek`。既定は月〜金)の順で決まる(`is_workday()`)。設定はメイン画面の`w`キー(ダイアログ表示中は無効)で開く`稼働日の設定`画面(`ui/workday_dialog.py`)で行う。画面は、曜日の既定のトグル(最後の1つは外せない)・カレンダー(`1か月`・`3か月`の切り替えと`◀`・`▶`。開くたびに今月の1か月表示から。日のボタンのクリックで稼働日/休みを切り替え、既定から変えた日はオレンジの枠)・期間でまとめて設定(`開始日`・`終了日`と`稼働日にする`・`休みにする`。`validate_period()`)・既定から変えた日の一覧(`既定に戻す`)からなる。閉じると`refresh_all()`でメインパネル(`稼働日だけ表示`のアイテム)・集計画面へ反映する。集計画面の`稼働集計`タブからは`稼働日を設定`ボタンで開く。上書きは既定と違う日だけを保存し(既定に戻すと削除)、曜日の既定を変えると新しい既定と同じ値になった上書きを削除する(`TodoService.set_workweek()`・`set_workday()`・`set_workday_range()`)。Undoの対象外。祝日データが無い場合は曜日の既定だけで判定する。`workweek`は既定のときは保存しない任意項目のため、スキーマの`version`は上げない(無い・不正・空は月〜金として読む。`parse_workweek()`)
```

`## データの保存先`の`- 日ごとの見積り履歴(\`estimate_history\`)・稼働日の上書き(\`workday_overrides\`)も...`の項目の`稼働日の上書き(\`workday_overrides\`)`を`稼働日の上書き(\`workday_overrides\`)・稼働する曜日の既定(\`workweek\`。月〜金以外のときだけ)`に直す。

`## 設定`の節の直前にある`### 稼働集計`以外で`稼働日を選ぶ`に触れている箇所(`←`・`→`キーの説明など)は、`稼働日の設定`画面に読み替えて直す(`grep -n "稼働日を選ぶ" CLAUDE.md`で確認する)。

- [ ] **Step 2: `README.md`の機能一覧を直す**

`集計画面`の項目の`稼働日はカレンダーで選び直せ、`を`稼働日は`w`キーの稼働日の設定画面(曜日の既定・日ごと・期間でまとめて)で選び直せ、`に直す。`grep -n "稼働日を選ぶ" README.md`で他に触れている箇所があれば合わせる。

- [ ] **Step 3: `docs/development.md`にモジュールを足す**

モジュール構成の`ui/`の一覧(`end_date_dialog.py`などが並ぶ所)に、`workday_dialog.py`: 稼働日の設定画面(`w`キー。曜日の既定・カレンダー・期間でまとめて設定・変更した日の一覧)を足す(`grep -n "end_date_dialog" docs/development.md`で場所を確認する)。

- [ ] **Step 4: 確認**

Run: `uv run pytest -q -n auto && uv run mypy src test`
Expected: PASS

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add CLAUDE.md README.md docs/development.md
git commit -m "docs: 稼働日の設定画面と曜日の既定をCLAUDE.md・README・開発者向け資料に反映する"
```
