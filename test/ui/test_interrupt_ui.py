"""割り込みタスク(`i`・割り振りダイアログ・作業ログ・集計タブ)。"""

import asyncio
from datetime import date, datetime, timedelta
from typing import Any, cast

import pytest
from nicegui.testing import User

from test.domain.test_interrupt import _service
from test.ui.harness import AppEnv, _wait_until, click_displayed, hides, make_item, minutes_ago, press, set_value, shows
from todoapp.domain.models import Category, ExecutionRecord, Group, ScheduleType
from todoapp.ui.interrupt_dialog import interrupt_candidates


def _end_within_today(start: datetime) -> datetime:
    """開始の5分後。ただし現在(と0:00の跨ぎ)を越えないよう、開始から現在までの半分を上限にする。"""
    elapsed = (datetime.now() - start).total_seconds()
    return start + timedelta(seconds=min(300, int(elapsed / 2)))


def _interrupt_record(**kwargs: object) -> ExecutionRecord:
    start = minutes_ago(10)
    record = ExecutionRecord(
        item_id="",
        item_name="割り込み",
        start_time=start,
        end_time=_end_within_today(start),
        manual=True,
        interrupt_kind="",
    )
    record.item_id = f"manual:{record.id}"
    for key, value in kwargs.items():
        setattr(record, key, value)
    return record


def _click(user: User, marker: str) -> None:
    user.find(marker=marker).click()


def _click_stop(user: User, marker: str) -> None:
    """`click.stop`で登録されたボタン(行の選択へ伝えない)を押す。"""
    user.find(marker=marker).trigger("click.stop")


def test_interrupt_candidates_are_todays_open_items_filtered_by_name() -> None:
    service, _ = _service()
    today = date(2026, 12, 12)
    a = service.add_item("設計レビュー", ScheduleType.ONE_TIME, today)
    b = service.add_item("実装", ScheduleType.ONE_TIME, today)
    done = service.add_item("完了済み", ScheduleType.ONE_TIME, today)
    service.add_item("明日の分", ScheduleType.ONE_TIME, date(2026, 12, 13))
    service.toggle_done([done.id], today)

    assert [i.id for i in interrupt_candidates(service, today, "")] == [a.id, b.id]
    assert [i.id for i in interrupt_candidates(service, today, "レビュー")] == [a.id]


async def test_i_starts_and_stops_an_interrupt_and_opens_the_dialog(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A", ScheduleType.ONE_TIME)])
    await app_user.open("/")

    await press(app_user, "i")

    await _wait_until(
        lambda: any(r.interrupt_kind == "" and r.end_time is None for r in app_env.todos().records), "開始されません"
    )
    await shows(app_user, "割り込み")  # フローティング表示

    await press(app_user, "i")

    await shows(app_user, "割り込みの割り振り")
    assert all(r.end_time is not None for r in app_env.todos().records)


async def _stopped_interrupt(app_user: User, app_env: AppEnv) -> None:
    await app_user.open("/")
    await press(app_user, "i")
    await _wait_until(lambda: bool(app_env.todos().records), "開始されません")
    await press(app_user, "i")
    await shows(app_user, "割り込みの割り振り")


async def test_dialog_sets_the_kind(app_user: User, app_env: AppEnv) -> None:
    await _stopped_interrupt(app_user, app_env)

    _click(app_user, "interrupt-kind-会議")

    await hides(app_user, "割り込みの割り振り")
    [record] = app_env.todos().records
    assert (record.interrupt_kind, record.item_name) == ("会議", "会議")


async def test_dialog_assigns_the_time_to_a_planned_item(app_user: User, app_env: AppEnv) -> None:
    item = make_item("画面A", ScheduleType.ONE_TIME)
    app_env.seed(items=[item])
    await _stopped_interrupt(app_user, app_env)

    _click(app_user, f"interrupt-item-{item.id}")

    await hides(app_user, "割り込みの割り振り")
    [record] = app_env.todos().records
    assert (record.item_id, record.manual, record.interrupt_kind) == (item.id, False, None)


async def test_closing_the_dialog_keeps_the_record_unclassified(app_user: User, app_env: AppEnv) -> None:
    await _stopped_interrupt(app_user, app_env)

    click_displayed(app_user, "閉じる(未分類のまま残す)")

    await hides(app_user, "割り込みの割り振り")
    [record] = app_env.todos().records
    assert record.interrupt_kind == ""


async def test_the_timer_tick_does_not_fail_while_an_interrupt_runs(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("画面A", ScheduleType.ONE_TIME, estimate_hours=1.0)])
    await app_user.open("/")
    await press(app_user, "i")
    await _wait_until(lambda: bool(app_env.todos().records), "開始されません")

    await asyncio.sleep(1.5)  # 1秒タイマーが数回回る(見積り超過の判定でKeyErrorにならない)

    assert app_env.todos().records[0].end_time is None


async def _open_log(user: User) -> None:
    await user.open("/")
    await press(user, "l")
    await shows(user, "作業ログ")


async def test_log_shows_the_kind_badge_and_an_assign_button(app_user: User, app_env: AppEnv) -> None:
    classified = _interrupt_record(interrupt_kind="会議", item_name="会議")
    unclassified = _interrupt_record(start_time=minutes_ago(30))
    unclassified.end_time = _end_within_today(unclassified.start_time)
    app_env.seed(records=[classified, unclassified])
    await _open_log(app_user)

    [badge] = app_user.find(marker=f"log-interrupt-badge-{classified.id}").elements
    assert cast(Any, badge).text == "会議"
    [badge2] = app_user.find(marker=f"log-interrupt-badge-{unclassified.id}").elements
    assert cast(Any, badge2).text == "未分類"
    assert len(app_user.find(marker=f"log-interrupt-assign-{classified.id}").elements) == 1


async def test_log_assign_button_reopens_the_dialog_and_reassigns(app_user: User, app_env: AppEnv) -> None:
    record = _interrupt_record()
    app_env.seed(records=[record])
    await _open_log(app_user)

    _click_stop(app_user, f"log-interrupt-assign-{record.id}")
    await shows(app_user, "割り込みの割り振り")
    _click(app_user, "interrupt-kind-仕事")

    await _wait_until(lambda: app_env.todos().records[0].interrupt_kind == "仕事", "種類が付きません")


async def test_running_interrupt_has_no_enabled_assign_button(app_user: User, app_env: AppEnv) -> None:
    record = _interrupt_record(end_time=None)
    app_env.seed(records=[record])
    await _open_log(app_user)

    [button] = app_user.find(marker=f"log-interrupt-assign-{record.id}").elements
    assert not cast(Any, button).enabled


async def test_dialog_applies_the_chosen_category_with_the_kind(app_user: User, app_env: AppEnv) -> None:
    work = Category(name="開発")
    app_env.seed(categories=[work])
    await _stopped_interrupt(app_user, app_env)

    set_value(app_user, "interrupt-category", work.id)
    _click(app_user, "interrupt-kind-会議")

    await hides(app_user, "割り込みの割り振り")
    [record] = app_env.todos().records
    assert (record.interrupt_kind, record.category_id) == ("会議", work.id)


async def test_dialog_without_a_category_keeps_it_unset(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(categories=[Category(name="開発")])
    await _stopped_interrupt(app_user, app_env)

    _click(app_user, "interrupt-kind-会議")

    await hides(app_user, "割り込みの割り振り")
    assert app_env.todos().records[0].category_id is None


async def test_dialog_preselects_the_current_category_and_hides_expired_ones(app_user: User, app_env: AppEnv) -> None:
    work = Category(name="開発")
    old = Category(name="旧案件", expiry_date=date.today() - timedelta(days=1))
    record = _interrupt_record(category_id=work.id)
    app_env.seed(categories=[work, old], records=[record])
    await app_user.open("/")
    await press(app_user, "l")
    await shows(app_user, "作業ログ")

    user_click = app_user.find(marker=f"log-interrupt-assign-{record.id}")
    user_click.trigger("click.stop")
    await shows(app_user, "割り込みの割り振り")

    [select] = app_user.find(marker="interrupt-category").elements
    assert cast(Any, select).value == work.id
    assert set(cast(Any, select).options) == {None, work.id}


async def test_dialog_rows_show_the_category_and_group_to_tell_same_names_apart(
    app_user: User, app_env: AppEnv
) -> None:
    work = Category(name="開発")
    group = Group(name="A社案件")
    a = make_item("設計", ScheduleType.ONE_TIME, category_id=work.id, group_id=group.id)
    b = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(items=[a, b], categories=[work], groups=[group])
    await _stopped_interrupt(app_user, app_env)

    [category_a] = app_user.find(marker=f"interrupt-item-category-{a.id}").elements
    [group_a] = app_user.find(marker=f"interrupt-item-group-{a.id}").elements
    [category_b] = app_user.find(marker=f"interrupt-item-category-{b.id}").elements
    assert cast(Any, category_a).text == "開発"
    assert cast(Any, group_a).text == "A社案件"
    assert cast(Any, category_b).text == "未定"
    with pytest.raises(AssertionError):  # グループなしのアイテムには、グループのバッジを出さない
        app_user.find(marker=f"interrupt-item-group-{b.id}").elements


# --- 付け替え後の再割り振り -------------------------------------------------------------------


def _assigned_record(item_id: str, item_name: str) -> ExecutionRecord:
    record = _interrupt_record()
    record.item_id = item_id
    record.item_name = item_name
    record.manual = False
    record.interrupt_kind = None
    record.from_interrupt = True
    return record


async def test_log_marks_an_assigned_record_and_offers_the_assign_button(app_user: User, app_env: AppEnv) -> None:
    item = make_item("設計", ScheduleType.ONE_TIME, done_date=date.today())
    assigned = _assigned_record(item.id, item.name)
    app_env.seed(items=[item], records=[assigned])
    await _open_log(app_user)

    [badge] = app_user.find(marker=f"log-from-interrupt-badge-{assigned.id}").elements
    assert cast(Any, badge).text == "割り込み"
    [button] = app_user.find(marker=f"log-interrupt-assign-{assigned.id}").elements
    assert cast(Any, button).enabled


async def test_log_has_no_assign_button_for_a_plain_record(app_user: User, app_env: AppEnv) -> None:
    item = make_item("設計", ScheduleType.ONE_TIME, done_date=date.today())
    plain = _assigned_record(item.id, item.name)
    plain.from_interrupt = False
    app_env.seed(items=[item], records=[plain])
    await _open_log(app_user)

    try:
        found = len(app_user.find(marker=f"log-interrupt-assign-{plain.id}").elements)
    except AssertionError:
        found = 0
    assert found == 0


async def test_assigned_record_goes_back_to_an_interrupt_kind_from_the_log(app_user: User, app_env: AppEnv) -> None:
    item = make_item("設計", ScheduleType.ONE_TIME, done_date=date.today())
    assigned = _assigned_record(item.id, item.name)
    app_env.seed(items=[item], records=[assigned])
    await _open_log(app_user)

    _click_stop(app_user, f"log-interrupt-assign-{assigned.id}")
    await shows(app_user, "割り込みの割り振り")
    _click(app_user, "interrupt-kind-会議")

    await _wait_until(lambda: app_env.todos().records[0].interrupt_kind == "会議", "割り込みに戻りません")
    [record] = app_env.todos().records
    assert (record.manual, record.from_interrupt, record.item_id) == (True, False, f"manual:{record.id}")


async def test_assigned_record_moves_to_another_item_from_the_log(app_user: User, app_env: AppEnv) -> None:
    first = make_item("設計", ScheduleType.ONE_TIME, done_date=date.today())
    other = make_item("レビュー", ScheduleType.ONE_TIME)
    assigned = _assigned_record(first.id, first.name)
    app_env.seed(items=[first, other], records=[assigned])
    await _open_log(app_user)

    _click_stop(app_user, f"log-interrupt-assign-{assigned.id}")
    await shows(app_user, "割り込みの割り振り")
    _click(app_user, f"interrupt-item-{other.id}")

    await _wait_until(lambda: app_env.todos().records[0].item_id == other.id, "付け替わりません")
    assert app_env.todos().records[0].from_interrupt is True
