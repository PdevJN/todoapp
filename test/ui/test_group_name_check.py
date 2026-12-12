from datetime import datetime

from todoapp.domain.models import AppData
from todoapp.domain.service import TodoService
from todoapp.ui.group_name_check import check_new_group_name


class _Repository:
    def load(self) -> AppData:
        return AppData(items=[], records=[])

    def save(self, data: AppData) -> None:
        pass


def test_check_new_group_name() -> None:
    service = TodoService(_Repository(), clock=datetime.now)
    service.add_group("既存")

    assert check_new_group_name(service, "新規") is None
    assert check_new_group_name(service, "") == "グループ名を入力してください"
    assert check_new_group_name(service, "a\tb") == "グループ名に制御文字は使えません"
    assert check_new_group_name(service, "既存") == "同じ名前のグループが既にあります"


def test_name_check_is_scoped_to_the_parent() -> None:
    service = TodoService(_Repository(), clock=datetime.now)
    parent = service.add_group("A社")
    service.add_group("設計", parent_id=parent.id)
    assert check_new_group_name(service, "設計", parent.id) == "同じ名前のグループが既にあります"
    assert check_new_group_name(service, "設計") is None


def test_check_new_group_path() -> None:
    from todoapp.ui.group_name_check import check_new_group_path

    service = TodoService(_Repository(), clock=datetime.now)
    service.add_group_path(["A", "B"])

    assert check_new_group_path(service, "A / B / C") == (["A", "B", "C"], None)
    assert check_new_group_path(service, "新規") == (["新規"], None)
    assert check_new_group_path(service, "A / B")[1] == "同じ名前のグループが既にあります"
    assert check_new_group_path(service, "A//B")[1] == "グループ名を入力してください"
    assert check_new_group_path(service, "a/b/c/d")[1] == "グループは3階層までです"
    assert check_new_group_path(service, "A / x\ty")[1] == "グループ名に制御文字は使えません"
