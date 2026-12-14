"""稼働日の設定画面(wキー)。"""

from datetime import date, timedelta

from nicegui.testing import User

from test.ui.harness import AppEnv, _wait_until, hides, make_item, press, set_value, shows
from todoapp.domain.models import ScheduleType
from todoapp.domain.work_summary import DEFAULT_WORKWEEK, is_workday

TODAY = date.today()
MONTH_START = TODAY.replace(day=1)
FIRST_SAT = MONTH_START + timedelta(days=(5 - MONTH_START.weekday()) % 7)


def _add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


async def _open(app_user: User) -> None:
    await app_user.open("/")
    await press(app_user, "w")
    await shows(app_user, "稼働日の設定")


async def test_w_opens_the_dialog_with_this_month(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    await shows(app_user, f"{TODAY.year}年{TODAY.month}月")


async def test_clicking_a_day_toggles_it_and_saves_the_override(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    app_user.find(marker=f"workday-day-{FIRST_SAT.isoformat()}").click()

    await _wait_until(lambda: app_env.todos().workday_overrides == {FIRST_SAT: True}, "上書きが保存されません")
    app_user.find(marker=f"workday-day-{FIRST_SAT.isoformat()}").click()  # 既定に戻すと上書きが消える
    await _wait_until(lambda: app_env.todos().workday_overrides == {}, "上書きが消えません")


async def test_weekday_toggle_saves_the_workweek(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    app_user.find(marker="workweek-5").click()

    await _wait_until(lambda: app_env.todos().workweek == DEFAULT_WORKWEEK | {5}, "曜日の既定が保存されません")


async def test_the_last_working_weekday_cannot_be_removed(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(workweek=frozenset({0}))
    await _open(app_user)

    app_user.find(marker="workweek-0").click()

    await app_user.should_see("稼働する曜日を1つ以上残してください")
    assert app_env.todos().workweek == frozenset({0})


async def test_three_month_view_and_navigation(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)
    third = _add_months(MONTH_START, 2)
    await hides(app_user, f"{third.year}年{third.month}月")

    set_value(app_user, "workday-months", 3)
    await shows(app_user, f"{third.year}年{third.month}月")

    app_user.find(marker="workday-next").click()
    fourth = _add_months(MONTH_START, 3)
    await shows(app_user, f"{fourth.year}年{fourth.month}月")


async def test_range_sets_days_off_and_reports_the_count(app_user: User, app_env: AppEnv) -> None:
    start = TODAY + timedelta(days=30)
    end = start + timedelta(days=5)
    await _open(app_user)

    set_value(app_user, "workday-range-start", start.isoformat())
    set_value(app_user, "workday-range-end", end.isoformat())
    app_user.find(marker="workday-range-off").click()

    await app_user.should_see("6日を休みにしました")
    overrides = app_env.todos().workday_overrides
    assert not any(is_workday(start + timedelta(days=i), overrides, {}) for i in range(6))
    assert all(value is False for value in overrides.values())  # 既に休みの日(土日)には上書きを作らない


async def test_range_with_the_start_after_the_end_is_rejected(app_user: User, app_env: AppEnv) -> None:
    await _open(app_user)

    set_value(app_user, "workday-range-start", (TODAY + timedelta(days=5)).isoformat())
    set_value(app_user, "workday-range-end", TODAY.isoformat())
    app_user.find(marker="workday-range-off").click()

    await app_user.should_see("開始日は終了日以前にしてください")
    assert app_env.todos().workday_overrides == {}


async def test_changed_days_are_listed_and_can_be_reset(app_user: User, app_env: AppEnv) -> None:
    day = TODAY + timedelta(days=40)
    app_env.seed(workday_overrides={day: not is_workday(day, {}, {})})
    await _open(app_user)

    app_user.find(marker=f"workday-reset-{day.isoformat()}").click()

    await shows(app_user, "既定から変えた日はありません")
    assert app_env.todos().workday_overrides == {}


async def test_reset_of_an_override_equal_to_the_default_keeps_the_default(
    app_user: User, app_env: AppEnv
) -> None:
    day = TODAY + timedelta(days=40)
    default = is_workday(day, {}, {})
    app_env.seed(workday_overrides={day: default})  # 既定と同じ値の上書き(後から祝日が増えた場合など)
    await _open(app_user)

    app_user.find(marker=f"workday-reset-{day.isoformat()}").click()

    await shows(app_user, "既定から変えた日はありません")
    assert app_env.todos().workday_overrides == {}


async def test_closing_refreshes_the_main_panel(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(
        items=[make_item("メール確認", ScheduleType.DAILY, workdays_only=True)],
        workday_overrides={TODAY: True},
    )
    await app_user.open("/")
    await shows(app_user, "メール確認")
    await press(app_user, "w")
    await shows(app_user, "稼働日の設定")

    app_user.find(marker=f"workday-day-{TODAY.isoformat()}").click()  # 今日を休みに
    app_user.find(marker="workday-close").click()

    await hides(app_user, "稼働日の設定")
    await hides(app_user, "メール確認")
