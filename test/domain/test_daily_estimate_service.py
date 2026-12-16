"""毎回の見積り(サービス: 設定と、対象日ごとに本日の見積りへ入れる処理)。"""

from __future__ import annotations

from datetime import date, timedelta

from test.domain.test_service import _service
from todoapp.domain.models import DailyEstimate, ScheduleType, today_estimate_seconds

TODAY = date(2026, 8, 30)  # _service()の時計の日(日曜)
H = 3600


def test_apply_sets_today_estimate_and_history() -> None:
    service, repository, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)

    assert service.apply_daily_estimates(TODAY) is True

    assert today_estimate_seconds(item, TODAY) == 30 * 60
    assert service.estimate_history == [DailyEstimate(TODAY, item.id, 30 * 60)]
    assert repository.saved is not None


def test_apply_is_idempotent() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)

    assert service.apply_daily_estimates(TODAY) is False
    assert len(service.estimate_history) == 1


def test_apply_does_not_overwrite_a_value_set_today() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.edit_item(item.id, today_estimate_hours=1.0)

    assert service.apply_daily_estimates(TODAY) is False
    assert today_estimate_seconds(item, TODAY) == H


def test_apply_does_not_refill_a_value_cleared_today() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)
    service.edit_item(item.id, today_estimate_hours=0.0)

    assert service.apply_daily_estimates(TODAY) is False
    assert today_estimate_seconds(item, TODAY) is None
    assert service.estimate_history == []


def test_apply_runs_again_on_the_next_day() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)
    tomorrow = TODAY + timedelta(days=1)

    assert service.apply_daily_estimates(tomorrow) is True
    assert today_estimate_seconds(item, tomorrow) == 30 * 60
    assert [e.day for e in service.estimate_history] == [TODAY, tomorrow]


def test_apply_skips_items_that_are_not_due_today() -> None:
    service, _, _ = _service()
    weekly = service.add_item("週報", ScheduleType.WEEKLY, TODAY - timedelta(days=1))  # 土曜が対象日
    service.set_item_daily_estimate(weekly.id, 1.0)
    ended = service.add_item("終了済み", ScheduleType.DAILY, TODAY - timedelta(days=10))
    service.set_item_daily_estimate(ended.id, 1.0)
    service.set_item_end_date(ended.id, TODAY - timedelta(days=1))

    assert service.apply_daily_estimates(TODAY) is False


def test_apply_skips_non_workday_for_workdays_only() -> None:
    service, _, _ = _service()
    item = service.add_item("朝会", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.25)
    service.set_item_workdays_only(item.id, True)

    assert service.apply_daily_estimates(TODAY) is False  # TODAYは日曜
    monday = TODAY + timedelta(days=1)
    assert service.apply_daily_estimates(monday) is True


def test_apply_skips_done_and_skipped_items() -> None:
    service, _, _ = _service()
    done = service.add_item("済み", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(done.id, 1.0)
    service.set_done([done.id], True, TODAY)
    skipped = service.add_item("飛ばす", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(skipped.id, 1.0)
    service.set_skipped([skipped.id], True, TODAY)

    assert service.apply_daily_estimates(TODAY) is False


def test_apply_is_not_undoable() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)

    assert service.undo() == "毎回の見積りの設定"  # 自動の適用は履歴に積まない


def test_apply_again_after_undo_restores_today() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.edit_item(item.id, name="メール確認(朝)")  # 適用より前の操作
    service.apply_daily_estimates(TODAY)

    service.undo()  # 名前の変更を取り消すと、その時点のitemsに戻り今日の分も消える
    assert today_estimate_seconds(service.items[0], TODAY) is None

    assert service.apply_daily_estimates(TODAY) is True
    assert today_estimate_seconds(service.items[0], TODAY) == 30 * 60


def test_set_daily_estimate_is_undoable_and_only_for_repeating() -> None:
    service, _, _ = _service()
    daily = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    one_time = service.add_item("資料作成", ScheduleType.ONE_TIME, TODAY)

    service.set_item_daily_estimate(daily.id, 0.5)
    service.set_item_daily_estimate(one_time.id, 0.5)

    assert daily.daily_estimate_hours == 0.5
    assert one_time.daily_estimate_hours == 0.0
    service.undo()
    assert service.items[0].daily_estimate_hours == 0.0


def test_set_daily_estimate_is_zero_for_dividers() -> None:
    service, _, _ = _service()
    item = service.add_item("昼食", ScheduleType.DAILY, TODAY)
    service.set_item_divider(item.id, "#ffe082")

    service.set_item_daily_estimate(item.id, 1.0)

    assert item.daily_estimate_hours == 0.0


def test_set_item_divider_clears_the_daily_estimate() -> None:
    service, _, _ = _service()
    item = service.add_item("昼食", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 1.0)

    service.set_item_divider(item.id, "#ffe082")

    assert item.daily_estimate_hours == 0.0
    assert service.apply_daily_estimates(TODAY + timedelta(days=1)) is False


def test_clearing_the_daily_estimate_keeps_todays_value() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)

    service.set_item_daily_estimate(item.id, 0.0)

    assert today_estimate_seconds(item, TODAY) == 30 * 60


# --- スキップ -------------------------------------------------------------------------------


def test_skipping_removes_today_from_history_and_unskipping_restores_it() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.edit_item(item.id, today_estimate_hours=1.0)  # 手で入れた値も同じ扱い

    service.set_skipped([item.id], True, TODAY)
    assert service.estimate_history == []

    service.set_skipped([item.id], False, TODAY)
    assert service.estimate_history == [DailyEstimate(TODAY, item.id, H)]


def test_skipping_is_undone_with_the_history() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.edit_item(item.id, today_estimate_hours=1.0)
    service.set_skipped([item.id], True, TODAY)

    service.undo()

    assert service.estimate_history == [DailyEstimate(TODAY, item.id, H)]


def test_unskipping_lets_the_daily_estimate_apply() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.5)
    service.set_skipped([item.id], True, TODAY)
    assert service.apply_daily_estimates(TODAY) is False

    service.set_skipped([item.id], False, TODAY)

    assert service.apply_daily_estimates(TODAY) is True
    assert service.estimate_history == [DailyEstimate(TODAY, item.id, 30 * 60)]


def test_unskipping_without_a_today_estimate_records_nothing() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_skipped([item.id], True, TODAY)

    service.set_skipped([item.id], False, TODAY)

    assert service.estimate_history == []


# --- レビューでの指摘 --------------------------------------------------------------------------


def test_saving_an_unchanged_divider_on_a_new_day_pushes_no_undo() -> None:
    service, _, clock = _service()
    item = service.add_item("昼食", ScheduleType.DAILY, TODAY)
    service.set_item_divider(item.id, "#ffe082")
    clock.advance(24 * 3600)  # 翌日に、何も変えずに保存し直す

    service.set_item_divider(item.id, "#ffe082")

    # 履歴は前日の「区切りの設定」と「アイテムを追加」の2件だけ(今日の保存は積まれていない)
    assert [service.undo(), service.undo(), service.undo()] == ["区切りの設定", "アイテムを追加", None]


def test_setting_today_estimate_while_skipped_is_not_recorded() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    service.set_skipped([item.id], True, TODAY)

    service.edit_item(item.id, today_estimate_hours=1.0)

    assert service.estimate_history == []
    service.set_skipped([item.id], False, TODAY)
    assert service.estimate_history == [DailyEstimate(TODAY, item.id, H)]  # 解除で記録する


# --- Minorの対処 ---------------------------------------------------------------------------


def test_apply_ignores_non_repeating_and_dividers_even_if_the_data_has_a_value() -> None:
    from todoapp.domain.models import TodoItem

    service, _, _ = _service()
    # 保存データを手で書き換えた場合など、通常の操作では持たない値
    service.items.append(TodoItem("資料作成", ScheduleType.ONE_TIME, TODAY, daily_estimate_hours=1.0))
    service.items.append(TodoItem("昼食", ScheduleType.DAILY, TODAY, daily_estimate_hours=1.0, divider_color="#ffe082"))

    assert service.apply_daily_estimates(TODAY) is False


def test_auto_value_is_withdrawn_when_today_stops_being_due() -> None:
    service, _, _ = _service()
    monday = TODAY + timedelta(days=1)
    item = service.add_item("朝会", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.25)
    service.set_item_workdays_only(item.id, True)
    service.apply_daily_estimates(monday)  # 祝日データが無いため、平日として入る

    service.set_holidays({monday: "祝日"})  # 後から祝日を取得した

    assert service.apply_daily_estimates(monday) is True
    assert today_estimate_seconds(item, monday) is None
    assert service.estimate_history == []


def test_withdrawn_auto_value_returns_when_today_is_due_again() -> None:
    service, _, _ = _service()
    monday = TODAY + timedelta(days=1)
    item = service.add_item("朝会", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.25)
    service.set_item_workdays_only(item.id, True)
    service.apply_daily_estimates(monday)
    service.set_workday(monday, False)  # 稼働日の設定で休みにした
    service.apply_daily_estimates(monday)

    service.set_workday(monday, True)  # 稼働日に戻した

    assert service.apply_daily_estimates(monday) is True
    assert today_estimate_seconds(item, monday) == 15 * 60


def test_manual_value_is_not_withdrawn() -> None:
    service, _, clock = _service()
    clock.advance(24 * 3600)  # 月曜
    monday = TODAY + timedelta(days=1)
    item = service.add_item("朝会", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(item.id, 0.25)
    service.set_item_workdays_only(item.id, True)
    service.edit_item(item.id, today_estimate_hours=1.0)  # 手で入れた

    service.set_holidays({monday: "祝日"})

    assert service.apply_daily_estimates(monday) is False
    assert today_estimate_seconds(item, monday) == H


def test_auto_flag_is_saved_only_when_set() -> None:
    from todoapp.domain.models import TodoItem

    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    assert "today_estimate_auto" not in item.to_dict()
    service.set_item_daily_estimate(item.id, 0.5)
    service.apply_daily_estimates(TODAY)

    assert item.to_dict()["today_estimate_auto"] is True
    assert TodoItem.from_dict(item.to_dict()).today_estimate_auto is True


def test_apply_can_be_limited_to_some_items() -> None:
    service, _, _ = _service()
    editing = service.add_item("メール確認", ScheduleType.DAILY, TODAY)
    other = service.add_item("日報", ScheduleType.DAILY, TODAY)
    service.set_item_daily_estimate(other.id, 0.5)

    with service.undo_group("アイテムを編集"):
        service.set_item_daily_estimate(editing.id, 0.5)
        service.apply_daily_estimates(TODAY, item_ids={editing.id})

    assert today_estimate_seconds(editing, TODAY) == 30 * 60
    assert today_estimate_seconds(other, TODAY) is None  # 編集の保存のUndoに、他のアイテムの自動の分を含めない
