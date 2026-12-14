from datetime import date

import pytest

from todoapp.domain.models import Group, ScheduleType, TodoItem
from todoapp.domain.service import GroupSummary
from todoapp.ui.formatting import (
    carried_badge_text,
    estimate_to_hours_minutes,
    format_duration,
    format_estimate,
    format_estimate_cell,
    format_gap,
    format_group_remaining,
    group_remaining_tip,
    format_group_summary,
    format_hhmm,
    format_signed_hhmm,
    format_weekday,
    format_work_balance,
    gap_background,
    hours_minutes_to_estimate,
)


def test_format_duration_at_zero_boundary() -> None:
    # 境界値分析: 経過時間の下限0秒
    assert format_duration(0) == "00:00:00"


def test_format_duration_clamps_negative_values_to_zero() -> None:
    # 同値分析: 負数(異常値)は0秒と同じ表示に丸められる
    assert format_duration(-1) == "00:00:00"


def test_format_duration_seconds_only() -> None:
    # 同値クラス: 60秒未満(秒のみ)
    assert format_duration(45) == "00:00:45"


def test_format_duration_at_one_minute_boundary() -> None:
    # 境界値分析: 59秒(分未満の上限)と60秒(1分ちょうど)の境目
    assert format_duration(59) == "00:00:59"
    assert format_duration(60) == "00:01:00"


def test_format_duration_minutes_and_seconds() -> None:
    # 同値クラス: 1分以上60分未満
    assert format_duration(125) == "00:02:05"


def test_format_duration_at_one_hour_boundary() -> None:
    # 境界値分析: 3599秒(1時間未満の上限)と3600秒(1時間ちょうど)の境目
    assert format_duration(3599) == "00:59:59"
    assert format_duration(3600) == "01:00:00"


def test_format_duration_hours_minutes_seconds() -> None:
    # 同値クラス: 1時間以上
    assert format_duration(3661) == "01:01:01"


def test_format_duration_does_not_wrap_hours_beyond_two_digits() -> None:
    # 境界値分析: 2桁の範囲を超える時間数(実行時間が長時間に及ぶケース)でも
    # ゼロ埋めが壊れず、そのままの桁数で表示されることを確認する
    assert format_duration(100 * 3600) == "100:00:00"


def test_format_duration_truncates_fractional_seconds() -> None:
    # 境界値分析: 60秒未満の小数(59.9)はintで切り捨てられ、1分に繰り上がらない
    assert format_duration(59.9) == "00:00:59"


def test_estimate_to_hours_minutes_splits_fractional_hours() -> None:
    assert estimate_to_hours_minutes(1.5) == (1, 30)


def test_estimate_to_hours_minutes_rounds_to_nearest_minute() -> None:
    # 10分(0.1666…時間)のように割り切れない値も分単位に戻る
    assert estimate_to_hours_minutes(10 / 60) == (0, 10)


def test_hours_minutes_to_estimate_accepts_fractional_hours() -> None:
    assert hours_minutes_to_estimate(1.5, 15) == 1.75


def test_hours_minutes_round_trip_keeps_minutes() -> None:
    for hours, minutes in [(0, 0), (0, 10), (1, 59), (12, 1)]:
        assert estimate_to_hours_minutes(hours_minutes_to_estimate(hours, minutes)) == (hours, minutes)


def test_format_estimate_shapes() -> None:
    assert format_estimate(1.5) == "1時間30分"
    assert format_estimate(0.75) == "45分"
    assert format_estimate(2.0) == "2時間"


def test_format_gap_shows_sign_for_overrun_and_surplus() -> None:
    assert format_gap(1800) == "+00:30:00"
    assert format_gap(-1200) == "-00:20:00"


def test_format_gap_is_unsigned_at_zero() -> None:
    assert format_gap(0) == "00:00:00"
    assert format_gap(0.4) == "00:00:00"


def test_format_gap_is_dash_without_gap() -> None:
    assert format_gap(None) == "-"


def test_gap_background_is_none_without_estimate_or_gap() -> None:
    assert gap_background(None, None) is None
    assert gap_background(600, None) is None
    assert gap_background(None, 3600) is None


def test_gap_background_is_none_at_zero_gap() -> None:
    assert gap_background(0, 3600) is None
    assert gap_background(0.4, 3600) is None


def test_gap_background_is_red_for_overrun_and_blue_for_surplus() -> None:
    assert gap_background(1800, 3600) == "rgba(229, 57, 53, 0.34)"
    assert gap_background(-1800, 3600) == "rgba(30, 136, 229, 0.34)"


def test_gap_background_gets_darker_as_ratio_grows_and_caps_at_full_ratio() -> None:
    assert gap_background(360, 3600) == "rgba(229, 57, 53, 0.132)"
    assert gap_background(3600, 3600) == "rgba(229, 57, 53, 0.6)"
    assert gap_background(7200, 3600) == "rgba(229, 57, 53, 0.6)"
    assert gap_background(-7200, 3600) == "rgba(30, 136, 229, 0.6)"


def test_format_estimate_cell_shows_today_estimate_in_parentheses() -> None:
    assert format_estimate_cell(None, None) == "-"
    assert format_estimate_cell(10800, None) == "03:00:00"
    assert format_estimate_cell(10800, 5400) == "03:00:00 (01:30:00)"
    assert format_estimate_cell(None, 5400) == "- (01:30:00)"


def test_format_work_balance_shows_remaining_or_overrun() -> None:
    assert format_work_balance(8.0, 3 * 3600) == ("残り 5時間", False)
    assert format_work_balance(8.0, 0) == ("残り 8時間", False)
    assert format_work_balance(8.0, 10 * 3600 + 30 * 60) == ("超過 2時間30分", True)


def test_format_work_balance_exact_match_is_not_over() -> None:
    # 境界値分析: 合計が標準労働時間ちょうどは超過扱いにしない
    assert format_work_balance(8.0, 8 * 3600) == ("残り 0分", False)
    assert format_work_balance(8.0, 8 * 3600 + 60) == ("超過 1分", True)


def test_format_hhmm_at_zero_boundary() -> None:
    assert format_hhmm(0) == "00:00"
    assert format_hhmm(-1) == "00:00"


def test_format_hhmm_rounds_seconds_half_up_to_minutes() -> None:
    # 境界値分析: 29秒は切り捨て、30秒ちょうどは繰り上げ(偶数丸めにしない)
    assert format_hhmm(29) == "00:00"
    assert format_hhmm(30) == "00:01"
    assert format_hhmm(90) == "00:02"
    assert format_hhmm(5369) == "01:29"
    assert format_hhmm(5370) == "01:30"


def test_format_hhmm_carries_minutes_into_hours() -> None:
    assert format_hhmm(3570) == "01:00"
    assert format_hhmm(3600 * 25) == "25:00"


def test_format_weekday_covers_monday_to_sunday() -> None:
    assert [format_weekday(date(2026, 10, 12 + i)) for i in range(7)] == [
        "(月)", "(火)", "(水)", "(木)", "(金)", "(土)", "(日)"
    ]


def test_carried_badge_text_shows_original_date_for_one_time_items() -> None:
    item = TodoItem(
        name="資料作成", schedule_type=ScheduleType.ONE_TIME, anchor_date=date(2026, 10, 21),
        carried_from=date(2026, 10, 20),
    )  # fmt: skip

    assert carried_badge_text(item) == "繰越 10/20〜"


def test_carried_badge_text_is_none_when_not_carried_or_not_one_time() -> None:
    plain = TodoItem(name="a", schedule_type=ScheduleType.ONE_TIME, anchor_date=date(2026, 10, 21))
    changed = TodoItem(
        name="b", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 10, 21),
        carried_from=date(2026, 10, 20),
    )  # fmt: skip

    assert carried_badge_text(plain) is None
    assert carried_badge_text(changed) is None


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(5400, "+01:30"), (-2700, "-00:45"), (0, "00:00"), (10, "00:00"), (-20, "00:00"), (90, "+00:02"), (-73800, "-20:30")],
)
def test_format_signed_hhmm(seconds: float, expected: str) -> None:
    # 秒は四捨五入して分にし、分に丸めて0なら符号を付けない
    assert format_signed_hhmm(seconds) == expected


def _group_summary(estimate: int | None, cumulative: float, over: int = 0, unestimated: int = 0) -> GroupSummary:
    # 見積りなしのアイテムは累積0として作る(残りは見積りのあるアイテムだけで数える)
    return GroupSummary(
        Group(name="G"),
        3,
        estimate,
        cumulative,
        over,
        estimated_cumulative_seconds=cumulative,
        estimated_count=3 - unestimated,
    )


def test_format_group_remaining_shows_the_left_over_time() -> None:
    assert format_group_remaining(_group_summary(5 * 3600, 4.5 * 3600)) == ("00:30:00", False)


def test_format_group_remaining_marks_over_budget_and_over_count() -> None:
    assert format_group_remaining(_group_summary(3600, 2 * 3600, over=2)) == ("超過 01:00:00(超過 2件)", True)
    assert format_group_remaining(_group_summary(5 * 3600, 4 * 3600, over=1)) == ("01:00:00(超過 1件)", False)


def test_format_group_remaining_counts_items_without_estimates() -> None:
    assert format_group_remaining(_group_summary(3600, 600, unestimated=2)) == ("00:50:00(見積りなし 2件)", False)
    assert format_group_remaining(_group_summary(3600, 2 * 3600, over=1, unestimated=1)) == (
        "超過 01:00:00(超過 1件・見積りなし 1件)",
        True,
    )


def test_format_group_remaining_ignores_the_time_of_items_without_estimates() -> None:
    summary = GroupSummary(
        Group(name="G"), 2, 3600, 5 * 3600.0, 0, estimated_cumulative_seconds=1800.0, estimated_count=1
    )
    assert format_group_remaining(summary) == ("00:30:00(見積りなし 1件)", False)


def test_group_remaining_tip_explains_which_items_are_counted() -> None:
    assert group_remaining_tip(_group_summary(3600, 600, unestimated=1)) == "見積りがあるアイテム 2件の 見積り − 累積"
    assert group_remaining_tip(_group_summary(None, 600)) is None


def test_format_group_remaining_exactly_used_up_is_not_over() -> None:
    assert format_group_remaining(_group_summary(3600, 3600)) == ("00:00:00", False)


def test_format_group_remaining_without_estimate_is_a_dash() -> None:
    assert format_group_remaining(_group_summary(None, 3600)) == ("-", False)


def test_format_group_summary_joins_the_three_values() -> None:
    assert format_group_summary(_group_summary(5 * 3600, 4.5 * 3600, over=1)) == (
        "見積り 05:00:00 / 累積 04:30:00 / 残り 00:30:00(超過 1件)"
    )
    assert format_group_summary(_group_summary(None, 600)) == "見積り - / 累積 00:10:00 / 残り -"


def test_format_group_tooltip_for_a_single_level_keeps_the_old_format() -> None:
    from todoapp.domain.models import Group
    from todoapp.domain.service import GroupSummary
    from todoapp.ui.formatting import format_group_summary, format_group_tooltip

    summary = GroupSummary(Group(name="テスト設計"), 1, 7200, 1800.0, 0)
    assert format_group_tooltip([summary]) == f"テスト設計\n{format_group_summary(summary)}"


def test_format_group_tooltip_lists_the_path_and_each_level() -> None:
    from todoapp.domain.models import Group
    from todoapp.domain.service import GroupSummary
    from todoapp.ui.formatting import format_group_summary, format_group_tooltip

    a = GroupSummary(Group(name="A社案件"), 3, 10800, 3600.0, 0)
    b = GroupSummary(Group(name="テスト設計"), 2, 7200, 1800.0, 0)
    lines = format_group_tooltip([a, b]).splitlines()
    assert lines[0] == "A社案件 / テスト設計"
    assert lines[1] == f"A社案件: {format_group_summary(a)}"
    assert lines[2] == f"テスト設計: {format_group_summary(b)}"
