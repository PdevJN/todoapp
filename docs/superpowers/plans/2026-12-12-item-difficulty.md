# アイテムの難易度 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** アイテムに`難易度`(易・中・難・未設定)を付け、バッジ表示・編集一覧の絞り込み・集計画面の`アイテム別`の列と`難易度別`タブ(表・円グラフ)で、見積りと実績のズレを振り返れるようにする。

**Architecture:** `domain/models.py`に`Difficulty`と`TodoItem.difficulty`(任意項目・スキーマ`version`は3のまま)を足す。集計は`TodoService.difficulty_summaries()`に集約し、UIは既存の`グループ別`タブ・バッジ・絞り込みと同じ作りに揃える。設定は編集フォームのセレクトだけで、フォームの保存と1件のUndoにまとめる。

**Tech Stack:** Python 3.13、NiceGUI(Quasar・ECharts)、pytest、mypy(strict)、uv

**Spec:** `docs/superpowers/specs/2026-12-12-item-difficulty-design.md`

## Global Constraints

- 難易度は`易`(`easy`)・`中`(`normal`)・`難`(`hard`)の3段階と未設定(`None`)。保存値は英語の文字列
- 保存データのスキーマ`version`は上げない。未設定は`difficulty`キーを書かない。無い・不明な値は未設定として読む
- バッジ色(Quasar名): `易`=`light-blue`・`中`=`light-green`・`難`=`red`。円グラフ用の16進: `#03a9f4`・`#8bc34a`・`#f44336`。未設定のバッジは出さず、円グラフではグレー(`UNCATEGORIZED_COLOR`)
- 型ヒントは全ての関数に付け、`uv run mypy src test`を通す(strict)
- コメントは多くても3行以内
- キー操作は追加しない(`SHORTCUT_KEYS`・ヘルプのキー一覧は変更しない)
- `難易度別`の`累積合計`は全アイテム、`GAP`は見積りがあるアイテムだけの`累積 − 見積り`の和
- テストは`uv run pytest -q -n 4`、型は`uv run mypy src test`。コミットはユーザーに確認してから行う(このプロジェクトの決まり)

## Review Focus

- 既存の`todos.json`(`difficulty`キーが無い)を読んでも落ちず、全て未設定になる → Task 1のテスト
- `difficulty`に不正な値(`"x"`・数値・`null`)が入っていても読み込みが落ちない → Task 1のテスト
- 見積りが1件も無い難易度の`見積り合計`・`GAP`は`-`(0にしない) → Task 2のテスト
- 見積り未設定のアイテムが混ざる難易度で、`累積合計`には入り`GAP`には入らない → Task 2のテスト
- 難易度ごとの累積が全て0のとき、円グラフは空表示になる → Task 5のテスト
- 難易度を変えたあとのUndoで元に戻る(編集フォームの保存は1件) → Task 3のテスト

---

## File Structure

| ファイル | 役割 |
|---|---|
| `src/todoapp/domain/models.py` | `Difficulty`・表示名・色・`TodoItem.difficulty`・読み書き |
| `src/todoapp/domain/service.py` | `set_items_difficulty()`・`DifficultySummary`・`difficulty_summaries()`・`ItemGapRow.difficulty`・累積計算の共通化 |
| `src/todoapp/ui/edit_dialog.py` | 編集フォームの`難易度`セレクト |
| `src/todoapp/ui/main_view.py` | メインパネルのバッジ |
| `src/todoapp/ui/list_view.py` | 編集一覧のバッジ・`難易度`の絞り込み |
| `src/todoapp/ui/category_summary_dialog.py` | `アイテム別`の列・`難易度別`タブ・円グラフ |
| `README.md`・`CLAUDE.md` | 仕様の反映 |

---

### Task 1: 難易度のデータモデルと読み書き

**Files:**
- Modify: `src/todoapp/domain/models.py`(`ScheduleType`の近く、`TodoItem`)
- Test: `test/domain/test_difficulty.py`(新規)

**Interfaces:**
- Produces:
  - `class Difficulty(str, Enum)`: `EASY="easy"`・`NORMAL="normal"`・`HARD="hard"`
  - `DIFFICULTY_LABELS: dict[Difficulty, str]`(`易`・`中`・`難`)、`DIFFICULTY_UNSET_LABEL = "未設定"`
  - `DIFFICULTY_COLORS: dict[Difficulty, str]`(Quasar名)、`DIFFICULTY_CHART_COLORS: dict[Difficulty, str]`(16進)
  - `TodoItem.difficulty: Difficulty | None = None`

- [ ] **Step 1: 失敗するテストを書く**

`test/domain/test_difficulty.py`:

```python
from datetime import date

from todoapp.domain.models import (
    DIFFICULTY_CHART_COLORS,
    DIFFICULTY_COLORS,
    DIFFICULTY_LABELS,
    Difficulty,
    ScheduleType,
    TodoItem,
)


def _item(**kwargs: object) -> TodoItem:
    return TodoItem(name="a", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 12), **kwargs)  # type: ignore[arg-type]


def test_labels_and_colors_cover_every_difficulty() -> None:
    assert {d: DIFFICULTY_LABELS[d] for d in Difficulty} == {
        Difficulty.EASY: "易",
        Difficulty.NORMAL: "中",
        Difficulty.HARD: "難",
    }
    assert set(DIFFICULTY_COLORS) == set(Difficulty) == set(DIFFICULTY_CHART_COLORS)


def test_difficulty_round_trips_through_dict() -> None:
    item = _item(difficulty=Difficulty.HARD)

    data = item.to_dict()

    assert data["difficulty"] == "hard"
    assert TodoItem.from_dict(data).difficulty is Difficulty.HARD


def test_unset_difficulty_is_not_written() -> None:
    assert "difficulty" not in _item().to_dict()


def test_legacy_data_without_difficulty_reads_as_unset() -> None:
    data = _item().to_dict()
    data.pop("difficulty", None)

    assert TodoItem.from_dict(data).difficulty is None


def test_invalid_difficulty_values_read_as_unset() -> None:
    for invalid in ("x", 3, None, [], {}):
        data = _item().to_dict()
        data["difficulty"] = invalid
        assert TodoItem.from_dict(data).difficulty is None
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_difficulty.py -q`
Expected: FAIL(`ImportError: cannot import name 'Difficulty'`)

- [ ] **Step 3: 実装する**

`src/todoapp/domain/models.py`の`class ScheduleType`の直後(別のクラスの前)に追加:

```python
class Difficulty(str, Enum):
    EASY = "easy"
    NORMAL = "normal"
    HARD = "hard"


DIFFICULTY_LABELS = {Difficulty.EASY: "易", Difficulty.NORMAL: "中", Difficulty.HARD: "難"}
DIFFICULTY_UNSET_LABEL = "未設定"
# バッジ(Quasarの色名)と円グラフ(16進)の色。易=水色、中=薄緑色、難=赤色
DIFFICULTY_COLORS = {Difficulty.EASY: "light-blue", Difficulty.NORMAL: "light-green", Difficulty.HARD: "red"}
DIFFICULTY_CHART_COLORS = {Difficulty.EASY: "#03a9f4", Difficulty.NORMAL: "#8bc34a", Difficulty.HARD: "#f44336"}


def parse_difficulty(value: object) -> Difficulty | None:
    """保存値を難易度にする。無い・不明な値は未設定(`None`)。"""
    try:
        return Difficulty(value)
    except ValueError:
        return None
```

`TodoItem`の`end_date`の次の行(`links`の前)にフィールドを追加:

```python
    difficulty: Difficulty | None = None  # 難易度(未設定は`None`)。見積りと実績の振り返りに使う
```

`to_dict`を、辞書を変数に受けてから返す形に変え、未設定のときは書かない:

```python
    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            ...既存のキーをそのまま...
            "links": [link.to_dict() for link in self.links],
        }
        if self.difficulty is not None:
            data["difficulty"] = self.difficulty.value
        return data
```

`from_dict`の`TodoItem(...)`に、`end_date=...`の次の行として追加:

```python
            difficulty=parse_difficulty(data.get("difficulty")),
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain/test_difficulty.py -q && uv run mypy src test | tail -1`
Expected: `5 passed`、`Success: no issues found`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp/domain/models.py test/domain/test_difficulty.py
git commit -m "feat: アイテムに難易度(易・中・難)を持たせる"
```

---

### Task 2: サービス(設定・集計・アイテム別の行)

**Files:**
- Modify: `src/todoapp/domain/service.py`(`ItemGapRow`、`group_summaries`の累積計算、`set_items_group`の近く、`item_gap_rows`)
- Test: `test/domain/test_difficulty.py`(追記)

**Interfaces:**
- Consumes: Task 1の`Difficulty`
- Produces:
  - `TodoService.set_items_difficulty(item_ids: Iterable[str], difficulty: Difficulty | None) -> None`(`@undoable("難易度の設定")`)
  - `class DifficultySummary(NamedTuple)`: `difficulty: Difficulty | None`・`item_count: int`・`estimate_seconds: int | None`・`cumulative_seconds: float`・`gap_seconds: float | None`・`estimated_count: int`
  - `TodoService.difficulty_summaries() -> list[DifficultySummary]`(順序: 易・中・難・未設定)
  - `ItemGapRow.difficulty: Difficulty | None = None`(末尾)
  - `TodoService._cumulative_by_item() -> dict[str, float]`

- [ ] **Step 1: 失敗するテストを書く**

`test/domain/test_difficulty.py`に追記(先頭のimportも足す):

```python
from datetime import datetime, timedelta

from todoapp.domain.models import AppData, ExecutionRecord
from todoapp.domain.service import TodoService

TODAY = date(2026, 12, 12)


class _Repository:
    def load(self) -> AppData:
        return AppData(items=[], records=[])

    def save(self, data: AppData) -> None:
        pass


def _service() -> TodoService:
    return TodoService(_Repository(), clock=lambda: datetime(2026, 12, 12, 12, 0, 0))


def _add(service: TodoService, name: str, estimate: float = 0.0, difficulty: Difficulty | None = None) -> TodoItem:
    item = service.add_item(name, ScheduleType.ONE_TIME, TODAY, estimate_hours=estimate)
    service.set_items_difficulty([item.id], difficulty)
    return item


def _spend(service: TodoService, item: TodoItem, hours: float, *, running: bool = False) -> None:
    start = datetime(2026, 12, 12, 0, 0, 0)
    end = None if running else start + timedelta(hours=hours)
    service.records.append(ExecutionRecord(item_id=item.id, item_name=item.name, start_time=start, end_time=end))


def test_set_items_difficulty_is_undoable() -> None:
    service = _service()
    a = _add(service, "A")

    service.set_items_difficulty([a.id, "missing"], Difficulty.HARD)
    assert a.difficulty is Difficulty.HARD

    service.undo()
    assert service.items[0].difficulty is None  # Undoはアイテムを置き換えるため、`a`ではなく現在の一覧を見る


def test_difficulty_summaries_are_ordered_and_include_empty_rows() -> None:
    summaries = _service().difficulty_summaries()

    assert [s.difficulty for s in summaries] == [Difficulty.EASY, Difficulty.NORMAL, Difficulty.HARD, None]
    assert all(s.item_count == 0 and s.estimate_seconds is None and s.gap_seconds is None for s in summaries)


def test_difficulty_summary_totals_and_gap() -> None:
    service = _service()
    a = _add(service, "A", estimate=2.0, difficulty=Difficulty.HARD)  # 3時間使った(+1時間)
    b = _add(service, "B", estimate=1.0, difficulty=Difficulty.HARD)  # 30分使った(-30分)
    c = _add(service, "C", difficulty=Difficulty.HARD)  # 見積りなし、1時間使った
    _spend(service, a, 3)
    _spend(service, b, 0.5)
    _spend(service, c, 1)

    hard = next(s for s in service.difficulty_summaries() if s.difficulty is Difficulty.HARD)

    assert hard.item_count == 3
    assert hard.estimate_seconds == 3 * 3600
    assert hard.cumulative_seconds == 4.5 * 3600  # 見積り未設定のCも含む
    assert hard.gap_seconds == (3.5 - 3) * 3600  # 見積りのあるA・Bだけ: 累積3.5h − 見積り3h
    assert hard.estimated_count == 2


def test_difficulty_without_any_estimate_has_no_gap_but_has_cumulative() -> None:
    service = _service()
    a = _add(service, "A", difficulty=Difficulty.EASY)
    _spend(service, a, 2)

    easy = service.difficulty_summaries()[0]

    assert (easy.estimate_seconds, easy.gap_seconds, easy.estimated_count) == (None, None, 0)
    assert easy.cumulative_seconds == 2 * 3600


def test_difficulty_summary_counts_unset_items_and_running_records() -> None:
    service = _service()
    a = _add(service, "A", estimate=1.0)
    _spend(service, a, 0, running=True)  # 実行中: 0:00〜12:00の12時間

    unset = service.difficulty_summaries()[3]

    assert unset.difficulty is None
    assert unset.item_count == 1
    assert unset.cumulative_seconds == 12 * 3600


def test_item_gap_rows_carry_the_difficulty() -> None:
    service = _service()
    a = _add(service, "A", estimate=1.0, difficulty=Difficulty.NORMAL)

    [row] = service.item_gap_rows(TODAY)

    assert row.name == a.name
    assert row.difficulty is Difficulty.NORMAL
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_difficulty.py -q`
Expected: FAIL(`AttributeError: ... set_items_difficulty`)

- [ ] **Step 3: 実装する**

`domain/service.py`:

1. importに`Difficulty`を足す。
2. `ItemGapRow`の末尾に`difficulty: Difficulty | None = None`を足す。
3. `DifficultySummary`を`GroupSummary`の近くに定義:

```python
class DifficultySummary(NamedTuple):
    """難易度ごとの集計1行分。`gap_seconds`は見積りがあるアイテムだけの累積−見積り(1件も無ければ`None`)。"""

    difficulty: Difficulty | None
    item_count: int
    estimate_seconds: int | None
    cumulative_seconds: float
    gap_seconds: float | None
    estimated_count: int
```

4. `group_summaries()`の先頭の累積計算を共通化する。`group_summaries`内の
`now = self._clock()`〜`cumulative[...] = ...`のループを削り、次のメソッドを足して`cumulative = self._cumulative_by_item()`に置き換える:

```python
    def _cumulative_by_item(self) -> dict[str, float]:
        """アイテムごとの累積経過時間(全期間。実行中の分を含む)。"""
        now = self._clock()
        cumulative: dict[str, float] = {}
        for record in self._data.records:
            cumulative[record.item_id] = cumulative.get(record.item_id, 0.0) + record.elapsed_seconds(now)
        return cumulative
```

5. `set_items_group`の後ろに追加:

```python
    @undoable("難易度の設定")
    def set_items_difficulty(self, item_ids: Iterable[str], difficulty: Difficulty | None) -> None:
        ids = set(item_ids)
        for item in self._data.items:
            if item.id in ids:
                item.difficulty = difficulty
        self._save()

    def difficulty_summaries(self) -> list[DifficultySummary]:
        """難易度(易・中・難・未設定)ごとの合計。累積は全アイテム、GAPは見積りがあるアイテムだけで数える。"""
        cumulative = self._cumulative_by_item()
        summaries: list[DifficultySummary] = []
        for difficulty in (Difficulty.EASY, Difficulty.NORMAL, Difficulty.HARD, None):
            members = [item for item in self._data.items if item.difficulty is difficulty]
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
```

6. `item_gap_rows`の`ItemGapRow(...)`のうち、`item`がある2か所(`estimate > 0`の分と`else`の分)の末尾に`difficulty=item.difficulty`を足す。`item is None`の行は変更しない。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain -q && uv run mypy src test | tail -1`
Expected: 全て通る、`Success`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp/domain/service.py test/domain/test_difficulty.py
git commit -m "feat: 難易度の設定と難易度ごとの集計をサービスに加える"
```

---

### Task 3: 編集フォームの`難易度`

**Files:**
- Modify: `src/todoapp/ui/edit_dialog.py`(セレクトの追加・読み込み・保存)
- Test: `test/ui/test_difficulty_ui.py`(新規)

**Interfaces:**
- Consumes: Task 2の`set_items_difficulty`、Task 1の`Difficulty`・`DIFFICULTY_LABELS`・`DIFFICULTY_UNSET_LABEL`
- Produces: マーカー`edit-difficulty`のセレクト(値は`None`・`"easy"`・`"normal"`・`"hard"`)

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_difficulty_ui.py`:

```python
"""難易度の設定(編集フォーム)・バッジ・絞り込み・集計画面。"""

from typing import Any, cast

from nicegui import ui
from nicegui.testing import User

from test.ui.harness import AppEnv, _wait_until, click_displayed, click_row, hides, make_item, press, set_value, shows
from todoapp.domain.models import Difficulty, ScheduleType


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


async def test_edit_form_sets_and_clears_the_difficulty(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")])
    await _open_edit(app_user, "画面A")
    [select] = app_user.find(marker="edit-difficulty").elements
    assert cast(Any, select).value is None

    set_value(app_user, "edit-difficulty", "hard")
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].difficulty is Difficulty.HARD

    await _open_edit_again(app_user, "画面A")
    [select] = app_user.find(marker="edit-difficulty").elements
    assert cast(Any, select).value == "hard"
    set_value(app_user, "edit-difficulty", None)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].difficulty is None


async def _open_edit_again(app_user: User, name: str) -> None:
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


async def test_saving_the_form_with_a_difficulty_is_one_undo_step(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")])
    await _open_edit(app_user, "画面A")
    set_value(app_user, "edit-difficulty", "easy")
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].difficulty is Difficulty.EASY

    await press(app_user, "z", ctrl=True)

    await _wait_until(lambda: app_env.todos().items[0].difficulty is None, "取り消されません")
```

(`click_row`・`press`のシグネチャは`test/ui/harness.py`を確認すること。`press(user, "z", ctrl=True)`は、既存のUndoテスト(`test/ui/test_undo*.py`)の呼び方に合わせる。メタキーが必要なら`meta=True`にする。)

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_difficulty_ui.py -q`
Expected: FAIL(`edit-difficulty`が見つからない)

- [ ] **Step 3: 実装する**

`ui/edit_dialog.py`:

1. importに`DIFFICULTY_LABELS`・`DIFFICULTY_UNSET_LABEL`・`Difficulty`を足す。
2. グループの行(`with ui.row()... self._group_select ...`)の直後、`self._link_editor.build()`の前に追加:

```python
            self._difficulty_select = (
                ui.select(
                    {None: DIFFICULTY_UNSET_LABEL, **{d.value: label for d, label in DIFFICULTY_LABELS.items()}},
                    label="難易度",
                    value=None,
                )
                .classes("w-full")
                .mark("edit-difficulty")
            )
```

3. `open_for`の`self._set_group_options(item.group_id)`の次の行に追加:

```python
        self._difficulty_select.value = item.difficulty.value if item.difficulty is not None else None
```

4. `_save`の`self._service.set_items_group([self._item_id], group_id)`の次の行に追加:

```python
            self._service.set_items_difficulty([self._item_id], Difficulty(self._difficulty_select.value) if self._difficulty_select.value else None)
```

(長ければ、`difficulty_value = self._difficulty_select.value`を`with`の前で取り、`Difficulty(difficulty_value) if difficulty_value else None`にする。)

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_difficulty_ui.py -q && uv run mypy src test | tail -1`
Expected: 2 passed、`Success`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp/ui/edit_dialog.py test/ui/test_difficulty_ui.py
git commit -m "feat: アイテム編集フォームで難易度を設定できるようにする"
```

---

### Task 4: バッジ(メインパネル・編集一覧)と編集一覧の絞り込み

**Files:**
- Modify: `src/todoapp/ui/main_view.py`(グループのバッジの直後)
- Modify: `src/todoapp/ui/list_view.py`(絞り込みの追加、行データ、バッジのテンプレート)
- Test: `test/ui/test_difficulty_ui.py`(追記)

**Interfaces:**
- Consumes: Task 1の`DIFFICULTY_LABELS`・`DIFFICULTY_COLORS`
- Produces: 編集一覧の行に`difficulty_label`(未設定は`""`)・`difficulty_color`、マーカー`list-difficulty-filter`のセレクト(値: `"__all__"`・`"__none__"`・`"easy"`・`"normal"`・`"hard"`)

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_difficulty_ui.py`に追記:

```python
def _list_table(user: User) -> ui.table:
    [table] = [t for t in user.find(kind=ui.table).elements if any(c["name"] == "end" for c in t.columns)]
    return table


async def _open_list(user: User) -> ui.table:
    await user.open("/")
    await press(user, "Escape")
    await shows(user, "編集一覧")
    return _list_table(user)


async def test_main_panel_shows_the_difficulty_badge_with_tooltip(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("難しい作業", difficulty=Difficulty.HARD), make_item("未設定の作業")])

    await app_user.open("/")

    await shows(app_user, "難しい作業")
    tooltips = [t.text for t in app_user.find(kind=ui.tooltip).elements]
    assert "難易度: 難" in tooltips
    assert sum(1 for t in tooltips if t.startswith("難易度:")) == 1  # 未設定はバッジを出さない


async def test_list_rows_carry_the_difficulty_label_and_color(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("A", difficulty=Difficulty.EASY), make_item("B")])
    table = await _open_list(app_user)

    rows = {r["name"]: r for r in table.rows}

    assert (rows["A"]["difficulty_label"], rows["A"]["difficulty_color"]) == ("易", "light-blue")
    assert rows["B"]["difficulty_label"] == ""


async def test_list_difficulty_filter_narrows_the_list(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[
            make_item("A", ScheduleType.ONE_TIME, difficulty=Difficulty.EASY),
            make_item("B", ScheduleType.ONE_TIME, difficulty=Difficulty.HARD),
            make_item("C", ScheduleType.ONE_TIME),
        ]
    )
    table = await _open_list(app_user)
    assert {r["name"] for r in table.rows} == {"A", "B", "C"}

    set_value(app_user, "list-difficulty-filter", "hard")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"B"}, "難で絞り込まれません")

    set_value(app_user, "list-difficulty-filter", "__none__")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"C"}, "未設定で絞り込まれません")

    set_value(app_user, "list-difficulty-filter", "__all__")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A", "B", "C"}, "絞り込みを解除できません")
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_difficulty_ui.py -q`
Expected: FAIL(新しい3件)

- [ ] **Step 3: 実装する**

`ui/main_view.py`: importに`DIFFICULTY_COLORS`・`DIFFICULTY_LABELS`を足し、グループのバッジの`if summary is not None:`ブロックの直後(`skipped = is_skipped(...)`の前)に追加:

```python
            if item.difficulty is not None:
                with ui.badge(DIFFICULTY_LABELS[item.difficulty]).props(f"color={DIFFICULTY_COLORS[item.difficulty]}"):
                    ui.tooltip(f"難易度: {DIFFICULTY_LABELS[item.difficulty]}")
```

`ui/list_view.py`:

1. importに`DIFFICULTY_COLORS`・`DIFFICULTY_LABELS`・`DIFFICULTY_UNSET_LABEL`を足し、定数を追加:

```python
_DIFFICULTY_ALL = "__all__"
_DIFFICULTY_NONE = "__none__"
_DIFFICULTY_OPTIONS = {
    _DIFFICULTY_ALL: "すべて",
    _DIFFICULTY_NONE: DIFFICULTY_UNSET_LABEL,
    **{d.value: label for d, label in DIFFICULTY_LABELS.items()},
}
```

2. グループの絞り込み(`self._group_filter.on_value_change(self.render.refresh)`)の直後に追加:

```python
                self._difficulty_filter = (
                    ui.select(_DIFFICULTY_OPTIONS, label="難易度", value=_DIFFICULTY_ALL)
                    .classes("w-32")
                    .mark("list-difficulty-filter")
                )
                self._difficulty_filter.on_value_change(self.render.refresh)
```

3. `render`の行の絞り込み(グループの`continue`の後、`cumulative = ...`の前)に追加:

```python
            difficulty_filter = self._difficulty_filter.value
            item_difficulty = item.difficulty.value if item.difficulty is not None else _DIFFICULTY_NONE
            if difficulty_filter != _DIFFICULTY_ALL and item_difficulty != difficulty_filter:
                continue
```

(`difficulty_filter`の取得はループの外に出してよい。)

4. 行の辞書に追加(`"group_color"`の次):

```python
                    "difficulty_label": DIFFICULTY_LABELS[item.difficulty] if item.difficulty is not None else "",
                    "difficulty_color": DIFFICULTY_COLORS[item.difficulty] if item.difficulty is not None else "grey",
```

5. アイテム名列のテンプレートの、グループの`<q-badge v-if="props.row.group_label" ...>...</q-badge>`の直後に追加:

```html
                        <q-badge v-if="props.row.difficulty_label" :color="props.row.difficulty_color">
                            {{ props.row.difficulty_label }}
                            <q-tooltip>難易度: {{ props.row.difficulty_label }}</q-tooltip>
                        </q-badge>
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest -q -n 4 && uv run mypy src test | tail -1`
Expected: 全て通る、`Success`(他のテストが、絞り込みの追加で壊れていないことも確認する)

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp/ui/main_view.py src/todoapp/ui/list_view.py test/ui/test_difficulty_ui.py
git commit -m "feat: 難易度のバッジ表示と編集一覧の絞り込みを加える"
```

---

### Task 5: 集計画面(`アイテム別`の列・`難易度別`タブ・円グラフ)

**Files:**
- Modify: `src/todoapp/ui/category_summary_dialog.py`
- Test: `test/ui/test_category_summary_dialog.py`(追記)

**Interfaces:**
- Consumes: Task 2の`DifficultySummary`・`difficulty_summaries()`・`ItemGapRow.difficulty`、Task 1の定数、`format_gap`・`gap_background`・`format_duration`(`ui/formatting.py`)
- Produces: `difficulty_pie_data(summaries: list[DifficultySummary]) -> list[dict[str, Any]]`(モジュール関数)、タブ`難易度別`

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_category_summary_dialog.py`のimportに`Difficulty`・`DifficultySummary`・`difficulty_pie_data`を足して追記:

```python
def test_difficulty_pie_data_uses_accumulated_seconds_and_difficulty_colors() -> None:
    summaries = [
        DifficultySummary(Difficulty.EASY, 2, 3600, 1800.0, -1800.0, 1),
        DifficultySummary(Difficulty.NORMAL, 0, None, 0.0, None, 0),
        DifficultySummary(Difficulty.HARD, 1, None, 7200.0, None, 0),
        DifficultySummary(None, 3, None, 600.0, None, 0),
    ]

    data = difficulty_pie_data(summaries)

    assert [d["name"] for d in data] == ["易", "難", "未設定"]  # 0秒の難易度は含めない
    assert [d["value"] for d in data] == [1800.0, 7200.0, 600.0]
    assert data[0]["itemStyle"] == {"color": "#03a9f4"}
    assert data[2]["itemStyle"] == {"color": UNCATEGORIZED_COLOR}
    assert data[0]["tooltip"] == "易  累積 00:30:00・2件 / GAP -00:30:00"
    assert data[1]["tooltip"] == "難  累積 02:00:00・1件 / GAP -"


def test_difficulty_pie_data_is_empty_without_accumulated_time() -> None:
    assert difficulty_pie_data([DifficultySummary(Difficulty.EASY, 1, None, 0.0, None, 0)]) == []


async def test_difficulty_tab_shows_totals_per_difficulty(app_user: User, app_env: AppEnv) -> None:
    easy = make_item("易しい", ScheduleType.ONE_TIME, estimate_hours=1.0, difficulty=Difficulty.EASY)
    app_env.seed(items=[easy, make_item("難しい", ScheduleType.ONE_TIME, difficulty=Difficulty.HARD)])
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")

    select_tab(app_user, "難易度別")

    await shows(app_user, "未設定")
    await shows(app_user, "01:00:00")  # 易の見積り合計


async def test_item_tab_shows_the_difficulty_column(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("難しい", ScheduleType.ONE_TIME, difficulty=Difficulty.HARD)])
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")
    select_tab(app_user, "アイテム別")

    await shows(app_user, "難易度")
```

(`難しい`のアイテムが`アイテム別`に出るのは、本日の対象のため。`ONE_TIME`の基準日が今日(`make_item`の既定)であること。上の「難易度別」テストの`01:00:00`が他の表示と重ならないことを確認し、重なる場合は見積りを`3.0`にして`03:00:00`で確かめる。)

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_category_summary_dialog.py -q`
Expected: FAIL(`ImportError: ... difficulty_pie_data`)

- [ ] **Step 3: 実装する**

`ui/category_summary_dialog.py`:

1. import: `from todoapp.domain.models import DIFFICULTY_CHART_COLORS, DIFFICULTY_COLORS, DIFFICULTY_LABELS, DIFFICULTY_UNSET_LABEL, Category`、`from todoapp.domain.service import DifficultySummary, GroupSummary, ItemGapRow, TodoService`。定数 `_TAB_DIFFICULTY = "難易度別"` を`_TAB_GROUP`の次に追加。

2. `group_pie_data`の後ろに関数を追加:

```python
def difficulty_pie_data(summaries: list[DifficultySummary]) -> list[dict[str, Any]]:
    """難易度ごとの累積合計(秒。全アイテム)を円グラフの系列データにする。0秒の難易度は除外し、色は難易度の色(未設定はグレー)。"""
    data: list[dict[str, Any]] = []
    for s in summaries:
        if s.cumulative_seconds <= 0:
            continue
        name = DIFFICULTY_LABELS[s.difficulty] if s.difficulty is not None else DIFFICULTY_UNSET_LABEL
        color = DIFFICULTY_CHART_COLORS[s.difficulty] if s.difficulty is not None else UNCATEGORIZED_COLOR
        data.append(
            {
                "name": name,
                "value": s.cumulative_seconds,
                "itemStyle": {"color": color},
                "tooltip": f"{name}  累積 {format_duration(s.cumulative_seconds)}・{s.item_count}件 / GAP {format_gap(s.gap_seconds)}",
            }
        )
    return data
```

3. `__init__`と`open()`の`_pie_visible`の辞書に`_TAB_DIFFICULTY: False`を足す。

4. `build()`: タブに`self.difficulty_tab = ui.tab(_TAB_DIFFICULTY)`を`group_tab`の次に足し、パネルを`group_tab`のパネルの次(`work_tab`の前)に足す:

```python
                with ui.tab_panel(self.difficulty_tab).classes("p-0 gap-2"):
                    self.difficulty_pie_container, self.difficulty_pie_chart, self.difficulty_pie_empty_label = (
                        self._build_pie(_GAP_TOOLTIP_FORMATTER, "累積のある難易度がありません")
                    )
                    self.difficulty_container = ui.column().classes("w-full gap-0")
```

5. `refresh()`の`self._refresh_groups(...)`の次に`self._refresh_difficulties(self._service.difficulty_summaries())`。`_apply_pie_visibility`に`self.difficulty_pie_container.set_visibility(self._pie_visible[_TAB_DIFFICULTY])`を足す。

6. メソッドを追加:

```python
    def _refresh_difficulties(self, summaries: list[DifficultySummary]) -> None:
        self._update_pie(self.difficulty_pie_chart, self.difficulty_pie_empty_label, difficulty_pie_data(summaries))
        self.difficulty_container.clear()
        with self.difficulty_container:
            with ui.row().classes(f"{_ITEM_ROW_CLASSES} text-xs text-gray-500 font-bold"):
                ui.label("難易度").classes("col")
                for label in ("件数", "見積り合計", "累積合計"):
                    ui.label(label).classes(_ITEM_NUMBER_CLASSES)
                with ui.label("GAP").classes("w-36 text-right font-mono px-1"):
                    ui.tooltip("見積りがあるアイテムだけの 累積 − 見積り の和(見積り未設定は含めない)")
            for summary in summaries:
                self._render_difficulty_row(summary)

    def _render_difficulty_row(self, summary: DifficultySummary) -> None:
        with ui.row().classes(_ITEM_ROW_CLASSES):
            with ui.row().classes("col items-center no-wrap gap-0"):
                if summary.difficulty is not None:
                    ui.badge(DIFFICULTY_LABELS[summary.difficulty]).props(f"color={DIFFICULTY_COLORS[summary.difficulty]}")
                else:
                    ui.label(DIFFICULTY_UNSET_LABEL).classes("text-gray-500")
            ui.label(str(summary.item_count)).classes(_ITEM_NUMBER_CLASSES)
            ui.label(_format_optional(summary.estimate_seconds)).classes(_ITEM_NUMBER_CLASSES)
            ui.label(format_duration(summary.cumulative_seconds)).classes(_ITEM_NUMBER_CLASSES)
            gap_text = format_gap(summary.gap_seconds)
            if summary.gap_seconds is not None:
                gap_text += f" ({summary.estimated_count}件)"
            gap_label = ui.label(gap_text).classes("w-36 text-right font-mono px-1 rounded")
            if summary.gap_seconds is not None:
                with gap_label:
                    ui.tooltip(f"見積りがあるアイテム {summary.estimated_count}件の 累積 − 見積り")
            background = gap_background(summary.gap_seconds, summary.estimate_seconds)
            if background is not None:
                gap_label.style(f"background: {background}")
```

7. `アイテム別`: `_render_item_header`の`ui.label("アイテム名").classes("col")`の次に`ui.label("難易度").classes("w-12 text-center")`、`_render_item_row`の名前ラベルの次に:

```python
            label = DIFFICULTY_LABELS[row.difficulty] if row.difficulty is not None else "-"
            ui.label(label).classes("w-12 text-center")
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest -q -n 4 && uv run mypy src test | tail -1`
Expected: 全て通る、`Success`

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add src/todoapp/ui/category_summary_dialog.py test/ui/test_category_summary_dialog.py
git commit -m "feat: 集計画面に難易度別タブとアイテム別の難易度列を加える"
```

---

### Task 6: 仕様の反映と最終確認

**Files:**
- Modify: `CLAUDE.md`・`README.md`

- [ ] **Step 1: `CLAUDE.md`に`## 難易度`の節を足す**

`## グループ機能`の節の後ろ(`## カテゴリ機能`の前)に、`docs/superpowers/specs/2026-12-12-item-difficulty-design.md`の「目的と使い方」「データ」「設定」「表示」「`難易度別`タブ」「円グラフ」の要点を、他の節と同じ文体(`である`調ではなく箇条書き・`キー名`はバッククォート)で書く。`## データの保存先`の`アイテム(...)`の括弧に`難易度`を足し、`スキーマversionは3のまま`と明記する。

- [ ] **Step 2: `README.md`の機能一覧に`難易度`の項目を足す**

`**グループ**`の項目の次に、1項目で: `**難易度**: アイテムに易・中・難を付けられる(編集フォーム)。バッジ表示と編集一覧の絞り込みに加え、集計画面の難易度別タブ(件数・見積り合計・累積合計・GAP・円グラフ)とアイテム別の列で、見積りと実績のズレを難易度ごとに振り返れる`。

- [ ] **Step 3: 全体の確認**

Run: `uv run pytest -q -n 4 && uv run mypy src test | tail -1`
Expected: 全て通る、`Success`

- [ ] **Step 4: 手動確認をユーザーに依頼する**(GUIの確認はユーザーが行う決まり)

確認項目: ①編集フォームで難易度を設定・解除できる ②メインパネル・編集一覧にバッジが出る ③編集一覧の絞り込み ④集計画面の`難易度別`タブ(表・円グラフ・GAPの色・マウスオーバー)と`アイテム別`の列 ⑤Undoで戻る

- [ ] **Step 5: コミット**(ユーザーの確認後)

```bash
git add CLAUDE.md README.md
git commit -m "docs: アイテムの難易度を仕様・READMEに反映する"
```
