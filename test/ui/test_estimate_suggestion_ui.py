"""実績からの本日の見積りの提案(編集フォーム)。"""

from datetime import date, datetime, time, timedelta

from nicegui import ui
from nicegui.testing import User

from test.ui.harness import AppEnv, click_displayed, click_row, hides, make_item, make_record, press, set_value, shows
from todoapp.domain.models import ExecutionRecord, ScheduleType, TodoItem


def _past_record(item: TodoItem, days_ago: int, minutes: int) -> ExecutionRecord:
    start = datetime.combine(date.today() - timedelta(days=days_ago), time(9))
    return make_record(item, start, start + timedelta(minutes=minutes))


def _is_shown(user: User, marker: str) -> bool:
    try:
        return len(user.find(marker=marker).elements) == 1
    except AssertionError:
        return False


def _text(user: User, marker: str) -> str:
    [element] = user.find(marker=marker).elements
    return str(getattr(element, "text", ""))


def _value(user: User, marker: str) -> object:
    [element] = user.find(marker=marker).elements
    return getattr(element, "value", None)


async def _open_edit(app_user: User, name: str) -> None:
    await app_user.open("/")
    click_row(app_user, name)
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")


async def test_shows_the_suggestion_from_past_actuals(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY)
    app_env.seed(items=[item], records=[_past_record(item, 1, 40), _past_record(item, 2, 50), _past_record(item, 3, 47)])
    await _open_edit(app_user, "メール確認")

    assert _text(app_user, "edit-suggestion") == "実績からの推奨 45分(直近3回の中央値)"
    tooltips = [t.text for t in app_user.find(kind=ui.tooltip).elements]
    yesterday = date.today() - timedelta(days=1)
    assert any(text.startswith(f"{yesterday.strftime('%m/%d')}(") and " 40分\n" in text for text in tooltips)


async def test_apply_fills_hours_and_minutes(app_user: User, app_env: AppEnv) -> None:
    item = make_item("資料作成", ScheduleType.DAILY)
    app_env.seed(items=[item], records=[_past_record(item, 1, 90)])
    await _open_edit(app_user, "資料作成")
    balance_before = _text(app_user, "edit-work-balance")

    app_user.find(marker="edit-suggestion-apply").click()

    assert _value(app_user, "edit-today-hours") == 1
    assert _value(app_user, "edit-today-minutes") == 30
    assert _text(app_user, "edit-work-balance") != balance_before  # 残り時間のラベルも再計算される


async def test_no_row_without_past_actuals(app_user: User, app_env: AppEnv) -> None:
    item = make_item("新しい作業", ScheduleType.DAILY)
    start = datetime.combine(date.today(), time(0, 1))
    app_env.seed(items=[item], records=[make_record(item, start, start + timedelta(minutes=1))])  # 今日だけ
    await _open_edit(app_user, "新しい作業")

    assert not _is_shown(app_user, "edit-suggestion")

    set_value(app_user, "edit-divider", True)
    set_value(app_user, "edit-divider", False)

    assert not _is_shown(app_user, "edit-suggestion")  # 区切りを戻しても、提案が無ければ出さない


async def test_divider_switch_hides_and_restores_the_row(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY)
    app_env.seed(items=[item], records=[_past_record(item, 1, 30)])
    await _open_edit(app_user, "メール確認")
    assert _is_shown(app_user, "edit-suggestion")

    set_value(app_user, "edit-divider", True)
    assert not _is_shown(app_user, "edit-suggestion")

    set_value(app_user, "edit-divider", False)
    assert _is_shown(app_user, "edit-suggestion")


async def test_saved_divider_shows_the_row_after_turning_the_switch_off(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY, divider_color="#ff9800")
    app_env.seed(items=[item], records=[_past_record(item, 1, 30)])
    await _open_edit(app_user, "メール確認")
    assert not _is_shown(app_user, "edit-suggestion")

    set_value(app_user, "edit-divider", False)

    assert _is_shown(app_user, "edit-suggestion")


async def test_undecided_schedule_hides_and_restores_the_row(app_user: User, app_env: AppEnv) -> None:
    item = make_item("メール確認", ScheduleType.DAILY)
    app_env.seed(items=[item], records=[_past_record(item, 1, 30)])
    await _open_edit(app_user, "メール確認")

    set_value(app_user, "edit-schedule", ScheduleType.UNDECIDED.value)
    assert not _is_shown(app_user, "edit-suggestion")

    set_value(app_user, "edit-schedule", ScheduleType.WEEKLY.value)
    assert _is_shown(app_user, "edit-suggestion")


async def test_switching_items_updates_the_suggestion(app_user: User, app_env: AppEnv) -> None:
    first = make_item("メール確認", ScheduleType.DAILY)
    second = make_item("日報", ScheduleType.DAILY)
    app_env.seed(items=[first, second], records=[_past_record(first, 1, 30)])
    await _open_edit(app_user, "メール確認")
    assert _is_shown(app_user, "edit-suggestion")
    click_displayed(app_user, "キャンセル")
    await hides(app_user, "アイテムの編集")

    click_row(app_user, "日報")
    await press(app_user, "e")
    await shows(app_user, "アイテムの編集")

    assert not _is_shown(app_user, "edit-suggestion")  # 前のアイテムの提案が残らない
