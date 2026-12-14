"""曜日の既定(workweek)による稼働日の判定と保存。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from todoapp.domain.models import AppData
from todoapp.domain.service import TodoService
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


# --- サービス -----------------------------------------------------------------------------


def _service() -> TodoService:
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


def test_reset_workday_removes_an_override_that_already_matches_the_default() -> None:
    service = _service()
    service.set_workday(MON, False)  # 祝日データが無い間に休みにした
    service.set_holidays({MON: "元日"})  # 後から祝日と分かり、既定も休みになった

    service.reset_workday(MON)

    assert service.workday_overrides == {}
    assert service.is_workday(MON) is False
