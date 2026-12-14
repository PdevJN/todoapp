"""繰り返しの間隔・第N曜日の表示と編集フォーム。"""

from datetime import date

import pytest

from nicegui.testing import User

from test.ui.harness import (
    AppEnv,
    _wait_until,
    click_displayed,
    click_row,
    hides,
    make_item,
    press,
    set_value,
    shows,
)
from todoapp.domain.models import NthWeekday, ScheduleType, TodoItem
from todoapp.ui.formatting import schedule_label


def _item(schedule_type: ScheduleType, interval: int = 1, nth: NthWeekday | None = None) -> TodoItem:
    return TodoItem(
        name="x", schedule_type=schedule_type, anchor_date=date(2026, 12, 1), interval=interval, nth_weekday=nth
    )


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        (_item(ScheduleType.DAILY), "毎日"),
        (_item(ScheduleType.DAILY, 2), "隔日"),
        (_item(ScheduleType.DAILY, 3), "3日おき"),
        (_item(ScheduleType.WEEKLY), "週次"),
        (_item(ScheduleType.WEEKLY, 2), "隔週"),
        (_item(ScheduleType.WEEKLY, 4), "4週おき"),
        (_item(ScheduleType.MONTHLY), "月次"),
        (_item(ScheduleType.MONTHLY, 2), "2か月おき"),
        (_item(ScheduleType.MONTHLY, 1, NthWeekday(2, 2)), "第2水曜"),
        (_item(ScheduleType.MONTHLY, 1, NthWeekday(-1, 4)), "最終金曜"),
        (_item(ScheduleType.MONTHLY, 2, NthWeekday(2, 2)), "2か月おき 第2水曜"),
        (_item(ScheduleType.ONE_TIME), "当日"),
        (_item(ScheduleType.UNDECIDED), "未定"),
    ],
)
def test_schedule_label(item: TodoItem, expected: str) -> None:
    assert schedule_label(item) == expected


# --- 編集フォーム ---------------------------------------------------------------------------


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


def _is_shown(user: User, marker: str) -> bool:
    try:
        return len(user.find(marker=marker).elements) == 1
    except AssertionError:
        return False


async def test_edit_form_sets_a_weekly_interval(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("定例", ScheduleType.WEEKLY)])
    await _open_edit(app_user, "定例")

    set_value(app_user, "edit-interval", 2)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].interval == 2


async def test_edit_form_sets_the_second_wednesday_of_a_month(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("月例", ScheduleType.MONTHLY)])
    await _open_edit(app_user, "月例")
    assert _is_shown(app_user, "edit-month-mode")
    assert not _is_shown(app_user, "edit-nth")

    set_value(app_user, "edit-month-mode", "nth")
    assert _is_shown(app_user, "edit-nth") and _is_shown(app_user, "edit-nth-weekday")
    set_value(app_user, "edit-nth", 2)
    set_value(app_user, "edit-nth-weekday", 2)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].nth_weekday == NthWeekday(2, 2)


async def test_interval_and_month_mode_are_shown_only_for_the_right_schedule(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("毎日の作業", ScheduleType.DAILY)])
    await _open_edit(app_user, "毎日の作業")

    assert _is_shown(app_user, "edit-interval")
    assert not _is_shown(app_user, "edit-month-mode")
    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    assert not _is_shown(app_user, "edit-interval")


async def test_daily_anchor_is_shown_only_when_the_interval_is_two_or_more(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("毎日の作業", ScheduleType.DAILY)])
    await _open_edit(app_user, "毎日の作業")
    assert not _is_shown(app_user, "edit-anchor")

    set_value(app_user, "edit-interval", 2)

    assert _is_shown(app_user, "edit-anchor")


async def test_switching_to_one_time_clears_the_interval_on_save(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("定例", ScheduleType.WEEKLY, interval=3)])
    await _open_edit(app_user, "定例")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    assert app_env.todos().items[0].interval == 1


async def test_saving_the_recurrence_is_one_undo_step(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("定例", ScheduleType.WEEKLY)])
    await _open_edit(app_user, "定例")
    set_value(app_user, "edit-interval", 2)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")

    await press(app_user, "z", ctrl=True)

    await _wait_until(lambda: app_env.todos().items[0].interval == 1, "取り消されません")


async def test_rejects_an_out_of_range_interval(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("定例", ScheduleType.WEEKLY)])
    await _open_edit(app_user, "定例")
    set_value(app_user, "edit-interval", 100)

    click_displayed(app_user, "保存")

    assert app_user.notify.contains("間隔は1〜99の整数にしてください")
    assert app_env.todos().items[0].interval == 1


# --- 次の対象日の表示 -------------------------------------------------------------------------


def _next_dates_text(user: User) -> str:
    [label] = user.find(marker="edit-next-dates").elements
    return str(getattr(label, "text", ""))


async def test_edit_form_previews_the_next_due_dates(app_user: User, app_env: AppEnv) -> None:
    from datetime import date, timedelta

    monday = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)
    app_env.seed(items=[make_item("定例", ScheduleType.DAILY)])
    await _open_edit(app_user, "定例")

    set_value(app_user, "edit-schedule", ScheduleType.WEEKLY.value)
    set_value(app_user, "edit-anchor", monday.isoformat())
    set_value(app_user, "edit-interval", 2)

    text = _next_dates_text(app_user)
    assert text.startswith("次の対象日: ")
    assert monday.strftime("%m/%d") in text
    assert (monday + timedelta(days=7)).strftime("%m/%d") not in text  # 隔週なので翌週は入らない
    assert (monday + timedelta(days=14)).strftime("%m/%d") in text


async def test_next_due_preview_follows_the_anchor_date(app_user: User, app_env: AppEnv) -> None:
    from datetime import date, timedelta

    start = date.today() + timedelta(days=30)
    app_env.seed(items=[make_item("定例", ScheduleType.WEEKLY)])
    await _open_edit(app_user, "定例")

    set_value(app_user, "edit-anchor", start.isoformat())

    assert start.strftime("%m/%d") in _next_dates_text(app_user)


async def test_next_due_preview_is_hidden_for_daily_and_one_time(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("毎日の作業", ScheduleType.DAILY)])
    await _open_edit(app_user, "毎日の作業")
    assert not _is_shown(app_user, "edit-next-dates")

    set_value(app_user, "edit-interval", 2)
    assert _is_shown(app_user, "edit-next-dates")

    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    assert not _is_shown(app_user, "edit-next-dates")


# --- バッジのマウスオーバー(次の対象日) -------------------------------------------------------


def test_next_due_text_lists_the_next_dates() -> None:
    from todoapp.ui.formatting import next_due_text

    item = TodoItem(name="x", schedule_type=ScheduleType.WEEKLY, anchor_date=date(2026, 12, 14), interval=2)

    assert next_due_text(item, date(2026, 12, 13)) == "次の対象日: 12/14(月)・12/28(月)・01/11(月)"


def test_next_due_text_is_none_where_it_is_not_useful() -> None:
    from todoapp.ui.formatting import next_due_text

    daily = TodoItem(name="x", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 14))
    one_time = TodoItem(name="x", schedule_type=ScheduleType.ONE_TIME, anchor_date=date(2026, 12, 14))
    assert next_due_text(daily, date(2026, 12, 13)) is None
    assert next_due_text(one_time, date(2026, 12, 13)) is None


async def test_main_panel_schedule_badge_shows_the_next_dates_on_hover(app_user: User, app_env: AppEnv) -> None:
    from nicegui import ui

    app_env.seed(items=[make_item("隔週の作業", ScheduleType.WEEKLY, interval=2)])

    await app_user.open("/")

    await shows(app_user, "隔週の作業")
    tooltips = [t.text for t in app_user.find(kind=ui.tooltip).elements]
    assert any(text.startswith("次の対象日: ") for text in tooltips)


async def test_list_row_carries_the_next_dates_tip(app_user: User, app_env: AppEnv) -> None:
    from nicegui import ui

    app_env.seed(items=[make_item("隔週の作業", ScheduleType.WEEKLY, interval=2), make_item("毎日の作業")])
    await app_user.open("/")
    await press(app_user, "Escape")
    await shows(app_user, "編集一覧")
    [table] = [t for t in app_user.find(kind=ui.table).elements if any(c["name"] == "end" for c in t.columns)]

    rows = {r["name"]: r for r in table.rows}

    assert rows["隔週の作業"]["schedule_tip"].startswith("次の対象日: ")
    assert rows["毎日の作業"]["schedule_tip"] == ""


# --- 稼働日だけ表示 -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        (TodoItem(name="x", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 1), workdays_only=True), "毎日・稼働日"),
        (TodoItem(name="x", schedule_type=ScheduleType.WEEKLY, anchor_date=date(2026, 12, 1), interval=2, workdays_only=True), "隔週・稼働日"),
        (
            TodoItem(
                name="x", schedule_type=ScheduleType.MONTHLY, anchor_date=date(2026, 12, 1), interval=2,
                nth_weekday=NthWeekday(2, 2), workdays_only=True,
            ),
            "2か月おき 第2水曜・稼働日",
        ),
    ],
)
def test_schedule_label_marks_workdays_only(item: TodoItem, expected: str) -> None:
    assert schedule_label(item) == expected


def test_next_due_text_skips_non_workdays_even_for_plain_daily() -> None:
    from todoapp.ui.formatting import next_due_text

    item = TodoItem(name="x", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 1), workdays_only=True)

    text = next_due_text(item, date(2026, 12, 18), lambda day: day.weekday() < 5)

    assert text == "次の対象日: 12/18(金)・12/21(月)・12/22(火)"


def test_schedule_label_can_leave_out_the_workdays_suffix() -> None:
    item = TodoItem(name="x", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 1), workdays_only=True)

    assert schedule_label(item, mark_workdays=False) == "毎日"


def test_schedule_tip_puts_the_workdays_note_above_the_next_dates() -> None:
    from todoapp.ui.formatting import schedule_tip

    item = TodoItem(name="x", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 1), workdays_only=True)

    assert schedule_tip(item, date(2026, 12, 18), lambda day: day.weekday() < 5) == (
        "稼働日だけ表示(土日祝・休みの日は出さない)\n次の対象日: 12/18(金)・12/21(月)・12/22(火)"
    )


def test_schedule_tip_is_the_next_dates_or_none_without_the_switch() -> None:
    from todoapp.ui.formatting import schedule_tip

    daily = TodoItem(name="x", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 1))
    weekly = TodoItem(name="x", schedule_type=ScheduleType.WEEKLY, anchor_date=date(2026, 12, 14), interval=2)

    assert schedule_tip(daily, date(2026, 12, 13)) is None
    assert schedule_tip(weekly, date(2026, 12, 13)) == "次の対象日: 12/14(月)・12/28(月)・01/11(月)"


async def test_main_panel_badge_keeps_the_short_label_and_shows_workdays_on_hover(app_user: User, app_env: AppEnv) -> None:
    from nicegui import ui

    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY, workdays_only=True)], workday_overrides={date.today(): True})

    await app_user.open("/")

    await shows(app_user, "メール確認")
    badges = [b.text for b in app_user.find(kind=ui.badge).elements]
    assert "毎日" in badges and "毎日・稼働日" not in badges  # メインパネルは表示を短く保つ
    tooltips = [t.text for t in app_user.find(kind=ui.tooltip).elements]
    assert any(text.startswith("稼働日だけ表示") for text in tooltips)


async def test_list_keeps_the_workdays_suffix(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", ScheduleType.DAILY, workdays_only=True)], workday_overrides={date.today(): True})
    await app_user.open("/")
    await press(app_user, "Escape")
    await shows(app_user, "編集一覧")
    from nicegui import ui

    [table] = [t for t in app_user.find(kind=ui.table).elements if any(c["name"] == "end" for c in t.columns)]
    assert table.rows[0]["schedule"] == "毎日・稼働日"
