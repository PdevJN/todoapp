"""繰り返しのアイテムの終了日(編集一覧の列での直接編集・編集フォーム・メインパネルの表示)。"""

from datetime import date, timedelta

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, click_displayed, click_row, hides, make_item, press, set_value, shows
from todoapp.domain.models import ScheduleType
from todoapp.ui.formatting import end_date_text

TODAY = date.today()


def _list_table(user: User) -> ui.table:
    [table] = [t for t in user.find(ui.table).elements if any(c["name"] == "end" for c in t.columns)]
    return table


async def _open_list(user: User) -> ui.table:
    await user.open("/")
    await press(user, "Escape")  # 編集一覧へ切り替え(基準日の絞り込みの既定は当日)
    await shows(user, "編集一覧")
    return _list_table(user)


def test_end_date_text_shows_the_date_only_for_repeating_items() -> None:
    assert end_date_text(make_item("A", end_date=date(2026, 12, 31))) == "12/31"
    assert end_date_text(make_item("A")) == "-"
    assert end_date_text(make_item("A", ScheduleType.ONE_TIME, end_date=date(2026, 12, 31))) == "-"
    assert end_date_text(make_item("A", ScheduleType.UNDECIDED, end_date=date(2026, 12, 31))) == "-"


async def test_list_rows_carry_the_end_date_and_whether_it_is_editable(app_user: User, app_env: AppEnv) -> None:
    yesterday = TODAY - timedelta(days=1)
    app_env.seed(
        items=[
            make_item("終了済み", end_date=yesterday),
            make_item("期限なし"),
            make_item("当日", ScheduleType.ONE_TIME),
        ]
    )
    table = await _open_list(app_user)
    rows = {row["name"]: row for row in table.rows}
    assert rows["終了済み"]["end"] == yesterday.strftime("%m/%d")
    assert rows["終了済み"]["ended"] is True
    assert rows["終了済み"]["end_editable"] is True
    assert rows["期限なし"]["end"] == "-"
    assert rows["期限なし"]["ended"] is False
    assert rows["当日"]["end_editable"] is False


async def test_editing_the_end_date_from_the_list_saves_it(app_user: User, app_env: AppEnv) -> None:
    item = make_item("散歩")
    app_env.seed(items=[item])
    table = await _open_list(app_user)

    UserInteraction(app_user, {table}, None).trigger("editEndDate", {"id": item.id})
    await shows(app_user, "終了日の設定")
    set_value(app_user, "end-date-picker", (TODAY + timedelta(days=10)).isoformat())
    click_displayed(app_user, "保存")

    await hides(app_user, "終了日の設定")
    assert app_env.todos().items[0].end_date == TODAY + timedelta(days=10)
    expected = (TODAY + timedelta(days=10)).strftime("%m/%d")
    await _wait_until(lambda: _list_table(app_user).rows[0]["end"] == expected, "終了日の列が更新されていません")


async def test_clearing_the_end_date_from_the_list(app_user: User, app_env: AppEnv) -> None:
    item = make_item("散歩", end_date=TODAY + timedelta(days=3))
    app_env.seed(items=[item])
    table = await _open_list(app_user)

    UserInteraction(app_user, {table}, None).trigger("editEndDate", {"id": item.id})
    await shows(app_user, "終了日の設定")
    click_displayed(app_user, "クリア")

    await hides(app_user, "終了日の設定")
    assert app_env.todos().items[0].end_date is None


async def test_end_date_before_the_anchor_is_rejected_and_the_dialog_stays_open(app_user: User, app_env: AppEnv) -> None:
    item = make_item("週次", ScheduleType.WEEKLY)
    app_env.seed(items=[item])
    table = await _open_list(app_user)

    UserInteraction(app_user, {table}, None).trigger("editEndDate", {"id": item.id})
    await shows(app_user, "終了日の設定")
    set_value(app_user, "end-date-picker", (TODAY - timedelta(days=1)).isoformat())
    click_displayed(app_user, "保存")

    await app_user.should_see("終了日は基準日以降の日付にしてください")
    await shows(app_user, "終了日の設定")
    assert app_env.todos().items[0].end_date is None


async def test_end_date_cannot_be_edited_for_one_time_items(app_user: User, app_env: AppEnv) -> None:
    item = make_item("当日", ScheduleType.ONE_TIME)
    app_env.seed(items=[item])
    table = await _open_list(app_user)

    UserInteraction(app_user, {table}, None).trigger("editEndDate", {"id": item.id})
    await hides(app_user, "終了日の設定")


async def test_end_date_dialog_blocks_list_shortcuts(app_user: User, app_env: AppEnv) -> None:
    item = make_item("散歩")
    app_env.seed(items=[item])
    table = await _open_list(app_user)

    UserInteraction(app_user, {table}, None).trigger("editEndDate", {"id": item.id})
    await shows(app_user, "終了日の設定")
    await press(app_user, "e")  # ダイアログ表示中は編集フォームを開かない
    await hides(app_user, "アイテムの編集")


async def test_main_panel_hides_a_repeating_item_after_its_end_date(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[
            make_item("終了済み", end_date=TODAY - timedelta(days=1)),
            make_item("今日まで", end_date=TODAY),
        ]
    )
    await app_user.open("/")
    await shows(app_user, "今日まで")
    await hides(app_user, "終了済み")


async def test_edit_form_sets_and_clears_the_end_date(app_user: User, app_env: AppEnv) -> None:
    item = make_item("散歩")
    app_env.seed(items=[item])
    await app_user.open("/")
    click_row(app_user, "散歩")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")
    set_value(app_user, "edit-end-date", (TODAY + timedelta(days=5)).isoformat())
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].end_date == TODAY + timedelta(days=5)

    # 当日へ変えると終了日は消える
    click_row(app_user, "散歩")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")
    set_value(app_user, "edit-schedule", ScheduleType.ONE_TIME.value)
    click_displayed(app_user, "保存")
    await hides(app_user, "アイテムの編集")
    saved = app_env.todos().items[0]
    assert saved.schedule_type is ScheduleType.ONE_TIME
    assert saved.end_date is None


async def test_edit_form_rejects_an_end_date_before_the_anchor(app_user: User, app_env: AppEnv) -> None:
    item = make_item("月次", ScheduleType.MONTHLY)
    app_env.seed(items=[item])
    await app_user.open("/")
    click_row(app_user, "月次")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")
    set_value(app_user, "edit-end-date", (TODAY - timedelta(days=1)).isoformat())
    click_displayed(app_user, "保存")
    await app_user.should_see("終了日は基準日以降の日付にしてください")
    await shows(app_user, "アイテムの編集")
    assert app_env.todos().items[0].end_date is None
