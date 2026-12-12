# グループの階層化(サブグループ)と選択手間の軽減 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** グループに親子関係(最大3段)を持たせ、親の合計に子孫を足し上げて見られるようにする。あわせて、グループの割り当て時に、検索・最近使ったグループ・キーボード操作で、目的のグループを短い手順で選べるようにする。

**Architecture:** `Group.parent_id`と階層の補助関数(パス・深さ・子孫・高さ・深さ優先の並び・親の検証)を`domain/models.py`に足し、`TodoService`のグループ操作(追加・編集・並び替え・削除・名前の重複・合計)を階層対応にする。UIは、グループ一覧・集計画面を深さ優先のインデント表示と開閉に、編集ダイアログに`親グループ`を、割り当てダイアログに検索・最近使った・`↑`/`↓`/`Enter`を、編集フォームの選択欄にパスでの絞り込みを足す。

**Tech Stack:** Python 3.13、NiceGUI 4、pytest(NiceGUIの`User`シミュレーション)、mypy、uv

**Spec:** `docs/superpowers/specs/2026-12-12-group-hierarchy-design.md`(前提: `2026-12-11-item-group-design.md`。名前の重複の範囲だけ新しい設計書が置き換える)

## Global Constraints

- すべての関数に型引数・戻り値の型ヒントを付ける(`uv run mypy src`が通ること)。コメントは3行以内
- 画面の文言は日本語。スキーマの`version`は3のまま(`parent_id`は任意項目。無い場合は最上位として読む)
- **段数の上限は3**(`GROUP_MAX_DEPTH = 3`。最上位が1段目)。親は存在するグループだけ。自分自身・子孫は親にできない。部分木が上限を超える移動もできない
- 名前の重複は**同じ親の中だけ**禁止(最上位同士も重複不可)。`グループ名`は最大30文字・空不可・制御文字禁止(`has_control_chars()`)・前後の空白を除いて検証
- 並び順は`groups`リスト内の兄弟の順。表示順は親→子(兄弟順)→孫の深さ優先。ドラッグ&ドロップは同じ親の兄弟の間だけ
- 合計: 親の合計 = 自分に直接入れたアイテムと全ての子孫のアイテムの合計。`見積り合計`=見積りが設定されたアイテムの見積りの和、`累積合計`=全アイテム(見積り未設定・実行中を含む)の累積の和、`残り`=`見積り合計 − 累積合計`(マイナスは超過・赤)。見積りが1件も無い場合の`見積り合計`・`残り`は`-`。`超過件数`も子孫を含む。`本日の見積り`は使わない
- 削除: 直接入れていたアイテムは`グループなし`へ。子グループは、削除したグループの親の下へ繰り上げる(複数同時なら、残るグループのうち最も近い祖先の下へ)。子またはアイテムがある場合は確認ダイアログ
- 存在しない`parent_id`・存在しない`group_id`は、最上位・グループなしとして扱う(落ちない)
- 「最近使ったグループ」はメモリのみ(保存しない・Undoの対象外)。`set_items_group()`でグループを割り当てたときに更新し、5件まで表示、削除済みのグループは出さない
- `TodoService`の編集系メソッドには`@undoable("操作名")`を付ける。画面側で検証してからサービスを呼ぶ
- キー操作を足すときは`ui/keyboard.py`の`SHORTCUT_KEYS`・`ui/help_dialog.py`・`README.md`のキー一覧を更新する(本計画では新しいキーは増えない。割り当てダイアログ内の`↑`/`↓`/`Enter`はダイアログ内の入力欄のイベント)
- **このプロジェクトではコミット前に必ずユーザーに確認を取る**(各タスクの`Commit`ステップの前に、変更内容を示して確認すること)。GUIの動作確認は、ユーザーが手動で行うことを優先する。mainへのPRは指示があるまで作らない
- テストは`uv run pytest`(`test/ui/test_log_view.py::test_log_next_day_returns_to_today`は曜日に依存する既知の失敗で、`--deselect`する)、型は`uv run mypy src`

## Review Focus

1. 循環・自己参照・存在しない`parent_id`が保存データにあっても、表示・集計・並び順で無限ループや`KeyError`にならない(最上位として扱う)
2. グループの削除で子を繰り上げた結果、同じ親の下に同名のグループが並ぶことがある。許容する(保存・表示は壊れない。名前を変えるときの重複検証だけ効く)
3. 親と子を同時に選んで削除したとき、孫が残る最も近い祖先の下へ繰り上がる。孫のアイテム・累積は失われない
4. グループを別の親へ移すと、移動先の兄弟の末尾に入る。部分木ごと上限3段を超える移動は拒否される
5. 検索・最近使った・`Enter`: 一致が無いとき`Enter`は何も選ばない。最近使ったグループが削除・Undoで消えても、一覧に出さずエラーにならない。検索語の前後の空白・大文字小文字は無視する

---

## File Structure

| ファイル | 役割 |
|---|---|
| `src/todoapp/domain/models.py` (変更) | `Group.parent_id`・`GROUP_MAX_DEPTH`・階層の補助関数・`validate_group_parent()` |
| `src/todoapp/domain/service.py` (変更) | 階層対応のグループ操作・`GroupTotals`・`GroupSummary`(階層・`direct`)・最近使ったグループ |
| `src/todoapp/ui/group_pick_filter.py` (新規) | 検索語でグループ一覧を絞り込む純粋関数 |
| `src/todoapp/ui/group_name_check.py` (変更) | 親を指定した名前の検証 |
| `src/todoapp/ui/group_edit_dialog.py` (変更) | `親グループ`の選択・親ごとの重複検証・削除確認の文言 |
| `src/todoapp/ui/group_list_dialog.py` (変更) | 階層表示・開閉・兄弟の間だけの並び替え |
| `src/todoapp/ui/group_pick_dialog.py` (変更) | 検索・最近使った・`↑`/`↓`/`Enter` |
| `src/todoapp/ui/edit_dialog.py` (変更) | グループ選択欄をパス表示・入力で絞り込み・最近使った先頭 |
| `src/todoapp/ui/formatting.py` (変更) | `format_group_tooltip()` |
| `src/todoapp/ui/main_view.py`・`list_view.py` (変更) | バッジのツールチップ(パスと各段の合計)・編集一覧の絞り込み(子孫を含む) |
| `src/todoapp/ui/category_summary_dialog.py` (変更) | `グループ別`タブの階層表示・開閉・直接の行・最上位ごとの円グラフ |
| `src/todoapp/main.py` (変更) | 削除確認の文言(子グループ) |
| `CLAUDE.md`・`README.md`・`docs/development.md`・`ui/help_dialog.py` (変更) | 仕様の反映 |
| `test/...` | 各タスクに記載 |

---

### Task 1: モデルと保存(`parent_id`・階層の補助・親の検証)

**Files:**
- Modify: `src/todoapp/domain/models.py`(`Group`と`validate_group_name()`の周辺)
- Test: `test/domain/test_group_hierarchy.py`(新規)、`test/repository/test_json_repository.py`

**Interfaces:**
- Produces(`domain/models.py`):
  - `GROUP_MAX_DEPTH = 3`、`GROUP_PATH_SEPARATOR = " / "`
  - `Group.parent_id: str | None = None`
  - `group_parent_id(groups_by_id: dict[str, Group], group: Group) -> str | None`(存在する親だけ。自分自身・存在しない親は`None`)
  - `group_path(groups: list[Group], group_id: str) -> list[Group]`(最上位→自分。無い場合は空)
  - `group_path_text(groups, group_id) -> str`(`A社案件 / テスト設計`)
  - `group_depth(groups, group_id) -> int`
  - `group_descendant_ids(groups, group_id) -> set[str]`
  - `group_height(groups, group_id) -> int`(葉は1)
  - `ordered_groups(groups) -> list[tuple[Group, int]]`(深さ優先。深さは最上位が1)
  - `validate_group_parent(groups, group_id: str | None, parent_id: str | None) -> str | None`(`group_id`が`None`は新規)
  - `selectable_group_parents(groups, group_id: str | None) -> list[tuple[Group, int]]`

- [ ] **Step 1: 失敗するテストを書く** — `test/domain/test_group_hierarchy.py`

```python
from todoapp.domain.models import (
    GROUP_MAX_DEPTH,
    Group,
    group_depth,
    group_descendant_ids,
    group_height,
    group_parent_id,
    group_path,
    group_path_text,
    ordered_groups,
    selectable_group_parents,
    validate_group_parent,
)


def _tree() -> list[Group]:
    a = Group(name="A社案件", id="a")
    b = Group(name="テスト設計", id="b", parent_id="a")
    c = Group(name="ログイン画面", id="c", parent_id="b")
    d = Group(name="B社案件", id="d")
    e = Group(name="製造", id="e", parent_id="a")
    return [a, b, c, d, e]


def test_parent_id_round_trips_and_defaults_to_none() -> None:
    group = Group(name="G", parent_id="p")
    assert Group.from_dict(group.to_dict()).parent_id == "p"
    legacy = Group(name="G").to_dict()
    legacy.pop("parent_id", None)
    assert Group.from_dict(legacy).parent_id is None


def test_group_path_depth_and_text() -> None:
    groups = _tree()
    assert [g.id for g in group_path(groups, "c")] == ["a", "b", "c"]
    assert group_depth(groups, "c") == 3
    assert group_depth(groups, "a") == 1
    assert group_path_text(groups, "c") == "A社案件 / テスト設計 / ログイン画面"
    assert group_path(groups, "missing") == []


def test_descendants_and_height() -> None:
    groups = _tree()
    assert group_descendant_ids(groups, "a") == {"b", "c", "e"}
    assert group_descendant_ids(groups, "c") == set()
    assert group_height(groups, "a") == 3
    assert group_height(groups, "e") == 1


def test_ordered_groups_is_depth_first_in_sibling_order() -> None:
    assert [(g.id, depth) for g, depth in ordered_groups(_tree())] == [
        ("a", 1), ("b", 2), ("c", 3), ("e", 2), ("d", 1),
    ]


def test_dangling_or_cyclic_parents_are_treated_as_top_level() -> None:
    dangling = Group(name="X", id="x", parent_id="gone")
    selfref = Group(name="Y", id="y", parent_id="y")
    p, q = Group(name="P", id="p", parent_id="q"), Group(name="Q", id="q", parent_id="p")
    groups = [dangling, selfref, p, q]
    by_id = {g.id: g for g in groups}
    assert group_parent_id(by_id, dangling) is None
    assert group_parent_id(by_id, selfref) is None
    assert {g.id for g, _ in ordered_groups(groups)} == {"x", "y", "p", "q"}  # 循環でも全て出る・止まる
    assert len(group_path(groups, "p")) <= 2


def test_validate_group_parent() -> None:
    groups = _tree()
    assert validate_group_parent(groups, None, None) is None
    assert validate_group_parent(groups, None, "gone") == "親グループが見つかりません"
    assert validate_group_parent(groups, None, "b") is None  # 新規を2段目の下(3段目)に作れる
    assert validate_group_parent(groups, None, "c") == f"グループは{GROUP_MAX_DEPTH}階層までです"  # 4段目は不可
    assert validate_group_parent(groups, "a", "a") == "自分自身や自分の子孫は親にできません"
    assert validate_group_parent(groups, "a", "c") == "自分自身や自分の子孫は親にできません"
    assert validate_group_parent(groups, "b", "d") is None  # 部分木(高さ2)をB社案件の下へ(深さ1+2=3)
    assert validate_group_parent(groups, "a", "d") == f"グループは{GROUP_MAX_DEPTH}階層までです"  # 高さ3の部分木は2段目以下へ置けない
    assert validate_group_parent(groups, "c", None) is None


def test_selectable_group_parents_excludes_self_descendants_and_too_deep() -> None:
    groups = _tree()
    assert [(g.id, depth) for g, depth in selectable_group_parents(groups, "b")] == [("a", 1), ("d", 1), ("e", 2)]
    assert [g.id for g, _ in selectable_group_parents(groups, None)] == ["a", "b", "d", "e"]
```

追加(`test/repository/test_json_repository.py`の既存のグループ往復テストの隣): `parent_id`付きのグループが保存・読み込みで保たれること、`parent_id`の無い既存データが最上位として読めること。

```python
def test_group_parent_id_round_trips_and_legacy_groups_are_top_level(tmp_path: Path) -> None:
    repository = JsonTodoRepository(tmp_path / "todos.json")
    parent = Group(name="A社案件")
    child = Group(name="テスト設計", parent_id=parent.id)
    repository.save(AppData(items=[], records=[], groups=[parent, child]))
    loaded = repository.load()
    assert [(g.name, g.parent_id) for g in loaded.groups] == [("A社案件", None), ("テスト設計", parent.id)]
```

(`Path`・`JsonTodoRepository`・`AppData`・`Group`が未インポートなら、既存のインポートに揃えて足す。)

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_group_hierarchy.py test/repository/test_json_repository.py -q`
Expected: FAIL(`ImportError: cannot import name 'GROUP_MAX_DEPTH'`など)

- [ ] **Step 3: 実装する** — `domain/models.py`

`Group`を次に置き換える:

```python
@dataclass
class Group:
    name: str
    color: str = CATEGORY_COLORS[0]
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    parent_id: str | None = None  # 親グループ。Noneは最上位(任意項目。無ければ最上位として読む)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "color": self.color, "parent_id": self.parent_id}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Group:
        return Group(
            id=data.get("id") or uuid.uuid4().hex,
            name=data["name"],
            color=data.get("color") or CATEGORY_COLORS[0],
            parent_id=data.get("parent_id"),
        )
```

`validate_group_name()`の直後に追加(`GROUP_NAME_MAX_LENGTH`の定義の隣に`GROUP_MAX_DEPTH = 3`・`GROUP_PATH_SEPARATOR = " / "`も置く):

```python
def group_parent_id(groups_by_id: dict[str, Group], group: Group) -> str | None:
    """存在する親だけを返す。自分自身・存在しない親は最上位(None)として扱う。"""
    parent_id = group.parent_id
    return parent_id if parent_id is not None and parent_id != group.id and parent_id in groups_by_id else None


def group_path(groups: list[Group], group_id: str) -> list[Group]:
    """最上位から自分までのグループ。循環があっても止まる。グループが無ければ空。"""
    by_id = {g.id: g for g in groups}
    path: list[Group] = []
    seen: set[str] = set()
    current = by_id.get(group_id)
    while current is not None and current.id not in seen:
        seen.add(current.id)
        path.append(current)
        parent_id = group_parent_id(by_id, current)
        current = by_id.get(parent_id) if parent_id is not None else None
    path.reverse()
    return path


def group_path_text(groups: list[Group], group_id: str) -> str:
    return GROUP_PATH_SEPARATOR.join(g.name for g in group_path(groups, group_id))


def group_depth(groups: list[Group], group_id: str) -> int:
    return len(group_path(groups, group_id))


def _group_children(groups: list[Group]) -> dict[str | None, list[Group]]:
    by_id = {g.id: g for g in groups}
    children: dict[str | None, list[Group]] = {}
    for group in groups:
        children.setdefault(group_parent_id(by_id, group), []).append(group)
    return children


def group_descendant_ids(groups: list[Group], group_id: str) -> set[str]:
    children = _group_children(groups)
    found: set[str] = set()
    stack = [group_id]
    while stack:
        for child in children.get(stack.pop(), []):
            if child.id not in found and child.id != group_id:
                found.add(child.id)
                stack.append(child.id)
    return found


def group_height(groups: list[Group], group_id: str) -> int:
    """そのグループを根とする部分木の段数(葉は1)。"""
    children = _group_children(groups)

    def height(gid: str, seen: frozenset[str]) -> int:
        return 1 + max((height(c.id, seen | {gid}) for c in children.get(gid, []) if c.id not in seen | {gid}), default=0)

    return height(group_id, frozenset())


def ordered_groups(groups: list[Group]) -> list[tuple[Group, int]]:
    """深さ優先(親→子(兄弟順)→孫)の並びと深さ(最上位が1)。循環などで到達できないグループは最上位として末尾に足す。"""
    children = _group_children(groups)
    result: list[tuple[Group, int]] = []
    seen: set[str] = set()

    def walk(parent_id: str | None, depth: int) -> None:
        for group in children.get(parent_id, []):
            if group.id in seen:
                continue
            seen.add(group.id)
            result.append((group, depth))
            walk(group.id, depth + 1)

    walk(None, 1)
    result.extend((g, 1) for g in groups if g.id not in seen)
    return result


def validate_group_parent(groups: list[Group], group_id: str | None, parent_id: str | None) -> str | None:
    """親グループの指定を検証する。`group_id`が`None`は新規。問題があれば表示用メッセージ、無ければNone。"""
    if parent_id is None:
        return None
    if not any(g.id == parent_id for g in groups):
        return "親グループが見つかりません"
    if group_id is not None and (parent_id == group_id or parent_id in group_descendant_ids(groups, group_id)):
        return "自分自身や自分の子孫は親にできません"
    height = group_height(groups, group_id) if group_id is not None else 1
    if group_depth(groups, parent_id) + height > GROUP_MAX_DEPTH:
        return f"グループは{GROUP_MAX_DEPTH}階層までです"
    return None


def selectable_group_parents(groups: list[Group], group_id: str | None) -> list[tuple[Group, int]]:
    """親に選べるグループ(深さ優先の並びと深さ)。自分・子孫・上限を超えるグループを除く。"""
    return [(g, depth) for g, depth in ordered_groups(groups) if validate_group_parent(groups, group_id, g.id) is None]
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain/test_group_hierarchy.py test/domain/test_group_models.py test/repository -q && uv run mypy src`
Expected: PASS・mypyエラーなし(`Group.to_dict()`が`parent_id`を含むので、`test_group_models`の往復テストも通る)

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/domain/models.py test/domain/test_group_hierarchy.py test/repository/test_json_repository.py
git commit -m "feat: グループに親子関係と階層の補助関数・親の検証を追加する"
```

---

### Task 2: サービスのグループ操作を階層対応にする(追加・編集・並び替え・削除・名前の重複)

**Files:**
- Modify: `src/todoapp/domain/service.py`(`is_group_name_taken`〜`delete_groups`)、`src/todoapp/ui/group_name_check.py`、`src/todoapp/ui/group_edit_dialog.py`(`_save`の呼び出しだけ)
- Test: `test/domain/test_groups.py`(既存の呼び出しを直し、階層のテストを足す)、`test/ui/test_group_name_check.py`

**Interfaces:**
- Consumes: Task 1 の`group_parent_id`・`ordered_groups`ほか
- Produces(`TodoService`):
  - `is_group_name_taken(name: str, parent_id: str | None = None, exclude_id: str | None = None) -> bool`(同じ親の中だけ。存在しない親は最上位として扱う)
  - `add_group(name: str, parent_id: str | None = None) -> Group`(`parent_id`が存在しなければ`KeyError`)
  - `edit_group(group_id: str, *, name: str, color: str, parent_id: str | None) -> None`(親が変わったら新しい兄弟の末尾へ)
  - `move_group_to(group_id, target_id)`(親が違えば`ValueError`)
  - `group_child_count(group_ids: Iterable[str]) -> int`(削除で繰り上がる子グループの数)
  - `delete_groups(group_ids)`(子を最も近い残る祖先の下へ繰り上げる)
- Produces(`ui/group_name_check.py`): `check_new_group_name(service, name, parent_id: str | None = None) -> str | None`

- [ ] **Step 1: 失敗するテストを書く** — `test/domain/test_groups.py`

まず既存テストを直す: `service.edit_group(a.id, name="A2", color="red")`に`parent_id=None`を足す(`edit_group`の`parent_id`が必須になるため)。その上で、次を末尾に足す。

```python
def test_name_uniqueness_is_scoped_to_the_same_parent() -> None:
    service = _service()
    a, b = service.add_group("A社"), service.add_group("B社")
    service.add_group("設計", parent_id=a.id)

    assert service.is_group_name_taken("設計", parent_id=a.id)
    assert not service.is_group_name_taken("設計", parent_id=b.id)  # 別の親の下は同名可
    assert not service.is_group_name_taken("設計")  # 最上位には無い
    assert service.is_group_name_taken("A社")  # 最上位同士は不可
    assert not service.is_group_name_taken("設計", parent_id="gone")  # 存在しない親は最上位として扱う


def test_add_group_with_unknown_parent_raises() -> None:
    with pytest.raises(KeyError):
        _service().add_group("X", parent_id="gone")


def test_edit_group_changing_parent_moves_it_to_the_end_of_the_new_siblings() -> None:
    service = _service()
    a, b = service.add_group("A"), service.add_group("B")
    x = service.add_group("X", parent_id=a.id)
    y = service.add_group("Y", parent_id=b.id)
    z = service.add_group("Z", parent_id=b.id)

    service.edit_group(x.id, name="X", color=x.color, parent_id=b.id)

    assert [g.name for g in service.groups if g.parent_id == b.id] == ["Y", "Z", "X"]
    service.edit_group(y.id, name="Y2", color=y.color, parent_id=b.id)  # 親が同じなら位置は変えない
    assert [g.name for g in service.groups if g.parent_id == b.id] == ["Y2", "Z", "X"]
    assert z.parent_id == b.id


def test_move_group_to_only_between_siblings() -> None:
    service = _service()
    a, b = service.add_group("A"), service.add_group("B")
    x = service.add_group("X", parent_id=a.id)
    y = service.add_group("Y", parent_id=a.id)

    service.move_group_to(y.id, x.id)
    assert [g.name for g in service.groups if g.parent_id == a.id] == ["Y", "X"]
    with pytest.raises(ValueError):
        service.move_group_to(x.id, b.id)


def test_delete_group_promotes_children_one_level_up_and_ungroups_its_items() -> None:
    service = _service()
    a = service.add_group("A")
    b = service.add_group("B", parent_id=a.id)
    c = service.add_group("C", parent_id=b.id)
    item = _item(service, "直接")
    other = _item(service, "孫")
    service.set_items_group([item.id], b.id)
    service.set_items_group([other.id], c.id)

    assert service.group_child_count([b.id]) == 1
    service.delete_groups([b.id])

    assert [g.id for g in service.groups] == [a.id, c.id]
    assert c.parent_id == a.id  # 1つ上の階層(削除したグループの親)へ
    assert item.group_id is None  # 直接入れていたアイテムはグループなしへ
    assert other.group_id == c.id  # 子孫のアイテムは巻き込まない


def test_delete_top_level_group_makes_children_top_level() -> None:
    service = _service()
    a = service.add_group("A")
    b = service.add_group("B", parent_id=a.id)
    service.delete_groups([a.id])
    assert b.parent_id is None


def test_delete_parent_and_child_together_promotes_grandchild_to_nearest_survivor() -> None:
    service = _service()
    a = service.add_group("A")
    b = service.add_group("B", parent_id=a.id)
    c = service.add_group("C", parent_id=b.id)
    service.delete_groups([b.id, c.id] + [])  # 孫Cも消す場合
    assert [g.id for g in service.groups] == [a.id]

    service = _service()
    a = service.add_group("A")
    b = service.add_group("B", parent_id=a.id)
    c = service.add_group("C", parent_id=b.id)
    d = service.add_group("D", parent_id=c.id)  # 4段は通常作れないが、データ上の防御として繰り上げが効くこと
    service.delete_groups([b.id, c.id])
    assert d.parent_id == a.id


def test_undo_restores_the_hierarchy() -> None:
    service = _service()
    a = service.add_group("A")
    b = service.add_group("B", parent_id=a.id)
    service.delete_groups([a.id])
    assert b.parent_id is None

    service.undo()

    restored = {g.id: g for g in service.groups}
    assert restored[b.id].parent_id == a.id
```

`test/ui/test_group_name_check.py`に追加:

```python
def test_name_check_is_scoped_to_the_parent() -> None:
    service = _service()  # 既存ファイルのヘルパーに合わせる
    parent = service.add_group("A社")
    service.add_group("設計", parent_id=parent.id)
    assert check_new_group_name(service, "設計", parent.id) == "同じ名前のグループが既にあります"
    assert check_new_group_name(service, "設計") is None
```

(`_service`相当のヘルパーが無ければ、そのファイルの既存テストが使う作り方に揃える。)

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_groups.py test/ui/test_group_name_check.py -q`
Expected: FAIL(`edit_group() missing ... parent_id`、`unexpected keyword argument 'parent_id'`など)

- [ ] **Step 3: 実装する** — `domain/service.py`

インポートに`group_parent_id`を足す。`is_group_name_taken`〜`delete_groups`を次に置き換える。

```python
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

    @undoable("グループを編集")
    def edit_group(self, group_id: str, *, name: str, color: str, parent_id: str | None) -> None:
        group = self._find_group(group_id)
        if parent_id is not None:
            self._find_group(parent_id)
        group.name = name
        group.color = color
        if group.parent_id != parent_id:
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
```

`ui/group_name_check.py`:

```python
def check_new_group_name(service: TodoService, name: str, parent_id: str | None = None) -> str | None:
    """新しいグループの名前を検証する(形式と、同じ親の中での重複)。問題があれば表示用メッセージ、無ければNone。"""
    error = validate_group_name(name)
    if error is None and service.is_group_name_taken(name, parent_id):
        return "同じ名前のグループが既にあります"
    return error
```

`ui/group_edit_dialog.py`の`_save`のうち、次の2か所を最小限に直す(`親グループ`の選択はTask 6で足す。ここでは現在の親を保つだけ):

```python
        group = next((g for g in self._service.groups if g.id == self._group_id), None)
        parent_id = group.parent_id if group is not None else None
        ...
        if error is None and self._service.is_group_name_taken(name, parent_id, exclude_id=self._group_id):
        ...
        self._service.edit_group(self._group_id, name=name, color=self._selected_color, parent_id=parent_id)
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain test/ui/test_group_name_check.py test/ui/test_group_list.py test/ui/test_group_assign.py -q --deselect test/ui/test_log_view.py::test_log_next_day_returns_to_today && uv run mypy src`
Expected: PASS

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/domain/service.py src/todoapp/ui/group_name_check.py src/todoapp/ui/group_edit_dialog.py test/domain/test_groups.py test/ui/test_group_name_check.py
git commit -m "feat: グループの追加・編集・並び替え・削除・名前の重複を階層に対応させる"
```

---

### Task 3: 合計の足し上げ(`GroupSummary`の階層・`direct`)

**Files:**
- Modify: `src/todoapp/domain/service.py`(`GroupSummary`・`group_summaries()`)
- Test: `test/domain/test_groups.py`

**Interfaces:**
- Consumes: Task 1 の`ordered_groups`・`group_descendant_ids`・`group_parent_id`
- Produces(`domain/service.py`):
  - `GroupTotals(NamedTuple)`: `item_count: int`・`estimate_seconds: int | None`・`cumulative_seconds: float`・`over_count: int`、プロパティ`remaining_seconds`
  - `GroupSummary`に`parent_id: str | None = None`・`depth: int = 1`・`direct: GroupTotals = GroupTotals(0, None, 0.0, 0)`を追加(既存の5項目は子孫を含む合計になる)。メソッド`as_direct() -> GroupSummary`(直接入れたアイテムだけの合計で置き換えたコピー)
  - `group_summaries()`は深さ優先の順で返す

- [ ] **Step 1: 失敗するテストを書く** — `test/domain/test_groups.py`

```python
def test_summaries_roll_up_descendants_and_keep_direct_totals() -> None:
    service = _service()
    a = service.add_group("A社案件")
    b = service.add_group("テスト設計", parent_id=a.id)
    c = service.add_group("ログイン画面", parent_id=b.id)
    direct = _item(service, "直接", estimate=1.0)
    mid = _item(service, "プロセス直下", estimate=2.0)
    leaf = _item(service, "動き", estimate=3.0)
    no_estimate = _item(service, "見積りなし")
    service.set_items_group([direct.id], a.id)
    service.set_items_group([mid.id], b.id)
    service.set_items_group([leaf.id, no_estimate.id], c.id)
    _spend(service, leaf, 4.0)  # 見積り3hを超過
    _spend(service, no_estimate, 1.0)

    summaries = {s.group.id: s for s in service.group_summaries()}

    top = summaries[a.id]
    assert (top.item_count, top.estimate_seconds, top.cumulative_seconds, top.over_count) == (4, 6 * 3600, 5 * 3600, 1)
    assert top.remaining_seconds == 3600
    assert top.direct.item_count == 1 and top.direct.estimate_seconds == 3600 and top.direct.cumulative_seconds == 0
    assert (summaries[b.id].item_count, summaries[b.id].estimate_seconds) == (3, 5 * 3600)
    assert (summaries[c.id].item_count, summaries[c.id].depth, summaries[c.id].parent_id) == (2, 3, b.id)
    assert top.depth == 1 and top.parent_id is None


def test_summaries_are_in_depth_first_order_and_as_direct_replaces_totals() -> None:
    service = _service()
    a = service.add_group("A")
    d = service.add_group("D")
    b = service.add_group("B", parent_id=a.id)
    item = _item(service, "x", estimate=1.0)
    service.set_items_group([item.id], a.id)

    summaries = service.group_summaries()

    assert [s.group.id for s in summaries] == [a.id, b.id, d.id]
    direct = summaries[0].as_direct()
    assert (direct.item_count, direct.estimate_seconds) == (1, 3600)
    assert summaries[1].estimate_seconds is None  # 見積りの無い子は`-`扱い(None)


def test_summary_with_dangling_parent_is_top_level_and_dangling_item_group_is_ignored() -> None:
    service = _service()
    orphan = service.add_group("孤児")
    orphan.parent_id = "gone"  # 保存データの手編集を想定
    item = _item(service, "x", estimate=1.0)
    item.group_id = "also-gone"

    [summary] = service.group_summaries()

    assert (summary.group.id, summary.depth, summary.parent_id, summary.item_count) == (orphan.id, 1, None, 0)
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_groups.py -q`
Expected: FAIL(`GroupSummary`に`depth`などが無い)

- [ ] **Step 3: 実装する** — `domain/service.py`

`GroupSummary`の定義を次に置き換える:

```python
class GroupTotals(NamedTuple):
    item_count: int
    estimate_seconds: int | None  # 見積りが設定されたアイテムの見積りの和。1件も無ければNone
    cumulative_seconds: float  # 全アイテム(見積り未設定を含む)の累積経過時間の和
    over_count: int  # 累積が見積りを超えているアイテムの数

    @property
    def remaining_seconds(self) -> float | None:
        """見積り合計 − 累積合計(マイナスは超過)。見積りが無ければNone。"""
        return None if self.estimate_seconds is None else self.estimate_seconds - self.cumulative_seconds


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

    @property
    def remaining_seconds(self) -> float | None:
        return None if self.estimate_seconds is None else self.estimate_seconds - self.cumulative_seconds

    def as_direct(self) -> GroupSummary:
        """直接入れたアイテムだけの合計に置き換えたコピー(表示の整形に同じ関数を使うため)。"""
        d = self.direct
        return self._replace(
            item_count=d.item_count,
            estimate_seconds=d.estimate_seconds,
            cumulative_seconds=d.cumulative_seconds,
            over_count=d.over_count,
        )


def _group_totals(members: list[TodoItem], cumulative: dict[str, float]) -> GroupTotals:
    # 見積りは10分=0.1666…時間のような小数で保存されるため、秒に丸める(`is_over_estimate`と同じ)
    estimates = {item.id: round(item.estimate_hours * 3600) for item in members}
    with_estimate = [seconds for seconds in estimates.values() if seconds > 0]
    over = sum(1 for item in members if 0 < estimates[item.id] < cumulative.get(item.id, 0.0))
    return GroupTotals(
        item_count=len(members),
        estimate_seconds=sum(with_estimate) if with_estimate else None,
        cumulative_seconds=sum(cumulative.get(item.id, 0.0) for item in members),
        over_count=over,
    )
```

(`TodoItem`・`ordered_groups`・`group_descendant_ids`をインポートに足す。`from __future__ import annotations`が無ければ、`as_direct`の戻り値は`"GroupSummary"`と書く。)

`group_summaries()`を次に置き換える:

```python
    def group_summaries(self) -> list[GroupSummary]:
        """全グループの合計(深さ優先の順)。記録は1回だけ走査する。親は子孫のアイテムを足し上げる。"""
        now = self._clock()
        cumulative: dict[str, float] = {}
        for record in self._data.records:
            cumulative[record.item_id] = cumulative.get(record.item_id, 0.0) + record.elapsed_seconds(now)
        groups = self._data.groups
        by_id = {g.id: g for g in groups}
        members_by_group: dict[str, list[TodoItem]] = {}
        for item in self._data.items:
            if item.group_id in by_id:
                members_by_group.setdefault(item.group_id, []).append(item)
        summaries: list[GroupSummary] = []
        for group, depth in ordered_groups(groups):
            own = members_by_group.get(group.id, [])
            members = own + [m for gid in group_descendant_ids(groups, group.id) for m in members_by_group.get(gid, [])]
            total = _group_totals(members, cumulative)
            summaries.append(
                GroupSummary(
                    group=group,
                    item_count=total.item_count,
                    estimate_seconds=total.estimate_seconds,
                    cumulative_seconds=total.cumulative_seconds,
                    over_count=total.over_count,
                    parent_id=group_parent_id(by_id, group),
                    depth=depth,
                    direct=_group_totals(own, cumulative),
                )
            )
        return summaries
```

注意: `item.group_id in by_id`は`None in dict`も安全。mypyが`members_by_group.setdefault(item.group_id, ...)`の`None`を指摘する場合は`if item.group_id is not None and item.group_id in by_id:`に直す。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain test/ui/test_formatting.py test/ui/test_category_summary_dialog.py test/ui/test_group_display.py -q --deselect test/ui/test_log_view.py::test_log_next_day_returns_to_today && uv run mypy src`
Expected: PASS(既存のグループ合計テストは、階層の無いグループでは値が変わらない)

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/domain/service.py test/domain/test_groups.py
git commit -m "feat: グループの合計に子孫を足し上げ、直接入れた分も持たせる"
```

---

### Task 4: 最近使ったグループとパス・検索の絞り込み

**Files:**
- Modify: `src/todoapp/domain/service.py`(`__init__`・`set_items_group`・`recent_groups`)
- Create: `src/todoapp/ui/group_pick_filter.py`
- Test: `test/domain/test_groups.py`、`test/ui/test_group_pick_filter.py`(新規)

**Interfaces:**
- Consumes: Task 1 の`ordered_groups`・`group_path`・`group_path_text`
- Produces:
  - `TodoService.recent_groups(limit: int = 5) -> list[Group]`(新しい順・重複なし・存在するものだけ)
  - `ui/group_pick_filter.py`: `class GroupFilterResult(NamedTuple)`: `rows: list[tuple[Group, int]]`(表示する行。一致した行と、その祖先)・`matched_ids: list[str]`(一致した行のIDを表示順に)。`filter_group_rows(groups: list[Group], query: str) -> GroupFilterResult`(空の検索語は全行・`matched_ids`は全ID)

- [ ] **Step 1: 失敗するテストを書く**

`test/domain/test_groups.py`:

```python
def test_recent_groups_are_newest_first_unique_and_skip_deleted() -> None:
    service = _service()
    a, b, c = service.add_group("A"), service.add_group("B"), service.add_group("C")
    items = [_item(service, name) for name in ("x", "y", "z", "w")]
    service.set_items_group([items[0].id], a.id)
    service.set_items_group([items[1].id], b.id)
    service.set_items_group([items[2].id], c.id)
    service.set_items_group([items[3].id], a.id)  # Aをもう一度: 先頭へ・重複しない

    assert [g.name for g in service.recent_groups()] == ["A", "C", "B"]
    service.delete_groups([c.id])
    assert [g.name for g in service.recent_groups()] == ["A", "B"]
    assert [g.name for g in service.recent_groups(limit=1)] == ["A"]


def test_clearing_the_group_does_not_touch_recent_groups() -> None:
    service = _service()
    a = service.add_group("A")
    item = _item(service, "x")
    service.set_items_group([item.id], a.id)
    service.set_items_group([item.id], None)
    assert [g.name for g in service.recent_groups()] == ["A"]


def test_recent_groups_are_limited_to_five_by_default() -> None:
    service = _service()
    item = _item(service, "x")
    for index in range(7):
        service.set_items_group([item.id], service.add_group(f"G{index}").id)
    assert [g.name for g in service.recent_groups()] == ["G6", "G5", "G4", "G3", "G2"]
```

`test/ui/test_group_pick_filter.py`:

```python
from todoapp.domain.models import Group
from todoapp.ui.group_pick_filter import filter_group_rows


def _groups() -> list[Group]:
    return [
        Group(name="A社案件", id="a"),
        Group(name="テスト設計", id="b", parent_id="a"),
        Group(name="ログイン画面", id="c", parent_id="b"),
        Group(name="製造", id="e", parent_id="a"),
        Group(name="B社案件", id="d"),
        Group(name="テスト設計", id="f", parent_id="d"),
    ]


def test_empty_query_returns_all_rows_in_tree_order() -> None:
    result = filter_group_rows(_groups(), "  ")
    assert [(g.id, depth) for g, depth in result.rows] == [("a", 1), ("b", 2), ("c", 3), ("e", 2), ("d", 1), ("f", 2)]
    assert result.matched_ids == ["a", "b", "c", "e", "d", "f"]


def test_query_matches_the_whole_path_and_keeps_ancestors() -> None:
    result = filter_group_rows(_groups(), "ログイン")
    assert [g.id for g, _ in result.rows] == ["a", "b", "c"]  # 祖先は文脈として残る
    assert result.matched_ids == ["c"]


def test_query_on_a_parent_name_matches_its_whole_subtree() -> None:
    result = filter_group_rows(_groups(), "b社")
    assert result.matched_ids == ["d", "f"]  # 大文字小文字は区別しない・子孫もパスに含まれる


def test_same_name_in_different_parents_is_told_apart_by_path() -> None:
    assert filter_group_rows(_groups(), "a社案件 / テスト").matched_ids == ["b", "c"]


def test_no_match_returns_nothing() -> None:
    result = filter_group_rows(_groups(), "存在しない")
    assert result.rows == [] and result.matched_ids == []
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/domain/test_groups.py test/ui/test_group_pick_filter.py -q`
Expected: FAIL(`recent_groups`・`group_pick_filter`が無い)

- [ ] **Step 3: 実装する**

`domain/service.py`: `__init__`に`self._recent_group_ids: list[str] = []`を足す(`self._history = UndoHistory()`の隣)。`set_items_group`を次に置き換え、`recent_groups`を足す:

```python
    @undoable("グループの設定")
    def set_items_group(self, item_ids: Iterable[str], group_id: str | None) -> None:
        if group_id is not None:
            self._find_group(group_id)
        ids = set(item_ids)
        for item in self._data.items:
            if item.id in ids:
                item.group_id = group_id
        if group_id is not None:
            # 最近使ったグループ(メモリのみ。Undoの対象にしない)
            self._recent_group_ids = [group_id] + [g for g in self._recent_group_ids if g != group_id]
            del self._recent_group_ids[10:]
        self._save()

    def recent_groups(self, limit: int = 5) -> list[Group]:
        """直近に割り当てたグループ(新しい順・重複なし)。削除されたグループは出さない。"""
        by_id = {g.id: g for g in self._data.groups}
        return [by_id[gid] for gid in self._recent_group_ids if gid in by_id][:limit]
```

`ui/group_pick_filter.py`:

```python
from __future__ import annotations

from typing import NamedTuple

from todoapp.domain.models import Group, group_path, group_path_text, ordered_groups


class GroupFilterResult(NamedTuple):
    rows: list[tuple[Group, int]]  # 表示する行(一致した行と、その祖先)と深さ
    matched_ids: list[str]  # 一致した行のID(表示順)


def filter_group_rows(groups: list[Group], query: str) -> GroupFilterResult:
    """検索語をパス(`A社案件 / テスト設計`)への部分一致で絞り込む。大文字小文字・前後の空白は無視する。"""
    rows = ordered_groups(groups)
    needle = query.strip().casefold()
    if not needle:
        return GroupFilterResult(rows, [g.id for g, _ in rows])
    matched = [g.id for g, _ in rows if needle in group_path_text(groups, g.id).casefold()]
    keep = set(matched)
    for group_id in matched:
        keep.update(g.id for g in group_path(groups, group_id))
    return GroupFilterResult([(g, depth) for g, depth in rows if g.id in keep], matched)
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/domain/test_groups.py test/ui/test_group_pick_filter.py -q && uv run mypy src`
Expected: PASS

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/domain/service.py src/todoapp/ui/group_pick_filter.py test/domain/test_groups.py test/ui/test_group_pick_filter.py
git commit -m "feat: 最近使ったグループとパスでの絞り込みを追加する"
```

---

### Task 5: グループ編集ダイアログの`親グループ`

**Files:**
- Modify: `src/todoapp/ui/group_edit_dialog.py`
- Test: `test/ui/test_group_list.py`(編集ダイアログのテストが既にあるファイル。無ければ`test/ui/test_group_hierarchy_ui.py`を新規)

**Interfaces:**
- Consumes: Task 1 の`selectable_group_parents`・`validate_group_parent`、Task 2 のサービス
- Produces: マーカー`group-parent-select`(`ui.select`。値は親のID、`None`は最上位)

- [ ] **Step 1: 失敗するテストを書く** — `test/ui/test_group_hierarchy_ui.py`(新規。以降のUIタスクのテストもここへ足す)

```python
"""グループの階層(親グループ・一覧の階層表示・選択)のUI。"""

from typing import Any

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, click_displayed, hides, make_item, press, set_value, shows
from todoapp.domain.models import Group


def _group_table(user: User) -> ui.table:
    [table] = [t for t in user.find(kind=ui.table).elements if any(c["name"] == "count" for c in t.columns)]
    return table


def _rows(user: User) -> list[dict[str, Any]]:
    return list(_group_table(user).rows)


def _select_row(user: User, group_id: str) -> None:
    UserInteraction(user, {_group_table(user)}, None).trigger("rowClick", [{}, {"id": group_id}])


async def _open_list(user: User) -> None:
    await user.open("/")
    await press(user, "G", shift=True)
    await shows(user, "グループ一覧")


async def _open_edit(user: User, group_id: str) -> None:
    await _open_list(user)
    _select_row(user, group_id)
    await press(user, "e")
    await shows(user, "グループの編集")


async def test_edit_dialog_changes_the_parent_and_moves_to_the_end_of_new_siblings(
    app_user: User, app_env: AppEnv
) -> None:
    a, b = Group(name="A社案件"), Group(name="B社案件")
    child = Group(name="設計", parent_id=a.id)
    app_env.seed(groups=[a, b, child])
    await _open_edit(app_user, child.id)

    set_value(app_user, "group-parent-select", b.id)
    click_displayed(app_user, "保存")

    await hides(app_user, "グループの編集")
    saved = {g.name: g.parent_id for g in app_env.todos().groups}
    assert saved["設計"] == b.id


async def test_parent_options_exclude_self_descendants_and_too_deep(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A")
    b = Group(name="B", parent_id=a.id)
    c = Group(name="C", parent_id=b.id)
    d = Group(name="D")
    app_env.seed(groups=[a, b, c, d])
    await _open_edit(app_user, b.id)

    [select] = app_user.find(marker="group-parent-select").elements
    assert isinstance(select, ui.select)
    # 自分(B)と子孫(C)は選べない。Bの高さは2なので、2段目(B自身の下)にもならない
    assert set(select.options) == {None, a.id, d.id}


async def test_same_name_is_allowed_under_a_different_parent_but_not_the_same_parent(
    app_user: User, app_env: AppEnv
) -> None:
    a, b = Group(name="A社案件"), Group(name="B社案件")
    app_env.seed(groups=[a, b, Group(name="設計", parent_id=a.id), Group(name="設計", parent_id=b.id)])
    await _open_edit(app_user, [g for g in app_env.todos().groups if g.parent_id == b.id][0].id)

    set_value(app_user, "group-parent-select", a.id)  # Aの下には既に「設計」がある
    click_displayed(app_user, "保存")
    await shows(app_user, "同じ名前のグループが既にあります")

    assert [g.parent_id for g in app_env.todos().groups if g.name == "設計"].count(a.id) == 1


async def test_delete_confirmation_mentions_children_and_items(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件")
    child = Group(name="設計", parent_id=a.id)
    item = make_item("x", group_id=a.id)
    app_env.seed(items=[item], groups=[a, child])
    await _open_edit(app_user, a.id)

    click_displayed(app_user, "削除")

    await shows(app_user, "子グループ1件は1つ上の階層へ移ります")
    await shows(app_user, "アイテム1件はグループなしに戻ります")
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_group_hierarchy_ui.py -q`
Expected: FAIL(`group-parent-select`が無い)

- [ ] **Step 3: 実装する** — `ui/group_edit_dialog.py`

インポートに`selectable_group_parents`・`validate_group_parent`を足す。`build()`の`グループ名`の行の後(`カラー`ラベルの前)に追加:

```python
            self._parent_select = (
                ui.select({None: "なし(最上位)"}, label="親グループ", value=None).classes("w-full").mark("group-parent-select")
            )
```

`open_for`の`self._select_color(group.color)`の前に追加:

```python
        options: dict[str | None, str] = {None: "なし(最上位)"}
        options.update(
            {g.id: "　" * (depth - 1) + g.name for g, depth in selectable_group_parents(self._service.groups, group_id)}
        )
        self._parent_select.set_options(options, value=group.parent_id if group.parent_id in options else None)
```

`_save`を次に置き換える(Task 2の暫定の`parent_id`取得は不要になる):

```python
    def _save(self) -> None:
        if self._group_id is None:
            return
        name = self._name_input.value.strip()
        parent_id = self._parent_select.value
        error = validate_group_name(name)
        if error is None:
            error = validate_group_parent(self._service.groups, self._group_id, parent_id)
        if error is None and self._service.is_group_name_taken(name, parent_id, exclude_id=self._group_id):
            error = "同じ名前のグループが既にあります"
        if error is not None:
            ui.notify(error, type="warning")
            return
        self._service.edit_group(self._group_id, name=name, color=self._selected_color, parent_id=parent_id)
        self.dialog.close()
        self._refresh_all()
```

`_confirm_delete`を次に置き換える:

```python
    def _confirm_delete(self) -> None:
        if self._group_id is None:
            return
        linked_count = self._service.group_item_count([self._group_id])
        child_count = self._service.group_child_count([self._group_id])
        if linked_count == 0 and child_count == 0:
            self._delete()
            return
        notes = []
        if child_count:
            notes.append(f"子グループ{child_count}件は1つ上の階層へ移ります")
        if linked_count:
            notes.append(f"アイテム{linked_count}件はグループなしに戻ります")
        self._confirm_dialog.open(f"このグループを削除します。{'。'.join(notes)}。削除しますか?", self._delete)
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_group_hierarchy_ui.py test/ui/test_group_list.py -q && uv run mypy src`
Expected: PASS(既存の`test_group_list.py`の削除確認の文言を検証しているテストがあれば、新しい文言(`アイテム1件はグループなしに戻ります`)に合わせて直す)

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/ui/group_edit_dialog.py test/ui/test_group_hierarchy_ui.py test/ui/test_group_list.py
git commit -m "feat: グループの編集ダイアログに親グループの選択を追加する"
```

---

### Task 6: グループ一覧の階層表示・開閉・兄弟の間だけの並び替え

**Files:**
- Modify: `src/todoapp/ui/group_list_dialog.py`
- Test: `test/ui/test_group_hierarchy_ui.py`

**Interfaces:**
- Consumes: Task 3 の`GroupSummary.depth`ほか
- Produces: 行の項目`depth: int`・`has_children: bool`・`collapsed: bool`を追加。表の`toggle`イベント(引数は行のID)で開閉。`GroupListDialog._collapsed: set[str]`(保存しない)。`_rendered_ids`は表示中の行だけ

- [ ] **Step 1: 失敗するテストを書く** — `test/ui/test_group_hierarchy_ui.py`に追加

```python
from test.ui.test_app_flows import _drop_row


def _tree() -> list[Group]:
    a = Group(name="A社案件", id="a")
    return [a, Group(name="設計", id="b", parent_id="a"), Group(name="製造", id="c", parent_id="a"), Group(name="B社案件", id="d")]


async def test_group_list_shows_the_tree_with_rolled_up_totals(app_user: User, app_env: AppEnv) -> None:
    groups = _tree()
    app_env.seed(
        items=[make_item("x", estimate_hours=1.0, group_id="b"), make_item("y", estimate_hours=2.0, group_id="c")],
        groups=groups,
    )
    await _open_list(app_user)

    rows = {r["id"]: r for r in _rows(app_user)}
    assert [r["id"] for r in _rows(app_user)] == ["a", "b", "c", "d"]
    assert (rows["a"]["depth"], rows["b"]["depth"]) == (1, 2)
    assert rows["a"]["count"] == 2 and rows["a"]["estimate"] == "03:00:00"  # 子孫を含む合計
    assert rows["a"]["has_children"] is True and rows["d"]["has_children"] is False


async def test_toggle_collapses_and_expands_children(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(groups=_tree())
    await _open_list(app_user)

    UserInteraction(app_user, {_group_table(app_user)}, None).trigger("toggle", "a")
    await _wait_until(lambda: [r["id"] for r in _rows(app_user)] == ["a", "d"], "子の行が閉じません")
    assert _rows(app_user)[0]["collapsed"] is True

    UserInteraction(app_user, {_group_table(app_user)}, None).trigger("toggle", "a")
    await _wait_until(lambda: len(_rows(app_user)) == 4, "子の行が開きません")


async def test_adding_from_the_list_creates_a_top_level_group(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(groups=_tree())
    await _open_list(app_user)

    app_user.find(content="新しいグループ名").type("C社案件").trigger("keydown.enter.exact")

    await _wait_until(lambda: len(_rows(app_user)) == 5, "グループが追加されません")
    assert [(g.name, g.parent_id) for g in app_env.todos().groups][-1] == ("C社案件", None)


async def test_dropping_among_siblings_reorders_but_other_parents_are_ignored(
    app_user: User, app_env: AppEnv
) -> None:
    app_env.seed(groups=_tree())
    await _open_list(app_user)

    _drop_row(app_user, column="count", fixed_rows=0, old_index=1, new_index=2)  # 設計→製造の位置(兄弟)
    await _wait_until(lambda: [g.id for g in app_env.todos().groups] == ["a", "c", "b", "d"], "兄弟の並び替えができません")

    _drop_row(app_user, column="count", fixed_rows=0, old_index=0, new_index=1)  # A社案件を、自分の子(別の親)の行へ
    assert [g.id for g in app_env.todos().groups] == ["a", "c", "b", "d"]  # 無視される
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_group_hierarchy_ui.py -q`
Expected: FAIL(行に`depth`が無い・`toggle`が効かない)

- [ ] **Step 3: 実装する** — `ui/group_list_dialog.py`

インポートに`group_parent_id`を足す。`__init__`に`self._collapsed: set[str] = set()`を足す。`build()`の`body-cell-name`スロットを次に置き換え、`self.table.on("rowClick", ...)`の隣に`toggle`を登録する:

```python
            self.table.on("toggle", self._on_toggle)
            self.table.add_slot(
                "body-cell-name",
                r"""
                <q-td :props="props">
                    <div class="row items-center no-wrap" :style="{ paddingLeft: (props.row.depth - 1) * 1.25 + 'rem' }">
                        <q-btn v-if="props.row.has_children" flat dense round size="xs"
                               :icon="props.row.collapsed ? 'chevron_right' : 'expand_more'"
                               @click.stop="() => $parent.$emit('toggle', props.row.id)" />
                        <span v-else style="display: inline-block; width: 1.75rem"></span>
                        <q-badge :color="props.row.color" class="ellipsis" style="max-width: 100%">
                            {{ props.row.name }}
                            <q-tooltip max-width="20rem" style="word-break: break-all">{{ props.row.name }}</q-tooltip>
                        </q-badge>
                    </div>
                </q-td>
                """,
            )
```

`refresh()`の行の組み立て部分を次に置き換える(`self._rendered_ids`以降はそのまま):

```python
    def refresh(self) -> None:
        summaries = self._service.group_summaries()
        parent_of = {s.group.id: s.parent_id for s in summaries}
        # 存在しなくなったグループの開閉状態は捨てる
        self._collapsed &= set(parent_of)
        parents_with_children = {s.parent_id for s in summaries if s.parent_id is not None}

        def hidden(group_id: str) -> bool:
            parent = parent_of.get(group_id)
            seen: set[str] = set()
            while parent is not None and parent not in seen:
                if parent in self._collapsed:
                    return True
                seen.add(parent)
                parent = parent_of.get(parent)
            return False

        rows = []
        for summary in summaries:
            if hidden(summary.group.id):
                continue
            remaining, over = format_group_remaining(summary)
            rows.append(
                {
                    "id": summary.group.id,
                    "name": summary.group.name,
                    "color": summary.group.color,
                    "depth": summary.depth,
                    "has_children": summary.group.id in parents_with_children,
                    "collapsed": summary.group.id in self._collapsed,
                    "count": summary.item_count,
                    "estimate": format_duration(summary.estimate_seconds) if summary.estimate_seconds is not None else "-",
                    "cumulative": format_duration(summary.cumulative_seconds),
                    "remaining": remaining,
                    "over": over,
                }
            )
        self._rendered_ids = [str(row["id"]) for row in rows]
        self.table.update_rows(rows, clear_selection=False)
        # 削除・Undo・折りたたみで見えなくなったグループを選択から外し、表のチェックを選択状態に揃える
        valid = set(self._rendered_ids)
        self._state.select_groups(self._state.selected_group_ids & valid)
        if self._state.selected_group_id not in valid:
            self._state.select_group(None)
        self.table.selected = [{"id": i} for i in self._rendered_ids if i in self._state.selected_group_ids]

    def _on_toggle(self, e: GenericEventArguments) -> None:
        group_id = e.args if isinstance(e.args, str) else e.args[0]
        self._collapsed ^= {group_id}
        self.refresh()
```

`_on_reorder`を次に置き換える:

```python
    def _on_reorder(self, old_index: int, new_index: int) -> None:
        ids = self._rendered_ids
        if 0 <= old_index < len(ids) and 0 <= new_index < len(ids) and old_index != new_index:
            by_id = {g.id: g for g in self._service.groups}
            moved = by_id.get(ids[old_index])
            target = by_id.get(ids[new_index])
            if moved is not None:
                wanted = group_parent_id(by_id, moved)
                # 移動先の行が兄弟の子孫なら、その兄弟の位置へ入れる。別の親の行なら無視する
                seen: set[str] = set()
                while target is not None and target.id not in seen and group_parent_id(by_id, target) != wanted:
                    seen.add(target.id)
                    parent = group_parent_id(by_id, target)
                    target = by_id.get(parent) if parent is not None else None
                if target is not None and group_parent_id(by_id, target) == wanted and target.id != moved.id:
                    self._service.move_group_to(moved.id, target.id)
        self._refresh_all()
```

`_add_group`は`check_new_group_name(self._service, name)`のまま(最上位)。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_group_hierarchy_ui.py test/ui/test_group_list.py test/ui/test_app_flows.py -q --deselect test/ui/test_log_view.py::test_log_next_day_returns_to_today && uv run mypy src`
Expected: PASS(「別の親の行へのドロップ」のテストでは、行1・行0が親子なので`target`が見つからず無視される)

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/ui/group_list_dialog.py test/ui/test_group_hierarchy_ui.py
git commit -m "feat: グループ一覧を階層表示にし、開閉と兄弟の間だけの並び替えに対応する"
```

---

### Task 7: 割り当てダイアログの検索・最近使った・キーボード

**Files:**
- Modify: `src/todoapp/ui/group_pick_dialog.py`
- Test: `test/ui/test_group_assign.py`(既存の割り当てテストを新しい構造に合わせ、足す)

**Interfaces:**
- Consumes: Task 4 の`filter_group_rows`・`recent_groups`
- Produces: マーカー`group-pick-search`(検索欄)。候補は`最近使った`(検索語が空のときだけ)→絞り込み後の一覧の順。`↑`/`↓`(`keydown.up`・`keydown.down`)で候補のカーソルを動かし、`Enter`(`keydown.enter.exact`)でカーソルの候補を割り当てる。カーソルの行は`bg-blue-1`で示す

- [ ] **Step 1: 失敗するテストを書く** — `test/ui/test_group_assign.py`に追加

```python
def _tree_groups() -> list[Group]:
    a = Group(name="A社案件", id="a")
    return [
        a,
        Group(name="テスト設計", id="b", parent_id="a"),
        Group(name="ログイン画面", id="c", parent_id="b"),
        Group(name="製造", id="e", parent_id="a"),
        Group(name="B社案件", id="d"),
    ]


async def _open_pick(app_user: User, app_env: AppEnv, **item_kwargs: str | None) -> None:
    app_env.seed(items=[make_item("画面A", **item_kwargs)], groups=_tree_groups())
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "a")
    await shows(app_user, "グループを選択")


async def test_pick_dialog_shows_the_tree_with_indent(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)
    for name in ("A社案件", "テスト設計", "ログイン画面", "製造", "B社案件"):
        await shows(app_user, name)


async def test_search_filters_by_path_and_enter_assigns_the_first_match(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)

    search = app_user.find(marker="group-pick-search")
    search.type("ログイン")
    await hides(app_user, "B社案件")  # 一致しない行は消える
    await shows(app_user, "A社案件")  # 祖先は文脈として残る
    search.trigger("keydown.enter.exact")

    await hides(app_user, "グループを選択")
    assert app_env.todos().items[0].group_id == "c"


async def test_arrow_keys_move_the_cursor_and_enter_assigns(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)

    search = app_user.find(marker="group-pick-search")
    search.type("案件")  # A社案件・B社案件が一致(テスト設計などは祖先ではないので出ない)
    await hides(app_user, "ログイン画面")
    search.trigger("keydown.down")
    search.trigger("keydown.enter.exact")

    await hides(app_user, "グループを選択")
    assert app_env.todos().items[0].group_id == "d"  # 先頭(A社案件)から1つ下(B社案件)


async def test_enter_with_no_match_assigns_nothing(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)
    search = app_user.find(marker="group-pick-search")
    search.type("存在しない")
    await shows(app_user, "該当するグループがありません")
    search.trigger("keydown.enter.exact")
    assert app_env.todos().items[0].group_id is None
    await shows(app_user, "グループを選択")  # 閉じない


async def test_recent_groups_are_listed_first_and_enter_picks_the_most_recent(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env, group_id="c")  # 既に「ログイン画面」へ入れている状態から始める
    click_displayed(app_user, "製造")  # 製造を割り当てる(これが最近使ったに入る)
    await hides(app_user, "グループを選択")

    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    await shows(app_user, "最近使った")
    await shows(app_user, "A社案件 / 製造")  # 最近使ったはパスつきで出す
    app_user.find(marker="group-pick-search").trigger("keydown.enter.exact")  # 検索が空のEnter=先頭の最近使った

    await hides(app_user, "グループを選択")
    assert app_env.todos().items[0].group_id == "e"


async def test_recent_group_that_was_deleted_is_not_listed(app_user: User, app_env: AppEnv) -> None:
    await _open_pick(app_user, app_env)
    click_displayed(app_user, "製造")  # 製造が最近使ったに入る
    await hides(app_user, "グループを選択")

    await press(app_user, "G", shift=True)  # グループ一覧から製造を削除する(アイテムが属するので確認が出る)
    await shows(app_user, "グループ一覧")
    UserInteraction(app_user, {_group_table(app_user)}, None).trigger("rowClick", [{}, {"id": "e"}])
    await press(app_user, "Delete")
    await shows(app_user, "グループなしに戻ります")
    app_user.find(kind=ui.button, content="削除する").click()
    await _wait_until(lambda: all(g.id != "e" for g in app_env.todos().groups), "グループが削除されません")
    await press(app_user, "Escape")  # 一覧を閉じる
    await hides(app_user, "グループ一覧")

    click_row(app_user, "画面A")
    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    await hides(app_user, "A社案件 / 製造")  # 最近使ったに出ない


テストファイルの先頭のインポートに、`from test.ui.harness import _wait_until`と`from test.ui.test_group_hierarchy_ui import _group_table`(または同等のヘルパー)を足す。

既存の`test_a_key_assigns_the_group_to_all_selected_items`などは、グループがフラット(最上位)のままなので、そのまま通る。

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_group_assign.py -q`
Expected: FAIL(`group-pick-search`が無い)

- [ ] **Step 3: 実装する** — `ui/group_pick_dialog.py`を次に置き換える

```python
from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from todoapp.domain.models import GROUP_NAME_MAX_LENGTH, group_path_text
from todoapp.domain.service import TodoService
from todoapp.ui.dialog_base import DialogMixin
from todoapp.ui.group_name_check import check_new_group_name
from todoapp.ui.group_pick_filter import filter_group_rows
from todoapp.ui.js_handlers import IME_SAFE_ENTER_HANDLER

_CURSOR_CLASS = "bg-blue-1"


class GroupPickDialog(DialogMixin):
    """選択中のアイテムへグループをまとめて割り当てる(`グループなし`で外す)。検索・最近使った・`↑`/`↓`/`Enter`で選べる。"""

    def __init__(self, service: TodoService, refresh_all: Callable[[], None]) -> None:
        self._service = service
        self._refresh_all = refresh_all
        self._item_ids: set[str] = set()
        self._candidates: list[str] = []  # キーボードで選べる候補(表示順)
        self._cursor: int | None = None

    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-96 gap-2"):
            ui.label("グループを選択").classes("text-lg font-bold")
            self._count_label = ui.label("").classes("text-sm text-gray-500")
            self._search = (
                ui.input(placeholder="検索(親の名前でも探せます。↑↓で選んでEnter)")
                .props("dense clearable")
                .classes("w-full")
                .mark("group-pick-search")
            )
            self._search.on_value_change(self._render)
            self._search.on("keydown.enter.exact", self._on_enter, js_handler=IME_SAFE_ENTER_HANDLER)
            self._search.on("keydown.down", lambda: self._move(1))
            self._search.on("keydown.up", lambda: self._move(-1))
            self._container = ui.column().classes("w-full gap-1").style("max-height: 50vh; overflow-y: auto")
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                self._new_group_input = ui.input(placeholder="新しいグループ名(追加して割り当て)").props(
                    f"maxlength={GROUP_NAME_MAX_LENGTH}"
                ).classes("flex-grow")
                self._new_group_input.on("keydown.enter.exact", self._create_and_assign, js_handler=IME_SAFE_ENTER_HANDLER)
                ui.button("追加", on_click=self._create_and_assign)
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end")

    def open_for(self, item_ids: set[str]) -> None:
        self._item_ids = set(item_ids)
        self._new_group_input.value = ""
        self._search.value = ""
        self._count_label.set_text(f"{len(self._item_ids)}件のアイテム")
        self._render()
        self.dialog.open()
        self._search.run_method("focus")

    def _render(self) -> None:
        groups = self._service.groups
        query = str(self._search.value or "")
        result = filter_group_rows(groups, query)
        recents = [] if query.strip() else self._service.recent_groups()
        recent_ids = [g.id for g in recents]
        # 候補の順は、最近使った → 絞り込み後の一覧。検索中は、最初に一致した行から始める
        self._candidates = recent_ids + [g.id for g, _ in result.rows]
        if recent_ids:
            self._cursor = 0
        elif query.strip() and result.matched_ids:
            self._cursor = self._candidates.index(result.matched_ids[0])
        else:
            self._cursor = None
        self._container.clear()
        with self._container:
            if recents:
                ui.label("最近使った").classes("text-xs text-gray-500 mt-1")
                for group in recents:
                    self._row(group.id, group_path_text(groups, group.id), group.color, depth=1)
            if not query.strip():
                ui.label("グループなし").classes("w-full px-3 py-1 rounded cursor-pointer bg-grey-3").on(
                    "click", lambda: self._assign(None)
                )
            if not result.rows:
                ui.label("該当するグループがありません").classes("text-gray-400 italic px-3")
            for group, depth in result.rows:
                self._row(group.id, group.name, group.color, depth, tooltip=group_path_text(groups, group.id))
        self._mark_cursor()

    def _row(self, group_id: str, text: str, color: str, depth: int, tooltip: str | None = None) -> None:
        label = ui.label(text).classes(f"w-full px-3 py-1 rounded cursor-pointer text-white bg-{color} ellipsis")
        label.style(f"margin-left: {(depth - 1) * 1.25}rem; width: calc(100% - {(depth - 1) * 1.25}rem)")
        label.props(f'data-group-id="{group_id}"')
        label.on("click", lambda gid=group_id: self._assign(gid))
        if tooltip:
            with label:
                ui.tooltip(tooltip)

    def _mark_cursor(self) -> None:
        """カーソルの行(最初に一致する行)を強調する。同じグループが最近使ったにも一覧にも出るため、先に見つかった方を使う。"""
        for element in self._container.descendants():
            if isinstance(element, ui.label) and element.props.get("data-group-id"):
                element.classes(remove=_CURSOR_CLASS)
        if self._cursor is None or not self._candidates:
            return
        wanted = self._candidates[self._cursor]
        for element in self._container.descendants():
            if isinstance(element, ui.label) and element.props.get("data-group-id") == wanted:
                element.classes(add=_CURSOR_CLASS)
                break

    def _move(self, delta: int) -> None:
        if not self._candidates:
            return
        start = -1 if self._cursor is None else self._cursor
        self._cursor = max(0, min(len(self._candidates) - 1, start + delta)) if self._cursor is not None else (0 if delta > 0 else len(self._candidates) - 1)
        self._mark_cursor()

    def _on_enter(self) -> None:
        if self._cursor is None or not self._candidates:
            return
        self._assign(self._candidates[self._cursor])

    def _create_and_assign(self) -> None:
        name = self._new_group_input.value.strip()
        error = check_new_group_name(self._service, name)
        if error is not None:
            ui.notify(error, type="warning")
            return
        self._assign(self._service.add_group(name).id)

    def _assign(self, group_id: str | None) -> None:
        if group_id is not None and not self._service.group_exists(group_id):
            ui.notify("グループが見つかりません(別の画面で削除された可能性があります)", type="warning")
            self.dialog.close()
            self._refresh_all()
            return
        self._service.set_items_group(self._item_ids, group_id)
        self.dialog.close()
        self._refresh_all()
```

注意:
- `label.props('data-group-id="..."')`はテストで`element.props`から読むためのもの。NiceGUIのラベルは任意の`data-*`属性を`props`で持てる。もし`_mark_cursor`の検索が`ui.label`の`props`で動かない場合は、`self._row_elements: dict[str, list[ui.label]]`を`_row`で貯めて、そこから引く形に直す(挙動は同じ)。
- `_move`は読みにくいので、実装時に次の等価な形に整理してよい: カーソルが`None`なら`↓`で先頭・`↑`で末尾、それ以外は`max(0, min(last, cursor + delta))`。
- `Enter`のキー判定は、既存の`IME_SAFE_ENTER_HANDLER`(日本語変換確定のEnterを除く)を使う。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_group_assign.py test/ui/test_group_hierarchy_ui.py -q && uv run mypy src`
Expected: PASS

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/ui/group_pick_dialog.py test/ui/test_group_assign.py
git commit -m "feat: グループの割り当てダイアログに検索・最近使った・キーボード選択を追加する"
```

---

### Task 8: アイテム編集フォームのグループ選択(パス表示・入力で絞り込み・最近使った先頭)

**Files:**
- Modify: `src/todoapp/ui/edit_dialog.py`(`_group_select`の生成と`_set_group_options`)
- Test: `test/ui/test_group_assign.py`

**Interfaces:**
- Consumes: Task 1 の`group_path_text`・`ordered_groups`、Task 4 の`recent_groups`
- Produces: `_group_select`は`with_input=True`の`ui.select`(Quasarが、入力した文字でラベルを絞り込む)。選択肢のラベルは**パス全体**(`A社案件 / テスト設計 / ログイン画面`)で、順は`グループなし`→最近使った(重複させず先頭へ移す)→深さ優先の一覧。

- [ ] **Step 1: 失敗するテストを書く** — `test/ui/test_group_assign.py`に追加

```python
async def test_edit_form_options_are_paths_with_recent_first(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A"), make_item("画面B")], groups=_tree_groups())
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "a")
    await shows(app_user, "グループを選択")
    click_displayed(app_user, "製造")  # 製造を最近使ったにする
    await hides(app_user, "グループを選択")

    click_row(app_user, "画面B")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    [select] = app_user.find(marker="edit-group").elements
    assert isinstance(select, ui.select)
    labels = list(select.options.values()) if isinstance(select.options, dict) else []
    assert labels[0] == "グループなし"
    assert labels[1] == "A社案件 / 製造"  # 最近使ったが先頭(重複しない)
    assert labels.count("A社案件 / 製造") == 1
    assert "A社案件 / テスト設計 / ログイン画面" in labels
    assert select.props.get("use-input") is True or "use-input" in select.props  # 入力で絞り込める


async def test_edit_form_can_assign_a_nested_group(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A")], groups=_tree_groups())
    await app_user.open("/")
    click_row(app_user, "画面A")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    set_value(app_user, "edit-group", "c")
    click_displayed(app_user, "保存")

    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].group_id == "c"
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_group_assign.py -q`
Expected: FAIL(ラベルがパスでない・`use-input`が無い)

- [ ] **Step 3: 実装する** — `ui/edit_dialog.py`

インポートに`group_path_text`・`ordered_groups`を足す。`_group_select`の生成を次に変える:

```python
                self._group_select = (
                    ui.select({None: "グループなし"}, label="グループ(入力で絞り込み)", value=None, with_input=True)
                    .classes("flex-grow")
                    .mark("edit-group")
                )
```

`_set_group_options`を次に置き換える:

```python
    def _set_group_options(self, selected: str | None) -> None:
        groups = self._service.groups
        options: dict[str | None, str] = {None: "グループなし"}
        recent_ids = [g.id for g in self._service.recent_groups()]
        # ラベルはパス全体(親の名前でも絞り込める)。最近使ったグループを先頭へ移す(重複させない)
        for group_id in recent_ids:
            options[group_id] = group_path_text(groups, group_id)
        for group, _ in ordered_groups(groups):
            if group.id not in options:
                options[group.id] = group_path_text(groups, group.id)
        self._group_select.set_options(options, value=selected if selected in options else None)
```

(`with_input=True`が`use-input`プロップを付けること、ラベルで絞り込むことは、実装時にNiceGUI 4.0の`ui.select`で確認する。付かない場合は`.props("use-input input-debounce=0")`で足す。)

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_group_assign.py test/ui/test_group_display.py -q && uv run mypy src`
Expected: PASS(既存の`test_edit_form_assigns_and_clears_the_group`は、IDで値を設定するので影響を受けない)

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/ui/edit_dialog.py test/ui/test_group_assign.py
git commit -m "feat: アイテム編集フォームのグループ選択をパス表示・入力で絞り込みにする"
```

---

### Task 9: メインパネル・編集一覧の表示(パスのツールチップ・子孫を含む絞り込み)

**Files:**
- Modify: `src/todoapp/ui/formatting.py`(`format_group_tooltip`)、`src/todoapp/ui/main_view.py`(バッジのツールチップ)、`src/todoapp/ui/list_view.py`(絞り込みの選択肢・条件)
- Test: `test/ui/test_formatting.py`、`test/ui/test_group_display.py`

**Interfaces:**
- Consumes: Task 3 の`GroupSummary`、Task 1 の`group_path`・`ordered_groups`・`group_descendant_ids`
- Produces: `format_group_tooltip(path_summaries: list[GroupSummary]) -> str`(1段だけなら従来の`名前\n見積り … / 累積 … / 残り …`。2段以上なら1行目にパス、続けて各段の`名前: 見積り … / 累積 … / 残り …`)

- [ ] **Step 1: 失敗するテストを書く**

`test/ui/test_formatting.py`:

```python
def test_format_group_tooltip_for_a_single_level_keeps_the_old_format() -> None:
    summary = GroupSummary(Group(name="テスト設計"), 1, 7200, 1800.0, 0)
    assert format_group_tooltip([summary]) == f"テスト設計\n{format_group_summary(summary)}"


def test_format_group_tooltip_lists_the_path_and_each_level() -> None:
    a = GroupSummary(Group(name="A社案件"), 3, 10800, 3600.0, 0)
    b = GroupSummary(Group(name="テスト設計"), 2, 7200, 1800.0, 0)
    text = format_group_tooltip([a, b])
    assert text.splitlines()[0] == "A社案件 / テスト設計"
    assert text.splitlines()[1] == f"A社案件: {format_group_summary(a)}"
    assert text.splitlines()[2] == f"テスト設計: {format_group_summary(b)}"
```

(`GroupSummary`・`Group`・`format_group_tooltip`のインポートを足す。)

`test/ui/test_group_display.py`に、編集一覧の絞り込みのテストを追加(既存の編集一覧の絞り込みテストの作りに合わせる。`list-group-filter`のセレクトを`set_value`で切り替える):

```python
async def test_edit_list_filter_on_a_parent_includes_descendants(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    other = Group(name="B社案件", id="d")
    app_env.seed(
        items=[
            make_item("直接", group_id="a"),
            make_item("子", group_id="b"),
            make_item("別", group_id="d"),
        ],
        groups=[a, b, other],
    )
    await app_user.open("/")
    await press(app_user, "Escape")
    await shows(app_user, "編集一覧")

    set_value(app_user, "list-group-filter", "a")

    await shows(app_user, "子")
    await shows(app_user, "直接")
    await hides(app_user, "別")


async def test_main_badge_tooltip_shows_the_path_and_each_level(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    app_env.seed(items=[make_item("動き", group_id="b", estimate_hours=1.0)], groups=[a, b])
    await app_user.open("/")
    await shows(app_user, "動き")

    tooltips = [t.text for t in app_user.find(kind=ui.tooltip).elements if "A社案件 / 設計" in str(getattr(t, "text", ""))]
    assert tooltips, "パスのツールチップが見つかりません"
    assert "A社案件:" in tooltips[0] and "設計:" in tooltips[0]
```

(ツールチップの読み出し方は、既存の`test_group_display.py`のバッジのツールチップのテストに合わせる。)

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_formatting.py test/ui/test_group_display.py -q`
Expected: FAIL(`format_group_tooltip`が無い・子孫が絞り込まれない)

- [ ] **Step 3: 実装する**

`ui/formatting.py`(`format_group_summary`の直後):

```python
def format_group_tooltip(path_summaries: list[GroupSummary]) -> str:
    """バッジのツールチップ。1段ならグループ名と合計、2段以上ならパスと各段の合計。"""
    if len(path_summaries) == 1:
        only = path_summaries[0]
        return f"{only.group.name}\n{format_group_summary(only)}"
    lines = [" / ".join(s.group.name for s in path_summaries)]
    lines.extend(f"{s.group.name}: {format_group_summary(s)}" for s in path_summaries)
    return "\n".join(lines)
```

`ui/main_view.py`: インポートの`format_group_summary`を`format_group_tooltip`に替え、`group_path`を`todoapp.domain.models`からインポートする。バッジの部分(466〜470行付近)を次にする:

```python
            summary = self._group_summaries.get(item.group_id) if item.group_id else None
            if summary is not None:
                group = summary.group
                path = [self._group_summaries[g.id] for g in group_path(self._service.groups, group.id) if g.id in self._group_summaries]
                with ui.badge(group.name).props(f"color={group.color}").classes("ellipsis").style("max-width: 12rem"):
                    ui.tooltip(format_group_tooltip(path)).style("white-space: pre-line")
```

(元のコードの周辺の分岐構造は変えない。`format_group_summary`が他で使われていなければインポートから外す。)

`ui/list_view.py`: インポートに`group_descendant_ids`・`ordered_groups`を足し、選択肢と条件を次に変える。

```python
        groups_by_id = {g.id: g for g in self._service.groups}
        group_options = {_GROUP_ALL: "すべて", _GROUP_NONE: "グループなし"}
        group_options.update({g.id: "　" * (depth - 1) + g.name for g, depth in ordered_groups(self._service.groups)})
        ...
        group_filter = self._group_filter.value
        filter_ids = (
            {group_filter} | group_descendant_ids(self._service.groups, group_filter)
            if group_filter in groups_by_id
            else set()
        )
        ...
            if group_filter not in (_GROUP_ALL, _GROUP_NONE) and item.group_id not in filter_ids:
                continue
```

(`item.group_id != group_filter`だった条件を、`item.group_id not in filter_ids`に置き換える。合計行は`group_summaries()`の`s.group.id == group_filter`のまま、足し上げ済みの値になる。)

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_formatting.py test/ui/test_group_display.py test/ui/test_app_flows.py -q --deselect test/ui/test_log_view.py::test_log_next_day_returns_to_today && uv run mypy src`
Expected: PASS

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/ui/formatting.py src/todoapp/ui/main_view.py src/todoapp/ui/list_view.py test/ui/test_formatting.py test/ui/test_group_display.py
git commit -m "feat: バッジのツールチップにパスと各段の合計を出し、編集一覧の絞り込みを子孫まで含める"
```

---

### Task 10: 集計画面の`グループ別`タブ(階層・開閉・直接の行・最上位ごとの円グラフ)

**Files:**
- Modify: `src/todoapp/ui/category_summary_dialog.py`(`group_pie_data`・`_refresh_groups`・`_render_group_row`)
- Test: `test/ui/test_category_summary_dialog.py`

**Interfaces:**
- Consumes: Task 3 の`GroupSummary.depth`・`as_direct()`・`direct`
- Produces: `group_pie_data()`は`depth == 1`の最上位だけを、子孫を含む`cumulative_seconds`で描く。表は、インデントと`▼`/`▶`の開閉(`CategorySummaryDialog._collapsed_groups: set[str]`、開くたびに空から)、子を持つグループで直接入れたアイテムがある場合に`(このグループに直接入れたもの)`の行(深さ+1・灰色・斜体)

- [ ] **Step 1: 失敗するテストを書く** — `test/ui/test_category_summary_dialog.py`(既存の`group_pie_data`のテストの隣)

```python
def test_group_pie_data_uses_top_level_groups_with_rolled_up_totals() -> None:
    a = Group(name="A社案件", color="red", id="a")
    b = Group(name="設計", color="blue", id="b", parent_id="a")
    summaries = [
        GroupSummary(a, 3, 3600, 5400.0, 0, parent_id=None, depth=1),
        GroupSummary(b, 2, 3600, 3600.0, 0, parent_id="a", depth=2),
        GroupSummary(Group(name="空", id="z"), 0, None, 0.0, 0, parent_id=None, depth=1),
    ]
    assert group_pie_data(summaries) == [{"name": "A社案件", "value": 5400.0, "itemStyle": {"color": "red"}}]
```

UIのテスト(階層表示・開閉・直接の行)。既存の`グループ別`タブのテストの開き方に合わせて、次の3点を確認するテストを足す:

```python
async def test_group_tab_shows_tree_rows_and_a_direct_row_for_parents(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    app_env.seed(
        items=[make_item("直接", group_id="a", estimate_hours=1.0), make_item("子", group_id="b", estimate_hours=2.0)],
        groups=[a, b],
    )
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")
    select_tab(app_user, "グループ別")

    await shows(app_user, "A社案件")
    await shows(app_user, "設計")
    await shows(app_user, "(このグループに直接入れたもの)")  # 親に直接入れたアイテムがあるので足される


async def test_group_tab_has_no_direct_row_when_nothing_is_directly_in_the_parent(app_user: User, app_env: AppEnv) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    app_env.seed(items=[make_item("子", group_id="b")], groups=[a, b])
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")
    select_tab(app_user, "グループ別")

    await shows(app_user, "設計")
    await hides(app_user, "(このグループに直接入れたもの)")
```

開閉(`▼`/`▶`のボタン)のテストは、`ui.button`に`.mark("group-summary-toggle-<id>")`を付け、`app_user.find(marker=...).click()`で子の行が消える/戻ることを`hides`/`shows`で確認する形で書く。

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_category_summary_dialog.py -q`
Expected: FAIL(`group_pie_data`が子も含める・直接の行が無い)

- [ ] **Step 3: 実装する** — `ui/category_summary_dialog.py`

`group_pie_data`を次に置き換える:

```python
def group_pie_data(summaries: list[GroupSummary]) -> list[dict[str, Any]]:
    """最上位のグループごとの累積合計(秒。子孫を含む)を円グラフの系列データにする。0秒のグループは除外し、色はグループの色。"""
    return [
        {"name": s.group.name, "value": s.cumulative_seconds, "itemStyle": {"color": s.group.color}}
        for s in summaries
        if s.depth == 1 and s.cumulative_seconds > 0
    ]
```

`__init__`に`self._collapsed_groups: set[str] = set()`を足し、ダイアログを開くたびに空にする(既存の`open`で、`self._pie_visible`を初期化している箇所の隣で`self._collapsed_groups = set()`)。`_refresh_groups`と`_render_group_row`を次に置き換える:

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
                for label in ("件数", "見積り合計", "累積合計"):
                    ui.label(label).classes(_ITEM_NUMBER_CLASSES)
                ui.label("残り").classes("w-36 text-right font-mono px-1")
            parent_of = {s.group.id: s.parent_id for s in summaries}
            has_children = {s.parent_id for s in summaries if s.parent_id is not None}
            for summary in summaries:
                if self._is_hidden_group(summary.group.id, parent_of):
                    continue
                self._render_group_row(summary, summary.group.id in has_children)
                if summary.group.id in has_children and summary.direct.item_count > 0 and summary.group.id not in self._collapsed_groups:
                    self._render_group_row(summary.as_direct(), False, direct=True)

    def _is_hidden_group(self, group_id: str, parent_of: dict[str, str | None]) -> bool:
        parent = parent_of.get(group_id)
        seen: set[str] = set()
        while parent is not None and parent not in seen:
            if parent in self._collapsed_groups:
                return True
            seen.add(parent)
            parent = parent_of.get(parent)
        return False

    def _toggle_group(self, group_id: str) -> None:
        self._collapsed_groups ^= {group_id}
        self._refresh_groups(self._service.group_summaries())

    def _render_group_row(self, summary: GroupSummary, has_children: bool, direct: bool = False) -> None:
        remaining_text, _ = format_group_remaining(summary)
        depth = summary.depth + (1 if direct else 0)
        with ui.row().classes(_ITEM_ROW_CLASSES):
            with ui.row().classes("col items-center no-wrap gap-0").style(f"padding-left: {(depth - 1) * 1.25}rem"):
                if has_children:
                    collapsed = summary.group.id in self._collapsed_groups
                    ui.button(
                        icon="chevron_right" if collapsed else "expand_more",
                        on_click=lambda gid=summary.group.id: self._toggle_group(gid),
                    ).props("flat dense round size=xs").mark(f"group-summary-toggle-{summary.group.id}")
                else:
                    ui.element("span").style("display: inline-block; width: 1.75rem")
                name = "(このグループに直接入れたもの)" if direct else summary.group.name
                classes = "ellipsis text-gray-500 italic" if direct else "font-medium ellipsis"
                with ui.label(name).classes(classes):
                    ui.tooltip(name)
            ui.label(str(summary.item_count)).classes(_ITEM_NUMBER_CLASSES)
            ui.label(_format_optional(summary.estimate_seconds)).classes(_ITEM_NUMBER_CLASSES)
            ui.label(format_duration(summary.cumulative_seconds)).classes(_ITEM_NUMBER_CLASSES)
            remaining_label = ui.label(remaining_text).classes("w-36 text-right font-mono px-1 rounded")
            # `アイテム別`のGAPと同じ赤(超過)/青(余り)の濃淡。GAP = 累積合計 − 見積り合計 = −残り
            remaining = summary.remaining_seconds
            background = gap_background(-remaining if remaining is not None else None, summary.estimate_seconds)
            if background is not None:
                remaining_label.style(f"background: {background}")
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/ui/test_category_summary_dialog.py -q && uv run mypy src`
Expected: PASS(階層の無い既存のテストは、行の内容が変わらないので通る。名前のラベルが入れ子の行になるため、既存テストがラベルの位置に依存していれば直す)

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/ui/category_summary_dialog.py test/ui/test_category_summary_dialog.py
git commit -m "feat: 集計画面のグループ別タブを階層表示にし、円グラフは最上位ごとにする"
```

---

### Task 11: 削除確認(複数選択)と、ドキュメント・ヘルプの更新

**Files:**
- Modify: `src/todoapp/main.py`(`delete_selected_groups`)、`src/todoapp/ui/help_dialog.py`、`CLAUDE.md`、`README.md`、`docs/development.md`
- Test: `test/ui/test_group_hierarchy_ui.py`

- [ ] **Step 1: 失敗するテストを書く** — `test/ui/test_group_hierarchy_ui.py`に追加

```python
async def test_deleting_selected_parent_with_children_asks_for_confirmation_and_promotes(
    app_user: User, app_env: AppEnv
) -> None:
    a = Group(name="A社案件", id="a")
    b = Group(name="設計", id="b", parent_id="a")
    c = Group(name="ログイン", id="c", parent_id="b")
    app_env.seed(groups=[a, b, c])
    await _open_list(app_user)
    _select_row(app_user, "b")

    await press(app_user, "Delete")
    await shows(app_user, "子グループ1件は1つ上の階層へ移ります")
    app_user.find(kind=ui.button, content="削除する").click()

    await _wait_until(lambda: [g.id for g in app_env.todos().groups] == ["a", "c"], "グループが削除されません")
    assert [g.parent_id for g in app_env.todos().groups] == [None, "a"]
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/ui/test_group_hierarchy_ui.py -q`
Expected: FAIL(子を持つだけでは確認が出ない)

- [ ] **Step 3: 実装する** — `main.py`の`delete_selected_groups`

```python
    def delete_selected_groups() -> None:
        ids = set(state.selected_group_ids)
        if not ids:
            return
        linked_count = service.group_item_count(ids)
        child_count = service.group_child_count(ids)

        def do_delete() -> None:
            service.delete_groups(ids)
            state.select_groups(set())
            refresh_all()

        if len(ids) >= 2 or linked_count > 0 or child_count > 0:
            message = f"選択した{len(ids)}件のグループを削除します。"
            if child_count > 0:
                message += f"子グループ{child_count}件は1つ上の階層へ移ります。"
            if linked_count > 0:
                message += f"アイテム{linked_count}件はグループなしに戻ります。"
            message += "削除しますか?"
            confirm_dialog.open(message, do_delete)
        else:
            do_delete()
```

既存のテストが旧文言(`属するアイテムが…件あり、削除するとグループなしに戻ります`)を検証していれば、新しい文言に直す。

`ui/help_dialog.py`: `Alt+Enter`・`a`・`Shift + G`の行を次の趣旨に更新する。
- `("Shift + G", "グループ一覧表示(メイン画面のみ。階層(最大3段)で表示し、▼/▶で開閉。見積り・累積・残りは子孫を含む合計。サブグループは編集の親グループで作る)")`
- `("a", "選択中のアイテム(複数可)にグループを割り当て(メイン画面・編集一覧。検索欄に打つと親の名前でも絞り込み、最近使ったグループが先頭に出る。↑/↓で選んでEnter。グループなしで外す)")`

`README.md`: グループの説明(32行目)を、`階層(案件→プロセス→動きのように最大3段)`・`親の見積り・累積は子孫の合計`・`割り当ては検索・最近使ったグループ・キーボードで選べる`を含む文に更新する。キー一覧(`a`・`Shift + G`)も同趣旨に更新する。

`docs/development.md`: `ui/`の構成に`group_pick_filter.py   # グループ選択の検索(パスの部分一致)`の行を足す。

`CLAUDE.md`の`## グループ機能`の節を、階層の仕様に更新する。変更点は次のとおり。
1. 1つ目の項目の末尾に追記: 「`グループ`は親子(`parent_id`。任意項目でスキーマの`version`は上げない)で階層にでき、段数の上限は3(`GROUP_MAX_DEPTH`)。最上位に案件、サブグループにプロセス、その下に動きを入れる使い方を想定する。アイテムはどの段にも直接入れてよい」
2. 2つ目の項目(`グループは名前・カラーを持ち…`)の「並び順は登録順」を「並び順は同じ親の中の兄弟の順(深さ優先で表示)」に、検証の記述に「名前の重複は同じ親の中だけ不可(別の親の下は同名可)」「`validate_group_parent()`(存在・自分と子孫を親にしない・部分木を含め3段まで)」を足す。
3. 合計の項目に追記: 「親の合計は、直接入れたアイテムと全ての子孫のアイテムの合計(超過件数も同様)。`GroupSummary`は`parent_id`・`depth`・直接入れた分の`direct`を持つ」
4. `Shift+G`の項目に追記: 「階層をインデントして表示し、親の行の`▼`/`▶`で開閉する(保存しない)。登録欄は最上位のグループを作り、サブグループは編集ダイアログの`親グループ`で作る。並び替えは同じ親の兄弟の間だけ。削除では、子グループが削除したグループの親の下へ繰り上がり、アイテムは`グループなし`に戻る(子またはアイテムがあれば確認)」
5. `a`キーの項目に追記: 「割り当てダイアログは、上に検索欄(パス=`A社案件 / テスト設計`への部分一致。祖先は文脈として残る)、検索語が空のときは`最近使った`(直近5件・新しい順・メモリのみ)を出し、`↑`/`↓`でカーソルを動かして`Enter`で選べる(`TodoService.recent_groups()`・`ui/group_pick_filter.py`)。編集フォームの`グループ`選択欄は、パス表示で入力による絞り込みができ、最近使ったグループが先頭に並ぶ」
6. 表示の項目に追記: 「メインパネルのバッジは一番下の段の名前を出し、ツールチップにパスと各段の合計を出す。編集一覧の絞り込みは、上の段を選ぶと子孫のグループのアイテムも含める」
7. 集計画面の項目の差し替え: 「`グループ別`は階層表示(開閉可)で、値は子孫を含む。子を持つグループに直接入れたアイテムがあれば`(このグループに直接入れたもの)`の行を足す。円グラフは最上位のグループごと(子孫を含む累積合計)」
8. 入力規則の表の`グループ名`の行の重複欄を`同じ親の中で不可`に、`検証`の記述の`validate_group_parent()`・`is_group_name_taken(name, parent_id, exclude_id)`を足す。
9. Undoの項目: 変更なし(親子関係も`groups`のスナップショットで戻る)。

- [ ] **Step 4: 全体を確認する**

Run: `uv run pytest -q --deselect test/ui/test_log_view.py::test_log_next_day_returns_to_today && uv run mypy src`
Expected: 全てPASS・mypy(src)エラーなし(`mypy test`の既知の9件は別件)

- [ ] **Step 5: Commit**(確認後)

```bash
git add src/todoapp/main.py src/todoapp/ui/help_dialog.py CLAUDE.md README.md docs/development.md test/ui/test_group_hierarchy_ui.py
git commit -m "docs: グループの階層と選択手間の軽減を仕様・ヘルプに反映し、削除確認を子グループに対応させる"
```

---

## Self-Review

**Spec coverage**
- 階層の決まり(`parent_id`・上限3・循環防止・存在する親だけ・同じ親の中の重複・並び・どの段にも直接)→ Task 1・2
- 合計の足し上げ・`direct`・超過件数 → Task 3
- 削除(繰り上げ・確認文言・複数同時)→ Task 2・5・11
- グループ一覧(インデント・開閉・登録は最上位・兄弟の間だけの並び替え)→ Task 6
- 編集ダイアログの`親グループ` → Task 5
- 割り当て(`a`)・編集フォームの階層つき選択肢 → Task 7・8
- メインパネル・編集一覧(葉の名前・パスのツールチップ・子孫を含む絞り込み・合計行)→ Task 9
- 集計画面(階層・開閉・直接の行・最上位ごとの円グラフ)→ Task 10
- 検索・最近使った・キーボード → Task 4・7・8
- 入力規則・ドキュメント → Task 11、検証は Task 1・2・5

**Rulings(設計書との差異。実装時にレジャーへ記録する)**
- 編集フォームの`最近使った`は、別枠ではなく、選択肢の先頭へ移す形にした(`ui.select`は同じ値の選択肢を重複できないため)。割り当てダイアログは別枠。
- 子を持たないグループには`(このグループに直接入れたもの)`の行を出さない(合計と同じ値になるため)。
- 子の繰り上げで同名の兄弟ができた場合は、そのままにする(名前を変えるときの重複検証だけが効く)。

**型・名前の整合**: `group_parent_id`(Task 1)→ Task 2・3・6で使用。`GroupTotals`/`GroupSummary.direct`/`as_direct()`(Task 3)→ Task 10。`filter_group_rows`/`recent_groups`(Task 4)→ Task 7・8。`check_new_group_name(service, name, parent_id=None)`(Task 2)→ Task 5・6・7で使用(一覧・割り当ての追加欄は最上位)。`edit_group`の`parent_id`必須化(Task 2)→ Task 5。
