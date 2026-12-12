import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

from todoapp.domain.models import (
    AppData,
    DailyEstimate,
    ExecutionRecord,
    Group,
    ItemLink,
    LinkTemplate,
    ScheduleType,
    TodoItem,
)
from todoapp.repository.json_repository import SCHEMA_VERSION, JsonTodoRepository, UnsupportedSchemaVersionError


def test_load_returns_empty_app_data_when_file_missing(tmp_path: Path) -> None:
    repository = JsonTodoRepository(path=tmp_path / "todos.json")
    data = repository.load()
    assert data == AppData(items=[], records=[])


def test_save_then_load_roundtrips(tmp_path: Path) -> None:
    repository = JsonTodoRepository(path=tmp_path / "todos.json")
    item = TodoItem(
        name="散歩",
        schedule_type=ScheduleType.WEEKLY,
        anchor_date=date(2026, 8, 24),
        estimate_hours=1.5,
    )
    record = ExecutionRecord(
        item_id=item.id,
        item_name=item.name,
        start_time=datetime(2026, 8, 30, 9, 0, 0),
        end_time=datetime(2026, 8, 30, 9, 20, 0),
    )
    repository.save(AppData(items=[item], records=[record]))

    loaded = repository.load()

    assert loaded == AppData(items=[item], records=[record])


def test_raises_on_unsupported_schema_version(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    path.write_text(json.dumps({"version": 999, "items": [], "records": []}), encoding="utf-8")
    repository = JsonTodoRepository(path=path)

    with pytest.raises(UnsupportedSchemaVersionError):
        repository.load()


def _item_data(name: str) -> AppData:
    return AppData(items=[TodoItem(name=name, schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 8, 24))], records=[])


def test_load_restores_from_backup_when_main_file_is_corrupt(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    repository = JsonTodoRepository(path=path)
    first = _item_data("一つ目")
    repository.save(first)
    repository.save(_item_data("二つ目"))  # 一つ目が.bakに残る
    path.write_text('{"version": 1, "items": [', encoding="utf-8")  # 書き込み途中で切れた状態

    loaded = repository.load()

    assert [i.name for i in loaded.items] == ["一つ目"]
    assert list(tmp_path.glob("todos.json.corrupt-*"))  # 壊れたファイルは退避される


def test_load_starts_empty_and_keeps_corrupt_file_when_no_backup(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    path.write_text("not json", encoding="utf-8")

    loaded = JsonTodoRepository(path=path).load()

    assert loaded == AppData(items=[], records=[])
    assert [p.read_text(encoding="utf-8") for p in tmp_path.glob("todos.json.corrupt-*")] == ["not json"]


def test_load_does_not_quarantine_unsupported_schema(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    path.write_text(json.dumps({"version": 999, "items": [], "records": []}), encoding="utf-8")

    with pytest.raises(UnsupportedSchemaVersionError):
        JsonTodoRepository(path=path).load()

    assert path.exists()


def test_load_uses_backup_when_main_file_is_missing(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    repository = JsonTodoRepository(path=path)
    repository.save(_item_data("一つ目"))
    repository.save(_item_data("二つ目"))
    path.unlink()

    loaded = repository.load()

    assert [i.name for i in loaded.items] == ["一つ目"]


def test_restore_from_backup_writes_main_file_back(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    repository = JsonTodoRepository(path=path)
    repository.save(_item_data("一つ目"))
    repository.save(_item_data("二つ目"))
    path.write_text("broken", encoding="utf-8")
    repository.load()

    path.with_name("todos.json.bak").unlink()  # 復元直後に再度落ちても、本体だけで読める
    loaded = repository.load()

    assert [i.name for i in loaded.items] == ["一つ目"]


def _write_raw(path: Path, version: int, name: str = "旧") -> None:
    payload = {
        "version": version,
        "items": [{"legacy_name": name}],
        "records": [],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _rename_legacy_name(raw: dict[str, Any]) -> dict[str, Any]:
    """テスト用の偽の移行: v0の`legacy_name`を、現行の項目へ変換する"""
    items = [
        TodoItem(name=i["legacy_name"], schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 8, 24)).to_dict()
        for i in raw["items"]
    ]
    return {**raw, "version": SCHEMA_VERSION, "items": items}


def test_load_migrates_old_version_and_keeps_pre_migration_copy(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    _write_raw(path, version=0, name="移行前")
    original = path.read_text(encoding="utf-8")

    loaded = JsonTodoRepository(path=path, migrations={0: _rename_legacy_name}).load()

    assert [i.name for i in loaded.items] == ["移行前"]
    assert (tmp_path / "todos.json.v0.bak").read_text(encoding="utf-8") == original


def test_load_applies_migrations_in_order(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    _write_raw(path, version=-1, name="連鎖")
    calls: list[int] = []

    def step_minus1(raw: dict[str, Any]) -> dict[str, Any]:
        calls.append(-1)
        return {**raw, "version": 0}

    def step0(raw: dict[str, Any]) -> dict[str, Any]:
        calls.append(0)
        return _rename_legacy_name(raw)

    loaded = JsonTodoRepository(path=path, migrations={-1: step_minus1, 0: step0}).load()

    assert calls == [-1, 0]
    assert [i.name for i in loaded.items] == ["連鎖"]


def test_load_rejects_newer_version_without_touching_file(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    _write_raw(path, version=SCHEMA_VERSION + 1)
    original = path.read_text(encoding="utf-8")

    with pytest.raises(UnsupportedSchemaVersionError):
        JsonTodoRepository(path=path, migrations={0: _rename_legacy_name}).load()

    assert path.read_text(encoding="utf-8") == original
    assert [p.name for p in tmp_path.iterdir()] == ["todos.json"]


def test_load_rejects_old_version_without_migration(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    _write_raw(path, version=0)

    with pytest.raises(UnsupportedSchemaVersionError):
        JsonTodoRepository(path=path).load()

    assert path.exists()


def test_save_then_load_roundtrips_links_and_templates(tmp_path: Path) -> None:
    repository = JsonTodoRepository(path=tmp_path / "todos.json")
    template = LinkTemplate(name="Jira", url_template="https://example.com/{project}/{id}")
    item = TodoItem(
        name="散歩",
        schedule_type=ScheduleType.DAILY,
        anchor_date=date(2026, 8, 24),
        links=[
            ItemLink(name="チケット", template_id=template.id, values={"project": "P", "id": "1"}),
            ItemLink(name="資料", url="https://example.com/doc"),
        ],
    )
    data = AppData(items=[item], records=[], link_templates=[template])
    repository.save(data)

    assert repository.load() == data
    assert json.loads((tmp_path / "todos.json").read_text(encoding="utf-8"))["version"] == SCHEMA_VERSION


def test_load_migrates_v1_file_and_keeps_pre_migration_copy(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    item = {"id": "i1", "name": "散歩", "schedule_type": "daily", "anchor_date": "2026-08-24", "estimate_hours": 0.0}
    path.write_text(
        json.dumps({"version": 1, "items": [item], "records": [], "categories": []}, ensure_ascii=False),
        encoding="utf-8",
    )
    original = path.read_text(encoding="utf-8")

    loaded = JsonTodoRepository(path=path).load()

    assert loaded.items[0].name == "散歩"
    assert loaded.items[0].links == []
    assert loaded.link_templates == []
    assert (tmp_path / "todos.json.v1.bak").read_text(encoding="utf-8") == original


def test_save_then_load_roundtrips_estimate_history_and_workday_overrides(tmp_path: Path) -> None:
    repository = JsonTodoRepository(path=tmp_path / "todos.json")
    data = AppData(
        items=[],
        records=[],
        estimate_history=[DailyEstimate(date(2026, 10, 22), "i1", 5400)],
        workday_overrides={date(2026, 10, 12): True, date(2026, 10, 13): False},
    )

    repository.save(data)

    assert repository.load() == data
    raw = json.loads((tmp_path / "todos.json").read_text(encoding="utf-8"))
    assert raw["version"] == 3
    assert raw["workday_overrides"] == {"2026-10-12": True, "2026-10-13": False}


def _v2_item(item_id: str, name: str, **extra: Any) -> dict[str, Any]:
    base = {
        "id": item_id,
        "name": name,
        "schedule_type": "daily",
        "anchor_date": "2026-10-22",
        "estimate_hours": 0.0,
        "links": [],
    }
    return {**base, **extra}


def test_load_migrates_v2_file_and_seeds_history_from_todays_estimates(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    items = [
        _v2_item("i1", "設計", today_estimate_hours=1.5, today_estimate_date="2026-10-22"),
        _v2_item("i2", "見積りなし"),
        _v2_item("i3", "0時間", today_estimate_hours=0.0, today_estimate_date="2026-10-22"),
    ]
    path.write_text(
        json.dumps(
            {"version": 2, "items": items, "records": [], "categories": [], "link_templates": []},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    original = path.read_text(encoding="utf-8")

    loaded = JsonTodoRepository(path=path).load()

    assert loaded.estimate_history == [DailyEstimate(date(2026, 10, 22), "i1", 5400)]
    assert loaded.workday_overrides == {}
    assert (tmp_path / "todos.json.v2.bak").read_text(encoding="utf-8") == original


def test_groups_and_item_group_id_are_saved_and_loaded(tmp_path: Path) -> None:
    repository = JsonTodoRepository(tmp_path / "todos.json")
    group = Group(name="テスト設計", color="blue")
    item = TodoItem(
        name="ログイン画面", schedule_type=ScheduleType.ONE_TIME, anchor_date=date(2026, 12, 1), group_id=group.id
    )
    repository.save(AppData(items=[item], records=[], groups=[group]))

    loaded = repository.load()

    assert loaded.groups == [group]
    assert loaded.items[0].group_id == group.id


def test_file_without_groups_loads_as_empty_groups(tmp_path: Path) -> None:
    path = tmp_path / "todos.json"
    path.write_text('{"version": 3, "items": [], "records": []}', encoding="utf-8")

    assert JsonTodoRepository(path).load().groups == []


def test_group_parent_id_round_trips(tmp_path: Path) -> None:
    repository = JsonTodoRepository(tmp_path / "todos.json")
    parent = Group(name="A社案件")
    child = Group(name="テスト設計", parent_id=parent.id)
    repository.save(AppData(items=[], records=[], groups=[parent, child]))
    loaded = repository.load()
    assert [(g.name, g.parent_id) for g in loaded.groups] == [("A社案件", None), ("テスト設計", parent.id)]
