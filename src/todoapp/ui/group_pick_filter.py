from __future__ import annotations

from typing import NamedTuple

from todoapp.domain.models import Group, group_path, group_path_text, ordered_groups


class GroupFilterResult(NamedTuple):
    rows: list[tuple[Group, int]]  # 表示する行(一致した行と、その祖先)と深さ
    matched_ids: list[str]  # 一致した行のID(表示順)


def filter_group_rows(groups: list[Group], query: str) -> GroupFilterResult:
    """検索語をパス(`A社案件 / テスト設計`)への部分一致で絞り込む。大文字小文字・前後の空白は無視する。"""
    rows = ordered_groups(groups)
    needle = query.strip().casefold()
    if not needle:
        return GroupFilterResult(rows, [g.id for g, _ in rows])
    matched = [g.id for g, _ in rows if needle in group_path_text(groups, g.id).casefold()]
    keep = set(matched)
    for group_id in matched:
        keep.update(g.id for g in group_path(groups, group_id))
    return GroupFilterResult([(g, depth) for g, depth in rows if g.id in keep], matched)
