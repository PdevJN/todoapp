from __future__ import annotations

from datetime import date

from test.domain.test_service import _service
from todoapp.domain.models import (
    ScheduleType,
    TodoItem,
    divider_rgb,
    divider_text_color,
    is_divider,
    validate_divider_color,
)


def _item() -> TodoItem:
    return TodoItem(name="昼食", schedule_type=ScheduleType.DAILY, anchor_date=date(2026, 12, 12))


def test_item_is_not_divider_by_default_and_color_not_saved() -> None:
    item = _item()

    assert is_divider(item) is False
    assert "divider_color" not in item.to_dict()


def test_divider_color_round_trips() -> None:
    item = _item()
    item.divider_color = "#ffe082"

    restored = TodoItem.from_dict(item.to_dict())

    assert restored.divider_color == "#ffe082"
    assert is_divider(restored) is True


def test_invalid_saved_divider_color_is_read_as_not_divider() -> None:
    data = _item().to_dict()
    data["divider_color"] = "red"

    assert TodoItem.from_dict(data).divider_color is None


def test_validate_divider_color() -> None:
    assert validate_divider_color("#ffe082") is None
    assert validate_divider_color("#FFE082") is None
    assert validate_divider_color("ffe082") is not None
    assert validate_divider_color("#fff") is not None
    assert validate_divider_color("") is not None


def test_divider_text_color_follows_background_brightness() -> None:
    assert divider_text_color("#ffe082") == "#000000"
    assert divider_text_color("#ffffff") == "#000000"
    assert divider_text_color("#1a237e") == "#ffffff"
    assert divider_text_color("#000000") == "#ffffff"


def test_set_item_divider_clears_estimates_and_difficulty_and_is_undoable() -> None:
    from todoapp.domain.models import Difficulty

    service, _, _ = _service()
    item = service.add_item("昼食", ScheduleType.DAILY, date(2026, 8, 30))
    service.edit_item(item.id, estimate_hours=1.0, today_estimate_hours=0.5)
    service.set_items_difficulty([item.id], Difficulty.HARD)

    service.set_item_divider(item.id, "#ffe082")

    assert item.divider_color == "#ffe082"
    assert item.estimate_hours == 0
    assert item.today_estimate_hours == 0
    assert item.today_estimate_date == date(2026, 8, 30)  # 0で解除した日として残る
    assert item.difficulty is None

    service.undo()
    assert service.items[0].divider_color is None
    assert service.items[0].estimate_hours == 1.0


def test_set_item_divider_none_turns_back_to_normal_item() -> None:
    service, _, _ = _service()
    item = service.add_item("昼食", ScheduleType.DAILY, date(2026, 8, 30))
    service.set_item_divider(item.id, "#ffe082")

    service.set_item_divider(item.id, None)

    assert item.divider_color is None


def test_divider_rgb_splits_the_hex_color() -> None:
    assert divider_rgb("#ffe082") == "255, 224, 130"
    assert divider_rgb("#000000") == "0, 0, 0"


def test_divider_text_color_considers_the_blend_with_the_theme_base() -> None:
    # 黒はダークの土台(暗い色)に重ねても暗いので白文字。薄い黄色は重ねても明るいので黒文字
    assert divider_text_color("#000000", 0.85, (30, 30, 30)) == "#ffffff"
    assert divider_text_color("#ffe082", 0.85, (30, 30, 30)) == "#000000"
    # 濃い青も、ライトの白い土台へ半透明で重ねると明るくなり、黒文字が読みやすい
    assert divider_text_color("#1a237e", 0.3) == "#000000"
