"""編集一覧の基準日(絞り込みで間隔1の毎日を除外しない・列での直接編集)と、編集フォームの保存で基準日を保つこと。"""

from datetime import date, timedelta

from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_interaction import UserInteraction

from test.ui.harness import AppEnv, _wait_until, click_displayed, click_row, hides, make_item, press, set_value, shows
from todoapp.domain.models import ScheduleType

TODAY = date.today()
PAST = TODAY - timedelta(days=10)


def _list_table(user: User) -> ui.table:
    [table] = [t for t in user.find(ui.table).elements if any(c["name"] == "end" for c in t.columns)]
    return table


async def _open_list(user: User) -> ui.table:
    await user.open("/")
    await press(user, "Escape")  # 編集一覧へ切り替え(基準日の絞り込みの既定は当日)
    await shows(user, "編集一覧")
    return _list_table(user)


# --- 絞り込み -----------------------------------------------------------------------------


async def test_anchor_filter_keeps_plain_daily_items_registered_on_another_day(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[
            make_item("毎日の作業", anchor_date=PAST),
            make_item("隔日の作業", interval=2, anchor_date=PAST),
            make_item("週次の作業", ScheduleType.WEEKLY, anchor_date=PAST),
        ]
    )

    table = await _open_list(app_user)

    names = [row["name"] for row in table.rows]
    assert "毎日の作業" in names  # 間隔1の毎日は基準日を判定に使わないため、絞り込みで除外しない
    assert "隔日の作業" not in names
    assert "週次の作業" not in names


# --- 列での直接編集 -------------------------------------------------------------------------


async def test_list_rows_carry_whether_the_anchor_is_editable(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("毎日"), make_item("当日", ScheduleType.ONE_TIME), make_item("未定", ScheduleType.UNDECIDED)])

    table = await _open_list(app_user)

    rows = {row["name"]: row for row in table.rows}
    assert rows["毎日"]["anchor_editable"] is True
    assert rows["当日"]["anchor_editable"] is True
    assert rows["未定"]["anchor_editable"] is False


async def test_editing_the_anchor_from_the_list_saves_it_and_undoes(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認")
    app_env.seed(items=[item])
    table = await _open_list(app_user)
    new_anchor = TODAY + timedelta(days=3)

    UserInteraction(app_user, {table}, None).trigger("editAnchorDate", {"id": item.id})
    await shows(app_user, "基準日の設定")
    set_value(app_user, "anchor-date-picker", new_anchor.isoformat())
    click_displayed(app_user, "保存")

    await hides(app_user, "基準日の設定")
    assert app_env.todos().items[0].anchor_date == new_anchor
    expected = new_anchor.strftime("%m/%d")
    await _wait_until(lambda: _list_table(app_user).rows[0]["anchor"] == expected, "基準日の列が更新されていません")

    await press(app_user, "z", ctrl=True)
    await _wait_until(lambda: app_env.todos().items[0].anchor_date == TODAY, "取り消されません")


async def test_anchor_after_the_end_date_is_rejected_and_the_dialog_stays_open(app_user: User, app_env: AppEnv) -> None:
    item = make_item("週次", ScheduleType.WEEKLY, end_date=TODAY + timedelta(days=3))
    app_env.seed(items=[item])
    table = await _open_list(app_user)

    UserInteraction(app_user, {table}, None).trigger("editAnchorDate", {"id": item.id})
    await shows(app_user, "基準日の設定")
    set_value(app_user, "anchor-date-picker", (TODAY + timedelta(days=5)).isoformat())
    click_displayed(app_user, "保存")

    await app_user.should_see("終了日は基準日以降の日付にしてください")
    await shows(app_user, "基準日の設定")
    assert app_env.todos().items[0].anchor_date == TODAY


async def test_anchor_cannot_be_edited_for_undecided_items(app_user: User, app_env: AppEnv) -> None:
    item = make_item("未定", ScheduleType.UNDECIDED)
    app_env.seed(items=[item])
    table = await _open_list(app_user)

    UserInteraction(app_user, {table}, None).trigger("editAnchorDate", {"id": item.id})

    await hides(app_user, "基準日の設定")


async def test_anchor_dialog_blocks_list_shortcuts(app_user: User, app_env: AppEnv) -> None:
    item = make_item("散歩")
    app_env.seed(items=[item])
    table = await _open_list(app_user)

    UserInteraction(app_user, {table}, None).trigger("editAnchorDate", {"id": item.id})
    await shows(app_user, "基準日の設定")
    await press(app_user, "e")  # ダイアログ表示中は編集フォームを開かない

    await hides(app_user, "アイテムの編集")


# --- 編集フォームの保存 -------------------------------------------------------------------


async def test_saving_the_edit_form_keeps_the_anchor_of_a_plain_daily_item(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(items=[make_item("メール確認", anchor_date=PAST)])
    await app_user.open("/")
    click_row(app_user, "メール確認")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    click_displayed(app_user, "保存")

    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].anchor_date == PAST  # 保存した日(今日)に置き換えない


async def test_saving_the_edit_form_keeps_the_anchor_of_an_undecided_item(app_user: User, app_env: AppEnv) -> None:
    item = make_item("いつか", ScheduleType.UNDECIDED, anchor_date=PAST)
    app_env.seed(items=[item])
    table = await _open_list(app_user)  # 未定はメインパネルに出ないため、編集一覧で選ぶ
    UserInteraction(app_user, {table}, None).trigger("rowClick", [[], {"id": item.id}])
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    click_displayed(app_user, "保存")

    await hides(app_user, "アイテムの編集")
    assert app_env.todos().items[0].anchor_date == PAST
