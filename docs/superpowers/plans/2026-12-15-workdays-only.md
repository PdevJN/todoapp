# 繰り返しアイテムを稼働日だけ表示する Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 繰り返しアイテムにアイテムごとの`稼働日だけ表示`スイッチを足し、オンのアイテムは稼働日でない日にメインパネル(と`items_due_today()`を通る全ての画面)へ出さない。

**Architecture:** 判定の`is_due_today()`は純粋関数のまま、呼び出し側が求めた「その日が稼働日か」を引数で受け取る。`TodoService`が祝日データを持ち(`set_holidays()`)、`is_workday(day)`と`items_due_today()`の1か所で絞り込む。表示(バッジの`・稼働日`、`次の対象日`)は`ui/formatting.py`と編集フォームで扱う。

**Tech Stack:** Python 3.13、NiceGUI 4.0.0、pytest(`nicegui.testing.User`)、mypy(strict)

**Spec:** `docs/superpowers/specs/2026-12-15-workdays-only-design.md`

## Global Constraints

- 新しい項目は`TodoItem.workdays_only: bool = False`。`True`のときだけ`todos.json`へ保存し、無い・真偽値でない値は`False`として読む。スキーマの`version`は上げない(3のまま)
- 繰り返し以外(`当日`・`未定`)のアイテムは`workdays_only=False`に揃える
- 稼働日の判定は`domain/work_summary.py`の`is_workday(day, overrides, holidays)`(格子の上書き`workday_overrides`が優先、祝日データが無ければ土日だけ除く)
- 対象日が稼働日でない回は出さない(前後へずらさない)。`間隔`は暦日で数える(従来どおり)
- 実行中のアイテムは、従来どおり絞り込みに関わらず表示する
- 編集系のサービスメソッドには`@undoable("操作名")`を付ける。編集フォームの保存は`undo_group("アイテムを編集")`の中で1件のUndoにまとめる
- キー操作は追加しない(`SHORTCUT_KEYS`・ヘルプ・README.mdのキー一覧は変更なし)
- 画面の文言は日本語。スイッチは`稼働日だけ表示`、バッジの接尾辞は`・稼働日`
- テストは`uv run pytest`、型チェックは`uv run mypy src test`(strict)。コミット前にユーザーへ確認する(プロジェクトのルール)

## Review Focus

- 稼働日の格子で**土曜を稼働日にした**日に、オンのアイテムが出ること(祝日・土日の既定より上書きが優先)→ Task 2のテストで固定
- **祝日データが無い**(初回起動でCSV取得に失敗した)とき、土日だけを除いて平日の祝日は出ること → Task 2のテストで固定
- オンのまま**`当日`へ変えて保存**したアイテムが`workdays_only=True`を持ち続けないこと(当日のアイテムが休日に消える)→ Task 2(サービス)・Task 4(画面)のテストで固定
- **実行中のアイテム**が休日の表示でも消えないこと(計測中に行が消えると止められない)→ Task 4のテストで固定
- **間隔1の`毎日`**でオンにしたとき、`次の対象日`(編集フォーム・バッジのツールチップ)が出て休日を飛ばすこと(従来は出さない条件のため漏れやすい)→ Task 3・Task 4のテストで固定

---

### Task 1: 保存データと判定(`domain/models.py`)

**Files:**
- Modify: `src/todoapp/domain/models.py`(`TodoItem`のフィールド・`to_dict()`・`from_dict()`、`is_due_today()`、`next_due_dates()`)
- Test: `test/domain/test_workdays_only.py`(新規)

**Interfaces:**
- Produces:
  - `TodoItem.workdays_only: bool = False`
  - `is_due_today(item: TodoItem, today: date, is_workday: bool = True) -> bool`
  - `next_due_dates(item: TodoItem, start: date, count: int, is_workday: Callable[[date], bool] | None = None) -> list[date]`

- [ ] **Step 1: Write the failing test**

`test/domain/test_workdays_only.py`を作る。

```python
"""繰り返しアイテムを稼働日だけ表示する(判定と保存)。"""

from __future__ import annotations

from datetime import date

import pytest

from todoapp.domain.models import ScheduleType, TodoItem, is_due_today, next_due_dates

SAT = date(2026, 12, 19)  # 土曜
SUN = date(2026, 12, 20)
MON = date(2026, 12, 21)


def _weekday_only(day: date) -> bool:
    return day.weekday() < 5


def _item(schedule_type: ScheduleType = ScheduleType.DAILY, anchor: date = date(2026, 12, 1), **kwargs: object) -> TodoItem:
    return TodoItem(name="x", schedule_type=schedule_type, anchor_date=anchor, **kwargs)  # type: ignore[arg-type]


# --- 保存 ---------------------------------------------------------------------------------


def test_workdays_only_is_saved_only_when_on() -> None:
    assert "workdays_only" not in _item().to_dict()
    assert _item(workdays_only=True).to_dict()["workdays_only"] is True


def test_workdays_only_round_trips() -> None:
    assert TodoItem.from_dict(_item(workdays_only=True).to_dict()).workdays_only is True


@pytest.mark.parametrize("bad", [None, "true", 1, "yes"])
def test_missing_or_invalid_workdays_only_is_read_as_off(bad: object) -> None:
    data = _item().to_dict()
    if bad is not None:
        data["workdays_only"] = bad

    assert TodoItem.from_dict(data).workdays_only is False


# --- 判定 ---------------------------------------------------------------------------------


def test_on_item_is_not_due_on_a_non_workday() -> None:
    item = _item(workdays_only=True)

    assert is_due_today(item, SAT, is_workday=False) is False
    assert is_due_today(item, MON, is_workday=True) is True


def test_off_item_ignores_the_workday() -> None:
    assert is_due_today(_item(), SAT, is_workday=False) is True


def test_default_is_workday_keeps_the_old_result() -> None:
    assert is_due_today(_item(workdays_only=True), SAT) is True


def test_one_time_and_undecided_are_unchanged() -> None:
    one_time = _item(ScheduleType.ONE_TIME, SAT, workdays_only=True)
    undecided = _item(ScheduleType.UNDECIDED, SAT, workdays_only=True)

    assert is_due_today(one_time, SAT, is_workday=False) is True  # 当日は対象外(保存時にFalseへ揃えるが、判定でも見ない)
    assert is_due_today(undecided, SAT, is_workday=True) is False


def test_every_other_day_counts_calendar_days_and_skips_the_holiday_hit() -> None:
    # 基準日12/17(木)から隔日: 12/17・19(土)・21(月)…。土曜の回は出さず、次は暦日どおり月曜
    item = _item(ScheduleType.DAILY, date(2026, 12, 17), interval=2, workdays_only=True)

    assert is_due_today(item, SAT, is_workday=False) is False
    assert is_due_today(item, date(2026, 12, 20), is_workday=False) is False
    assert is_due_today(item, MON, is_workday=True) is True


def test_monthly_on_a_saturday_is_not_moved() -> None:
    # 毎月19日。2026-12-19は土曜なので出さず、前後(18日・21日)にもずらさない
    item = _item(ScheduleType.MONTHLY, date(2026, 11, 19), workdays_only=True)

    assert is_due_today(item, SAT, is_workday=False) is False
    assert is_due_today(item, date(2026, 12, 18), is_workday=True) is False
    assert is_due_today(item, MON, is_workday=True) is False


# --- 次の対象日 -----------------------------------------------------------------------------


def test_next_due_dates_skips_non_workdays() -> None:
    item = _item(workdays_only=True)

    assert next_due_dates(item, date(2026, 12, 18), 3, _weekday_only) == [date(2026, 12, 18), MON, date(2026, 12, 22)]


def test_next_due_dates_without_a_predicate_treats_every_day_as_a_workday() -> None:
    item = _item(workdays_only=True)

    assert next_due_dates(item, date(2026, 12, 18), 2) == [date(2026, 12, 18), SAT]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/domain/test_workdays_only.py -q`
Expected: FAIL(`TypeError: TodoItem.__init__() got an unexpected keyword argument 'workdays_only'`など)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/domain/models.py`の`TodoItem`に、`nth_weekday`の次へフィールドを足す。

```python
    nth_weekday: NthWeekday | None = None  # 月次の「第N曜日」指定。未設定は基準日と同じ日付
    workdays_only: bool = False  # 稼働日だけ表示する(繰り返しのアイテムのみ有効)。Trueのときだけ保存する
```

`to_dict()`の`nth_weekday`の保存の後に足す。

```python
        if self.nth_weekday is not None:
            data["nth_weekday"] = self.nth_weekday.to_dict()
        if self.workdays_only:
            data["workdays_only"] = True
        return data
```

`from_dict()`の`nth_weekday=...`の次に足す。

```python
            nth_weekday=NthWeekday.from_dict(data.get("nth_weekday")),
            workdays_only=data.get("workdays_only") is True,
```

`is_due_today()`を次のように変える(先頭の判定に1行足すだけ。以降は従来どおり)。

```python
def is_due_today(item: TodoItem, today: date, is_workday: bool = True) -> bool:
    """`today`が実行対象日か。`is_workday`は呼び出し側が求めた`today`の稼働日判定(稼働日だけ表示のアイテムで使う)。"""
    if item.schedule_type is ScheduleType.UNDECIDED or has_ended(item, today):
        return False
    if item.schedule_type is ScheduleType.ONE_TIME:
        return today == item.anchor_date
    if item.workdays_only and not is_workday:
        return False  # 稼働日でない回は出さない(前後へずらさない)
    if item.schedule_type is ScheduleType.DAILY and item.interval == 1:
        return True  # 間隔1の毎日は基準日を使わない
    ...  # ここから下は変更しない
```

`next_due_dates()`を次のように変える。`Callable`は`collections.abc`から読み込む(既に読み込んでいなければ`from collections.abc import Callable`を足す)。

```python
def next_due_dates(
    item: TodoItem, start: date, count: int, is_workday: Callable[[date], bool] | None = None
) -> list[date]:
    """`start`(当日を含む)以降の対象日を、近い順に最大`count`件返す(編集フォームの確認表示用)。

    `is_workday`が`None`なら、全ての日を稼働日として扱う。
    """
    result: list[date] = []
    for offset in range(NEXT_DUE_SEARCH_DAYS):
        day = start + timedelta(days=offset)
        if is_due_today(item, day, is_workday(day) if is_workday is not None else True):
            result.append(day)
            if len(result) == count:
                break
    return result
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/domain/test_workdays_only.py test/domain/test_recurrence.py test/domain/test_models.py -q`
Expected: PASS

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/domain/models.py test/domain/test_workdays_only.py
git commit -m "feat: 繰り返しアイテムの稼働日だけ表示の項目と判定を足す"
```

---

### Task 2: サービスと祝日データの受け渡し(`domain/service.py`・`main.py`)

**Files:**
- Modify: `src/todoapp/domain/service.py`(`__init__`、`items_due_today()`、新規`set_holidays()`・`is_workday()`・`set_item_workdays_only()`)
- Modify: `src/todoapp/main.py`(`build_app_ui()`の祝日読み込みの直後と`_refresh_holidays()`)
- Test: `test/domain/test_workdays_only.py`(追記)

**Interfaces:**
- Consumes: `is_due_today(item, today, is_workday)`(Task 1)、`TodoItem.workdays_only`
- Produces:
  - `TodoService.set_holidays(holidays: Mapping[date, str]) -> None`
  - `TodoService.is_workday(day: date) -> bool`
  - `TodoService.set_item_workdays_only(item_id: str, workdays_only: bool) -> None`(`@undoable("稼働日だけ表示の設定")`)

- [ ] **Step 1: Write the failing test**

`test/domain/test_workdays_only.py`の末尾に足す。

```python
# --- サービス -----------------------------------------------------------------------------


def _service_with(*items: TodoItem):  # type: ignore[no-untyped-def]
    from test.domain.test_service import _service

    service, _, _ = _service()
    for item in items:
        service._data.items.append(item)  # 判定だけを見るため直接入れる
    return service


def test_items_due_today_hides_on_items_on_weekends() -> None:
    on = _item(workdays_only=True)
    off = _item()
    service = _service_with(on, off)

    assert service.items_due_today(SAT) == [off]
    assert service.items_due_today(MON) == [on, off]


def test_holidays_are_not_workdays_after_set_holidays() -> None:
    on = _item(workdays_only=True)
    service = _service_with(on)
    holiday = date(2026, 12, 22)  # 火曜を祝日にする

    assert service.items_due_today(holiday) == [on]  # 祝日データが無い間は土日だけ除く
    service.set_holidays({holiday: "テストの日"})
    assert service.items_due_today(holiday) == []
    assert service.is_workday(holiday) is False


def test_workday_override_wins_over_the_weekend() -> None:
    on = _item(workdays_only=True)
    service = _service_with(on)
    service.set_workday(SAT, True, {})  # 格子で土曜を稼働日にする

    assert service.items_due_today(SAT) == [on]
    service.set_workday(MON, False, {})  # 平日をオフにする
    assert service.items_due_today(MON) == []


def test_set_item_workdays_only_saves_and_undoes() -> None:
    from test.domain.test_service import _service

    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, date(2026, 12, 1))

    service.set_item_workdays_only(item.id, True)

    assert item.workdays_only is True
    service.undo()
    assert service.items[0].workdays_only is False


def test_set_item_workdays_only_is_off_for_non_repeating_items() -> None:
    from test.domain.test_service import _service

    service, _, _ = _service()
    one_time = service.add_item("当日", ScheduleType.ONE_TIME, date(2026, 12, 1))

    service.set_item_workdays_only(one_time.id, True)

    assert one_time.workdays_only is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/domain/test_workdays_only.py -q`
Expected: FAIL(`AttributeError: 'TodoService' object has no attribute 'set_holidays'`など。`test_items_due_today_hides_on_items_on_weekends`は土曜にも出てしまい失敗する)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/domain/service.py`の`TodoService.__init__`の最後に足す(祝日データ。未設定の間は空で、土日だけを除く)。

```python
        self._holidays: Mapping[date, str] = {}
```

`workday_overrides`のプロパティの近く(`next_workday()`の前後)に足す。`is_workday`は既に`domain/work_summary.py`から読み込まれている関数を使う(メソッド名と同じなので、メソッドの中ではモジュールの関数として呼ぶ)。

```python
    def set_holidays(self, holidays: Mapping[date, str]) -> None:
        """稼働日の判定に使う祝日データを持たせる。画面を開くときと、祝日の手動更新の後に渡す。"""
        self._holidays = holidays

    def is_workday(self, day: date) -> bool:
        """稼働日か(格子の上書き・祝日を含む)。祝日データが無ければ土日だけを除く。"""
        return is_workday(day, self._data.workday_overrides, self._holidays)
```

`items_due_today()`を変える。

```python
    def items_due_today(self, today: date, done_filter: DoneFilter = DoneFilter.ALL) -> list[TodoItem]:
        workday = self.is_workday(today)
        return [
            item
            for item in self._data.items
            if is_due_today(item, today, workday) and matches_done_filter(item, today, done_filter)
        ]
```

`set_item_recurrence()`の次に足す。

```python
    @undoable("稼働日だけ表示の設定")
    def set_item_workdays_only(self, item_id: str, workdays_only: bool) -> None:
        """稼働日だけ表示するかを設定する。繰り返し以外のアイテムは持たない(Falseにする)。"""
        item = self._find_item(item_id)
        item.workdays_only = workdays_only and item.schedule_type in REPEATING_SCHEDULES
        self._save()
```

`src/todoapp/main.py`の`build_app_ui()`で、祝日の読み込みと初回取得の後(`if not holidays: ... _refresh_holidays()`の直後)に足す。

```python
    if not holidays:
        # (既存のコメント)
        _refresh_holidays()
    service.set_holidays(holidays)
```

`_refresh_holidays()`は`holidays`を`clear()`・`update()`で書き換えるが、共有のサービスが別の画面の辞書を持っている場合もあるため、成功した後にも渡し直す。

```python
        holidays.clear()
        holidays.update(fetched)
        holiday_repository.save(holidays)
        service.set_holidays(holidays)
        return True
```

(`_refresh_holidays()`は`service`の定義より後で呼ばれるので、そのまま参照できる。`service`が`build_app_ui()`の先頭で決まっていることを確認する)

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/domain -q && uv run pytest test/ui/test_app_smoke.py test/test_main.py -q`
Expected: PASS

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/domain/service.py src/todoapp/main.py test/domain/test_workdays_only.py
git commit -m "feat: 稼働日だけ表示のアイテムを、稼働日でない日の実行対象から外す"
```

---

### Task 3: バッジの文言と`次の対象日`のツールチップ(`ui/formatting.py`)

**Files:**
- Modify: `src/todoapp/ui/formatting.py`(`schedule_label()`・`next_due_text()`)
- Modify: `src/todoapp/ui/main_view.py:554`(`next_due_text(item, today)`の呼び出し)
- Modify: `src/todoapp/ui/list_view.py:301`(同上)
- Test: `test/ui/test_recurrence_ui.py`(追記)

**Interfaces:**
- Consumes: `next_due_dates(item, start, count, is_workday)`(Task 1)、`TodoService.is_workday(day)`(Task 2)
- Produces:
  - `schedule_label(item: TodoItem) -> str`(`workdays_only`なら末尾に`・稼働日`)
  - `next_due_text(item: TodoItem, today: date, is_workday: Callable[[date], bool] | None = None) -> str | None`

- [ ] **Step 1: Write the failing test**

`test/ui/test_recurrence_ui.py`の末尾に足す。

```python
# --- 稼働日だけ表示 -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        (TodoItem(name="x", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 1), workdays_only=True), "毎日・稼働日"),
        (TodoItem(name="x", schedule_type=ScheduleType.WEEKLY, anchor_date=date(2026, 12, 1), interval=2, workdays_only=True), "隔週・稼働日"),
        (
            TodoItem(
                name="x", schedule_type=ScheduleType.MONTHLY, anchor_date=date(2026, 12, 1), interval=2,
                nth_weekday=NthWeekday(2, 2), workdays_only=True,
            ),
            "2か月おき 第2水曜・稼働日",
        ),
    ],
)
def test_schedule_label_marks_workdays_only(item: TodoItem, expected: str) -> None:
    assert schedule_label(item) == expected


def test_next_due_text_skips_non_workdays_even_for_plain_daily() -> None:
    from todoapp.ui.formatting import next_due_text

    item = TodoItem(name="x", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 1), workdays_only=True)

    text = next_due_text(item, date(2026, 12, 18), lambda day: day.weekday() < 5)

    assert text == "次の対象日: 12/18(金)・12/21(月)・12/22(火)"


async def test_main_panel_badge_shows_the_workdays_suffix(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY, workdays_only=True)], workday_overrides={date.today(): True})

    await app_user.open("/")

    await shows(app_user, "毎日・稼働日")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/ui/test_recurrence_ui.py -q -k "workdays or non_workdays"`
Expected: FAIL(`'毎日' == '毎日・稼働日'`など)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/ui/formatting.py`の`schedule_label()`を、従来の文言を作る部分と接尾辞を付ける部分に分ける。

```python
def schedule_label(item: TodoItem) -> str:
    """スケジュールのバッジ・列の文言。間隔1・日付指定は従来どおり(毎日・週次・月次)。稼働日だけ表示は`・稼働日`を付ける。"""
    label = _recurrence_label(item)
    return f"{label}・稼働日" if item.workdays_only and item.schedule_type in REPEATING_SCHEDULES else label


def _recurrence_label(item: TodoItem) -> str:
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

`next_due_text()`を変える(`Callable`は`from collections.abc import Callable`で読み込む)。

```python
def next_due_text(
    item: TodoItem, today: date, is_workday: Callable[[date], bool] | None = None
) -> str | None:
    """スケジュールのバッジのマウスオーバー用。繰り返し以外と、間隔1の毎日(常に対象)は出さない。

    稼働日だけ表示の間隔1の毎日は、毎日ではなくなるため出す(休日は`is_workday`で飛ばす)。
    """
    if item.schedule_type not in REPEATING_SCHEDULES:
        return None
    if item.schedule_type is ScheduleType.DAILY and item.interval < 2 and not item.workdays_only:
        return None
    return format_next_dates(next_due_dates(item, today, 3, is_workday))
```

`src/todoapp/ui/main_view.py`(554行目付近)の呼び出しを変える。

```python
                next_due = next_due_text(item, today, self._service.is_workday)
```

`src/todoapp/ui/list_view.py`(301行目付近)の呼び出しを変える。

```python
                    "schedule_tip": next_due_text(item, today, self._service.is_workday) or "",
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/ui/test_recurrence_ui.py test/ui/test_formatting.py -q`
Expected: PASS

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/ui/formatting.py src/todoapp/ui/main_view.py src/todoapp/ui/list_view.py test/ui/test_recurrence_ui.py
git commit -m "feat: 稼働日だけ表示のアイテムのバッジに・稼働日を付け、次の対象日で休日を飛ばす"
```

---

### Task 4: 編集フォームのスイッチと、メインパネルでの表示(`ui/edit_dialog.py`)

**Files:**
- Modify: `src/todoapp/ui/edit_dialog.py`(`build()`の`_end_date_input`の次、`open_for()`、`_update_anchor_visibility()`、`_update_next_dates()`、`_save()`)
- Test: `test/ui/test_workdays_only_ui.py`(新規)

**Interfaces:**
- Consumes: `TodoService.set_item_workdays_only()`・`TodoService.is_workday()`(Task 2)、`next_due_dates(..., is_workday)`(Task 1)
- Produces: マーカー`edit-workdays-only`のスイッチ(`ui.switch`)

- [ ] **Step 1: Write the failing test**

`test/ui/test_workdays_only_ui.py`を作る。今日を休日にするには、格子の上書き(`workday_overrides={date.today(): False}`)で、実際の曜日に関わらず稼働日でない日にする。

```python
"""稼働日だけ表示(編集フォームのスイッチ・メインパネルでの表示)。"""

from datetime import date, timedelta

from nicegui.testing import User

from test.ui.harness import AppEnv, _wait_until, click_displayed, click_row, hides, make_item, minutes_ago, press, set_value, shows
from todoapp.domain.models import ExecutionRecord, ScheduleType


def _is_shown(user: User, marker: str) -> bool:
    try:
        return len(user.find(marker=marker).elements) == 1
    except AssertionError:
        return False


def _next_dates_text(user: User) -> str:
    [label] = user.find(marker="edit-next-dates").elements
    return str(getattr(label, "text", ""))


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


async def test_switch_is_shown_only_for_repeating_schedules(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)], workday_overrides={date.today(): True})
    await _open_edit(app_user, "メール確認")
    assert _is_shown(app_user, "edit-workdays-only")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)

    assert not _is_shown(app_user, "edit-workdays-only")


async def test_saving_the_switch_is_one_undo_step(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)], workday_overrides={date.today(): True})
    await _open_edit(app_user, "メール確認")
    set_value(app_user, "edit-workdays-only", True)
    set_value(app_user, "edit-interval", 2)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    saved = app_env.todos().items[0]
    assert (saved.interval, saved.workdays_only) == (2, True)

    await press(app_user, "z", ctrl=True)

    await _wait_until(lambda: app_env.todos().items[0].interval == 1, "取り消されません")
    assert app_env.todos().items[0].workdays_only is False  # 間隔と同じ1回のUndoで戻る


async def test_switching_to_one_time_turns_it_off_on_save(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY, workdays_only=True)], workday_overrides={date.today(): True})
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].workdays_only is False


async def test_plain_daily_shows_the_next_dates_when_the_switch_is_on(app_user: User, app_env: AppEnv) -> None:
    tomorrow = date.today() + timedelta(days=1)
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY)], workday_overrides={tomorrow: False})
    await _open_edit(app_user, "メール確認")
    assert not _is_shown(app_user, "edit-next-dates")

    set_value(app_user, "edit-workdays-only", True)

    assert _is_shown(app_user, "edit-next-dates")
    assert tomorrow.strftime("%m/%d") not in _next_dates_text(app_user)  # 稼働日でない明日は飛ばす


async def test_main_panel_hides_on_items_on_a_non_workday(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[make_item("メール確認", ScheduleType.DAILY, workdays_only=True), make_item("家事", ScheduleType.DAILY)],
        workday_overrides={date.today(): False},
    )

    await app_user.open("/")

    await shows(app_user, "家事")
    await app_user.should_not_see("メール確認")


async def test_running_item_stays_visible_on_a_non_workday(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY, workdays_only=True)
    app_env.seed(
        items=[item],
        records=[ExecutionRecord(item_id=item.id, item_name=item.name, start_time=minutes_ago(1))],
        workday_overrides={date.today(): False},
    )

    await app_user.open("/")

    await shows(app_user, "メール確認")
```

(名前の入力欄にはマーカーが無いため、1件のUndoの確認は`間隔`(`edit-interval`)と一緒に保存して行う。`press(app_user, "z", ctrl=True)`・`_wait_until`は`test/ui/test_divider_ui.py`と同じ使い方。記録の開始は、0:00を跨いでも揺れないよう`harness.minutes_ago()`を使う)

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest test/ui/test_workdays_only_ui.py -q`
Expected: スイッチのテストは FAIL(`edit-workdays-only`が見つからない)。メインパネルの2件はTask 2で既に通る(回帰の固定として残す)

- [ ] **Step 3: Write minimal implementation**

`src/todoapp/ui/edit_dialog.py`の`build()`で、`_end_date_input`の定義の直後に足す。

```python
            # 稼働日でない日(土日祝・格子でオフにした日)は出さない。繰り返しのときだけ出し、当日・未定では隠す
            self._workdays_only_switch = ui.switch("稼働日だけ表示").mark("edit-workdays-only")
            self._workdays_only_switch.on_value_change(self._update_next_dates)
```

`open_for()`で、`self._interval_input.value = item.interval`の近くに足す。

```python
        self._workdays_only_switch.value = item.workdays_only
```

`_update_anchor_visibility()`で、`self._end_date_input.set_visibility(repeating)`の次に足す。

```python
        self._workdays_only_switch.set_visibility(repeating)
```

`_update_next_dates()`を変える(間隔1の毎日でもスイッチがオンなら出し、休日を飛ばす。間隔1の毎日は基準日を使わないため、基準日の欄が空・不正でも今日で代える)。

```python
    def _update_next_dates(self) -> None:
        """入力中の繰り返し設定で、次の対象日(直近3件)を表示する。毎日・間隔1(稼働日だけ表示でない)や当日・未定では出さない。"""
        schedule = ScheduleType(self._schedule_select.value)
        interval = self._interval_value()
        workdays_only = bool(self._workdays_only_switch.value)
        if schedule not in REPEATING_SCHEDULES or (
            schedule is ScheduleType.DAILY and interval < 2 and not workdays_only
        ):
            self._next_dates_label.set_visibility(False)
            return
        try:
            anchor = (
                date.fromisoformat(self._anchor_input.value)
                if self._uses_anchor(schedule, interval)
                else date.today()
            )
            end_date = date.fromisoformat(self._end_date_input.value) if self._end_date_input.value else None
        except ValueError:
            self._next_dates_label.set_visibility(False)
            return
        nth_weekday = (
            NthWeekday(int(self._nth_select.value), int(self._nth_weekday_select.value))
            if schedule is ScheduleType.MONTHLY and self._month_mode_select.value == "nth"
            else None
        )
        preview = TodoItem(
            name="",
            schedule_type=schedule,
            anchor_date=anchor,
            interval=interval,
            nth_weekday=nth_weekday,
            end_date=end_date,
            workdays_only=workdays_only,
        )
        self._next_dates_label.set_text(
            format_next_dates(next_due_dates(preview, date.today(), 3, self._service.is_workday))
        )
        self._next_dates_label.set_visibility(True)
```

`build()`の中で`_update_next_dates`が`_workdays_only_switch`より前に呼ばれないことを確認する(スイッチの定義は`_next_dates_label`より前に置くので、`build()`中の値変更で呼ばれても属性はある。呼ばれる可能性がある場合は、スイッチの定義を`_schedule_select`の`on_value_change`登録より前に移す)。

`_save()`の`undo_group`の中で、`set_item_recurrence`の次に足す。

```python
            self._service.set_item_recurrence(self._item_id, interval, nth_weekday)
            self._service.set_item_workdays_only(self._item_id, bool(self._workdays_only_switch.value))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest test/ui/test_workdays_only_ui.py test/ui/test_recurrence_ui.py test/ui/test_end_date.py test/ui/test_divider_ui.py -q`
Expected: PASS

続けて全体: `uv run pytest -q -n auto` と `uv run mypy src test`
Expected: 全て PASS。文言`稼働日だけ表示`・`・稼働日`が既存の画面テストの文字検索(`shows`・`should_not_see`)に当たって落ちるものが無いこと(落ちたら、そのテストの検索語を完全一致の確認に変えるか、文言の衝突を報告する)

- [ ] **Step 5: Commit**(ユーザーに確認してから)

```bash
git add src/todoapp/ui/edit_dialog.py test/ui/test_workdays_only_ui.py
git commit -m "feat: 編集フォームに稼働日だけ表示のスイッチを足す"
```

---

### Task 5: ドキュメント

**Files:**
- Modify: `CLAUDE.md`(`### アイテムとスケジュール`の`終了日`の項目の次)
- Modify: `README.md:35`(`繰り返しの間隔`の項目)

- [ ] **Step 1: `CLAUDE.md`に追記する**

`- 繰り返し(\`毎日\`・\`週次\`・\`月次\`)のアイテムには、任意で\`終了日\`...`の項目の次に、次の1項目を足す。

```markdown
- 繰り返し(`毎日`・`週次`・`月次`)のアイテムは、編集フォームの`稼働日だけ表示`スイッチ(`TodoItem.workdays_only`。既定はオフ)で、稼働日でない日(土日祝・`稼働日を選ぶ`の格子でオフにした日)にメインパネルへ出さないようにできる。対象日が稼働日でない回は出さず、前後の稼働日へずらさない。`間隔`は従来どおり暦日で数える。稼働日の判定は`is_workday()`(格子の上書きが優先、祝日データが無ければ土日だけ除く)で、`TodoService`が祝日データを持ち(`set_holidays()`。画面を開くときと祝日の手動更新の後に渡す)、`is_workday(day)`と`items_due_today()`の1か所で絞り込む(`本日の見積り`の合計・終了予定・見積りなし・割り込みの候補にも効く)。判定は`is_due_today(item, day, is_workday)`、設定は`TodoService.set_item_workdays_only()`(Undoの対象。繰り返し以外はFalseにする。保存は名前などの変更と1件のUndoにまとめる)。スケジュールのバッジは`毎日・稼働日`のように表し、`次の対象日`(編集フォーム・バッジのツールチップ)は休日を飛ばす(間隔1の`毎日`でもオンなら出す)。実行中のアイテムは従来どおり表示する。`True`のときだけ保存する任意項目のため、スキーマの`version`は上げない
```

- [ ] **Step 2: `README.md`に1文足す**

35行目の`繰り返しの間隔`の項目の末尾に足す。

```markdown
。`稼働日だけ表示`をオンにすると、土日祝や休みにした日はメインパネルに出さない
```

(元の文末が`)`で終わっているので、`)`の後ろに`。`から続ける)

- [ ] **Step 3: 確認**

Run: `uv run pytest -q -n auto && uv run mypy src test`
Expected: PASS

- [ ] **Step 4: Commit**(ユーザーに確認してから)

```bash
git add CLAUDE.md README.md
git commit -m "docs: 稼働日だけ表示の仕様をCLAUDE.md・READMEに追記する"
```
