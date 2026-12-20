from datetime import date, datetime, timedelta

import pytest

from todoapp.domain.models import AppData, DailyEstimate, DoneFilter, ItemLink, ScheduleType, today_estimate_seconds
from todoapp.domain.service import ItemGapRow, TodoService


class FakeRepository:
    def __init__(self) -> None:
        self.saved: AppData | None = None

    def load(self) -> AppData:
        return AppData(items=[], records=[])

    def save(self, data: AppData) -> None:
        self.saved = data


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self._now = start

    def advance(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)

    def __call__(self) -> datetime:
        return self._now


def _service() -> tuple[TodoService, FakeRepository, FakeClock]:
    repository = FakeRepository()
    clock = FakeClock(datetime(2026, 8, 30, 9, 0, 0))
    service = TodoService(repository, clock=clock)
    return service, repository, clock


def test_add_item_appends_and_saves() -> None:
    service, repository, _ = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    assert item in service.items
    assert repository.saved is not None
    assert repository.saved.items == [item]


def test_start_then_stop_records_elapsed_time() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(600)
    service.stop_running()
    assert service.running_record() is None
    assert service.cumulative_seconds(item.id) == 600


def test_starting_another_item_stops_the_running_one() -> None:
    service, _, clock = _service()
    item_a = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    item_b = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))

    service.start(item_a.id)
    clock.advance(300)
    service.start(item_b.id)

    running = service.running_record()
    assert running is not None
    assert running.item_id == item_b.id
    assert service.cumulative_seconds(item_a.id) == 300


def test_toggle_execution_starts_and_stops() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))

    service.toggle_execution(item.id)
    assert service.running_record() is not None

    clock.advance(120)
    service.toggle_execution(item.id)
    assert service.running_record() is None
    assert service.cumulative_seconds(item.id) == 120


def test_cancel_running_removes_the_open_record() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(60)

    service.cancel_running(item.id)

    assert service.running_record() is None
    assert service.records == []


def test_cancel_running_does_nothing_when_item_is_not_running() -> None:
    service, _, _ = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))

    service.cancel_running(item.id)

    assert service.records == []


def test_delete_item_stops_running_record_then_removes_item_but_keeps_records() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(90)

    service.delete_item(item.id)

    assert service.items == []
    assert len(service.records) == 1
    assert service.records[0].end_time is not None
    assert service.records[0].item_name == "散歩"


def test_reorder_moves_item_to_new_index() -> None:
    service, _, _ = _service()
    item_a = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    item_b = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    service.add_item("C", ScheduleType.DAILY, date(2026, 8, 30))

    service.reorder(0, 2)

    assert [item.name for item in service.items] == ["B", "C", "A"]
    assert service.items[2] is item_a
    assert service.items[0] is item_b


def test_today_total_seconds_excludes_other_days() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))

    service.start(item.id)
    clock.advance(600)
    service.stop_running()

    yesterday_record = service.records[0]
    yesterday_record.start_time = datetime(2026, 8, 29, 9, 0, 0)
    yesterday_record.end_time = datetime(2026, 8, 29, 9, 10, 0)

    service.start(item.id)
    clock.advance(300)
    service.stop_running()

    assert service.today_total_seconds(item.id, date(2026, 8, 30)) == 300
    assert service.cumulative_seconds(item.id) == 900


def test_remaining_hours_decreases_as_execution_accumulates() -> None:
    service, _, clock = _service()
    item = service.add_item(
        "散歩", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=2.0
    )
    assert service.remaining_hours(item.id) == 2.0

    service.start(item.id)
    clock.advance(3600)
    service.stop_running()

    assert service.remaining_hours(item.id) == 1.0


def test_remaining_hours_does_not_go_below_zero() -> None:
    service, _, clock = _service()
    item = service.add_item(
        "散歩", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0
    )

    service.start(item.id)
    clock.advance(7200)
    service.stop_running()

    assert service.remaining_hours(item.id) == 0.0


def test_edit_record_updates_start_and_end_time() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(600)
    service.stop_running()
    record = service.records[0]

    new_start = datetime(2026, 8, 30, 8, 0, 0)
    new_end = datetime(2026, 8, 30, 8, 30, 0)
    service.edit_record(record.id, start_time=new_start, end_time=new_end)

    assert service.records[0].start_time == new_start
    assert service.records[0].end_time == new_end
    assert service.cumulative_seconds(item.id) == 1800


def test_delete_record_removes_it() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(60)
    service.stop_running()
    record = service.records[0]

    service.delete_record(record.id)

    assert service.records == []


def test_remaining_seconds_reflects_small_amounts_of_execution() -> None:
    service, _, clock = _service()
    item = service.add_item(
        "散歩", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=3.0
    )

    service.start(item.id)
    clock.advance(60)
    service.stop_running()

    assert service.remaining_seconds(item.id) == 3 * 3600 - 60


def test_add_category_assigns_random_color() -> None:
    service, _, _ = _service()
    category = service.add_category("仕事", kind="業務")
    assert category in service.categories
    assert category.color


def test_edit_category_updates_fields() -> None:
    service, _, _ = _service()
    category = service.add_category("仕事")

    service.edit_category(
        category.id,
        name="プライベート",
        kind="私用",
        expiry_date=date(2026, 12, 31),
        color="teal",
        prj_code="PRJ-001",
    )

    assert service.categories[0].name == "プライベート"
    assert service.categories[0].kind == "私用"
    assert service.categories[0].expiry_date == date(2026, 12, 31)
    assert service.categories[0].color == "teal"
    assert service.categories[0].prj_code == "PRJ-001"


def test_delete_category_clears_it_from_items() -> None:
    service, _, _ = _service()
    category = service.add_category("仕事")
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item.id, category.id)

    service.delete_category(category.id)

    assert service.categories == []
    assert service.items[0].category_id is None


def test_set_item_category_and_category_for_item() -> None:
    service, _, _ = _service()
    category = service.add_category("仕事")
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))

    service.set_item_category(item.id, category.id)

    assert service.category_for_item(item.id) == category


def test_category_for_item_is_none_when_uncategorized() -> None:
    service, _, _ = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))

    assert service.category_for_item(item.id) is None


def test_category_for_item_is_none_when_item_no_longer_exists() -> None:
    service, _, _ = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.delete_item(item.id)

    assert service.category_for_item(item.id) is None


def test_category_today_totals_groups_by_item_category() -> None:
    service, _, clock = _service()
    work = service.add_category("仕事")
    item_a = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    item_b = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item_a.id, work.id)

    service.start(item_a.id)
    clock.advance(600)
    service.stop_running()
    service.start(item_b.id)
    clock.advance(300)
    service.stop_running()

    totals = service.category_today_totals(date(2026, 8, 30))
    assert totals[work.id] == 600
    assert totals[None] == 300


def test_kind_today_totals_groups_by_category_kind() -> None:
    service, _, clock = _service()
    work = service.add_category("仕事", kind="業務")
    hobby = service.add_category("趣味", kind="業務")
    item_work = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    item_hobby = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    item_none = service.add_item("C", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item_work.id, work.id)
    service.set_item_category(item_hobby.id, hobby.id)

    service.start(item_work.id)
    clock.advance(600)
    service.stop_running()
    service.start(item_hobby.id)
    clock.advance(300)
    service.stop_running()
    service.start(item_none.id)
    clock.advance(60)
    service.stop_running()

    totals = service.kind_today_totals(date(2026, 8, 30))
    assert totals["業務"] == 900
    assert totals["未定"] == 60


def test_delete_items_removes_multiple_items_and_stops_running_one() -> None:
    service, _, clock = _service()
    item_a = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    item_b = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    item_c = service.add_item("C", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item_a.id)
    clock.advance(60)

    service.delete_items([item_a.id, item_b.id])

    assert [item.id for item in service.items] == [item_c.id]
    assert service.running_record() is None
    assert len(service.records) == 1
    assert service.records[0].end_time is not None


def test_delete_records_removes_multiple_records() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(60)
    service.stop_running()
    service.start(item.id)
    clock.advance(30)
    service.stop_running()
    record_ids = [r.id for r in service.records]

    service.delete_records(record_ids)

    assert service.records == []


def test_linked_item_count_counts_items_across_categories() -> None:
    service, _, _ = _service()
    work = service.add_category("仕事")
    hobby = service.add_category("趣味")
    item_a = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    item_b = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    service.add_item("C", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item_a.id, work.id)
    service.set_item_category(item_b.id, hobby.id)

    assert service.linked_item_count([work.id, hobby.id]) == 2
    assert service.linked_item_count([work.id]) == 1


def test_delete_categories_removes_multiple_and_resets_linked_items() -> None:
    service, _, _ = _service()
    work = service.add_category("仕事")
    hobby = service.add_category("趣味")
    item_a = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    item_b = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item_a.id, work.id)
    service.set_item_category(item_b.id, hobby.id)

    service.delete_categories([work.id, hobby.id])

    assert service.categories == []
    assert service.items[0].category_id is None
    assert service.items[1].category_id is None


def test_delete_categories_keeps_category_id_of_items_not_in_deleted_set() -> None:
    # 境界値分析: 削除対象IDの集合に「含まれない」アイテムは変更されないことを確認する
    service, _, _ = _service()
    work = service.add_category("仕事")
    hobby = service.add_category("趣味")
    item_work = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    item_hobby = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item_work.id, work.id)
    service.set_item_category(item_hobby.id, hobby.id)

    service.delete_categories([work.id])

    assert item_work.category_id is None
    assert item_hobby.category_id == hobby.id


def test_edit_item_updates_all_given_fields() -> None:
    service, _, _ = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0)

    service.edit_item(
        item.id,
        name="ジョギング",
        schedule_type=ScheduleType.WEEKLY,
        anchor_date=date(2026, 9, 1),
        estimate_hours=2.5,
    )

    assert item.name == "ジョギング"
    assert item.schedule_type == ScheduleType.WEEKLY
    assert item.anchor_date == date(2026, 9, 1)
    assert item.estimate_hours == 2.5


def test_edit_item_with_no_arguments_keeps_existing_values() -> None:
    # 同値分析: 全引数省略(すべてNone)は「変更しない」という同値クラスとして扱われる
    service, _, _ = _service()
    item = service.add_item(
        "散歩", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0
    )

    service.edit_item(item.id)

    assert item.name == "散歩"
    assert item.schedule_type == ScheduleType.DAILY
    assert item.anchor_date == date(2026, 8, 30)
    assert item.estimate_hours == 1.0


def test_edit_item_estimate_hours_can_be_reset_to_zero_boundary() -> None:
    # 境界値分析: estimate_hoursの下限0.0は「Noneでない有効値」として更新対象になる
    service, _, _ = _service()
    item = service.add_item(
        "散歩", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0
    )

    service.edit_item(item.id, estimate_hours=0.0)

    assert item.estimate_hours == 0.0


def test_edit_item_rename_updates_existing_records_of_the_item() -> None:
    # リネームすると、そのアイテムの過去の実行記録(実行中を含む)の名前も新しい名前に揃う
    service, repository, clock = _service()
    item = service.add_item("旧名", ScheduleType.DAILY, date(2026, 8, 30))
    other = service.add_item("別タスク", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(60)
    service.start(other.id)  # itemの記録は停止済み
    clock.advance(60)
    service.start(item.id)  # itemの実行中の記録

    service.edit_item(item.id, name="新名")

    names = [(r.item_id, r.item_name) for r in service.records]
    assert names == [(item.id, "新名"), (other.id, "別タスク"), (item.id, "新名")]
    assert repository.saved is not None
    assert [r.item_name for r in repository.saved.records] == ["新名", "別タスク", "新名"]


def test_edit_item_without_name_keeps_record_names() -> None:
    service, _, _ = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)

    service.edit_item(item.id, estimate_hours=1.0)

    assert service.records[0].item_name == "散歩"


def test_edit_item_unknown_id_raises_key_error() -> None:
    # 異常系(同値分析): 存在しないIDは全メソッド共通でKeyErrorとなる
    service, _, _ = _service()
    service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))

    with pytest.raises(KeyError):
        service.edit_item("unknown-id", name="別名")


def test_edit_record_unknown_id_raises_key_error() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(60)
    service.stop_running()

    with pytest.raises(KeyError):
        service.edit_record(
            "unknown-id",
            start_time=datetime(2026, 8, 30, 8, 0, 0),
            end_time=datetime(2026, 8, 30, 8, 10, 0),
        )


def test_edit_category_unknown_id_raises_key_error() -> None:
    service, _, _ = _service()
    service.add_category("仕事")
    service.add_category("趣味")

    with pytest.raises(KeyError):
        service.edit_category(
            "unknown-id", name="別名", kind="", expiry_date=None, color="teal", prj_code=""
        )


def test_delete_item_does_not_stop_a_different_running_item() -> None:
    # 境界値分析: 削除対象と「実行中のアイテムが一致しない」場合は実行中の記録を止めない
    service, _, clock = _service()
    running_item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    other_item = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(running_item.id)
    clock.advance(30)

    service.delete_item(other_item.id)

    running = service.running_record()
    assert running is not None
    assert running.item_id == running_item.id
    assert running.end_time is None


def test_delete_items_does_not_stop_running_item_when_not_in_deleted_set() -> None:
    service, _, clock = _service()
    running_item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    other_item = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(running_item.id)
    clock.advance(30)

    service.delete_items([other_item.id])

    running = service.running_record()
    assert running is not None
    assert running.item_id == running_item.id
    assert running.end_time is None


def test_items_due_today_filters_items_by_schedule() -> None:
    # ドメイン分析: サービス経由でも、実行対象日でないアイテムは一覧から除外される
    service, _, _ = _service()
    today = date(2026, 8, 30)
    daily = service.add_item("毎日", ScheduleType.DAILY, date(2026, 1, 1))
    due_one_time = service.add_item("当日", ScheduleType.ONE_TIME, today)
    service.add_item("別日", ScheduleType.ONE_TIME, date(2026, 8, 31))

    due_items = service.items_due_today(today)

    assert {item.id for item in due_items} == {daily.id, due_one_time.id}


def test_today_records_returns_only_todays_records_sorted_by_start_time() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))

    service.start(item.id)
    clock.advance(60)
    service.stop_running()
    record_a = service.records[0]

    service.start(item.id)
    clock.advance(60)
    service.stop_running()
    record_b = service.records[1]

    # 生成順(records配列の並び)とstart_timeの前後関係をわざと逆転させ、
    # today_recordsが開始時刻の昇順でソートして返すことを確認する
    record_a.start_time, record_b.start_time = record_b.start_time, record_a.start_time

    other_day_item = service.add_item("別件", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(other_day_item.id)
    clock.advance(60)
    service.stop_running()
    # 前日の記録は対象日(today)から除外される境界値
    other_day_record = service.records[2]
    other_day_record.start_time = datetime(2026, 8, 29, 9, 0, 0)
    other_day_record.end_time = datetime(2026, 8, 29, 9, 10, 0)

    result = service.today_records(date(2026, 8, 30))

    assert result == [record_b, record_a]


def test_category_for_item_returns_none_when_linked_category_no_longer_exists() -> None:
    # ドメイン分析: category_idが指すカテゴリが存在しない場合(データ不整合)は
    # 「未定」相当としてNoneを返すフォールバックが機能することを確認する
    service, _, _ = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    item.category_id = "orphaned-category-id"

    assert service.category_for_item(item.id) is None


def test_category_for_item_finds_category_that_is_not_first_in_the_list() -> None:
    service, _, _ = _service()
    first = service.add_category("仕事")
    second = service.add_category("趣味")
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item.id, second.id)

    assert service.category_for_item(item.id) == second
    assert first != second


def test_category_today_totals_excludes_records_from_other_days() -> None:
    # 境界値分析: 集計対象日と一致しない記録は合計に含まれない
    service, _, clock = _service()
    category = service.add_category("仕事")
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item.id, category.id)

    service.start(item.id)
    clock.advance(600)
    service.stop_running()
    yesterday_record = service.records[0]
    yesterday_record.start_time = datetime(2026, 8, 29, 9, 0, 0)
    yesterday_record.end_time = datetime(2026, 8, 29, 9, 5, 0)

    service.start(item.id)
    clock.advance(120)
    service.stop_running()

    totals = service.category_today_totals(date(2026, 8, 30))

    assert totals == {category.id: 120}


def test_category_today_all_totals_includes_categories_without_records() -> None:
    service, _, clock = _service()
    work = service.add_category("仕事")
    sales = service.add_category("営業")
    item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item.id, work.id)

    service.start(item.id)
    clock.advance(600)
    service.stop_running()

    totals = service.category_today_all_totals(date(2026, 8, 30))

    assert totals == [(work, 600), (sales, 0), (None, 0)]


def test_category_today_all_totals_hides_expired_category_without_records() -> None:
    # 有効期限が切れたカテゴリは、その日に1度も実行されていなければ集計に出さない
    service, _, _ = _service()
    work = service.add_category("仕事")
    service.add_category("旧案件", expiry_date=date(2026, 8, 29))

    totals = service.category_today_all_totals(date(2026, 8, 30))

    assert totals == [(work, 0), (None, 0)]


def test_category_today_all_totals_shows_expired_category_with_records() -> None:
    service, _, clock = _service()
    old = service.add_category("旧案件", expiry_date=date(2026, 8, 29))
    item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item.id, old.id)

    service.start(item.id)
    clock.advance(600)
    service.stop_running()

    assert service.category_today_all_totals(date(2026, 8, 30)) == [(old, 600), (None, 0)]


def test_category_today_all_totals_hides_expired_category_on_a_day_without_its_records() -> None:
    # 記録のある日(8/30)には出て、記録の無い別の日(8/29)には出ない
    service, _, clock = _service()
    old = service.add_category("旧案件", expiry_date=date(2026, 8, 29))
    item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item.id, old.id)
    service.start(item.id)
    clock.advance(60)
    service.stop_running()

    assert service.category_today_all_totals(date(2026, 8, 29)) == [(None, 0)]


def test_category_today_all_totals_keeps_category_on_its_expiry_date() -> None:
    # 有効期限日当日はまだ期限切れではないため、記録が無くても出す
    service, _, _ = _service()
    last_day = service.add_category("終了日", expiry_date=date(2026, 8, 30))

    assert service.category_today_all_totals(date(2026, 8, 30)) == [(last_day, 0), (None, 0)]


def test_selectable_categories_excludes_expired_categories() -> None:
    service, _, _ = _service()
    work = service.add_category("仕事")
    service.add_category("旧案件", expiry_date=date(2026, 8, 29))
    last_day = service.add_category("終了日", expiry_date=date(2026, 8, 30))

    assert service.selectable_categories() == [work, last_day]


def test_selectable_categories_keeps_the_given_expired_category() -> None:
    # 現在割り当て済みのカテゴリは、期限切れでも残す(保存時に未定へ変わってしまうのを防ぐ)
    service, _, _ = _service()
    work = service.add_category("仕事")
    old = service.add_category("旧案件", expiry_date=date(2026, 8, 29))

    assert service.selectable_categories(keep_id=old.id) == [work, old]


def test_category_today_all_totals_puts_uncategorized_last() -> None:
    service, _, clock = _service()
    work = service.add_category("仕事")
    item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))

    service.start(item.id)
    clock.advance(300)
    service.stop_running()

    totals = service.category_today_all_totals(date(2026, 8, 30))

    assert totals == [(work, 0), (None, 300)]


def test_category_today_all_totals_counts_unknown_category_as_uncategorized() -> None:
    # 存在しないカテゴリIDを持つアイテムの記録は「未定」に合算する
    service, _, clock = _service()
    item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    item.category_id = "missing"

    service.start(item.id)
    clock.advance(120)
    service.stop_running()

    totals = service.category_today_all_totals(date(2026, 8, 30))

    assert totals == [(None, 120)]


def test_category_today_all_totals_excludes_records_from_other_days() -> None:
    service, _, clock = _service()
    work = service.add_category("仕事")
    item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item.id, work.id)

    service.start(item.id)
    clock.advance(600)
    service.stop_running()

    totals = service.category_today_all_totals(date(2026, 8, 31))

    assert totals == [(work, 0), (None, 0)]


def test_category_today_item_totals_includes_due_items_without_records() -> None:
    service, _, clock = _service()
    work = service.add_category("仕事")
    design = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    review = service.add_item("レビュー", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(design.id, work.id)
    service.set_item_category(review.id, work.id)

    service.start(design.id)
    clock.advance(600)
    service.stop_running()

    totals = service.category_today_item_totals(date(2026, 8, 30))

    assert totals == {work.id: [("設計", 600, False), ("レビュー", 0, False)]}


def test_category_today_item_totals_appends_executed_items_not_due_today() -> None:
    # 本日が実行対象外のアイテムでも、本日実行していれば対象アイテムの後ろに並ぶ
    service, _, clock = _service()
    work = service.add_category("仕事")
    extra = service.add_item("臨時", ScheduleType.ONE_TIME, date(2026, 8, 29))
    daily = service.add_item("日次", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(extra.id, work.id)
    service.set_item_category(daily.id, work.id)

    service.start(extra.id)
    clock.advance(120)
    service.start(daily.id)
    clock.advance(60)
    service.start(extra.id)
    clock.advance(30)
    service.stop_running()

    totals = service.category_today_item_totals(date(2026, 8, 30))

    assert totals == {work.id: [("日次", 60, False), ("臨時", 150, False)]}


def test_category_today_item_totals_lists_deleted_item_records_as_uncategorized() -> None:
    service, _, clock = _service()
    work = service.add_category("仕事")
    item = service.add_item("旧タスク", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(item.id, work.id)

    service.start(item.id)
    clock.advance(90)
    service.stop_running()
    service.delete_item(item.id)

    totals = service.category_today_item_totals(date(2026, 8, 30))

    assert totals == {None: [("旧タスク", 90, False)]}


def test_category_today_item_totals_excludes_records_from_other_days() -> None:
    service, _, clock = _service()
    item = service.add_item("臨時", ScheduleType.ONE_TIME, date(2026, 8, 30))

    service.start(item.id)
    clock.advance(600)
    service.stop_running()

    totals = service.category_today_item_totals(date(2026, 8, 31))

    assert totals == {}


def test_is_over_estimate_is_false_without_estimate() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))

    service.start(item.id)
    clock.advance(3600)
    service.stop_running()

    assert service.is_over_estimate(item.id) is False


def test_is_over_estimate_boundary_at_estimate() -> None:
    # 境界値分析: 見積りちょうどはまだ超過ではなく、1秒でも超えたら超過
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=0.5)

    service.start(item.id)
    clock.advance(1800)
    assert service.is_over_estimate(item.id) is False

    clock.advance(1)
    assert service.is_over_estimate(item.id) is True


def test_is_over_estimate_counts_records_from_previous_days() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0)

    service.start(item.id)
    clock.advance(2400)
    service.stop_running()
    yesterday_record = service.records[0]
    yesterday_record.start_time = datetime(2026, 8, 29, 9, 0, 0)
    yesterday_record.end_time = datetime(2026, 8, 29, 9, 40, 0)

    service.start(item.id)
    clock.advance(1500)
    service.stop_running()

    assert service.is_over_estimate(item.id) is True


def test_item_gap_rows_reports_overrun_against_cumulative_estimate() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0)

    service.start(item.id)
    clock.advance(4500)
    service.stop_running()

    rows = service.item_gap_rows(date(2026, 8, 30))

    assert rows == [ItemGapRow("設計", 4500, 4500, 3600, 900)]


def test_item_gap_rows_reports_negative_gap_when_under_estimate() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0)

    service.start(item.id)
    clock.advance(2400)
    service.stop_running()

    rows = service.item_gap_rows(date(2026, 8, 30))

    assert rows[0].gap_seconds == -1200


def test_item_gap_rows_rounds_estimate_to_seconds() -> None:
    service, _, _ = _service()
    service.add_item("短い", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=10 / 60)

    rows = service.item_gap_rows(date(2026, 8, 30))

    assert rows[0].estimate_seconds == 600
    assert rows[0].gap_seconds == -600


def test_item_gap_rows_has_no_estimate_or_gap_without_estimate() -> None:
    service, _, clock = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))

    service.start(item.id)
    clock.advance(60)
    service.stop_running()

    assert service.item_gap_rows(date(2026, 8, 30)) == [ItemGapRow("散歩", 60, 60, None, None)]


def test_item_gap_rows_cumulative_includes_other_days_but_today_does_not() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0)

    service.start(item.id)
    clock.advance(1800)
    service.stop_running()
    clock.advance(86400)
    service.start(item.id)
    clock.advance(600)
    service.stop_running()

    rows = service.item_gap_rows(date(2026, 8, 31))

    assert rows == [ItemGapRow("設計", 600, 2400, 3600, -1200)]


def test_item_gap_rows_lists_due_items_then_executed_items_not_due_today() -> None:
    service, _, clock = _service()
    extra = service.add_item("臨時", ScheduleType.ONE_TIME, date(2026, 8, 29))
    service.add_item("日次", ScheduleType.DAILY, date(2026, 8, 30))

    service.start(extra.id)
    clock.advance(120)
    service.stop_running()

    rows = service.item_gap_rows(date(2026, 8, 30))

    assert [(r.name, r.today_seconds) for r in rows] == [("日次", 0), ("臨時", 120)]


def test_item_gap_rows_deleted_item_has_no_cumulative_estimate_or_gap() -> None:
    service, _, clock = _service()
    item = service.add_item("旧タスク", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0)

    service.start(item.id)
    clock.advance(90)
    service.stop_running()
    service.delete_item(item.id)

    assert service.item_gap_rows(date(2026, 8, 30)) == [ItemGapRow("旧タスク", 90, None, None, None)]


TODAY = date(2026, 8, 30)


def test_set_done_marks_items_done_today_and_saves() -> None:
    service, repository, _ = _service()
    a = service.add_item("A", ScheduleType.DAILY, TODAY)
    b = service.add_item("B", ScheduleType.DAILY, TODAY)

    service.set_done([a.id], True, TODAY)

    assert a.done_date == TODAY
    assert b.done_date is None
    assert repository.saved is not None


def test_set_done_false_clears_done_date() -> None:
    service, _, _ = _service()
    item = service.add_item("A", ScheduleType.DAILY, TODAY)
    service.set_done([item.id], True, TODAY)

    service.set_done([item.id], False, TODAY)

    assert item.done_date is None


def test_set_done_stops_running_item_and_keeps_its_record() -> None:
    service, _, clock = _service()
    item = service.add_item("A", ScheduleType.DAILY, TODAY)
    service.start(item.id)
    clock.advance(300)

    service.set_done([item.id], True, TODAY)

    assert service.running_record() is None
    assert service.today_total_seconds(item.id, TODAY) == 300


def test_set_done_does_not_stop_a_different_running_item() -> None:
    service, _, _ = _service()
    running = service.add_item("実行中", ScheduleType.DAILY, TODAY)
    other = service.add_item("他", ScheduleType.DAILY, TODAY)
    service.start(running.id)

    service.set_done([other.id], True, TODAY)

    assert service.running_record() is not None


def test_toggle_done_marks_all_done_when_any_is_not_done() -> None:
    service, _, _ = _service()
    a = service.add_item("A", ScheduleType.DAILY, TODAY)
    b = service.add_item("B", ScheduleType.DAILY, TODAY)
    service.set_done([a.id], True, TODAY)

    service.toggle_done([a.id, b.id], TODAY)

    assert a.done_date == TODAY and b.done_date == TODAY


def test_toggle_done_marks_all_undone_when_all_are_done() -> None:
    service, _, _ = _service()
    a = service.add_item("A", ScheduleType.DAILY, TODAY)
    b = service.add_item("B", ScheduleType.DAILY, TODAY)
    service.set_done([a.id, b.id], True, TODAY)

    service.toggle_done([a.id, b.id], TODAY)

    assert a.done_date is None and b.done_date is None


def test_repeating_item_done_yesterday_is_not_done_today() -> None:
    service, _, _ = _service()
    item = service.add_item("A", ScheduleType.DAILY, TODAY)
    service.set_done([item.id], True, TODAY)

    service.toggle_done([item.id], TODAY + timedelta(days=1))

    assert item.done_date == TODAY + timedelta(days=1)


def test_items_due_today_filters_by_done_state() -> None:
    service, _, _ = _service()
    open_item = service.add_item("未完了", ScheduleType.DAILY, TODAY)
    done_item = service.add_item("完了", ScheduleType.DAILY, TODAY)
    service.set_done([done_item.id], True, TODAY)

    assert service.items_due_today(TODAY, DoneFilter.ACTIVE) == [open_item]
    assert service.items_due_today(TODAY, DoneFilter.DONE) == [done_item]
    assert service.items_due_today(TODAY, DoneFilter.ALL) == [open_item, done_item]
    assert service.items_due_today(TODAY) == [open_item, done_item]


def test_move_item_to_takes_the_position_of_the_target_item() -> None:
    service, _, _ = _service()
    a = service.add_item("A", ScheduleType.DAILY, TODAY)
    hidden = service.add_item("非表示", ScheduleType.DAILY, TODAY)
    b = service.add_item("B", ScheduleType.DAILY, TODAY)

    service.move_item_to(a.id, b.id)

    assert [i.id for i in service.items] == [hidden.id, b.id, a.id]

    service.move_item_to(a.id, hidden.id)

    assert [i.id for i in service.items] == [a.id, hidden.id, b.id]


def test_item_gap_rows_marks_done_items() -> None:
    service, _, _ = _service()
    item = service.add_item("A", ScheduleType.DAILY, TODAY)
    service.add_item("B", ScheduleType.DAILY, TODAY)
    service.set_done([item.id], True, TODAY)

    rows = service.item_gap_rows(TODAY)

    assert [(r.name, r.done) for r in rows] == [("A", True), ("B", False)]


def test_category_today_item_totals_marks_done_items() -> None:
    service, _, _ = _service()
    work = service.add_category("仕事")
    item = service.add_item("設計", ScheduleType.DAILY, TODAY)
    service.set_item_category(item.id, work.id)
    service.set_done([item.id], True, TODAY)

    assert service.category_today_item_totals(TODAY) == {work.id: [("設計", 0, True)]}


def test_edit_item_sets_today_estimate_for_the_clock_date() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))

    service.edit_item(item.id, today_estimate_hours=1.0)

    assert item.today_estimate_hours == 1.0
    assert item.today_estimate_date == date(2026, 8, 30)


def test_edit_item_with_zero_today_estimate_clears_it_but_keeps_the_day() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=1.0)

    service.edit_item(item.id, today_estimate_hours=0.0)

    assert item.today_estimate_hours == 0.0
    # 0で解除した日も「今日は設定済み」として残し、毎回の見積りが再び入らないようにする
    assert item.today_estimate_date == date(2026, 8, 30)
    assert today_estimate_seconds(item, date(2026, 8, 30)) is None
    assert service.estimate_history == []


def test_today_remaining_seconds_counts_down_from_todays_execution_only() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=5.0)
    service.edit_item(item.id, today_estimate_hours=1.0)

    service.start(item.id)
    clock.advance(1200)

    assert service.today_remaining_seconds(item.id, date(2026, 8, 30)) == 2400


def test_today_remaining_seconds_does_not_go_below_zero() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=0.5)

    service.start(item.id)
    clock.advance(3600)

    assert service.today_remaining_seconds(item.id, date(2026, 8, 30)) == 0


def test_today_remaining_seconds_is_none_without_active_today_estimate() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0)
    assert service.today_remaining_seconds(item.id, date(2026, 8, 30)) is None

    service.edit_item(item.id, today_estimate_hours=1.0)
    assert service.today_remaining_seconds(item.id, date(2026, 8, 31)) is None


def test_item_gap_rows_include_today_estimate_without_changing_gap() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=2.0)
    service.edit_item(item.id, today_estimate_hours=0.5)

    service.start(item.id)
    clock.advance(600)
    service.stop_running()

    assert service.item_gap_rows(date(2026, 8, 30)) == [ItemGapRow("設計", 600, 600, 7200, -6600, False, 1800)]


def test_item_gap_rows_include_today_estimate_without_normal_estimate() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=0.5)

    row = service.item_gap_rows(date(2026, 8, 30))[0]

    assert row.estimate_seconds is None
    assert row.gap_seconds is None
    assert row.today_estimate_seconds == 1800


def test_today_estimate_total_seconds_sums_active_estimates_of_items_due_today() -> None:
    service, _, _ = _service()
    today = date(2026, 8, 30)
    a = service.add_item("A", ScheduleType.DAILY, today)
    b = service.add_item("B", ScheduleType.DAILY, today)
    service.add_item("通常見積りのみ", ScheduleType.DAILY, today, estimate_hours=5.0)
    not_due = service.add_item("対象外", ScheduleType.ONE_TIME, date(2026, 8, 1))
    service.edit_item(a.id, today_estimate_hours=1.0)
    service.edit_item(b.id, today_estimate_hours=0.5)
    service.edit_item(not_due.id, today_estimate_hours=3.0)

    assert service.today_estimate_total_seconds(today) == 5400


def test_today_estimate_total_seconds_includes_done_items_and_can_exclude_one() -> None:
    service, _, _ = _service()
    today = date(2026, 8, 30)
    a = service.add_item("A", ScheduleType.DAILY, today)
    b = service.add_item("B", ScheduleType.DAILY, today)
    service.edit_item(a.id, today_estimate_hours=1.0)
    service.edit_item(b.id, today_estimate_hours=0.5)
    service.set_done([a.id], True, today)

    assert service.today_estimate_total_seconds(today) == 5400
    assert service.today_estimate_total_seconds(today, exclude_item_id=b.id) == 3600


def test_today_estimate_total_seconds_ignores_estimates_set_on_other_days() -> None:
    service, _, clock = _service()
    item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=1.0)

    assert service.today_estimate_total_seconds(date(2026, 8, 31)) == 0


def test_item_name_candidates_are_unique_and_newest_first() -> None:
    service, _, _ = _service()
    today = date(2026, 8, 30)
    service.add_item("設計", ScheduleType.DAILY, today)
    service.add_item("実装", ScheduleType.DAILY, today)
    service.add_item("設計", ScheduleType.ONE_TIME, today)

    assert service.item_name_candidates() == ["設計", "実装"]


def test_item_name_candidates_include_names_of_deleted_items_from_records() -> None:
    service, _, clock = _service()
    item = service.add_item("レビュー", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(60)
    service.stop_running()
    service.delete_items({item.id})
    service.add_item("実装", ScheduleType.DAILY, date(2026, 8, 30))

    assert service.item_name_candidates() == ["実装", "レビュー"]


def test_item_name_candidates_skip_empty_names_and_follow_renames() -> None:
    service, _, clock = _service()
    item = service.add_item("旧名", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(60)
    service.stop_running()
    service.edit_item(item.id, name="新名")
    service.add_item("", ScheduleType.DAILY, date(2026, 8, 30))

    assert service.item_name_candidates() == ["新名"]


def test_is_category_name_taken() -> None:
    service, _, _ = _service()
    category = service.add_category("仕事")
    assert service.is_category_name_taken("仕事")
    assert not service.is_category_name_taken("仕事", exclude_id=category.id)
    assert service.is_category_name_taken("未定")
    assert not service.is_category_name_taken("趣味")


def test_toggle_skipped_skips_then_unskips_repeating_items() -> None:
    service, _, _ = _service()
    item = service.add_item("A", ScheduleType.DAILY, TODAY)

    assert service.toggle_skipped([item.id], TODAY) is True
    assert item.skip_date == TODAY
    assert service.items_due_today(TODAY, DoneFilter.ACTIVE) == []
    assert service.items_due_today(TODAY, DoneFilter.SKIPPED) == [item]

    service.toggle_skipped([item.id], TODAY)
    assert item.skip_date is None


def test_toggle_skipped_skips_all_when_any_is_not_skipped() -> None:
    service, _, _ = _service()
    a = service.add_item("A", ScheduleType.DAILY, TODAY)
    b = service.add_item("B", ScheduleType.WEEKLY, TODAY)
    service.toggle_skipped([a.id], TODAY)

    service.toggle_skipped([a.id, b.id], TODAY)

    assert a.skip_date == TODAY and b.skip_date == TODAY


def test_toggle_skipped_ignores_non_repeating_items() -> None:
    service, _, _ = _service()
    once = service.add_item("当日", ScheduleType.ONE_TIME, TODAY)
    undecided = service.add_item("未定", ScheduleType.UNDECIDED, TODAY)
    daily = service.add_item("毎日", ScheduleType.DAILY, TODAY)

    assert service.toggle_skipped([once.id, undecided.id], TODAY) is False  # 対象が無い
    assert once.skip_date is None and undecided.skip_date is None

    assert service.toggle_skipped([once.id, daily.id], TODAY) is True
    assert once.skip_date is None and daily.skip_date == TODAY


def test_skip_and_done_are_mutually_exclusive() -> None:
    service, _, _ = _service()
    item = service.add_item("A", ScheduleType.DAILY, TODAY)
    service.set_done([item.id], True, TODAY)

    service.toggle_skipped([item.id], TODAY)
    assert item.skip_date == TODAY and item.done_date is None

    service.set_done([item.id], True, TODAY)
    assert item.skip_date is None and item.done_date == TODAY


def test_skipping_running_item_stops_it_and_keeps_the_record() -> None:
    service, _, clock = _service()
    item = service.add_item("A", ScheduleType.DAILY, TODAY)
    service.toggle_execution(item.id)
    clock.advance(60)

    service.toggle_skipped([item.id], TODAY)

    assert service.running_record() is None
    assert service.today_total_seconds(item.id, clock().date()) == 60


def test_today_estimate_total_excludes_skipped_items() -> None:
    service, _, _ = _service()
    today = date(2026, 8, 30)
    a = service.add_item("A", ScheduleType.DAILY, today)
    b = service.add_item("B", ScheduleType.DAILY, today)
    service.edit_item(a.id, today_estimate_hours=2.0)
    service.edit_item(b.id, today_estimate_hours=1.0)

    service.toggle_skipped([b.id], today)

    assert service.today_estimate_total_seconds(today) == 2 * 3600


def test_move_category_to_takes_the_position_of_the_target_category() -> None:
    service, repository, _ = _service()
    a, b, c = (service.add_category(name) for name in "ABC")

    service.move_category_to(c.id, a.id)
    assert [x.name for x in service.categories] == ["C", "A", "B"]

    service.move_category_to(c.id, b.id)  # 下へ移動すると、移動先の位置(末尾)に入る
    assert [x.name for x in service.categories] == ["A", "B", "C"]
    assert repository.saved is not None


def test_move_category_to_same_category_keeps_order() -> None:
    service, _, _ = _service()
    a, b = (service.add_category(name) for name in "AB")

    service.move_category_to(a.id, a.id)

    assert [x.name for x in service.categories] == ["A", "B"]


def test_move_category_to_unknown_id_raises_without_changing_order() -> None:
    service, _, _ = _service()
    a, b = (service.add_category(name) for name in "AB")

    with pytest.raises(KeyError):
        service.move_category_to(a.id, "unknown")
    with pytest.raises(KeyError):
        service.move_category_to("unknown", a.id)

    assert [x.name for x in service.categories] == ["A", "B"]


def test_add_and_edit_link_template_saves() -> None:
    service, repository, _ = _service()
    template = service.add_link_template("Jira", "https://example.com/{id}")
    assert service.link_templates == [template]
    service.edit_link_template(template.id, name="Jira2", url_template="https://example.com/{project}/{id}")
    assert (template.name, template.url_template) == ("Jira2", "https://example.com/{project}/{id}")
    assert repository.saved is not None
    assert repository.saved.link_templates == [template]


def test_set_item_links_replaces_links_and_saves() -> None:
    service, repository, _ = _service()
    item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    links = [ItemLink(name="資料", url="https://example.com/doc")]
    service.set_item_links(item.id, links)
    assert item.links == links
    assert repository.saved is not None
    assert repository.saved.items[0].links == links


def test_link_url_resolves_through_registered_templates() -> None:
    service, _, _ = _service()
    template = service.add_link_template("Jira", "https://example.com/{id}")
    link = ItemLink(name="t", template_id=template.id, values={"id": "9"})
    assert service.link_url(link) == "https://example.com/9"


def test_delete_link_templates_removes_links_that_use_them() -> None:
    service, _, _ = _service()
    jira = service.add_link_template("Jira", "https://example.com/{id}")
    wiki = service.add_link_template("Wiki", "https://wiki.example.com/{id}")
    item = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    other = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    keep = ItemLink(name="資料", url="https://example.com/doc")
    service.set_item_links(item.id, [ItemLink(name="j", template_id=jira.id, values={"id": "1"}), keep])
    service.set_item_links(other.id, [ItemLink(name="w", template_id=wiki.id, values={"id": "2"})])

    assert service.linked_link_count([jira.id]) == 1
    assert service.linked_link_count([jira.id, wiki.id]) == 2

    service.delete_link_templates([jira.id])

    assert service.link_templates == [wiki]
    assert item.links == [keep]
    assert len(other.links) == 1


def test_carry_over_moves_anchor_to_tomorrow_and_keeps_remaining_estimate() -> None:
    service, repository, clock = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, date(2026, 8, 30), estimate_hours=2.0)
    service.start(item.id)
    clock.advance(1800)
    service.stop_running()
    before = service.remaining_seconds(item.id)

    carried = service.carry_over([item.id], date(2026, 8, 30))

    assert carried == [item.id]
    assert item.anchor_date == date(2026, 8, 31)
    assert item.carried_from == date(2026, 8, 30)
    assert service.remaining_seconds(item.id) == before == 5400
    assert repository.saved is not None


def test_executed_task_names_are_distinct_in_start_order_for_the_day() -> None:
    service, _, _ = _service()
    day = date(2026, 8, 30)
    service.add_manual_record(None, "後", datetime(2026, 8, 30, 13), datetime(2026, 8, 30, 14))
    service.add_manual_record(None, "先", datetime(2026, 8, 30, 9), datetime(2026, 8, 30, 10))
    service.add_manual_record(None, "先", datetime(2026, 8, 30, 11), datetime(2026, 8, 30, 12))
    service.add_manual_record(None, "別の日", datetime(2026, 8, 29, 9), datetime(2026, 8, 29, 10))

    assert service.executed_task_names(day) == ["先", "後"]
    assert service.executed_task_names(date(2026, 8, 31)) == []


def test_record_before_and_after_pick_the_nearest_within_the_window() -> None:
    service, _, _ = _service()
    service.add_manual_record(None, "遠い前", datetime(2026, 8, 30, 7), datetime(2026, 8, 30, 7, 30))
    service.add_manual_record(None, "前A", datetime(2026, 8, 30, 8, 10), datetime(2026, 8, 30, 8, 20))
    service.add_manual_record(None, "前B", datetime(2026, 8, 30, 8, 30), datetime(2026, 8, 30, 8, 45))
    service.add_manual_record(None, "後A", datetime(2026, 8, 30, 10, 5), datetime(2026, 8, 30, 10, 10))
    service.add_manual_record(None, "後B", datetime(2026, 8, 30, 10, 20), datetime(2026, 8, 30, 10, 25))

    before = service.record_before(datetime(2026, 8, 30, 9), 30)
    after = service.record_after(datetime(2026, 8, 30, 10), 30)

    assert before is not None and before.item_name == "前B"
    assert after is not None and after.item_name == "後A"
    assert service.record_before(datetime(2026, 8, 30, 9), 10) is None  # 15分前なので範囲外
    assert service.record_after(datetime(2026, 8, 30, 10), 3) is None
    assert service.record_before(datetime(2026, 8, 30, 9), 0) is None


def test_carry_over_with_target_moves_anchor_to_that_date() -> None:
    service, _, _ = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, date(2026, 8, 30), estimate_hours=2.0)

    carried = service.carry_over([item.id], date(2026, 8, 30), date(2026, 9, 5))

    assert carried == [item.id]
    assert item.anchor_date == date(2026, 9, 5)
    assert item.carried_from == date(2026, 8, 30)


def test_carry_over_with_target_moves_past_anchor_directly_to_target() -> None:
    service, _, _ = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, date(2026, 8, 28), estimate_hours=2.0)

    service.carry_over([item.id], date(2026, 8, 30), date(2026, 8, 30))

    assert item.anchor_date == date(2026, 8, 30)


def test_carry_over_with_target_skips_items_whose_anchor_is_not_before_target() -> None:
    service, _, _ = _service()
    same_day = service.add_item("今日の作業", ScheduleType.ONE_TIME, date(2026, 8, 30), estimate_hours=1.0)
    later = service.add_item("先の作業", ScheduleType.ONE_TIME, date(2026, 8, 30), estimate_hours=1.0)
    later.anchor_date = date(2026, 9, 10)  # 既に繰越先より後

    carried = service.carry_over([same_day.id, later.id], date(2026, 8, 30), date(2026, 8, 30))

    assert carried == []
    assert same_day.anchor_date == date(2026, 8, 30)
    assert later.anchor_date == date(2026, 9, 10)


def test_carry_over_from_past_anchor_moves_to_today() -> None:
    service, _, _ = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, date(2026, 8, 28), estimate_hours=2.0)

    service.carry_over([item.id], date(2026, 8, 30))

    assert item.anchor_date == date(2026, 8, 30)
    assert item.carried_from == date(2026, 8, 28)


def test_carry_over_from_friday_moves_to_monday() -> None:
    service, _, _ = _service()
    friday = date(2026, 8, 28)
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, friday, estimate_hours=2.0)

    service.carry_over([item.id], friday)

    assert item.anchor_date == date(2026, 8, 31)


def test_carry_over_skips_days_off_and_holidays() -> None:
    service, _, _ = _service()
    friday = date(2026, 8, 28)
    service.set_workday(date(2026, 8, 31), False)  # 月曜を休みに
    service.set_holidays({date(2026, 9, 1): "祝日"})  # 火曜は祝日
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, friday, estimate_hours=2.0)

    service.carry_over([item.id], friday)

    assert item.anchor_date == date(2026, 9, 2)


def test_carry_over_from_past_anchor_moves_to_today_even_on_a_day_off() -> None:
    service, _, _ = _service()
    sunday = date(2026, 8, 30)
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, date(2026, 8, 28), estimate_hours=2.0)

    service.carry_over([item.id], sunday)

    assert item.anchor_date == sunday


def test_carry_over_falls_back_to_tomorrow_when_no_workday_within_a_year() -> None:
    service, _, _ = _service()
    friday = date(2026, 8, 28)
    service.set_workday_range(date(2026, 8, 29), date(2027, 9, 30), False)
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, friday, estimate_hours=2.0)

    service.carry_over([item.id], friday)

    assert item.anchor_date == date(2026, 8, 29)


def test_carry_over_keeps_the_first_carried_from() -> None:
    service, _, _ = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, date(2026, 8, 28), estimate_hours=2.0)
    service.carry_over([item.id], date(2026, 8, 30))  # 8/28 -> 8/30

    service.carry_over([item.id], date(2026, 8, 30))  # 8/30 -> 8/31

    assert item.anchor_date == date(2026, 8, 31)
    assert item.carried_from == date(2026, 8, 28)


def test_carry_over_twice_in_a_row_does_not_move_a_future_anchor_again() -> None:
    service, _, _ = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, date(2026, 8, 30), estimate_hours=2.0)
    service.carry_over([item.id], date(2026, 8, 30))

    carried = service.carry_over([item.id], date(2026, 8, 30))

    assert carried == []
    assert item.anchor_date == date(2026, 8, 31)


def test_carry_over_only_moves_eligible_items_in_a_mixed_selection() -> None:
    service, _, _ = _service()
    ok = service.add_item("対象", ScheduleType.ONE_TIME, date(2026, 8, 30), estimate_hours=1.0)
    no_estimate = service.add_item("見積りなし", ScheduleType.ONE_TIME, date(2026, 8, 30))
    daily = service.add_item("毎日", ScheduleType.DAILY, date(2026, 8, 30), estimate_hours=1.0)
    done = service.add_item("完了", ScheduleType.ONE_TIME, date(2026, 8, 30), estimate_hours=1.0)
    service.set_done([done.id], True, date(2026, 8, 30))

    carried = service.carry_over([ok.id, no_estimate.id, daily.id, done.id], date(2026, 8, 30))

    assert carried == [ok.id]
    assert [i.anchor_date for i in (ok, no_estimate, daily, done)] == [date(2026, 8, 31)] + [date(2026, 8, 30)] * 3
    assert no_estimate.carried_from is None


def test_carry_over_returns_empty_and_does_not_save_when_nothing_is_eligible() -> None:
    service, repository, _ = _service()
    item = service.add_item("見積りなし", ScheduleType.ONE_TIME, date(2026, 8, 30))
    repository.saved = None

    assert service.carry_over([item.id], date(2026, 8, 30)) == []
    assert repository.saved is None


def test_carry_over_stops_running_item_and_keeps_its_record() -> None:
    service, _, clock = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, date(2026, 8, 30), estimate_hours=2.0)
    service.start(item.id)
    clock.advance(600)

    service.carry_over([item.id], date(2026, 8, 30))

    assert service.running_record() is None
    assert service.cumulative_seconds(item.id) == 600


def test_carry_over_does_not_carry_the_today_estimate_to_the_next_day() -> None:
    service, _, _ = _service()
    item = service.add_item("資料作成", ScheduleType.ONE_TIME, date(2026, 8, 30), estimate_hours=2.0)
    service.edit_item(item.id, today_estimate_hours=1.0)

    service.carry_over([item.id], date(2026, 8, 30))

    assert today_estimate_seconds(item, date(2026, 8, 31)) is None


# --- 稼働集計(見積り履歴・work_summary・set_workday) ----------------------------------------


def test_edit_item_records_daily_estimate_history() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))

    service.edit_item(item.id, today_estimate_hours=1.5)

    assert service.estimate_history == [DailyEstimate(date(2026, 8, 30), item.id, 5400)]


def test_edit_item_updates_the_same_day_history_instead_of_adding() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=1.0)

    service.edit_item(item.id, today_estimate_hours=2.0)

    assert service.estimate_history == [DailyEstimate(date(2026, 8, 30), item.id, 7200)]


def test_edit_item_with_zero_removes_only_todays_history() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=1.0)
    clock.advance(86400)  # 翌日
    service.edit_item(item.id, today_estimate_hours=2.0)

    service.edit_item(item.id, today_estimate_hours=0.0)

    assert service.estimate_history == [DailyEstimate(date(2026, 8, 30), item.id, 3600)]


def test_history_survives_item_deletion() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=1.0)

    service.delete_item(item.id)

    assert len(service.estimate_history) == 1


def test_undo_restores_estimate_history_together_with_the_item() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=1.0)

    service.undo()

    assert service.estimate_history == []
    assert service.items[0].today_estimate_hours == 0.0


def test_edit_item_without_today_estimate_leaves_history_untouched() -> None:
    service, _, _ = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=1.0)

    service.edit_item(item.id, name="設計2")

    assert len(service.estimate_history) == 1


def test_set_workday_stores_only_differences_from_default() -> None:
    service, repository, _ = _service()
    sunday, monday = date(2026, 8, 30), date(2026, 8, 31)

    service.set_workday(sunday, True)  # 日曜を稼働日に
    service.set_workday(monday, False)  # 月曜を非稼働日に
    assert service.workday_overrides == {sunday: True, monday: False}
    assert repository.saved is not None and repository.saved.workday_overrides == {sunday: True, monday: False}

    service.set_workday(sunday, False)  # 既定(非稼働)に戻す
    service.set_workday(monday, True)
    assert service.workday_overrides == {}


def test_set_workday_default_considers_holidays() -> None:
    service, _, _ = _service()
    holiday = date(2026, 8, 31)
    service.set_holidays({holiday: "臨時休業"})

    service.set_workday(holiday, True)  # 祝日を稼働日に → 既定(非稼働)と違う
    assert service.workday_overrides == {holiday: True}
    service.set_workday(holiday, False)
    assert service.workday_overrides == {}


def test_work_summary_combines_estimates_and_records() -> None:
    service, _, clock = _service()  # 2026-08-30(日曜) 09:00
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, today_estimate_hours=2.0)
    service.start(item.id)
    clock.advance(600)
    service.stop_running()

    summary = service.work_summary(date(2026, 8, 30), date(2026, 8, 30), {}, 8.0)

    assert summary.workday_count == 0  # 日曜は既定で非稼働
    assert summary.actual_seconds == 600
    assert summary.overtime_seconds == 600  # 休日出勤の実績
    assert summary.estimate_seconds == 7200
    assert summary.gap_seconds == 600 - 7200


def test_work_summary_includes_running_record_up_to_now() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(300)

    summary = service.work_summary(date(2026, 8, 30), date(2026, 8, 30), {}, 8.0)

    assert summary.actual_seconds == 300


def test_work_summary_assigns_records_to_their_own_day() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(600)
    service.stop_running()
    clock.advance(86400)
    service.start(item.id)
    clock.advance(1200)
    service.stop_running()

    summary = service.work_summary(date(2026, 8, 30), date(2026, 8, 31), {}, 8.0)

    assert [row.actual_seconds for row in summary.rows] == [600, 1200]


def test_resaving_an_unchanged_today_estimate_does_not_push_an_undo_entry() -> None:
    # 変更の無い保存で履歴の順序だけが変わり、取り消しの履歴が積まれないこと
    service, _, _ = _service()
    first = service.add_item("A", ScheduleType.DAILY, date(2026, 8, 30))
    second = service.add_item("B", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(first.id, today_estimate_hours=1.0)
    service.edit_item(second.id, today_estimate_hours=2.0)

    service.edit_item(first.id, today_estimate_hours=1.0)  # 同じ値で保存し直す

    assert service.undo() == "アイテムを編集"  # 取り消すのは、Bの見積りの設定
    assert [e.item_id for e in service.estimate_history] == [first.id]


def test_set_item_end_date_hides_the_item_after_the_end_date() -> None:
    service, repository, _ = _service()
    item = service.add_item("散歩", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_end_date(item.id, date(2026, 8, 31))
    assert repository.saved is not None and repository.saved.items[0].end_date == date(2026, 8, 31)
    assert [i.id for i in service.items_due_today(date(2026, 8, 31))] == [item.id]
    assert service.items_due_today(date(2026, 9, 1)) == []
    service.set_item_end_date(item.id, None)
    assert [i.id for i in service.items_due_today(date(2026, 9, 1))] == [item.id]


def test_set_item_anchor_date_saves_and_undoes() -> None:
    service, _, _ = _service()
    item = service.add_item("メール確認", ScheduleType.DAILY, date(2026, 8, 1))

    service.set_item_anchor_date(item.id, date(2026, 8, 20))

    assert item.anchor_date == date(2026, 8, 20)
    service.undo()
    assert service.items[0].anchor_date == date(2026, 8, 1)


def test_work_breakdown_by_item_and_category() -> None:
    service, _, clock = _service()  # 2026-08-30(日曜) 09:00
    category = service.add_category("開発")
    a = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    b = service.add_item("調査", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_category(a.id, category.id)
    service.edit_item(a.id, today_estimate_hours=1.0)
    for item, seconds in ((a, 1800), (b, 600)):
        service.start(item.id)
        clock.advance(seconds)
        service.stop_running()

    by_item = service.work_breakdown(date(2026, 8, 30), date(2026, 8, 30), "item")
    by_category = service.work_breakdown(date(2026, 8, 30), date(2026, 8, 30), "category")

    assert [(r.name, r.estimate_seconds, r.actual_seconds, r.gap_seconds) for r in by_item] == [
        ("設計", 3600, 1800, -1800),
        ("調査", None, 600, None),
    ]
    assert [(r.name, r.estimate_seconds, r.actual_seconds) for r in by_category] == [
        ("開発", 3600, 1800),
        ("未定", None, 600),
    ]


def test_work_breakdown_groups_manual_records_and_marks_deleted_items() -> None:
    service, _, clock = _service()
    item = service.add_item("設計", ScheduleType.DAILY, date(2026, 8, 30))
    service.start(item.id)
    clock.advance(300)
    service.stop_running()
    service.delete_item(item.id)

    rows = service.work_breakdown(date(2026, 8, 30), date(2026, 8, 30), "item")

    assert [r.name for r in rows] == ["設計(削除済み)"]
