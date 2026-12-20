from __future__ import annotations

from datetime import date

import pytest

from test.domain.test_service import _service
from todoapp.domain.models import BreakRule, ScheduleType, TodoItem, required_break_seconds, validate_break_rule

TODAY = date(2026, 8, 30)
H = 3600


def _today_estimate(item: TodoItem, hours: float) -> None:
    item.today_estimate_hours = hours
    item.today_estimate_date = TODAY


@pytest.mark.parametrize(
    ("work_seconds", "expected"),
    [(0, 0), (6 * H, 0), (6 * H + 1, 45 * 60), (8 * H, 45 * 60), (8 * H + 1, H), (12 * H, H)],
)
def test_required_break_boundaries(work_seconds: float, expected: int) -> None:
    assert required_break_seconds(work_seconds) == expected


@pytest.mark.parametrize(
    ("work_seconds", "expected"),
    [(5 * H, 0), (5 * H + 1, 30 * 60), (9 * H, 30 * 60), (9 * H + 1, 90 * 60)],
)
def test_required_break_uses_the_given_rule(work_seconds: float, expected: int) -> None:
    assert required_break_seconds(work_seconds, BreakRule(5.0, 9.0, 30, 90)) == expected


@pytest.mark.parametrize(
    ("rule", "message"),
    [
        (BreakRule(10, 8, 45, 60), "基準1は基準2以下"),
        (BreakRule(0, 8, 45, 60), "基準1は0より大きく"),
        (BreakRule(6, 25, 45, 60), "基準2は0より大きく"),
        (BreakRule(6, 8, 45, 500), "休む時間は0以上"),
        (BreakRule(6, 8, 60, 45), "基準1を超えたときの休み"),
    ],
)
def test_validate_break_rule_rejects_bad_rules(rule: BreakRule, message: str) -> None:
    error = validate_break_rule(rule)
    assert error is not None and message in error


def test_validate_break_rule_accepts_default_and_equal_values() -> None:
    assert validate_break_rule(BreakRule()) is None
    assert validate_break_rule(BreakRule(8, 8, 60, 60)) is None


def test_projected_end_uses_the_given_break_rule() -> None:
    service, _, clock = _service()
    _today_estimate(service.add_item("開発", ScheduleType.DAILY, TODAY), 7.0)

    default = service.projected_end(clock())
    custom = service.projected_end(clock(), BreakRule(8.0, 9.0, 30, 60))

    assert default.break_shortfall == 45 * 60
    assert custom.break_shortfall == 0  # 7時間は新しい基準1(8時間)以下


def test_nothing_to_do_projects_nothing() -> None:
    service, _, clock = _service()

    result = service.projected_end(clock())

    assert result.work_remaining == 0
    assert result.break_shortfall == 0
    assert result.total_remaining == 0


def test_seven_hours_of_work_adds_the_45_minute_break() -> None:
    service, _, clock = _service()
    _today_estimate(service.add_item("開発", ScheduleType.DAILY, TODAY), 7.0)

    result = service.projected_end(clock())

    assert result.work_remaining == 7 * H
    assert result.break_shortfall == 45 * 60
    assert result.total_remaining == 7 * H + 45 * 60


def test_exactly_six_hours_needs_no_break() -> None:
    service, _, clock = _service()
    _today_estimate(service.add_item("開発", ScheduleType.DAILY, TODAY), 6.0)

    assert service.projected_end(clock()).break_shortfall == 0


def test_over_eight_hours_needs_an_hour() -> None:
    service, _, clock = _service()
    _today_estimate(service.add_item("開発", ScheduleType.DAILY, TODAY), 9.0)

    assert service.projected_end(clock()).break_shortfall == H


def test_done_and_skipped_items_are_not_counted() -> None:
    service, _, clock = _service()
    done = service.add_item("済", ScheduleType.ONE_TIME, TODAY)
    _today_estimate(done, 3.0)
    done.done_date = TODAY
    skipped = service.add_item("飛ばす", ScheduleType.DAILY, TODAY)
    _today_estimate(skipped, 3.0)
    skipped.skip_date = TODAY

    assert service.projected_end(clock()).work_remaining == 0


def test_executed_divider_counts_as_break_actual() -> None:
    service, _, clock = _service()
    work = service.add_item("開発", ScheduleType.DAILY, TODAY)
    _today_estimate(work, 7.0)
    lunch = service.add_item("昼食", ScheduleType.DAILY, TODAY)
    lunch.divider_color = "#ffe082"
    service.start(lunch.id)
    clock.advance(30 * 60)
    service.stop_running()

    result = service.projected_end(clock())

    assert result.break_shortfall == 15 * 60
    assert result.work_remaining == 7 * H


def test_unexecuted_divider_does_not_cover_the_break() -> None:
    service, _, clock = _service()
    _today_estimate(service.add_item("開発", ScheduleType.DAILY, TODAY), 7.0)
    service.add_item("昼食", ScheduleType.DAILY, TODAY).divider_color = "#ffe082"

    assert service.projected_end(clock()).break_shortfall == 45 * 60


def test_break_in_excluded_category_with_estimate_covers_the_break() -> None:
    service, _, clock = _service()
    category = service.add_category("休憩")
    category.exclude_from_copy = True
    work = service.add_item("開発", ScheduleType.DAILY, TODAY)
    _today_estimate(work, 9.0)
    rest = service.add_item("休憩", ScheduleType.DAILY, TODAY)
    _today_estimate(rest, 1.0)
    rest.category_id = category.id

    result = service.projected_end(clock())

    assert result.work_remaining == 9 * H
    assert result.break_remaining == H
    assert result.break_shortfall == 0


def test_stopped_work_counts_its_actual_time_only() -> None:
    service, _, clock = _service()
    work = service.add_item("開発", ScheduleType.DAILY, TODAY)
    _today_estimate(work, 8.0)
    service.start(work.id)
    clock.advance(2 * H)
    service.stop_running()

    result = service.projected_end(clock())

    assert result.work_remaining == 0
    assert result.work_total == 2 * H
    assert result.break_shortfall == 0


def test_running_break_counts_elapsed_time() -> None:
    service, _, clock = _service()
    _today_estimate(service.add_item("開発", ScheduleType.DAILY, TODAY), 7.0)
    lunch = service.add_item("昼食", ScheduleType.DAILY, TODAY)
    lunch.divider_color = "#ffe082"
    service.start(lunch.id)
    clock.advance(45 * 60)

    assert service.projected_end(clock()).break_shortfall == 0


def test_pending_items_counts_unfinished_work_items_even_without_estimates() -> None:
    service, _, clock = _service()
    service.add_item("開発", ScheduleType.DAILY, TODAY)
    service.add_item("昼食", ScheduleType.DAILY, TODAY).divider_color = "#ffe082"
    done = service.add_item("済", ScheduleType.ONE_TIME, TODAY)
    done.done_date = TODAY
    skipped = service.add_item("飛ばす", ScheduleType.DAILY, TODAY)
    skipped.skip_date = TODAY

    result = service.projected_end(clock())

    assert result.total_remaining == 0
    assert result.pending_items == 1


def test_regular_estimate_is_ignored_because_it_is_cumulative() -> None:
    service, _, clock = _service()
    item = service.add_item("開発", ScheduleType.DAILY, TODAY)
    item.estimate_hours = 10.0

    result = service.projected_end(clock())

    assert result.work_remaining == 0
    assert result.pending_items == 1


def test_running_item_subtracts_todays_time_from_the_today_estimate() -> None:
    service, _, clock = _service()
    item = service.add_item("開発", ScheduleType.DAILY, TODAY)
    _today_estimate(item, 2.0)
    service.start(item.id)
    clock.advance(30 * 60)

    assert service.projected_end(clock()).work_remaining == 90 * 60


def test_stopped_item_executed_today_has_no_remaining() -> None:
    service, _, clock = _service()
    item = service.add_item("開発", ScheduleType.DAILY, TODAY)
    _today_estimate(item, 2.0)
    service.start(item.id)
    clock.advance(30 * 60)
    service.stop_running()

    result = service.projected_end(clock())

    assert result.work_remaining == 0
    assert result.work_total == 30 * 60
    assert result.pending_items == 0


def test_executed_item_without_today_estimate_is_not_pending() -> None:
    service, _, clock = _service()
    item = service.add_item("開発", ScheduleType.DAILY, TODAY)
    service.start(item.id)
    clock.advance(60)
    service.stop_running()

    assert service.projected_end(clock()).pending_items == 0


def test_expired_today_estimate_is_not_counted() -> None:
    service, _, clock = _service()
    item = service.add_item("開発", ScheduleType.DAILY, TODAY)
    item.today_estimate_hours = 2.0
    item.today_estimate_date = date(2026, 8, 29)

    assert service.projected_end(clock()).work_remaining == 0
