# アイテムのグループ機能 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** カテゴリとは独立した`グループ`(名前・色・並び順)をアイテムに1つだけ割り当て、グループ単位の見積り合計・累積合計・残りを、グループ一覧・メインパネル・編集一覧・集計画面で確認できるようにする。

**Architecture:** `domain/models.py`に`Group`と`TodoItem.group_id`を足し、`TodoService`にカテゴリと同じ形のグループ操作(`@undoable`)と、合計を計算する`group_summaries()`を足す。UIはカテゴリ一覧・編集・選択ダイアログの作りを踏襲した`ui/group_*.py`を追加し、キー操作は`Shift+G`(一覧)と`a`(割り当て)を`KeyboardController`へ足す。

**Tech Stack:** Python 3.13、NiceGUI 4、pytest(NiceGUIの`User`シミュレーション)、mypy、uv

**Spec:** `docs/superpowers/specs/2026-12-11-item-group-design.md`

## Global Constraints

- すべての関数に型引数・戻り値の型ヒントを付ける(mypy `src`が通ること)。コメントは3行以内
- 画面の文言は日本語。スキーマの`version`は3のまま(`group_id`・`groups`は任意項目で、無ければ未設定・空リストとして読む)
- 入力欄は前後の空白を除いた値を保存時に検証し、問題があれば警告を表示して保存せず、ダイアログは開いたままにする。入力欄には`maxlength`を設定する。`グループ名`は最大30文字・空不可・制御文字禁止(`has_control_chars()`)・重複不可
- `TodoService`の編集系メソッドには`@undoable("操作名")`を付ける(実行・記録の操作には付けない)。画面側で検証してからサービスを呼ぶ(サービス自体は検証しない)
- キー操作を足すときは`ui/keyboard.py`の`SHORTCUT_KEYS`・`ui/help_dialog.py`・`README.md`のキー一覧を更新する(`test/ui/test_keyboard.py`が登録漏れを検出する)
- 合計の計算: `見積り合計`=見積りが設定されたアイテムの見積りの和、`累積合計`=全アイテム(見積り未設定を含む)の累積経過時間の和、`残り`=`見積り合計 − 累積合計`(マイナスは超過、赤)。見積りが1件も無いグループの`見積り合計`・`残り`は`-`。`本日の見積り`は使わない。完了済み・スキップ中・終了日を過ぎたアイテムも含める。削除済みアイテムの記録は含めない
- **このプロジェクトではコミット前に必ずユーザーに確認を取る**(各タスクの`Commit`ステップの前に、変更内容を示して確認すること)。GUIの動作確認は、ユーザーが手動で行うことを優先する
- テストは`uv run pytest`、型は`uv run mypy src`で実行する

## Review Focus

1. 保存データの`group_id`が、存在しないグループ(削除済み・手編集)を指す: 表示・集計で落ちず、グループなしとして扱う(`group_for_item()`が`None`を返し、`group_summaries()`に含まれない)
2. 見積りも記録も無いグループ(0件・0秒): `見積り合計`・`残り`は`-`、円グラフには含めず、0除算や`None`の演算で落ちない
3. グループ名の変更で、自分自身の名前との重複を誤検出しない(`exclude_id`)。同名・前後空白だけ違う名前・31文字・制御文字は保存されない
4. グループの削除をUndoで戻すと、属していたアイテムの`group_id`も戻る。Undoで無くなったグループが選択から外れる(存在しない選択のまま`e`・`DEL`で`KeyError`にならない)
5. 実行中のアイテムを含むグループ: 累積合計は実行中の分を含み、超過件数も実行中の累積で判定する

---

## File Structure

| ファイル | 役割 |
|---|---|
| `src/todoapp/domain/models.py` (変更) | `Group`・`GROUP_NAME_MAX_LENGTH`・`validate_group_name()`・`TodoItem.group_id`・`AppData.groups` |
| `src/todoapp/repository/json_repository.py` (変更) | `groups`の読み書き |
| `src/todoapp/domain/undo.py` (変更) | `Snapshot.groups` |
| `src/todoapp/domain/service.py` (変更) | グループ操作・`GroupSummary`・`group_summaries()` |
| `src/todoapp/ui/formatting.py` (変更) | 合計の表示文言 |
| `src/todoapp/ui/app_state.py` (変更) | グループの選択状態・`prune_selection` |
| `src/todoapp/ui/group_list_dialog.py` (新規) | グループ一覧(`Shift+G`) |
| `src/todoapp/ui/group_edit_dialog.py` (新規) | グループの編集(名前・色・削除) |
| `src/todoapp/ui/group_pick_dialog.py` (新規) | `a`キーの割り当てダイアログ |
| `src/todoapp/ui/keyboard.py` / `src/todoapp/main.py` (変更) | キー操作と配線 |
| `src/todoapp/ui/edit_dialog.py` / `main_view.py` / `list_view.py` / `category_summary_dialog.py` (変更) | 編集フォームのセレクト・バッジ・絞り込み・集計タブ |
| `test/domain/test_groups.py` (新規) ほか | 各タスクのテスト |

---

### Task 1: Group モデル・`group_id`・保存

**Files:**
- Modify: `src/todoapp/domain/models.py`(`CATEGORY_COLORS`の後・`TodoItem`・`AppData`)
- Modify: `src/todoapp/repository/json_repository.py`
- Create: `test/domain/test_group_models.py`
- Modify: `test/repository/test_json_repository.py`(末尾へ追記)

**Interfaces:**
- Produces: `Group(name: str, color: str = CATEGORY_COLORS[0], id: str)`、`Group.to_dict()`/`Group.from_dict()`、`GROUP_NAME_MAX_LENGTH = 30`、`validate_group_name(name: str) -> str | None`、`TodoItem.group_id: str | None`、`AppData.groups: list[Group]`

- [ ] **Step 1: 失敗するテストを書く**

`test/domain/test_group_models.py`:

```python
from datetime import date

from todoapp.domain.models import CATEGORY_COLORS, GROUP_NAME_MAX_LENGTH, Group, ScheduleType, TodoItem, validate_group_name


def test_group_round_trips_through_dict() -> None:
    group = Group(name="テスト設計", color="teal")
    assert Group.from_dict(group.to_dict()) == group


def test_group_default_color_is_the_first_category_color() -> None:
    assert Group(name="A").color == CATEGORY_COLORS[0]


def test_group_from_dict_fills_missing_color_and_id() -> None:
    group = Group.from_dict({"name": "A"})
    assert group.color == CATEGORY_COLORS[0]
    assert group.id


def test_item_group_id_round_trips_and_defaults_to_none() -> None:
    item = TodoItem(name="A", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 1), group_id="g1")
    assert TodoItem.from_dict(item.to_dict()).group_id == "g1"
    legacy = item.to_dict()
    del legacy["group_id"]
    assert TodoItem.from_dict(legacy).group_id is None


def test_validate_group_name() -> None:
    assert validate_group_name("テスト設計") is None
    assert validate_group_name("あ" * GROUP_NAME_MAX_LENGTH) is None
    assert validate_group_name("") == "グループ名を入力してください"
    assert validate_group_name("あ" * (GROUP_NAME_MAX_LENGTH + 1)) == f"グループ名は{GROUP_NAME_MAX_LENGTH}文字以内で入力してください"
    assert validate_group_name("a\tb") == "グループ名に制御文字は使えません"
    assert validate_group_name("a\u200bb") == "グループ名に制御文字は使えません"  # ゼロ幅スペース(Cf)
```

`test/repository/test_json_repository.py`の末尾へ追記(先頭のimportに`Group`が無ければ`from todoapp.domain.models import Group`を足す。ファイル内の既存の書き方に合わせて`tmp_path`を使う):

```python
def test_groups_and_item_group_id_are_saved_and_loaded(tmp_path: Path) -> None:
    repository = JsonTodoRepository(tmp_path / "todos.json")
    group = Group(name="テスト設計", color="blue")
    item = TodoItem(name="ログイン画面", schedule_type=ScheduleType.ONE_TIME, anchor_date=date(2026, 12, 1), group_id=group.id)
    repository.save(AppData(items=[item], records=[], groups=[group]))

    loaded = repository.load()

    assert loaded.groups == [group]
    assert loaded.items[0].group_id == group.id


def test_file_without_groups_loads_as_empty_groups(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    path.write_text('{"version": 3, "items": [], "records": []}', encoding="utf-8")

    assert JsonTodoRepository(path).load().groups == []
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_group_models.py test/repository/test_json_repository.py -q`
Expected: FAIL(`ImportError: cannot import name 'Group'`)

- [ ] **Step 3: 実装する**

`models.py`: `CATEGORY_NAME_MAX_LENGTH`の並びに`GROUP_NAME_MAX_LENGTH = 30`を足す。`Category`クラスの直後に追加:

```python
@dataclass
class Group:
    name: str
    color: str = CATEGORY_COLORS[0]
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "color": self.color}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Group:
        return Group(
            id=data.get("id") or uuid.uuid4().hex,
            name=data["name"],
            color=data.get("color") or CATEGORY_COLORS[0],
        )
```

`validate_category_fields()`の直前に追加:

```python
def validate_group_name(name: str) -> str | None:
    """グループ名を検証する。問題があればその内容(表示用メッセージ)を、無ければNoneを返す。呼び出し側で前後の空白を除いた値を渡す。"""
    if not name:
        return "グループ名を入力してください"
    if has_control_chars(name):
        return "グループ名に制御文字は使えません"
    if len(name) > GROUP_NAME_MAX_LENGTH:
        return f"グループ名は{GROUP_NAME_MAX_LENGTH}文字以内で入力してください"
    return None
```

`TodoItem`の`category_id`の次の行に`group_id: str | None = None  # 所属するグループ(1つだけ。未設定はグループなし)`を足し、`to_dict`に`"group_id": self.group_id,`(`"category_id"`の次)、`from_dict`の`TodoItem(...)`に`group_id=data.get("group_id"),`(`category_id=`の次)を足す。`AppData`に`groups: list[Group] = field(default_factory=list)`を`link_templates`の次へ足す。

`json_repository.py`: importに`Group`を足し、`_read()`の`link_templates = ...`の次に`groups = [Group.from_dict(group) for group in raw.get("groups", [])]`、`AppData(...)`に`groups=groups,`、`save()`のpayloadに`"groups": [group.to_dict() for group in data.groups],`(`"categories"`の次)を足す。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain/test_group_models.py test/repository/test_json_repository.py -q && uv run mypy src`
Expected: PASS

- [ ] **Step 5: Commit(ユーザーに確認してから)**

```bash
git add src/todoapp/domain/models.py src/todoapp/repository/json_repository.py test/domain/test_group_models.py test/repository/test_json_repository.py
git commit -m "feat: グループのモデルと保存を追加する

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: サービスのグループ操作・合計・Undo

**Files:**
- Modify: `src/todoapp/domain/undo.py`(`Snapshot`)
- Modify: `src/todoapp/domain/service.py`
- Create: `test/domain/test_groups.py`

**Interfaces:**
- Consumes: Task 1の`Group`・`TodoItem.group_id`・`AppData.groups`
- Produces(すべて`TodoService`):
  - `groups -> list[Group]`
  - `is_group_name_taken(name: str, exclude_id: str | None = None) -> bool`
  - `add_group(name: str) -> Group` / `edit_group(group_id: str, *, name: str, color: str) -> None` / `move_group_to(group_id: str, target_id: str) -> None`
  - `group_item_count(group_ids: Iterable[str]) -> int` / `delete_groups(group_ids: Iterable[str]) -> None`
  - `set_items_group(item_ids: Iterable[str], group_id: str | None) -> None`
  - `group_for_item(item_id: str) -> Group | None`
  - `group_summaries() -> list[GroupSummary]` / `group_summary(group_id: str) -> GroupSummary`
  - `GroupSummary(group, count, estimate_seconds: int | None, cumulative_seconds: float, over_count: int)`と`.remaining_seconds -> float | None`

- [ ] **Step 1: 失敗するテストを書く**

`test/domain/test_groups.py`:

```python
from datetime import date, datetime, timedelta

import pytest

from todoapp.domain.models import AppData, ExecutionRecord, ScheduleType, TodoItem
from todoapp.domain.service import TodoService

TODAY = date(2026, 8, 30)


class FakeRepository:
    def load(self) -> AppData:
        return AppData(items=[], records=[])

    def save(self, data: AppData) -> None:
        pass


def _service() -> TodoService:
    return TodoService(FakeRepository(), clock=lambda: datetime(2026, 8, 30, 12, 0, 0))


def _item(service: TodoService, name: str, estimate: float = 0.0) -> TodoItem:
    return service.add_item(name, ScheduleType.ONE_TIME, TODAY, estimate_hours=estimate)


def _spend(service: TodoService, item: TodoItem, hours: float, *, running: bool = False) -> None:
    start = datetime(2026, 8, 30, 0, 0, 0)
    end = None if running else start + timedelta(hours=hours)
    service.records.append(ExecutionRecord(item_id=item.id, item_name=item.name, start_time=start, end_time=end))


def test_add_edit_move_and_delete_groups() -> None:
    service = _service()
    a, b, c = service.add_group("A"), service.add_group("B"), service.add_group("C")
    service.edit_group(a.id, name="A2", color="red")
    service.move_group_to(c.id, a.id)

    assert [(g.name, g.color) for g in service.groups] == [("C", c.color), ("A2", "red"), ("B", b.color)]
    service.delete_groups([b.id])
    assert [g.name for g in service.groups] == ["C", "A2"]


def test_group_name_taken_ignores_the_group_being_edited() -> None:
    service = _service()
    a = service.add_group("A")
    service.add_group("B")

    assert service.is_group_name_taken("B")
    assert not service.is_group_name_taken("A", exclude_id=a.id)
    assert service.is_group_name_taken("B", exclude_id=a.id)
    assert not service.is_group_name_taken("C")


def test_set_items_group_assigns_and_clears_and_undoes_as_one_step() -> None:
    service = _service()
    group = service.add_group("G")
    x, y = _item(service, "x"), _item(service, "y")

    service.set_items_group([x.id, y.id], group.id)
    assert [i.group_id for i in service.items] == [group.id, group.id]
    assert service.group_for_item(x.id) == group

    assert service.undo() == "グループの設定"
    assert [i.group_id for i in service.items] == [None, None]

    service.set_items_group([x.id], group.id)
    service.set_items_group([x.id], None)
    assert service.group_for_item(x.id) is None


def test_set_items_group_without_change_does_not_push_history() -> None:
    service = _service()
    group = service.add_group("G")
    x = _item(service, "x")
    service.set_items_group([x.id], group.id)

    service.set_items_group([x.id], group.id)

    assert service.undo() == "グループの設定"  # 1回目の分だけ
    assert service.undo() != "グループの設定"


def test_delete_groups_returns_items_to_no_group_and_undo_restores_them() -> None:
    service = _service()
    group = service.add_group("G")
    x = _item(service, "x")
    service.set_items_group([x.id], group.id)
    assert service.group_item_count([group.id]) == 1

    service.delete_groups([group.id])
    assert service.items[0].group_id is None

    assert service.undo() == "グループを削除"
    assert service.items[0].group_id == group.id
    assert [g.id for g in service.groups] == [group.id]


def test_item_pointing_to_a_missing_group_is_treated_as_no_group() -> None:
    service = _service()
    x = _item(service, "x")
    x.group_id = "missing"

    assert service.group_for_item(x.id) is None
    assert service.group_summaries() == []


def test_group_summary_totals() -> None:
    service = _service()
    group = service.add_group("テスト設計")
    a = _item(service, "ログイン画面", estimate=2.0)  # 3時間使った(超過)
    b = _item(service, "一覧画面", estimate=3.0)  # 1時間使った
    c = _item(service, "設定画面")  # 見積りなし、30分使った
    other = _item(service, "別", estimate=1.0)  # グループ外
    service.set_items_group([a.id, b.id, c.id], group.id)
    _spend(service, a, 3)
    _spend(service, b, 1)
    _spend(service, c, 0.5)
    _spend(service, other, 9)

    summary = service.group_summary(group.id)

    assert summary.count == 3
    assert summary.estimate_seconds == 5 * 3600
    assert summary.cumulative_seconds == 4.5 * 3600
    assert summary.remaining_seconds == 0.5 * 3600
    assert summary.over_count == 1


def test_group_summary_remaining_goes_negative_when_over_budget() -> None:
    service = _service()
    group = service.add_group("G")
    a = _item(service, "a", estimate=1.0)
    service.set_items_group([a.id], group.id)
    _spend(service, a, 2)

    assert service.group_summary(group.id).remaining_seconds == -3600


def test_group_without_estimates_or_records() -> None:
    service = _service()
    empty = service.add_group("空")
    no_estimate = service.add_group("見積りなし")
    x = _item(service, "x")
    service.set_items_group([x.id], no_estimate.id)

    assert service.group_summary(empty.id).count == 0
    assert service.group_summary(empty.id).estimate_seconds is None
    assert service.group_summary(empty.id).remaining_seconds is None
    assert service.group_summary(no_estimate.id).estimate_seconds is None
    assert service.group_summary(no_estimate.id).cumulative_seconds == 0


def test_group_summary_counts_running_and_done_items_but_not_deleted_ones() -> None:
    service = _service()
    group = service.add_group("G")
    running = _item(service, "running", estimate=1.0)
    done = _item(service, "done", estimate=1.0)
    deleted = _item(service, "deleted", estimate=1.0)
    service.set_items_group([running.id, done.id, deleted.id], group.id)
    _spend(service, running, 0, running=True)  # 0:00開始・現在12:00 → 12時間(実行中も含む)
    _spend(service, done, 0.5)
    service.set_done([done.id], True, TODAY)
    _spend(service, deleted, 5)
    service.delete_item(deleted.id)

    summary = service.group_summary(group.id)

    assert summary.count == 2
    assert summary.cumulative_seconds == 12.5 * 3600
    assert summary.over_count == 1  # 実行中の12時間が見積り1時間を超えている


def test_group_summary_of_unknown_group_raises() -> None:
    with pytest.raises(KeyError):
        _service().group_summary("missing")
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_groups.py -q`
Expected: FAIL(`AttributeError: 'TodoService' object has no attribute 'add_group'`)

- [ ] **Step 3: 実装する**

`undo.py`: importに`Group`を足し、`Snapshot`に`groups: list[Group] = field(default_factory=list)  # アイテムの所属と食い違わないよう一緒に戻す`を`link_templates`の次へ足す。

`service.py`:

1. importに`Group`を足す。`ItemGapRow`の次に追加:

```python
class GroupSummary(NamedTuple):
    group: Group
    count: int
    estimate_seconds: int | None  # 見積りが設定されたアイテムの見積りの和。1件も無ければNone
    cumulative_seconds: float  # 全アイテム(見積り未設定を含む)の累積経過時間の和
    over_count: int  # 累積が見積りを超えているアイテムの数

    @property
    def remaining_seconds(self) -> float | None:
        """見積り合計 − 累積合計(マイナスは超過)。見積りが無ければNone。"""
        return None if self.estimate_seconds is None else self.estimate_seconds - self.cumulative_seconds
```

2. `categories`プロパティの次に`groups`プロパティ(`return self._data.groups`)。`_snapshot()`に`groups=copy.deepcopy(self._data.groups),`、`_restore()`に`self._data.groups = copy.deepcopy(snapshot.groups)`を足す。`_find_category`の次に:

```python
    def _find_group(self, group_id: str) -> Group:
        for group in self._data.groups:
            if group.id == group_id:
                return group
        raise KeyError(group_id)
```

3. `set_item_category`の次(カテゴリ関連の並び)に以下をまとめて足す:

```python
    def is_group_name_taken(self, name: str, exclude_id: str | None = None) -> bool:
        """同名のグループが既にあるか。編集中のグループは`exclude_id`で除く。"""
        return any(g.name == name and g.id != exclude_id for g in self._data.groups)

    @undoable("グループを追加")
    def add_group(self, name: str) -> Group:
        group = Group(name=name)
        self._data.groups.append(group)
        self._save()
        return group

    @undoable("グループを編集")
    def edit_group(self, group_id: str, *, name: str, color: str) -> None:
        group = self._find_group(group_id)
        group.name = name
        group.color = color
        self._save()

    @undoable("グループの並び替え")
    def move_group_to(self, group_id: str, target_id: str) -> None:
        """グループを、対象グループのいま居る位置へ移動する(`move_category_to`と同じ考え方)。"""
        group = self._find_group(group_id)
        target_index = self._data.groups.index(self._find_group(target_id))
        self._data.groups.remove(group)
        self._data.groups.insert(target_index, group)
        self._save()

    def group_item_count(self, group_ids: Iterable[str]) -> int:
        ids = set(group_ids)
        return sum(1 for item in self._data.items if item.group_id in ids)

    @undoable("グループを削除")
    def delete_groups(self, group_ids: Iterable[str]) -> None:
        ids = set(group_ids)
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
        for item in self._data.items:
            if item.id in ids:
                item.group_id = group_id
        self._save()

    def group_for_item(self, item_id: str) -> Group | None:
        item = next((i for i in self._data.items if i.id == item_id), None)
        if item is None or item.group_id is None:
            return None
        return next((g for g in self._data.groups if g.id == item.group_id), None)

    def group_summaries(self) -> list[GroupSummary]:
        """全グループの合計(登録順)。記録は1回だけ走査する。"""
        now = self._clock()
        cumulative: dict[str, float] = {}
        for record in self._data.records:
            cumulative[record.item_id] = cumulative.get(record.item_id, 0.0) + record.elapsed_seconds(now)
        summaries: list[GroupSummary] = []
        for group in self._data.groups:
            members = [item for item in self._data.items if item.group_id == group.id]
            # 見積りは10分=0.1666…時間のような小数で保存されるため、秒に丸める(`is_over_estimate`と同じ)
            estimates = {item.id: round(item.estimate_hours * 3600) for item in members}
            with_estimate = [seconds for seconds in estimates.values() if seconds > 0]
            over = sum(1 for item in members if 0 < estimates[item.id] < cumulative.get(item.id, 0.0))
            summaries.append(
                GroupSummary(
                    group=group,
                    count=len(members),
                    estimate_seconds=sum(with_estimate) if with_estimate else None,
                    cumulative_seconds=sum(cumulative.get(item.id, 0.0) for item in members),
                    over_count=over,
                )
            )
        return summaries

    def group_summary(self, group_id: str) -> GroupSummary:
        for summary in self.group_summaries():
            if summary.group.id == group_id:
                return summary
        raise KeyError(group_id)
```

注意: `test_item_pointing_to_a_missing_group_is_treated_as_no_group`は`group_summaries() == []`(グループが無いので空)を確認する。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain -q && uv run mypy src`
Expected: PASS(既存のテストも通る)

- [ ] **Step 5: Commit(ユーザーに確認してから)**

```bash
git add src/todoapp/domain/undo.py src/todoapp/domain/service.py test/domain/test_groups.py
git commit -m "feat: グループの操作と合計の計算をサービスに追加する

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: 合計の表示文言と選択状態

**Files:**
- Modify: `src/todoapp/ui/formatting.py`
- Modify: `src/todoapp/ui/app_state.py`
- Modify: `src/todoapp/main.py`(`prune_selection`の呼び出し1か所)
- Modify: `test/ui/test_formatting.py`、`test/ui/test_app_state.py`

**Interfaces:**
- Consumes: `GroupSummary`(Task 2)
- Produces: `format_group_remaining(summary: GroupSummary) -> tuple[str, bool]`(表示文言と超過か)、`format_group_summary(summary: GroupSummary) -> str`、`AppState.selected_group_id`・`selected_group_ids`・`select_group()`・`select_groups()`、`AppState.prune_selection(item_ids, category_ids, group_ids)`

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_formatting.py`の末尾へ(importは既存の流儀に合わせて足す。`Group`・`GroupSummary`を使う):

```python
from todoapp.domain.models import Group
from todoapp.domain.service import GroupSummary
from todoapp.ui.formatting import format_group_remaining, format_group_summary


def _summary(estimate: int | None, cumulative: float, over: int = 0) -> GroupSummary:
    return GroupSummary(Group(name="G"), 3, estimate, cumulative, over)


def test_format_group_remaining_shows_the_left_over_time() -> None:
    assert format_group_remaining(_summary(5 * 3600, 4.5 * 3600)) == ("00:30:00", False)


def test_format_group_remaining_marks_over_budget_and_over_count() -> None:
    assert format_group_remaining(_summary(3600, 2 * 3600, over=2)) == ("超過 01:00:00(超過 2件)", True)
    assert format_group_remaining(_summary(5 * 3600, 4 * 3600, over=1)) == ("01:00:00(超過 1件)", False)


def test_format_group_remaining_exactly_used_up_is_not_over() -> None:
    assert format_group_remaining(_summary(3600, 3600)) == ("00:00:00", False)


def test_format_group_remaining_without_estimate_is_a_dash() -> None:
    assert format_group_remaining(_summary(None, 3600)) == ("-", False)


def test_format_group_summary_joins_the_three_values() -> None:
    assert format_group_summary(_summary(5 * 3600, 4.5 * 3600, over=1)) == (
        "見積り 05:00:00 / 累積 04:30:00 / 残り 00:30:00(超過 1件)"
    )
    assert format_group_summary(_summary(None, 600)) == "見積り - / 累積 00:10:00 / 残り -"
```


`test/ui/test_app_state.py`の既存の`prune_selection`呼び出し2か所を`state.prune_selection({"kept"}, {"kept-c"}, {"kept-g"})`・`state.prune_selection({"a"}, {"c"}, {"g"})`に直し、各テストに`selected_group_id`・`selected_group_ids`のケースを足す:

```python
def test_prune_selection_drops_group_ids_that_no_longer_exist() -> None:
    state = AppState()
    state.select_group("gone")
    state.select_groups({"gone", "kept-g"})

    state.prune_selection(set(), set(), {"kept-g"})

    assert state.selected_group_id is None
    assert state.selected_group_ids == {"kept-g"}
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_formatting.py test/ui/test_app_state.py -q`
Expected: FAIL

- [ ] **Step 3: 実装する**

`formatting.py`: `from todoapp.domain.service import GroupSummary`を足し(`models`のimportの次)、末尾に追加:

```python
def format_group_remaining(summary: GroupSummary) -> tuple[str, bool]:
    """グループの`残り`の表示文言と、超過しているか(ちょうどは超過にしない)。見積りが無ければ`-`。"""
    remaining = summary.remaining_seconds
    if remaining is None:
        return "-", False
    over = round(remaining) < 0
    text = f"超過 {format_duration(abs(remaining))}" if over else format_duration(remaining)
    if summary.over_count > 0:
        text += f"(超過 {summary.over_count}件)"
    return text, over


def format_group_summary(summary: GroupSummary) -> str:
    """グループの合計を1行にする(バッジのツールチップ・編集一覧の合計行用)。"""
    estimate = format_duration(summary.estimate_seconds) if summary.estimate_seconds is not None else "-"
    remaining, _ = format_group_remaining(summary)
    return f"見積り {estimate} / 累積 {format_duration(summary.cumulative_seconds)} / 残り {remaining}"
```

`app_state.py`: `selected_category_ids`の次に`selected_group_id: str | None = None`と`selected_group_ids: set[str] = field(default_factory=set)`を足し、`select_group`・`select_groups`を`select_categories`の次に足す。`prune_selection`を以下にする:

```python
    def prune_selection(self, item_ids: set[str], category_ids: set[str], group_ids: set[str]) -> None:
        """Undo/Redoで無くなったアイテム・カテゴリ・グループを、選択から外す。"""
        if self.selected_item_id not in item_ids:
            self.selected_item_id = None
        self.selected_item_ids &= item_ids
        if self.selected_category_id not in category_ids:
            self.selected_category_id = None
        self.selected_category_ids &= category_ids
        if self.selected_group_id not in group_ids:
            self.selected_group_id = None
        self.selected_group_ids &= group_ids
```

`main.py`の`apply_history`内を`state.prune_selection({item.id for item in service.items}, {category.id for category in service.categories}, {group.id for group in service.groups})`にする。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_formatting.py test/ui/test_app_state.py -q && uv run mypy src`
Expected: PASS

- [ ] **Step 5: Commit(ユーザーに確認してから)**

```bash
git add src/todoapp/ui/formatting.py src/todoapp/ui/app_state.py src/todoapp/main.py test/ui/test_formatting.py test/ui/test_app_state.py
git commit -m "feat: グループの合計の表示文言と選択状態を追加する

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 4: グループ一覧・編集ダイアログと`Shift+G`

**Files:**
- Create: `src/todoapp/ui/group_list_dialog.py`、`src/todoapp/ui/group_edit_dialog.py`
- Modify: `src/todoapp/ui/keyboard.py`、`src/todoapp/main.py`、`src/todoapp/ui/help_dialog.py`、`README.md`
- Modify: `test/ui/test_keyboard_controller.py`(`_PREDICATES`)
- Create: `test/ui/test_group_list.py`

**Interfaces:**
- Consumes: Task 2・3の`TodoService`のグループ操作・`format_group_remaining()`・`AppState`の選択
- Produces: `GroupListDialog(service, state, refresh_all)`(`build()`・`open()`・`refresh()`・`select_all()`・`move_selection(delta)`・`has_selection()`・`clear_selection()`・`close()`)、`GroupEditDialog(service, refresh_all, confirm_dialog)`(`open_for(group_id)`)、`KeyboardController`の新しい引数`is_group_list_open`・`open_group_list`・`open_group_edit_dialog`・`select_all_groups`・`has_group_selection`・`clear_group_selection`・`close_group_list`・`move_group_selection`・`delete_selected_groups`

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_keyboard_controller.py`の`_PREDICATES`に`"is_group_list_open"`と`"has_group_selection"`を足す。同ファイルに追記:

```python
def test_shift_g_opens_the_group_list_on_main_screen_only(h: Harness) -> None:
    h.press("G", shift=True)
    assert h.called("open_group_list")


def test_shift_g_is_ignored_while_a_dialog_is_open_or_on_the_edit_list(h: Harness) -> None:
    h.set_true("is_dialog_open")
    h.press("G", shift=True)
    assert not h.called("open_group_list")

    h2 = Harness()
    h2.state.screen = Screen.LIST
    h2.press("G", shift=True)
    assert not h2.called("open_group_list")


def test_group_list_keys_route_to_the_group_callbacks(h: Harness) -> None:
    h.set_true("is_group_list_open")
    h.state.select_group("g1")
    h.press("e")
    h.press("j")
    h.press("Delete")
    h.press("a", meta=True)

    h.cb["open_group_edit_dialog"].assert_called_once_with("g1")
    h.cb["move_group_selection"].assert_called_once_with(1)
    assert h.called("delete_selected_groups") and h.called("select_all_groups")
    assert not h.called("delete_selected_categories")


def test_escape_in_group_list_clears_selection_then_closes(h: Harness) -> None:
    h.set_true("is_group_list_open", "has_group_selection")
    h.press("Escape")
    assert h.called("clear_group_selection") and not h.called("close_group_list")

    h2 = Harness()
    h2.set_true("is_group_list_open")
    h2.press("Escape")
    assert h2.called("close_group_list")
```

`test/ui/test_group_list.py`:

```python
"""グループ一覧(`Shift+G`)と、グループの追加・編集・削除・並び替え。"""

from typing import Any

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, click_displayed, hides, make_item, press, set_value, shows
from todoapp.domain.models import Group, ScheduleType
from todoapp.ui.vendor.sortable_table.sortable_table import SortableTable


def _group_table(user: User) -> ui.table:
    [table] = [t for t in user.find(kind=ui.table).elements if any(c["name"] == "count" for c in t.columns)]
    return table


def _rows(user: User) -> list[dict[str, Any]]:
    return list(_group_table(user).rows)


def _select_row(user: User, group_id: str) -> None:
    UserInteraction(user, {_group_table(user)}, None).trigger("rowClick", [{}, {"id": group_id}])


async def _open(user: User) -> None:
    await user.open("/")
    await press(user, "G", shift=True)
    await shows(user, "グループ一覧")


async def test_group_list_shows_totals_per_group(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    item = make_item("ログイン画面", ScheduleType.ONE_TIME, estimate_hours=2.0, group_id=group.id)
    app_env.seed(items=[item], groups=[group])

    await _open(app_user)

    [row] = _rows(app_user)
    assert (row["name"], row["count"], row["estimate"], row["cumulative"], row["remaining"]) == (
        "テスト設計", 1, "02:00:00", "00:00:00", "02:00:00",
    )
    assert row["over"] is False


async def test_adding_a_group_with_enter(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    app_user.find(content="新しいグループ名").type("  テスト設計  ").trigger("keydown.enter.exact")

    await _wait_rows(app_user, 1)
    assert [g.name for g in app_env.todos().groups] == ["テスト設計"]


async def test_invalid_group_names_are_rejected_with_a_warning(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(groups=[Group(name="既存")])
    await _open(app_user)

    app_user.find(content="新しいグループ名").type("既存").trigger("keydown.enter.exact")
    await app_user.should_see("同じ名前のグループが既にあります")

    app_user.find(content="新しいグループ名").type("a\tb").trigger("keydown.enter.exact")
    await app_user.should_see("グループ名に制御文字は使えません")

    assert [g.name for g in app_env.todos().groups] == ["既存"]


async def test_editing_a_group_saves_name_and_color(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="旧")
    app_env.seed(groups=[group])
    await _open(app_user)
    _select_row(app_user, group.id)

    await press(app_user, "e")
    await shows(app_user, "グループの編集")
    set_value(app_user, "group-name-input", "新")
    click_displayed(app_user, "保存")

    await hides(app_user, "グループの編集")
    assert [g.name for g in app_env.todos().groups] == ["新"]


async def test_renaming_to_the_same_name_is_not_a_duplicate(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="同じ")
    app_env.seed(groups=[group])
    await _open(app_user)
    _select_row(app_user, group.id)

    await press(app_user, "e")
    await shows(app_user, "グループの編集")
    click_displayed(app_user, "保存")

    await hides(app_user, "グループの編集")


async def test_delete_key_removes_the_selected_group_and_unlinks_items(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="G")
    app_env.seed(items=[make_item("x", group_id=group.id)], groups=[group])
    await _open(app_user)
    _select_row(app_user, group.id)

    await press(app_user, "Delete")
    await shows(app_user, "削除しますか")  # 属するアイテムがあるため確認ダイアログ
    click_displayed(app_user, "削除する")

    data = app_env.todos()
    assert data.groups == []
    assert data.items[0].group_id is None


async def test_dropping_a_row_reorders_groups(app_user: User, app_env: AppEnv) -> None:
    a, b, c = Group(name="A"), Group(name="B"), Group(name="C")
    app_env.seed(groups=[a, b, c])
    await _open(app_user)
    table = _group_table(app_user)
    [sortable] = [e for e in app_user.find(SortableTable).elements if e.props["table-html-id"] == table.html_id]

    UserInteraction(app_user, {sortable}, None).trigger("reorder", {"old_index": 0, "new_index": 2})

    assert [g.name for g in app_env.todos().groups] == ["B", "C", "A"]


async def test_undo_works_while_the_group_list_is_open_and_prunes_selection(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)
    app_user.find(content="新しいグループ名").type("G").trigger("keydown.enter.exact")
    await _wait_rows(app_user, 1)
    _select_row(app_user, app_env.todos().groups[0].id)

    await press(app_user, "z", ctrl=True)

    assert app_env.todos().groups == []
    await press(app_user, "e")  # 選択が残っていると、存在しないグループの編集でKeyErrorになる
    await hides(app_user, "グループの編集")


async def test_escape_closes_the_group_list(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)
    await press(app_user, "Escape")
    await hides(app_user, "グループ一覧")


async def _wait_rows(user: User, count: int) -> None:
    from test.ui.harness import _wait_until

    await _wait_until(lambda: len(_rows(user)) == count, f"グループ一覧の行が{count}件になりません")
```

`test/ui/harness.py`の`AppEnv.seed()`に`groups: list[Group] | None = None`を足し(importに`Group`を足す)、`AppData(...)`へ`groups=groups or []`を渡す。
- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_keyboard_controller.py test/ui/test_group_list.py -q`
Expected: FAIL

- [ ] **Step 3: 実装する**

**`src/todoapp/ui/group_edit_dialog.py`**(`CategoryEditDialog`と同じ作り。名前と色だけ):

```python
from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from todoapp.domain.models import CATEGORY_COLORS, GROUP_NAME_MAX_LENGTH, validate_group_name
from todoapp.domain.service import TodoService
from todoapp.ui.confirm_dialog import ConfirmDialog
from todoapp.ui.dialog_base import DialogMixin


class GroupEditDialog(DialogMixin):
    def __init__(self, service: TodoService, refresh_all: Callable[[], None], confirm_dialog: ConfirmDialog) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._confirm_dialog = confirm_dialog
        self._group_id: str | None = None
        self._selected_color = CATEGORY_COLORS[0]
        self._color_swatches: dict[str, ui.button] = {}

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("グループの編集").classes("text-lg font-bold")
            with ui.row().classes("items-center gap-2 w-full no-wrap"):
                self._color_badge = ui.badge("").props("outline")
                self._name_input = (
                    ui.input(label="グループ名")
                    .props(f"maxlength={GROUP_NAME_MAX_LENGTH}")
                    .classes("flex-grow")
                    .mark("group-name-input")
                )
            ui.label("カラー").classes("text-sm text-gray-500 -mb-1")
            with ui.row().classes("gap-1"):
                for color in CATEGORY_COLORS:
                    swatch = ui.button(on_click=lambda _, c=color: self._select_color(c))
                    swatch.props(f"round unelevated color={color} size=sm")
                    self._color_swatches[color] = swatch
            with ui.row().classes("w-full justify-between mt-2"):
                ui.button("削除", on_click=self._confirm_delete).props("flat color=negative")
                with ui.row().classes("gap-2"):
                    ui.button("キャンセル", on_click=self.dialog.close).props("flat")
                    ui.button("保存", on_click=self._save)

    def open_for(self, group_id: str) -> None:
        group = next((g for g in self._service.groups if g.id == group_id), None)
        if group is None:
            return
        self._group_id = group_id
        self._name_input.value = group.name
        self._select_color(group.color)
        self.dialog.open()

    def _select_color(self, color: str) -> None:
        self._selected_color = color
        self._color_badge.props(f"color={color}")
        for swatch_color, swatch in self._color_swatches.items():
            if swatch_color == color:
                swatch.classes(add="ring-2 ring-offset-1 ring-black")
            else:
                swatch.classes(remove="ring-2 ring-offset-1 ring-black")

    def _save(self) -> None:
        if self._group_id is None:
            return
        name = self._name_input.value.strip()
        error = validate_group_name(name)
        if error is None and self._service.is_group_name_taken(name, exclude_id=self._group_id):
            error = "同じ名前のグループが既にあります"
        if error is not None:
            ui.notify(error, type="warning")
            return
        self._service.edit_group(self._group_id, name=name, color=self._selected_color)
        self.dialog.close()
        self._refresh_all()

    def _confirm_delete(self) -> None:
        if self._group_id is None:
            return
        linked_count = self._service.group_item_count([self._group_id])
        if linked_count == 0:
            self._delete()
            return
        message = (
            f"このグループに属するアイテムが{linked_count}件あります。"
            "削除すると、それらのアイテムはグループなしに戻ります。削除しますか?"
        )
        self._confirm_dialog.open(message, self._delete)

    def _delete(self) -> None:
        if self._group_id is None:
            return
        self._service.delete_groups([self._group_id])
        self.dialog.close()
        self._refresh_all()
```

**`src/todoapp/ui/group_list_dialog.py`**(`CategoryListDialog`と同じ作り。固定行なし。`open_group_edit`は行クリックでは開かず`e`キーで開く、カテゴリ一覧と同じ):

```python
from __future__ import annotations

from collections.abc import Callable

from nicegui import ui
from nicegui.events import GenericEventArguments, TableSelectionEventArguments

from todoapp.domain.models import GROUP_NAME_MAX_LENGTH, validate_group_name
from todoapp.domain.service import TodoService
from todoapp.ui.app_state import AppState
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.formatting import format_duration, format_group_remaining
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER
from todoapp.ui.table_layout import FIT_TABLE_CLASS, FIT_TABLE_CSS, fixed_width
from todoapp.ui.vendor.sortable_table.sortable_table import SortableTable

# グループ列が残りの幅を取り、他の列は幅を固定する(`ui/table_layout.py`)
COLUMNS = [
    {"name": "name", "label": "グループ", "field": "name", "align": "left"},
    fixed_width({"name": "count", "label": "件数", "field": "count", "align": "right"}, 3.5),
    fixed_width({"name": "estimate", "label": "見積り合計", "field": "estimate", "align": "right"}, 6.5),
    fixed_width({"name": "cumulative", "label": "累積合計", "field": "cumulative", "align": "right"}, 6.5),
    fixed_width({"name": "remaining", "label": "残り", "field": "remaining", "align": "right"}, 10, ellipsis=True),
]


class GroupListDialog(DialogMixin):
    def __init__(self, service: TodoService, state: AppState, refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._state = state
        self._refresh_all = refresh_all
        self._rendered_ids: list[str] = []

    def build(self) -> None:
        ui.add_css(FIT_TABLE_CSS)
        with ui.dialog().props("persistent") as self.dialog, ui.card().classes("gap-2").style(
            "width: 44rem; max-width: calc(100vw - 2rem)"
        ):
            ui.label("グループ一覧").classes("text-lg font-bold")
            self.table = (
                ui.table(columns=COLUMNS, rows=[], row_key="id", selection="multiple", on_select=self._on_select)
                .props("dense")
                .classes(f"{FIT_TABLE_CLASS} w-full")
            )
            self.table.on("rowClick", self._on_row_click, args=[[], ["id"]])
            SortableTable(self.table, self._on_reorder)
            self.table.add_slot(
                "body-cell-name",
                r"""
                <q-td :props="props">
                    <q-badge :color="props.row.color" class="ellipsis" style="max-width: 100%">
                        {{ props.row.name }}
                        <q-tooltip max-width="20rem" style="word-break: break-all">{{ props.row.name }}</q-tooltip>
                    </q-badge>
                </q-td>
                """,
            )
            self.table.add_slot(
                "body-cell-remaining",
                r"""
                <q-td :props="props" :class="props.row.over ? 'text-negative' : ''">
                    {{ props.value }}
                    <q-tooltip v-if="props.value !== '-'">{{ props.value }}</q-tooltip>
                </q-td>
                """,
            )
            self._new_group_input = ui.input(placeholder="新しいグループ名を入力してEnter").props(
                f"maxlength={GROUP_NAME_MAX_LENGTH}"
            ).classes("w-full")
            self._new_group_input.on("keydown.enter.exact", self._add_group, js_handler=IME_SAFE_ENTER_HANDLER)
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end")

    def open(self) -> None:
        self.refresh()
        self.dialog.open()

    def refresh(self) -> None:
        rows = []
        for summary in self._service.group_summaries():
            remaining, over = format_group_remaining(summary)
            rows.append(
                {
                    "id": summary.group.id,
                    "name": summary.group.name,
                    "color": summary.group.color,
                    "count": summary.count,
                    "estimate": format_duration(summary.estimate_seconds) if summary.estimate_seconds is not None else "-",
                    "cumulative": format_duration(summary.cumulative_seconds),
                    "remaining": remaining,
                    "over": over,
                }
            )
        self._rendered_ids = [str(row["id"]) for row in rows]
        self.table.update_rows(rows, clear_selection=False)

    def _on_reorder(self, old_index: int, new_index: int) -> None:
        ids = self._rendered_ids
        if 0 <= old_index < len(ids) and 0 <= new_index < len(ids) and old_index != new_index:
            self._service.move_group_to(ids[old_index], ids[new_index])
        self._refresh_all()

    def _add_group(self) -> None:
        name = self._new_group_input.value.strip()
        if not name:
            return
        error = validate_group_name(name)
        if error is None and self._service.is_group_name_taken(name):
            error = "同じ名前のグループが既にあります"
        if error is not None:
            ui.notify(error, type="warning")
            return
        self._service.add_group(name)
        self._new_group_input.value = ""
        self._refresh_all()

    def _on_select(self, e: TableSelectionEventArguments) -> None:
        ids = {row["id"] for row in e.selection}
        self._state.select_groups(ids)
        if ids:
            self._state.select_group(next(iter(ids)))

    def _on_row_click(self, e: GenericEventArguments) -> None:
        group_id = e.args[1]["id"]
        self._state.select_group(group_id)
        self._state.select_groups({group_id})
        self.table.selected = [{"id": group_id}]

    def select_all(self) -> None:
        self.table.selected = [{"id": group_id} for group_id in self._rendered_ids]
        self._state.select_groups(set(self._rendered_ids))

    def move_selection(self, delta: int) -> None:
        if not self._rendered_ids:
            return
        current = self._state.selected_group_id
        if current in self._rendered_ids:
            index = max(0, min(len(self._rendered_ids) - 1, self._rendered_ids.index(current) + delta))
        else:
            index = 0 if delta > 0 else len(self._rendered_ids) - 1
        new_id = self._rendered_ids[index]
        self._state.select_group(new_id)
        self._state.select_groups({new_id})
        self.table.selected = [{"id": new_id}]

    def has_selection(self) -> bool:
        return bool(self._state.selected_group_id or self._state.selected_group_ids)

    def clear_selection(self) -> None:
        self.table.selected = []
        self._state.select_group(None)
        self._state.select_groups(set())

    def close(self) -> None:
        self.dialog.close()
```

**`keyboard.py`**:

1. `SHORTCUT_KEYS`の`"g"`の次に`"G"`を足す。
2. `__init__`の引数(`is_category_list_open`の次)に`is_group_list_open: Callable[[], bool]`、(`open_category_list`の次)に`open_group_list: Callable[[], None]`、(`open_category_edit_dialog`の次)に`open_group_edit_dialog: Callable[[str], None]`、(`select_all_categories`の次)に`select_all_groups: Callable[[], None]`、(`clear_category_selection`の次)に`has_group_selection: Callable[[], bool]`・`clear_group_selection: Callable[[], None]`・`close_group_list: Callable[[], None]`、(`move_category_selection`の次)に`move_group_selection: Callable[[int], None]`、(`delete_selected_categories`の次)に`delete_selected_groups: Callable[[], None]`を足し、本体で同名の`self._…`へ代入する(既存と同じ書き方)。
3. `_on_key`のEscape: カテゴリ一覧の処理(`if self._is_category_list_open(): … return`)の直後に追加:

```python
            if self._is_group_list_open():
                if self._has_group_selection():
                    self._clear_group_selection()
                    self._refresh_all()
                else:
                    self._close_group_list()
                return
```

4. `↑/↓/j/k`の分岐: `if self._is_category_list_open(): …`の次に`elif self._is_group_list_open(): self._move_group_selection(delta)`。
5. `e`: `if self._is_category_list_open() and …:`の次に`elif self._is_group_list_open() and self._state.selected_group_id is not None: self._open_group_edit_dialog(self._state.selected_group_id)`。
6. `g`の分岐の次に追加:

```python
        elif e.key == "G" and self._state.screen is Screen.MAIN and not self._is_dialog_open():
            self._open_group_list()
```

7. `DEL/Backspace`: `if self._is_category_list_open(): …`の次に`elif self._is_group_list_open(): self._delete_selected_groups()`。
8. `Cmd/Ctrl+A`: `if self._is_category_list_open(): …`の次に`elif self._is_group_list_open(): self._select_all_groups()`。

**`main.py`**:

1. importに`GroupEditDialog`・`GroupListDialog`を足す。`refresh_all()`に`group_list_dialog.refresh()`を足す。
2. `delete_selected_categories`の次に追加:

```python
    def delete_selected_groups() -> None:
        ids = set(state.selected_group_ids)
        if not ids:
            return
        linked_count = service.group_item_count(ids)

        def do_delete() -> None:
            service.delete_groups(ids)
            state.select_groups(set())
            refresh_all()

        if len(ids) >= 2 or linked_count > 0:
            message = f"選択した{len(ids)}件のグループを削除します。"
            if linked_count > 0:
                message += f"属するアイテムが{linked_count}件あり、削除するとグループなしに戻ります。"
            message += "削除しますか?"
            confirm_dialog.open(message, do_delete)
        else:
            do_delete()
```

3. `category_pick_dialog = …`の次に`group_list_dialog = GroupListDialog(service, state, refresh_all=refresh_all)`と`group_edit_dialog = GroupEditDialog(service, refresh_all=refresh_all, confirm_dialog=confirm_dialog)`。`category_kind_dialog.build()`の次に両方の`.build()`。`all_dialogs`へ両方を追加。
4. `is_non_category_dialog_open`のlambdaを、グループ一覧も除く形にする: `if dialog is not category_list_dialog and dialog is not group_list_dialog`。`KeyboardController(...)`へ`is_group_list_open=group_list_dialog.is_open,`・`open_group_list=group_list_dialog.open,`・`open_group_edit_dialog=group_edit_dialog.open_for,`・`select_all_groups=group_list_dialog.select_all,`・`has_group_selection=group_list_dialog.has_selection,`・`clear_group_selection=group_list_dialog.clear_selection,`・`close_group_list=group_list_dialog.close,`・`move_group_selection=group_list_dialog.move_selection,`・`delete_selected_groups=delete_selected_groups,`を足す。

**`help_dialog.py`**: `g`の行の次に`("Shift + G", "グループ一覧表示(メイン画面のみ。グループの追加・編集・削除・並び替えと、見積り・累積・残りの合計を確認)"),`を足す。**`README.md`**: キー一覧の`g`の行の次に`| `Shift + G` | グループ一覧表示(メイン画面のみ) |`を足す。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_keyboard_controller.py test/ui/test_keyboard.py test/ui/test_group_list.py -q && uv run mypy src`
Expected: PASS(`test_keyboard.py`が`"G"`の登録を確認する)。`test_group_list.py`のUIシミュレーションで要素の取り方が合わない場合は、`test/ui/test_app_flows.py`の同種のテスト(カテゴリ一覧)を参考に直す

- [ ] **Step 5: Commit(ユーザーに確認してから)**

```bash
git add src/todoapp/ui/group_list_dialog.py src/todoapp/ui/group_edit_dialog.py src/todoapp/ui/keyboard.py src/todoapp/ui/help_dialog.py src/todoapp/main.py README.md test/ui/harness.py test/ui/test_keyboard_controller.py test/ui/test_group_list.py
git commit -m "feat: グループ一覧と編集ダイアログを追加する(Shift+G)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 5: アイテムへのグループ割り当て(編集フォーム・`a`キー)

**Files:**
- Create: `src/todoapp/ui/group_pick_dialog.py`
- Modify: `src/todoapp/ui/edit_dialog.py`、`src/todoapp/ui/keyboard.py`、`src/todoapp/main.py`、`src/todoapp/ui/help_dialog.py`、`README.md`
- Modify: `test/ui/test_keyboard_controller.py`
- Create: `test/ui/test_group_assign.py`

**Interfaces:**
- Consumes: `TodoService.set_items_group()`・`groups`(Task 2)
- Produces: `GroupPickDialog(service, refresh_all)`の`open_for(item_ids: set[str])`、`KeyboardController`の引数`open_group_pick: Callable[[], None]`、`SHORTCUT_KEYS`の`"a"`

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_keyboard_controller.py`に追記:

```python
def test_plain_a_opens_the_group_pick_on_main_and_list_screens(h: Harness) -> None:
    h.press("a")
    assert h.called("open_group_pick")

    h2 = Harness()
    h2.state.screen = Screen.LIST
    h2.press("a")
    assert h2.called("open_group_pick")


def test_plain_a_is_ignored_while_a_dialog_is_open(h: Harness) -> None:
    h.set_true("is_dialog_open")
    h.press("a")
    assert not h.called("open_group_pick")


def test_cmd_a_still_selects_all_and_does_not_open_the_group_pick(h: Harness) -> None:
    h.press("a", meta=True)
    assert h.called("select_all_main_items")
    assert not h.called("open_group_pick")
```

`test/ui/test_group_assign.py`:

```python
"""アイテムへのグループの割り当て(編集フォームの選択欄・`a`キーのダイアログ)。"""

from test.ui.harness import AppEnv, click_displayed, click_row, hides, make_item, press, set_value, shows
from nicegui.testing import User
from todoapp.domain.models import Group


async def test_edit_form_assigns_and_clears_the_group(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(items=[make_item("ログイン画面")], groups=[group])
    await app_user.open("/")
    click_row(app_user, "ログイン画面")

    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")
    set_value(app_user, "edit-group", group.id)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].group_id == group.id

    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")
    set_value(app_user, "edit-group", None)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].group_id is None


async def test_a_key_assigns_the_group_to_all_selected_items(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(items=[make_item("画面A"), make_item("画面B"), make_item("画面C")], groups=[group])
    await app_user.open("/")
    click_row(app_user, "画面A")
    click_row(app_user, "画面B", shift=True)

    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    click_displayed(app_user, "テスト設計")

    await hides(app_user, "グループを選択")
    assert [i.group_id for i in app_env.todos().items] == [group.id, group.id, None]


async def test_a_key_can_remove_the_group(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="G")
    app_env.seed(items=[make_item("画面A", group_id=group.id)], groups=[group])
    await app_user.open("/")
    click_row(app_user, "画面A")

    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    click_displayed(app_user, "グループなし")

    assert app_env.todos().items[0].group_id is None


async def test_a_key_without_selection_does_not_open_the_dialog(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")], groups=[Group(name="G")])
    await app_user.open("/")

    await press(app_user, "a")

    await hides(app_user, "グループを選択")


async def test_a_key_works_on_the_edit_list(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="割当先")
    app_env.seed(items=[make_item("画面A")], groups=[group])
    await app_user.open("/")
    await press(app_user, "Escape")
    await shows(app_user, "編集一覧")
    click_row(app_user, "画面A")

    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    click_displayed(app_user, "割当先")

    assert app_env.todos().items[0].group_id == group.id
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_keyboard_controller.py test/ui/test_group_assign.py -q`
Expected: FAIL

- [ ] **Step 3: 実装する**

**`group_pick_dialog.py`**:

```python
from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin


class GroupPickDialog(DialogMixin):
    """選択中のアイテムへグループをまとめて割り当てる(`グループなし`で外す)。"""

    def __init__(self, service: TodoService, refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._item_ids: set[str] = set()

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-80 gap-2"):
            ui.label("グループを選択").classes("text-lg font-bold")
            self._count_label = ui.label("").classes("text-sm text-gray-500")
            self._container = ui.column().classes("w-full gap-1")
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end")

    def open_for(self, item_ids: set[str]) -> None:
        self._item_ids = set(item_ids)
        self._count_label.set_text(f"{len(self._item_ids)}件のアイテム")
        self._container.clear()
        with self._container:
            ui.label("グループなし").classes("w-full px-3 py-1 rounded cursor-pointer bg-grey-3").on(
                "click", lambda: self._assign(None)
            )
            for group in self._service.groups:
                ui.label(group.name).classes(
                    f"w-full px-3 py-1 rounded cursor-pointer text-white bg-{group.color} ellipsis"
                ).on("click", lambda gid=group.id: self._assign(gid))
        self.dialog.open()

    def _assign(self, group_id: str | None) -> None:
        self._service.set_items_group(self._item_ids, group_id)
        self.dialog.close()
        self._refresh_all()
```

**`edit_dialog.py`**: `_category_select`の定義とスロット追加の直後(`self._link_editor.build()`の前)に追加:

```python
            self._group_select = ui.select({None: "グループなし"}, label="グループ", value=None).classes("w-full").mark("edit-group")
```

`open_for()`の`self._category_select.set_options(...)`の次に追加:

```python
        group_options: dict[str | None, str] = {None: "グループなし"}
        group_options.update({g.id: g.name for g in self._service.groups})
        self._group_select.set_options(group_options, value=item.group_id)
```

`_save()`の`undo_group`内、`set_item_category`の次に`self._service.set_items_group([self._item_id], self._group_select.value)`を足す。

**`keyboard.py`**: `SHORTCUT_KEYS`に`"a"`を足す(`"g"`の前)。引数`open_group_pick: Callable[[], None]`を`open_group_list`の次に足して代入する。`elif e.key == "G" …`の次に追加(Cmd/Ctrl+Aの分岐より前に置き、修飾キー付きは除く):

```python
        elif (
            e.key == "a"
            and not (e.modifiers.meta or e.modifiers.ctrl)
            and not self._is_dialog_open()
            and self._state.screen in (Screen.MAIN, Screen.LIST)
        ):
            self._open_group_pick()
```

**`main.py`**: `GroupPickDialog`をimportし、`group_edit_dialog = …`の次に`group_pick_dialog = GroupPickDialog(service, refresh_all=refresh_all)`、`.build()`、`all_dialogs`へ追加。`_selected_item_ids()`の次に追加:

```python
    def open_group_pick() -> None:
        ids = _selected_item_ids()
        if ids:
            group_pick_dialog.open_for(ids)
```

`KeyboardController(...)`へ`open_group_pick=open_group_pick,`を足す。

**`help_dialog.py`**: `Shift + G`の行の次に`("a", "選択中のアイテム(複数可)にグループを割り当て(メイン画面・編集一覧。グループなしで外す。過去日の表示でも使える)"),`。**`README.md`**: `Shift + G`の行の次に`| `a` | 選択中のアイテムへグループを割り当て(メイン画面・編集一覧) |`。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_keyboard_controller.py test/ui/test_keyboard.py test/ui/test_group_assign.py -q && uv run mypy src`
Expected: PASS

- [ ] **Step 5: Commit(ユーザーに確認してから)**

```bash
git add src/todoapp/ui/group_pick_dialog.py src/todoapp/ui/edit_dialog.py src/todoapp/ui/keyboard.py src/todoapp/ui/help_dialog.py src/todoapp/main.py README.md test/ui/test_keyboard_controller.py test/ui/test_group_assign.py
git commit -m "feat: アイテムへのグループ割り当てを追加する(編集フォーム・aキー)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 6: メインパネルのバッジ・編集一覧の表示と絞り込み

**Files:**
- Modify: `src/todoapp/ui/main_view.py`、`src/todoapp/ui/list_view.py`
- Create: `test/ui/test_group_display.py`

**Interfaces:**
- Consumes: `group_for_item()`・`group_summaries()`・`format_group_summary()`・`format_group_remaining()`
- Produces: 編集一覧の行の`group_label`・`group_color`(グループなしは空文字)、絞り込みのマーカー`list-group-filter`(値は`"__all__"`・`"__none__"`・グループID)、合計行のマーカー`list-group-summary`

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_group_display.py`:

```python
"""メインパネル・編集一覧でのグループのバッジ・絞り込み・合計行。"""

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, click_displayed, make_item, press, set_value, shows
from todoapp.domain.models import Group, ScheduleType


def _list_table(user: User) -> ui.table:
    [table] = [t for t in user.find(kind=ui.table).elements if any(c["name"] == "end" for c in t.columns)]
    return table


async def _open_list(user: User) -> ui.table:
    await user.open("/")
    await press(user, "Escape")
    await shows(user, "編集一覧")
    return _list_table(user)


async def test_main_panel_shows_the_group_badge_with_totals_tooltip(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(
        items=[
            make_item("ログイン画面", ScheduleType.ONE_TIME, estimate_hours=2.0, group_id=group.id),
            make_item("グループ外", ScheduleType.ONE_TIME),
        ],
        groups=[group],
    )

    await app_user.open("/")

    await shows(app_user, "テスト設計")
    tooltips = [t.text for t in app_user.find(kind=ui.tooltip).elements]
    assert "見積り 02:00:00 / 累積 00:00:00 / 残り 02:00:00" in "".join(tooltips)


async def test_list_rows_carry_the_group_label_and_color(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計", color="teal")
    app_env.seed(items=[make_item("A", group_id=group.id), make_item("B")], groups=[group])

    table = await _open_list(app_user)

    rows = {row["name"]: row for row in table.rows}
    assert (rows["A"]["group_label"], rows["A"]["group_color"]) == ("テスト設計", "teal")
    assert rows["B"]["group_label"] == ""


async def test_item_pointing_to_a_missing_group_shows_no_badge(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("A", group_id="missing")])

    table = await _open_list(app_user)

    assert table.rows[0]["group_label"] == ""


async def test_group_filter_narrows_the_list(app_user: User, app_env: AppEnv) -> None:
    g1, g2 = Group(name="G1"), Group(name="G2")
    app_env.seed(
        items=[make_item("A", group_id=g1.id), make_item("B", group_id=g2.id), make_item("C")], groups=[g1, g2]
    )
    table = await _open_list(app_user)
    assert {r["name"] for r in table.rows} == {"A", "B", "C"}

    set_value(app_user, "list-group-filter", g1.id)
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A"}, "G1で絞り込まれません")

    set_value(app_user, "list-group-filter", "__none__")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"C"}, "グループなしで絞り込まれません")

    set_value(app_user, "list-group-filter", "__all__")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A", "B", "C"}, "絞り込みを解除できません")


async def test_summary_line_is_shown_only_while_filtering_by_a_group(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(
        items=[
            make_item("ログイン画面", estimate_hours=2.0, group_id=group.id),
            make_item("一覧画面", estimate_hours=3.0, group_id=group.id),
        ],
        groups=[group],
    )
    await _open_list(app_user)
    [summary] = app_user.find(marker="list-group-summary").elements
    assert not summary.visible

    set_value(app_user, "list-group-filter", group.id)
    await _wait_until(lambda: summary.visible, "合計行が表示されません")
    assert "見積り 05:00:00 / 累積 00:00:00 / 残り 05:00:00" in summary.text


async def test_group_filter_resets_when_the_filtered_group_is_deleted(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="G")
    app_env.seed(items=[make_item("A", group_id=group.id), make_item("B")], groups=[group])
    table = await _open_list(app_user)
    set_value(app_user, "list-group-filter", group.id)
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A"}, "絞り込まれません")

    # メイン画面へ戻り、グループ一覧でそのグループを削除する
    await press(app_user, "Escape")
    await press(app_user, "G", shift=True)
    await shows(app_user, "グループ一覧")
    [group_table] = [t for t in app_user.find(kind=ui.table).elements if any(c["name"] == "count" for c in t.columns)]
    UserInteraction(app_user, {group_table}, None).trigger("rowClick", [{}, {"id": group.id}])
    await press(app_user, "Delete")
    click_displayed(app_user, "削除する")

    [group_filter] = app_user.find(marker="list-group-filter").elements
    await _wait_until(lambda: group_filter.value == "__all__", "絞り込みが解除されません")
    await _wait_until(lambda: {r["name"] for r in table.rows} == {"A", "B"}, "一覧が全件に戻りません")
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_group_display.py -q`
Expected: FAIL

- [ ] **Step 3: 実装する**

**`main_view.py`**:

1. importの`formatting`から`format_group_summary`を足す。`__init__`に`self._group_summaries: dict[str, GroupSummary] = {}`を足し(`from todoapp.domain.service import GroupSummary`も)、`render()`の`items = [...]`の直前に`self._group_summaries = {s.group.id: s for s in self._service.group_summaries()}`を足す(1行ごとの再計算を避けるため、描画ごとに1回だけ計算する)。
2. `_render_row()`のカテゴリバッジ(`with ui.badge(category_label)…:`ブロック)の直後に追加:

```python
            group = self._service.group_for_item(item.id)
            if group is not None:
                with ui.badge(group.name).props(f"color={group.color}").classes("ellipsis").style("max-width: 12rem"):
                    summary = self._group_summaries.get(group.id)
                    text = f"{group.name}\n{format_group_summary(summary)}" if summary else group.name
                    ui.tooltip(text).style("white-space: pre-line")
```

**`list_view.py`**:

1. importの`formatting`へ`format_group_remaining`・`format_group_summary`を足す。定数を足す: `_GROUP_ALL = "__all__"`・`_GROUP_NONE = "__none__"`。
2. `build()`の絞り込み行(`self._anchor_filter`の次)に追加:

```python
                self._group_filter = (
                    ui.select({_GROUP_ALL: "すべて"}, label="グループ", value=_GROUP_ALL)
                    .classes("w-48")
                    .mark("list-group-filter")
                )
                self._group_filter.on_value_change(self.render.refresh)
```

絞り込み行の下(`ui.add_css(FIT_TABLE_CSS)`の前)に`self._group_summary_label = ui.label("").classes("text-sm text-gray-600").mark("list-group-summary")`を足し、`self._group_summary_label.set_visibility(False)`。

3. `render()`の先頭(`today = date.today()`の次)に、選択肢の更新と絞り込み値の検証を追加:

```python
        group_options = {_GROUP_ALL: "すべて", _GROUP_NONE: "グループなし"}
        group_options.update({g.id: g.name for g in self._service.groups})
        if self._group_filter.options != group_options:
            self._group_filter.set_options(group_options)
        if self._group_filter.value not in group_options:
            self._group_filter.value = _GROUP_ALL  # 絞り込み中のグループが無くなった(削除・Undo)ら解除する
        group_filter = self._group_filter.value
```

4. 行のループの`anchor_filter`判定の次に追加:

```python
            if group_filter == _GROUP_NONE and self._service.group_for_item(item.id) is not None:
                continue
            if group_filter not in (_GROUP_ALL, _GROUP_NONE) and item.group_id != group_filter:
                continue
```

5. 行の辞書に`"group_label": group.name if group else ""`・`"group_color": group.color if group else "grey"`を足す(ループ内で`group = self._service.group_for_item(item.id)`)。
6. `render()`の末尾に合計行の更新を追加:

```python
        summary = next((s for s in self._service.group_summaries() if s.group.id == group_filter), None)
        self._group_summary_label.set_visibility(summary is not None)
        if summary is not None:
            _, over = format_group_remaining(summary)
            self._group_summary_label.set_text(f"{summary.group.name}: {format_group_summary(summary)}")
            self._group_summary_label.classes(add="text-negative" if over else "text-gray-600", remove="text-gray-600" if over else "text-negative")
```

7. `body-cell-name`のスロットで、カテゴリのバッジの次に追加:

```
                        <q-badge v-if="props.row.group_label" :color="props.row.group_color" class="ellipsis" style="max-width: 100%">
                            {{ props.row.group_label }}
                            <q-tooltip max-width="20rem" style="word-break: break-all">{{ props.row.group_label }}</q-tooltip>
                        </q-badge>
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui -q && uv run mypy src`
Expected: PASS(既存の編集一覧・メインパネルのテストも通る)

- [ ] **Step 5: Commit(ユーザーに確認してから)**

```bash
git add src/todoapp/ui/main_view.py src/todoapp/ui/list_view.py test/ui/test_group_display.py
git commit -m "feat: メインパネルと編集一覧にグループのバッジ・絞り込み・合計を表示する

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 7: 集計画面の`グループ別`タブ

**Files:**
- Modify: `src/todoapp/ui/category_summary_dialog.py`
- Modify: `test/ui/test_category_summary_dialog.py`(追記)

**Interfaces:**
- Consumes: `group_summaries()`・`format_group_remaining()`・`gap_background()`
- Produces: `group_pie_data(summaries: list[GroupSummary]) -> list[dict[str, Any]]`(`category_summary_dialog.py`の関数)、タブ名`グループ別`、グループ行のコンテナ`group_container`

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_category_summary_dialog.py`の末尾へ追記(importは既存に合わせる。`GroupSummary`・`Group`・`group_pie_data`):

```python
from todoapp.domain.models import Group
from todoapp.domain.service import GroupSummary
from todoapp.ui.category_summary_dialog import group_pie_data


def test_group_pie_data_uses_cumulative_seconds_and_group_color_and_skips_zero() -> None:
    summaries = [
        GroupSummary(Group(name="設計", color="teal"), 2, 5 * 3600, 3600.0, 0),
        GroupSummary(Group(name="空", color="red"), 0, None, 0.0, 0),
    ]

    assert group_pie_data(summaries) == [{"name": "設計", "value": 3600.0, "itemStyle": {"color": "teal"}}]


async def test_summary_dialog_group_tab_lists_groups(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(
        items=[make_item("ログイン画面", ScheduleType.ONE_TIME, estimate_hours=2.0, group_id=group.id)],
        groups=[group],
    )
    await app_user.open("/")

    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")
    select_tab(app_user, "グループ別")

    await shows(app_user, "テスト設計")
    await shows(app_user, "02:00:00")
```

(ファイル冒頭のimportに`AppEnv`・`make_item`・`press`・`select_tab`・`shows`・`ScheduleType`が無ければ足す。)

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_category_summary_dialog.py -q`
Expected: FAIL

- [ ] **Step 3: 実装する**

`category_summary_dialog.py`:

1. importに`GroupSummary`(`service`から)と`format_group_remaining`(`formatting`から)を足す。定数`_TAB_GROUP = "グループ別"`を`_TAB_ITEM`の次へ。`_pie_visible`の初期値2か所(`__init__`と`open()`)に`_TAB_GROUP: False`を足す。
2. `gap_pie_data`の次に追加:

```python
def group_pie_data(summaries: list[GroupSummary]) -> list[dict[str, Any]]:
    """グループごとの累積合計(秒)を円グラフの系列データにする。0秒のグループは除外し、色はグループの色。"""
    return [
        {"name": s.group.name, "value": s.cumulative_seconds, "itemStyle": {"color": s.group.color}}
        for s in summaries
        if s.cumulative_seconds > 0
    ]
```

3. `build()`のタブ定義に`self.group_tab = ui.tab(_TAB_GROUP)`を`item_tab`の次へ足し、`tab_panels`に追加(`item_tab`のパネルの次、`work_tab`の前):

```python
                with ui.tab_panel(self.group_tab).classes("p-0 gap-2"):
                    self.group_pie_container, self.group_pie_chart, self.group_pie_empty_label = self._build_pie(
                        _CATEGORY_TOOLTIP_FORMATTER, "累積のあるグループがありません"
                    )
                    self.group_container = ui.column().classes("w-full gap-0")
```

4. `refresh()`の`self._refresh_items(...)`の次に`self._refresh_groups(self._service.group_summaries())`を足し、メソッドを追加:

```python
    def _refresh_groups(self, summaries: list[GroupSummary]) -> None:
        self._update_pie(self.group_pie_chart, self.group_pie_empty_label, group_pie_data(summaries))
        self.group_container.clear()
        with self.group_container:
            if not summaries:
                ui.label("グループはまだありません").classes("text-gray-400 italic")
                return
            with ui.row().classes(f"{_ITEM_ROW_CLASSES} text-xs text-gray-500 font-bold"):
                ui.label("グループ").classes("col")
                for label in ("件数", "見積り合計", "累積合計", "残り"):
                    ui.label(label).classes(_ITEM_NUMBER_CLASSES)
            for summary in summaries:
                self._render_group_row(summary)

    def _render_group_row(self, summary: GroupSummary) -> None:
        remaining_text, over = format_group_remaining(summary)
        with ui.row().classes(_ITEM_ROW_CLASSES):
            with ui.label(summary.group.name).classes("col font-medium ellipsis"):
                ui.tooltip(summary.group.name)
            ui.label(str(summary.count)).classes(_ITEM_NUMBER_CLASSES)
            ui.label(_format_optional(summary.estimate_seconds)).classes(_ITEM_NUMBER_CLASSES)
            ui.label(format_duration(summary.cumulative_seconds)).classes(_ITEM_NUMBER_CLASSES)
            remaining_label = ui.label(remaining_text).classes(_ITEM_NUMBER_CLASSES + " rounded")
            # `アイテム別`のGAPと同じ赤(超過)/青(余り)の濃淡。GAP = 累積合計 − 見積り合計 = −残り
            remaining = summary.remaining_seconds
            background = gap_background(-remaining if remaining is not None else None, summary.estimate_seconds)
            if background is not None:
                remaining_label.style(f"background: {background}")
```

注意: `残り`の文言は`(超過 n件)`を含み長いため、`_ITEM_NUMBER_CLASSES`の`w-20`では収まらない場合は、残りのセルだけ`w-36`に広げる(実機で確認して調整する)。

5. `_apply_pie_visibility()`に`self.group_pie_container.set_visibility(self._pie_visible[_TAB_GROUP])`を足す。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_category_summary_dialog.py -q && uv run mypy src`
Expected: PASS

- [ ] **Step 5: Commit(ユーザーに確認してから)**

```bash
git add src/todoapp/ui/category_summary_dialog.py test/ui/test_category_summary_dialog.py
git commit -m "feat: 集計画面にグループ別タブを追加する

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 8: ドキュメントと最終確認

**Files:**
- Modify: `CLAUDE.md`、`README.md`、`docs/development.md`

- [ ] **Step 1: `CLAUDE.md`に追記**

`## カテゴリ機能`の節の直前に`## グループ機能`の節を追加する。内容は設計書(`docs/superpowers/specs/2026-12-11-item-group-design.md`)の「データ」「合計の計算」「操作」「表示」を、既存の節と同じ文体(`〜できる`・`〜する`、キーや画面名はバッククォート)でまとめる。入力規則の表(`## 入力規則`)に次の行を足す:

```
| グループ名 | 30 | 制御文字は禁止、それ以外は自由 | 不可 | 不可 |
```

「検証は`domain/models.py`の…」の行に`validate_group_name()`と`TodoService.is_group_name_taken()`を足す。「Undo/Redo」の節の復元対象に`groups`を足す。「データの保存先」の`アイテム(…)・実行記録・カテゴリ・リンクテンプレート`に`グループ`を足す。「実装上の注意」へ、`group_id`・`groups`は任意項目のためスキーマ`version`は上げないことを書く。

- [ ] **Step 2: `README.md`と`docs/development.md`に追記**

`README.md`の機能説明(`**カテゴリ**:`の行の次)に`- **グループ**: カテゴリとは別に、アイテムを1つのグループへまとめられる(名前・カラー)。グループごとの見積り合計・累積合計・残りを、グループ一覧(`Shift+G`)・メインパネルのバッジ・編集一覧(絞り込み)・集計画面の`グループ別`タブで確認できる`を足す(Task 4・5でキー一覧は更新済み)。`docs/development.md`のモジュール構成(`category_*.py`の行の次)に`│   ├── group_*.py               # グループ一覧/編集/選択の各ダイアログ`を足す。

- [ ] **Step 3: 全体の確認**

Run: `uv run pytest -q && uv run mypy src`
Expected: すべてPASS(既存の`mypy test`の9件は別件で、今回の対象外)

- [ ] **Step 4: 手動確認の案内**

ユーザーに、次の流れで確認してもらう(GUIの確認はユーザーが行う):

1. `Shift+G`でグループ「テスト設計」を作り、色を変える
2. 「ログイン画面」(見積り2時間)・「一覧画面」(3時間)・「設定画面」(見積りなし)を作り、3件を選んで`a`でグループへ割り当てる
3. 各タスクを実行して、メインパネルのバッジのマウスオーバー・編集一覧の絞り込みと合計行・集計画面の`グループ別`タブの`残り`・超過の赤表示を確認する
4. `Cmd/Ctrl+Z`でグループの削除・割り当てを戻せること、グループ削除でアイテムがグループなしに戻ることを確認する

- [ ] **Step 5: Commit(ユーザーに確認してから)**

```bash
git add CLAUDE.md README.md docs/development.md
git commit -m "docs: グループ機能の仕様とキー操作を反映する

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```
