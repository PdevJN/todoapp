from datetime import date

from test.domain.test_service import _service
from todoapp.domain.models import ScheduleType, TodoItem, can_propose_carry_over
from todoapp.domain.service import TodoService

TODAY = date(2026, 8, 30)
YESTERDAY = date(2026, 8, 29)


def _item(service: TodoService, schedule: ScheduleType = ScheduleType.ONE_TIME, anchor: date = YESTERDAY) -> TodoItem:
    return service.add_item("資料", schedule, anchor)


def test_unfinished_past_one_time_item_is_proposed_without_estimate() -> None:
    service, _, _ = _service()
    item = _item(service)
    assert can_propose_carry_over(item, TODAY)
    assert service.carry_over_proposals(TODAY) == [item.id]


def test_not_proposed_when_today_future_done_recurring_undecided_or_divider() -> None:
    service, _, _ = _service()
    today_item = _item(service, anchor=TODAY)
    future = _item(service, anchor=date(2026, 8, 31))
    done = _item(service, anchor=YESTERDAY)
    service.toggle_done([done.id], TODAY)
    daily = _item(service, ScheduleType.DAILY)
    undecided = _item(service, ScheduleType.UNDECIDED)
    divider = _item(service)
    service.set_item_divider(divider.id, "#ff0000")
    assert not any(can_propose_carry_over(i, TODAY) for i in (today_item, future, done, daily, undecided, divider))
    assert service.carry_over_proposals(TODAY) == []


def test_proposal_carry_over_moves_unestimated_item_to_today() -> None:
    service, _, _ = _service()
    item = _item(service)
    assert service.carry_over([item.id], TODAY) == []  # `r`は見積りなしを対象にしない
    assert service.carry_over([item.id], TODAY, proposal=True) == [item.id]
    assert item.anchor_date == TODAY
    assert item.carried_from == YESTERDAY


def test_proposal_is_made_once_per_day() -> None:
    service, _, _ = _service()
    item = _item(service)
    assert service.take_carry_over_proposal(TODAY) == [item.id]
    assert service.take_carry_over_proposal(TODAY) == []
    assert service.take_carry_over_proposal(date(2026, 8, 31)) == [item.id]


def test_empty_proposal_does_not_consume_the_day() -> None:
    service, _, _ = _service()
    assert service.take_carry_over_proposal(TODAY) == []
    item = _item(service)
    assert service.take_carry_over_proposal(TODAY) == [item.id]


def test_marking_proposed_suppresses_the_proposal_for_that_day() -> None:
    service, _, _ = _service()
    item = _item(service)
    service.mark_carry_over_proposed(TODAY)
    assert service.take_carry_over_proposal(TODAY) == []
    assert service.take_carry_over_proposal(date(2026, 8, 31)) == [item.id]
