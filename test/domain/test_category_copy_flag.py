from __future__ import annotations

from todoapp.domain.models import Category


def test_exclude_from_copy_defaults_to_false_and_is_not_saved() -> None:
    category = Category(name="仕事")

    assert category.exclude_from_copy is False
    assert "exclude_from_copy" not in category.to_dict()


def test_exclude_from_copy_round_trips() -> None:
    category = Category(name="休憩", exclude_from_copy=True)

    restored = Category.from_dict(category.to_dict())

    assert restored.exclude_from_copy is True


def test_exclude_from_copy_reads_missing_or_invalid_as_false() -> None:
    assert Category.from_dict({"name": "仕事"}).exclude_from_copy is False
    assert Category.from_dict({"name": "仕事", "exclude_from_copy": "yes"}).exclude_from_copy is False



def test_edit_category_sets_and_keeps_exclude_from_copy() -> None:
    from test.domain.test_service import _service

    service, _, _ = _service()
    category = service.add_category("休憩")
    fields = {"name": "休憩", "kind": "", "expiry_date": None, "color": "teal", "prj_code": ""}

    service.edit_category(category.id, exclude_from_copy=True, **fields)  # type: ignore[arg-type]
    assert service.categories[0].exclude_from_copy is True

    service.edit_category(category.id, **fields)  # type: ignore[arg-type]  # 指定が無ければ変えない
    assert service.categories[0].exclude_from_copy is True

    service.edit_category(category.id, exclude_from_copy=False, **fields)  # type: ignore[arg-type]
    assert service.categories[0].exclude_from_copy is False
