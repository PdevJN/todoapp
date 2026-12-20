"""集計画面の`稼働集計`タブを、ブラウザ無し(NiceGUIの`user`)で操作する画面テスト。

期間は過去の固定日(2026-09-07〜)にして、今日の日付に依存させない。
"""

from datetime import date, datetime, timedelta

from nicegui import ui
from nicegui.testing import User

from test.ui.harness import (
    AppEnv,
    hides,
    is_displayed,
    make_item,
    make_record,
    minutes_ago,
    press,
    select_tab,
    select_toggle,
    set_value,
    shows,
)
from todoapp.domain.models import DailyEstimate, ScheduleType
from todoapp.domain.work_summary import month_bounds

MON = date(2026, 9, 7)


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute)


async def _open_period(user: User, start: date, end: date) -> None:
    await user.open("/")
    await press(user, "T", shift=True)
    await shows(user, "集計画面")
    select_tab(user, "稼働集計")
    select_toggle(user, "期間")
    set_value(user, "work-start", start.isoformat())
    set_value(user, "work-end", end.isoformat())


def _marked(user: User, marker: str) -> list[ui.element]:
    """マーカーを付けた表示中の要素。`find`は非表示の要素を返さず、折りたたみの中も区別できないため、直接探す。"""
    assert user.client is not None
    return [e for e in user.client.elements.values() if marker in e._markers and is_displayed(e)]  # noqa: SLF001


def _overtime_label(user: User) -> ui.label:
    [label] = user.find(marker="work-overtime").elements
    return label  # type: ignore[return-value]


async def test_period_shows_workdays_total_actual_and_overtime(app_user: User, app_env: AppEnv) -> None:
    item = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(
        items=[item],
        records=[
            make_record(item, _at(MON, 9), _at(MON, 18)),  # 9時間
            make_record(item, _at(MON + timedelta(days=1), 9), _at(MON + timedelta(days=1), 17, 30)),  # 8.5時間
        ],
    )

    await _open_period(app_user, MON, MON + timedelta(days=4))

    await shows(app_user, "5日")
    await shows(app_user, "40:00")  # 合計 = 5日 × 8時間
    await shows(app_user, "17:30")  # 実績
    await shows(app_user, "-22:30")  # 残業時間 = 17:30 - 40:00
    await shows(app_user, "残業時間(合計)")


async def test_estimate_and_gap_are_shown_from_history(app_user: User, app_env: AppEnv) -> None:
    item = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(
        items=[item],
        records=[make_record(item, _at(MON, 9), _at(MON, 18))],
        estimate_history=[DailyEstimate(MON, item.id, 8 * 3600)],
    )

    await _open_period(app_user, MON, MON + timedelta(days=4))

    await shows(app_user, "08:00")  # 見積り
    await shows(app_user, "+01:00")  # 見積りGAP = 9時間 - 8時間


async def test_overtime_is_green_at_exactly_the_target_and_red_above_it(app_user: User, app_env: AppEnv) -> None:
    item = make_item("設計", ScheduleType.ONE_TIME)
    records = [
        make_record(item, _at(MON + timedelta(days=offset), 8), _at(MON + timedelta(days=offset), 20))
        for offset in range(5)
    ]  # 12時間 × 5日 = 60時間 → 残業 = 60 - 40 = 20:00(目標20時間ちょうど)
    saturday = MON + timedelta(days=5)
    app_env.seed(items=[item], records=records + [make_record(item, _at(saturday, 10), _at(saturday, 10, 1))])

    await _open_period(app_user, MON, MON + timedelta(days=4))
    await shows(app_user, "+20:00")
    assert "text-green-600" in _overtime_label(app_user).classes
    assert "text-red-600" not in _overtime_label(app_user).classes

    set_value(app_user, "work-end", saturday.isoformat())  # 土曜の1分を含める → +20:01
    await shows(app_user, "+20:01")
    assert "text-red-600" in _overtime_label(app_user).classes


async def test_invalid_period_warns_and_keeps_the_previous_summary(app_user: User, app_env: AppEnv) -> None:
    await _open_period(app_user, MON, MON + timedelta(days=4))
    await shows(app_user, "5日")

    set_value(app_user, "work-start", (MON + timedelta(days=10)).isoformat())

    await app_user.should_see("開始日は終了日以前にしてください")
    await shows(app_user, "5日")


async def test_month_mode_starts_from_this_month_and_moves_with_arrows(app_user: User, app_env: AppEnv) -> None:
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    select_tab(app_user, "稼働集計")
    today = date.today()
    [month_label] = _marked(app_user, "work-month-label")
    assert month_label.text == f"{today.year}年{today.month}月"  # type: ignore[attr-defined]

    app_user.find(marker="work-prev-month").click()

    previous = today.replace(day=1) - timedelta(days=1)
    assert month_label.text == f"{previous.year}年{previous.month}月"  # type: ignore[attr-defined]


async def test_month_mode_labels_in_progress_month_as_balance_and_finished_month_as_overtime(
    app_user: User, app_env: AppEnv
) -> None:
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    select_tab(app_user, "稼働集計")
    today = date.today()
    this_month_end = month_bounds(today.year, today.month)[1]

    [title] = _marked(app_user, "work-overtime-title")
    assert title.text == ("過不足時間" if this_month_end > today else "残業時間")  # type: ignore[attr-defined]

    app_user.find(marker="work-prev-month").click()  # 終わった月は残業時間

    [title] = _marked(app_user, "work-overtime-title")
    assert title.text == "残業時間"  # type: ignore[attr-defined]


async def test_period_that_ends_after_today_is_labeled_balance_total(app_user: User, app_env: AppEnv) -> None:
    today = date.today()

    await _open_period(app_user, today.replace(day=1), today + timedelta(days=10))

    await shows(app_user, "過不足時間(合計)")


async def test_period_shows_monthly_breakdown_and_uncolored_total(app_user: User, app_env: AppEnv) -> None:
    item = make_item("設計", ScheduleType.ONE_TIME)
    weekdays = [
        date(2026, 8, 3) + timedelta(days=week * 7 + offset) for week in range(4) for offset in range(5)
    ]  # 8/3〜8/28の平日20日 × 12時間 = 240時間。8月の稼働日は21日(168時間)なので+72:00
    app_env.seed(items=[item], records=[make_record(item, _at(d, 8), _at(d, 20)) for d in weekdays])

    await _open_period(app_user, date(2026, 8, 3), date(2026, 9, 4))

    await shows(app_user, "月別の内訳")
    [august] = _marked(app_user, "work-month-2026-08")
    [september] = _marked(app_user, "work-month-2026-09")
    [total] = _marked(app_user, "work-month-total")
    assert august.text == "+72:00" and "text-red-600" in august.classes  # type: ignore[attr-defined]  # 目標20時間を上回る
    assert september.text == "-32:00" and "text-green-600" in september.classes  # type: ignore[attr-defined]
    assert total.text == "+40:00"  # type: ignore[attr-defined]  # 通算 = 240 - 25日 × 8時間
    assert "text-red-600" not in total.classes and "text-green-600" not in total.classes  # 通算は色なし


async def test_month_mode_has_no_monthly_breakdown(app_user: User, app_env: AppEnv) -> None:
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    select_tab(app_user, "稼働集計")

    assert not _marked(app_user, "work-month-total")


async def test_workday_settings_button_opens_the_dialog_and_closing_refreshes_the_count(
    app_user: User, app_env: AppEnv
) -> None:
    saturday = MON + timedelta(days=5)
    await _open_period(app_user, MON, MON + timedelta(days=6))
    await shows(app_user, "5日")
    assert not _marked(app_user, f"work-day-{saturday.isoformat()}")  # 格子はボタンに置き換えた

    app_user.find(marker="open-workday-settings").click()
    await shows(app_user, "稼働日の設定")
    app_user.find(marker="workweek-5").click()  # 土曜を稼働する曜日に
    app_user.find(marker="workday-close").click()  # 集計画面の`閉じる`も表示中のため、マーカーで押す

    await hides(app_user, "稼働日の設定")
    await shows(app_user, "6日")


async def test_saved_override_is_applied_when_reopened(app_user: User, app_env: AppEnv) -> None:
    app_env.seed(workday_overrides={MON: False})  # 月曜を非稼働日に

    await _open_period(app_user, MON, MON + timedelta(days=4))

    await shows(app_user, "4日")


async def test_chart_is_hidden_until_the_toggle_button_is_pressed(app_user: User, app_env: AppEnv) -> None:
    item = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(items=[item], records=[make_record(item, _at(MON, 9), _at(MON, 10))])
    await _open_period(app_user, MON, MON + timedelta(days=4))
    assert app_user.client is not None
    # 非表示の要素は`find`に出ないため、クライアントの要素から直接探す
    [chart] = [e for e in app_user.client.elements.values() if "work-chart" in e._markers]  # noqa: SLF001

    assert not is_displayed(chart)

    app_user.find(marker="summary-chart-toggle").click()

    assert is_displayed(chart)


async def test_recent_months_table_shows_rows_average_max_min(app_user: User, app_env: AppEnv) -> None:
    from todoapp.domain.work_summary import recent_complete_months
    from todoapp.ui.formatting import format_signed_hhmm

    months = recent_complete_months(date.today())
    (year, month) = months[-1]
    first, last = month_bounds(year, month)
    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
    weekdays = [d for d in days if d.weekday() < 5]  # テストでは祝日データが無いので平日=稼働日
    item = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(items=[item], records=[make_record(item, _at(weekdays[0], 8), _at(weekdays[0], 18))])  # 10時間

    await app_user.open("/")
    await press(app_user, "T", shift=True)
    select_tab(app_user, "稼働集計")

    await shows(app_user, "直近3か月の稼働")
    actual_overtime = 10 * 3600 - len(weekdays) * 8 * 3600  # 稼働日分の標準労働時間に届かずマイナス
    assert actual_overtime < 0
    [last_overtime] = _marked(app_user, f"recent-month-{year}-{month:02d}")
    assert last_overtime.text == "00:00"  # type: ignore[attr-defined]  # マイナスは0として表示する
    tooltips = [c for c in last_overtime.default_slot.children if isinstance(c, ui.tooltip)]
    assert [t.text for t in tooltips] == [f"実際の値 {format_signed_hhmm(actual_overtime)}"]
    for marker in ("recent-avg", "recent-max", "recent-min"):
        assert len(_marked(app_user, marker)) == 1
    [maximum] = _marked(app_user, "recent-max")
    assert maximum.text == "00:00"  # type: ignore[attr-defined]  # 全月がマイナス(0扱い)なので、最大は同値の古い月


async def test_recent_months_follow_the_displayed_month(app_user: User, app_env: AppEnv) -> None:
    await _open_period(app_user, date(2026, 9, 7), date(2026, 9, 20))  # 終了日は9月 -> 6〜8月

    assert _marked(app_user, "recent-month-2026-06")
    assert _marked(app_user, "recent-month-2026-08")
    assert not _marked(app_user, "recent-month-2026-09")

    set_value(app_user, "work-end", "2026-11-03")  # 終了日が11月 -> 8〜10月
    set_value(app_user, "work-start", "2026-10-01")

    assert _marked(app_user, "recent-month-2026-10")
    assert not _marked(app_user, "recent-month-2026-06")


# --- 週 ---------------------------------------------------------------------------------------


def _this_week(first_weekday: int) -> tuple[date, date]:
    from todoapp.domain.work_summary import week_bounds

    return week_bounds(date.today(), first_weekday)


def _week_label(start: date, end: date) -> str:
    from todoapp.ui.formatting import format_weekday

    return f"{start.month}/{start.day}{format_weekday(start)}〜{end.month}/{end.day}{format_weekday(end)}"


async def _open_week(user: User) -> None:
    await user.open("/")
    await press(user, "T", shift=True)
    await shows(user, "集計画面")
    select_tab(user, "稼働集計")
    select_toggle(user, "週")


def _text(element: ui.element) -> str:
    return str(getattr(element, "text", ""))


async def test_week_mode_starts_from_this_week_and_moves_with_arrows(app_user: User, app_env: AppEnv) -> None:
    start, end = _this_week(first_weekday=6)  # 既定は日曜始まり

    await _open_week(app_user)

    await shows(app_user, _week_label(start, end))
    app_user.find(marker="work-prev-week").click()
    await shows(app_user, _week_label(start - timedelta(days=7), end - timedelta(days=7)))


async def test_week_follows_the_calendar_week_start(app_user: User, app_env: AppEnv) -> None:
    from todoapp.repository.config_repository import AppConfig, ConfigRepository

    ConfigRepository(app_env.directory / "config.json").save(AppConfig(week_start="monday"))
    start, end = _this_week(first_weekday=0)

    await _open_week(app_user)

    await shows(app_user, _week_label(start, end))


async def test_week_shows_daily_rows_with_estimate_actual_gap_and_overtime(app_user: User, app_env: AppEnv) -> None:
    start, end = _this_week(first_weekday=6)
    previous = (start - timedelta(days=7), end - timedelta(days=7))  # 全て過去の週で確かめる
    sunday, monday = previous[0], previous[0] + timedelta(days=1)
    item = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(
        items=[item],
        records=[
            make_record(item, _at(monday, 9), _at(monday, 18, 30)),  # 9.5時間
            make_record(item, _at(sunday, 10), _at(sunday, 11)),  # 休みの日に1時間
        ],
        estimate_history=[DailyEstimate(monday, item.id, 8 * 3600)],
    )

    await _open_week(app_user)
    app_user.find(marker="work-prev-week").click()
    await press(app_user, "Alt", alt=True)  # 休みの日の行は既定で隠れているため表示する

    [monday_row] = _marked(app_user, f"work-day-{monday.isoformat()}")
    assert [_text(c) for c in monday_row.default_slot.children] == [
        f"{monday.month}/{monday.day}(月)", "08:00", "09:30", "+01:30", "+01:30"
    ]
    [sunday_row] = _marked(app_user, f"work-day-{sunday.isoformat()}")
    assert [_text(c) for c in sunday_row.default_slot.children] == [
        f"{sunday.month}/{sunday.day}(日) 休", "-", "01:00", "-", "+01:00"
    ]


async def test_week_future_days_have_no_actual_or_overtime(app_user: User, app_env: AppEnv) -> None:
    start, end = _this_week(first_weekday=6)
    if date.today() == end:
        return  # 週の最終日は、今週に明日以降の日が無い
    tomorrow = date.today() + timedelta(days=1)

    await _open_week(app_user)

    [row] = _marked(app_user, f"work-day-{tomorrow.isoformat()}")
    assert [_text(c) for c in row.default_slot.children][2:] == ["-", "-", "-"]


async def test_week_total_row_matches_the_week_overtime(app_user: User, app_env: AppEnv) -> None:
    start, end = _this_week(first_weekday=6)
    monday = start - timedelta(days=6)  # 前の週の月曜
    item = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(items=[item], records=[make_record(item, _at(monday, 9), _at(monday, 18))])

    await _open_week(app_user)
    app_user.find(marker="work-prev-week").click()

    [total] = _marked(app_user, "work-day-total")
    texts = [_text(c) for c in total.default_slot.children]
    assert texts[0] == "合計"
    assert texts[2] == "09:00"
    assert texts[4] == _text(_overtime_label(app_user))  # 稼働日5日 × 8時間との差 = -31:00
    assert texts[4] == "-31:00"


async def test_week_overtime_is_colored_against_the_prorated_monthly_target(app_user: User, app_env: AppEnv) -> None:
    start, _ = _this_week(first_weekday=6)
    sunday = start - timedelta(days=7)
    item = make_item("設計", ScheduleType.ONE_TIME)
    # 前の週の平日を全部休みにすると、週の稼働日は0で週の目安も0。休みの日の1時間がそのまま残業になり、目安を上回る
    app_env.seed(
        items=[item],
        records=[make_record(item, _at(sunday, 9), _at(sunday, 10))],
        workday_overrides={sunday + timedelta(days=offset): False for offset in range(1, 6)},
    )

    await _open_week(app_user)
    app_user.find(marker="work-prev-week").click()

    label = _overtime_label(app_user)
    assert _text(label) == "+01:00"
    assert "text-red-600" in label.classes
    tooltips = [_text(t) for t in app_user.find(kind=ui.tooltip).elements]
    assert any(t.startswith("週の目安 00:00(月の目標 20時間を日割り)") for t in tooltips)


async def test_week_hides_off_day_rows_by_default_and_option_toggles_them(app_user: User, app_env: AppEnv) -> None:
    start, end = _this_week(first_weekday=6)
    sunday = start - timedelta(days=7)
    item = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(items=[item], records=[make_record(item, _at(sunday, 10), _at(sunday, 11))])

    await _open_week(app_user)
    app_user.find(marker="work-prev-week").click()

    assert not _marked(app_user, f"work-day-{sunday.isoformat()}")
    assert _marked(app_user, f"work-day-{(sunday + timedelta(days=1)).isoformat()}")
    [hint] = _marked(app_user, "work-off-days-hint")
    assert _text(hint) == "休み 2日を非表示(option で表示)"
    # 合計の行は休みの日の実績も含めたまま
    [total] = _marked(app_user, "work-day-total")
    assert [_text(c) for c in total.default_slot.children][2] == "01:00"

    await press(app_user, "Alt", alt=True)
    assert _marked(app_user, f"work-day-{sunday.isoformat()}")
    assert not _marked(app_user, "work-off-days-hint")

    await press(app_user, "Alt", alt=True)  # 押すたびに切り替わる
    assert not _marked(app_user, f"work-day-{sunday.isoformat()}")


async def test_off_day_toggle_is_kept_across_weeks_and_reset_on_reopen(app_user: User, app_env: AppEnv) -> None:
    start, _ = _this_week(first_weekday=6)
    await _open_week(app_user)
    await press(app_user, "Alt", alt=True)
    app_user.find(marker="work-prev-week").click()

    assert _marked(app_user, f"work-day-{(start - timedelta(days=7)).isoformat()}")

    await press(app_user, "Escape")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")
    select_tab(app_user, "稼働集計")
    select_toggle(app_user, "週")

    assert not _marked(app_user, f"work-day-{(start - timedelta(days=7)).isoformat()}")


def _forecast_applicable() -> bool:
    """今月がまだ終わっておらず、今日までに稼働日がある(予測が出る)日か。月末・月初の休みの日はテストの対象外。"""
    from todoapp.domain.work_summary import is_workday

    today = date.today()
    last_day = (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    if today >= last_day:
        return False
    return any(is_workday(today.replace(day=d), {}, {}) for d in range(1, today.day + 1))


async def test_week_shows_the_month_end_overtime_forecast(app_user: User, app_env: AppEnv) -> None:
    if not _forecast_applicable():
        return
    item = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(items=[item], records=[make_record(item, minutes_ago(30), minutes_ago(10))])

    await _open_week(app_user)

    [forecast] = _marked(app_user, "work-forecast")
    assert _text(forecast)[0] in "+-"
    assert ("text-red-600" in forecast.classes) != ("text-green-600" in forecast.classes)
    await shows(app_user, f"{date.today().month}月末の残業時間(予測)")
    tooltips = [_text(t) for t in app_user.find(kind=ui.tooltip).elements]
    assert any("÷ 稼働日" in t and "残り" in t and "目標 20時間" in t for t in tooltips)


async def test_forecast_is_not_shown_in_month_mode_or_for_a_past_month(app_user: User, app_env: AppEnv) -> None:
    if not _forecast_applicable():
        return
    await _open_week(app_user)
    for _ in range(5):  # 5週前は必ず前の月の週になる
        app_user.find(marker="work-prev-week").click()

    assert not _marked(app_user, "work-forecast")

    select_toggle(app_user, "月")
    assert not _marked(app_user, "work-forecast")


async def test_week_breakdown_by_item_and_category(app_user: User, app_env: AppEnv) -> None:
    start, _ = _this_week(first_weekday=6)
    item = make_item("設計", ScheduleType.ONE_TIME)
    app_env.seed(items=[item], records=[make_record(item, _at(start, 9), _at(start, 10))])

    await _open_week(app_user)

    [row] = _marked(app_user, "work-breakdown-row-0")
    assert [_text(c) for c in row.default_slot.children][:3] == ["設計", "-", "01:00"]
    [total] = _marked(app_user, "work-breakdown-total")
    assert [_text(c) for c in total.default_slot.children][:3] == ["合計", "-", "01:00"]
    select_toggle(app_user, "カテゴリ別")
    [row] = _marked(app_user, "work-breakdown-row-0")
    assert _text(row.default_slot.children[0]) == "未定"
