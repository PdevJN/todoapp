from datetime import date, datetime, timedelta

from todoapp.domain.models import (
    DIFFICULTY_CHART_COLORS,
    DIFFICULTY_COLORS,
    DIFFICULTY_LABELS,
    AppData,
    Difficulty,
    ExecutionRecord,
    ScheduleType,
    TodoItem,
)
from todoapp.domain.service import TodoService

TODAY = date(2026, 12, 12)


def _item(difficulty: Difficulty | None = None) -> TodoItem:
    return TodoItem(name="a", schedule_type=ScheduleType.DAILY, anchor_date=TODAY, difficulty=difficulty)


def test_labels_and_colors_cover_every_difficulty() -> None:
    assert {d: DIFFICULTY_LABELS[d] for d in Difficulty} == {
        Difficulty.EASY: "易",
        Difficulty.NORMAL: "中",
        Difficulty.HARD: "難",
    }
    assert set(DIFFICULTY_COLORS) == set(Difficulty) == set(DIFFICULTY_CHART_COLORS)


def test_difficulty_round_trips_through_dict() -> None:
    data = _item(Difficulty.HARD).to_dict()

    assert data["difficulty"] == "hard"
    assert TodoItem.from_dict(data).difficulty is Difficulty.HARD


def test_unset_difficulty_is_not_written() -> None:
    assert "difficulty" not in _item().to_dict()


def test_legacy_data_without_difficulty_reads_as_unset() -> None:
    data = _item().to_dict()
    data.pop("difficulty", None)

    assert TodoItem.from_dict(data).difficulty is None


def test_invalid_difficulty_values_read_as_unset() -> None:
    invalid: object
    for invalid in ("x", 3, None, [], {}):
        data = _item().to_dict()
        data["difficulty"] = invalid
        assert TodoItem.from_dict(data).difficulty is None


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
    assert service.items[0].difficulty is Difficulty.HARD

    service.undo()
    assert service.items[0].difficulty is None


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
