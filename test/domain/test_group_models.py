from datetime import date

from todoapp.domain.models import CATEGORY_COLORS, GROUP_NAME_MAX_LENGTH, Group, ScheduleType, TodoItem, validate_group_name


def test_group_round_trips_through_dict() -> None:
    group = Group(name="テスト設計", color="teal")
    assert Group.from_dict(group.to_dict()) == group


def test_group_default_color_is_the_first_category_color() -> None:
    assert Group(name="A").color == CATEGORY_COLORS[0]


def test_group_from_dict_fills_missing_color_and_id() -> None:
    group = Group.from_dict({"name": "A"})
    assert group.color == CATEGORY_COLORS[0]
    assert group.id


def test_item_group_id_round_trips_and_defaults_to_none() -> None:
    item = TodoItem(name="A", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 1), group_id="g1")
    assert TodoItem.from_dict(item.to_dict()).group_id == "g1"
    legacy = item.to_dict()
    del legacy["group_id"]
    assert TodoItem.from_dict(legacy).group_id is None


def test_validate_group_name() -> None:
    assert validate_group_name("テスト設計") is None
    assert validate_group_name("あ" * GROUP_NAME_MAX_LENGTH) is None
    assert validate_group_name("") == "グループ名を入力してください"
    assert validate_group_name("あ" * (GROUP_NAME_MAX_LENGTH + 1)) == f"グループ名は{GROUP_NAME_MAX_LENGTH}文字以内で入力してください"
    assert validate_group_name("a\tb") == "グループ名に制御文字は使えません"
    assert validate_group_name("a​b") == "グループ名に制御文字は使えません"  # ゼロ幅スペース(Cf)
