"""割り込みの種類の編集(検証・名前の変更の記録への反映)。"""

from datetime import datetime

import pytest

from test.domain.test_interrupt import _service
from todoapp.domain.models import (
    INTERRUPT_KIND_MAX_LENGTH,
    INTERRUPT_KINDS_MAX_COUNT,
    ExecutionRecord,
    validate_interrupt_kinds,
)

START = datetime(2026, 12, 12, 9, 0, 0)


def _interrupt(kind: str, name: str | None = None) -> ExecutionRecord:
    record = ExecutionRecord(
        item_id="", item_name=kind if name is None else name, start_time=START, end_time=START, manual=True,
        interrupt_kind=kind,
    )
    record.item_id = f"manual:{record.id}"
    return record


def test_valid_kinds_pass() -> None:
    assert validate_interrupt_kinds(["会議", "仕事"]) is None
    assert validate_interrupt_kinds(["あ" * INTERRUPT_KIND_MAX_LENGTH]) is None
    assert validate_interrupt_kinds([f"種類{i}" for i in range(INTERRUPT_KINDS_MAX_COUNT)]) is None


@pytest.mark.parametrize(
    ("kinds", "message"),
    [
        ([], "割り込みの種類を1件以上設定してください"),
        ([f"種類{i}" for i in range(INTERRUPT_KINDS_MAX_COUNT + 1)], f"割り込みの種類は{INTERRUPT_KINDS_MAX_COUNT}件までです"),
        (["会議", ""], "割り込みの種類の名前を入力してください"),
        (["会\t議"], "割り込みの種類に制御文字は使えません"),
        (["あ" * (INTERRUPT_KIND_MAX_LENGTH + 1)], f"割り込みの種類は{INTERRUPT_KIND_MAX_LENGTH}文字以内で入力してください"),
        (["会議", "会議"], "割り込みの種類「会議」が重複しています"),
        (["未分類"], "「未分類」は割り込みの種類の名前に使えません"),
    ],
)
def test_invalid_kinds_are_rejected(kinds: list[str], message: str) -> None:
    assert validate_interrupt_kinds(kinds) == message


def test_rename_updates_kind_and_default_name_of_records() -> None:
    service, _ = _service()
    talk = _interrupt("会話")
    renamed_by_hand = _interrupt("会話", name="打合せの続き")
    other = _interrupt("会議")
    service.records.extend([talk, renamed_by_hand, other])

    service.rename_interrupt_kinds({"会話": "雑談"})

    assert (talk.interrupt_kind, talk.item_name) == ("雑談", "雑談")
    assert (renamed_by_hand.interrupt_kind, renamed_by_hand.item_name) == ("雑談", "打合せの続き")
    assert (other.interrupt_kind, other.item_name) == ("会議", "会議")


def test_rename_swaps_without_mixing() -> None:
    service, _ = _service()
    meeting = _interrupt("会議")
    talk = _interrupt("会話")
    service.records.extend([meeting, talk])

    service.rename_interrupt_kinds({"会議": "会話", "会話": "会議"})

    assert (meeting.interrupt_kind, meeting.item_name) == ("会話", "会話")
    assert (talk.interrupt_kind, talk.item_name) == ("会議", "会議")


def test_rename_leaves_unclassified_and_normal_records_alone() -> None:
    service, _ = _service()
    unclassified = _interrupt("", name="割り込み")
    normal = ExecutionRecord(item_id="a", item_name="会話", start_time=START, end_time=START)
    service.records.extend([unclassified, normal])

    service.rename_interrupt_kinds({"会話": "雑談", "": "x"})

    assert unclassified.interrupt_kind == ""
    assert (normal.interrupt_kind, normal.item_name) == (None, "会話")
