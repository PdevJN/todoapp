from __future__ import annotations

from todoapp.domain.models import validate_group_name
from todoapp.domain.service import TodoService


def check_new_group_name(service: TodoService, name: str) -> str | None:
    """新しいグループの名前を検証する(形式と重複)。問題があれば表示用メッセージ、無ければNone。"""
    error = validate_group_name(name)
    if error is None and service.is_group_name_taken(name):
        return "同じ名前のグループが既にあります"
    return error
