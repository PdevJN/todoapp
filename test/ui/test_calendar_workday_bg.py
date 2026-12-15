from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from todoapp.domain.service import TodoService
from todoapp.domain.work_summary import is_workday
from todoapp.repository.json_repository import JsonTodoRepository
from todoapp.ui.calendar_view import CalendarView, off_day_background_events

# 2026-12-14(月)〜2026-12-20(日)
MON = date(2026, 12, 14)
SAT = date(2026, 12, 19)
SUN = date(2026, 12, 20)


def _classes(events: list[dict[str, Any]]) -> dict[str, str]:
    return {event["start"]: event["classNames"][0] for event in events}


def _events(
    overrides: dict[date, bool] | None = None,
    holidays: dict[date, str] | None = None,
    workweek: frozenset[int] = frozenset(range(5)),
) -> dict[str, str]:
    overrides = overrides or {}
    holidays = holidays or {}
    return _classes(
        off_day_background_events(
            MON, SUN, lambda day: is_workday(day, overrides, holidays, workweek), holidays
        )
    )


def test_weekends_are_colored_by_weekday() -> None:
    assert _events() == {"2026-12-19": "sat-bg", "2026-12-20": "sun-bg"}


def test_weekday_made_off_is_gray() -> None:
    assert _events(overrides={MON: False})["2026-12-14"] == "off-bg"


def test_weekend_made_workday_is_not_colored() -> None:
    assert "2026-12-19" not in _events(overrides={SAT: True})


def test_holiday_is_green_even_on_weekend() -> None:
    events = _events(holidays={MON: "祝日A", SUN: "祝日B"})
    assert events["2026-12-14"] == "holiday-bg"
    assert events["2026-12-20"] == "holiday-bg"


def test_holiday_made_workday_is_not_colored() -> None:
    assert "2026-12-14" not in _events(overrides={MON: True}, holidays={MON: "祝日A"})


def test_workweek_including_saturday_leaves_saturday_uncolored() -> None:
    assert _events(workweek=frozenset(range(6))) == {"2026-12-20": "sun-bg"}


def test_weekday_off_by_workweek_is_gray() -> None:
    assert _events(workweek=frozenset(range(4)))["2026-12-18"] == "off-bg"


def test_events_are_background() -> None:
    (event,) = off_day_background_events(SAT, SAT, lambda _day: False, {})
    assert event == {"start": "2026-12-19", "display": "background", "classNames": ["sat-bg"]}


def _view(tmp_path: Path) -> tuple[CalendarView, TodoService]:
    service = TodoService(JsonTodoRepository(tmp_path / "todos.json"))
    view = CalendarView(
        service,
        open_record_edit_dialog=lambda _record_id: None,
        open_manual_record_dialog=lambda _day, _start: None,
        initial_week_start="sunday",
        on_week_start_change=lambda _week_start: None,
        holidays={},
        refresh_holidays=lambda: True,
    )
    return view, service


def test_view_uses_service_workday_overrides(tmp_path: Path) -> None:
    view, service = _view(tmp_path)
    today = date.today()
    weekday = today + timedelta(days=(7 - today.weekday()) % 7)  # 今日以降の月曜
    service.set_workday(weekday, False)

    events = _classes(view._build_off_day_events())

    assert events[weekday.isoformat()] == "off-bg"


def test_view_range_covers_old_records(tmp_path: Path) -> None:
    view, service = _view(tmp_path)
    old = datetime(2020, 1, 4, 9)  # 土曜
    service.add_manual_record(None, "昔の記録", old, old.replace(hour=10))

    events = _classes(view._build_off_day_events())

    assert events["2020-01-04"] == "sat-bg"
