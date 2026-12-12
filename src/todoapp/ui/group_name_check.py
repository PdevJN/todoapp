from __future__ import annotations

from todoapp.domain.models import GROUP_MAX_DEPTH, parse_group_path, validate_group_name
from todoapp.domain.service import TodoService

GROUP_PATH_HINT = "`/`で階層を区切って入力すると、親のグループもまとめて作れます(例: 親 / 子 / 孫)。名前に`/`を使うときは`\\/`と書きます。"


def check_new_group_name(service: TodoService, name: str, parent_id: str | None = None) -> str | None:
    """新しいグループの名前を検証する(形式と、同じ親の中での重複)。問題があれば表示用メッセージ、無ければNone。"""
    error = validate_group_name(name)
    if error is None and service.is_group_name_taken(name, parent_id):
        return "同じ名前のグループが既にあります"
    return error


def check_new_group_path(service: TodoService, text: str) -> tuple[list[str], str | None]:
    """`A / B / C`形式の入力を検証し、(段ごとの名前, 問題があれば表示用メッセージ)を返す。

    各段の名前の形式と、階層の上限、最下位まで全て既にあるか(重複)を見る。途中の段が既にあるのは問題にしない。
    """
    names = parse_group_path(text)
    if len(names) > GROUP_MAX_DEPTH:
        return names, f"グループは{GROUP_MAX_DEPTH}階層までです"
    for name in names:
        error = validate_group_name(name)
        if error is not None:
            return names, error
    if service.find_group_by_path(names) is not None:
        return names, "同じ名前のグループが既にあります"
    return names, None
