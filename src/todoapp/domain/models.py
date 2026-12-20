from __future__ import annotations

import calendar
import math
import random
import re
import unicodedata
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Any
from urllib.parse import quote

from todoapp.domain.work_summary import DEFAULT_WORKWEEK


class ScheduleType(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    ONE_TIME = "one_time"
    UNDECIDED = "undecided"  # 実行日が決まっていない。どの日にも表示せず、編集一覧でだけ見える


# カテゴリの入力文字数の上限と、予約名(カテゴリ未設定の表示名)
ITEM_NAME_MAX_LENGTH = 50
CATEGORY_NAME_MAX_LENGTH = 30
GROUP_NAME_MAX_LENGTH = 30
GROUP_MAX_DEPTH = 3  # グループの階層の上限(最上位が1段目)
GROUP_PATH_SEPARATOR = " / "
CATEGORY_KIND_MAX_LENGTH = 20
CATEGORY_PRJ_CODE_MAX_LENGTH = 20
UNCATEGORIZED_NAME = "未定"
DEFAULT_INTERRUPT_KINDS = ("会議", "仕事", "調整", "会話")
INTERRUPT_NAME = "割り込み"  # 割り込みの記録の名前(種類を付ける前)
INTERRUPT_UNCLASSIFIED_LABEL = "未分類"  # 種類を付けていない割り込みの表示名
INTERRUPT_KIND_MAX_LENGTH = 20
INTERRUPT_KINDS_MAX_COUNT = 10  # 割り振りダイアログのボタンが並びきる数
MANUAL_ITEM_ID_PREFIX = "manual:"  # 手動記録の`item_id`の接頭辞(アイテムを持たない記録の合成キー)
_PRJ_CODE_PATTERN = re.compile(r"[A-Za-z0-9_.\-]*")
LINK_TEMPLATE_NAME_MAX_LENGTH = 30
LINK_NAME_MAX_LENGTH = 30
LINK_URL_MAX_LENGTH = 500
LINK_VALUE_MAX_LENGTH = 200
LINK_RESOLVED_URL_MAX_LENGTH = 2000
LINK_MAX_PLACEHOLDERS = 5
_PLACEHOLDER_PATTERN = re.compile(r"\{([A-Za-z0-9_]+)\}")
_URL_SCHEMES = ("http://", "https://")

CATEGORY_COLORS = [
    "red",
    "orange",
    "amber",
    "green",
    "teal",
    "blue",
    "indigo",
    "purple",
    "pink",
    "brown",
]


@dataclass
class Category:
    name: str
    kind: str = ""
    expiry_date: date | None = None
    color: str = field(default_factory=lambda: random.choice(CATEGORY_COLORS))
    prj_code: str = ""
    exclude_from_copy: bool = False  # 作業ログの`経過時間をコピー`に含めない(任意項目。無ければFalse)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "expiry_date": self.expiry_date.isoformat() if self.expiry_date else None,
            "color": self.color,
            "prj_code": self.prj_code,
        }
        if self.exclude_from_copy:
            data["exclude_from_copy"] = True
        return data

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Category:
        expiry_date = data.get("expiry_date")
        return Category(
            id=data.get("id") or uuid.uuid4().hex,
            name=data["name"],
            kind=data.get("kind", ""),
            expiry_date=date.fromisoformat(expiry_date) if expiry_date else None,
            color=data.get("color") or random.choice(CATEGORY_COLORS),
            prj_code=data.get("prj_code", ""),
            exclude_from_copy=data.get("exclude_from_copy") is True,
        )


@dataclass
class Group:
    name: str
    color: str = CATEGORY_COLORS[0]
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    parent_id: str | None = None  # 親グループ。Noneは最上位(任意項目。無ければ最上位として読む)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "color": self.color, "parent_id": self.parent_id}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Group:
        return Group(
            id=data.get("id") or uuid.uuid4().hex,
            name=data["name"],
            color=data.get("color") or CATEGORY_COLORS[0],
            parent_id=data.get("parent_id"),
        )


@dataclass
class LinkTemplate:
    name: str
    url_template: str  # 例: https://example.com/{project}/issues/{id}
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "url_template": self.url_template}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> LinkTemplate:
        return LinkTemplate(
            id=data.get("id") or uuid.uuid4().hex, name=data["name"], url_template=data["url_template"]
        )


@dataclass
class ItemLink:
    name: str
    template_id: str | None = None  # Noneはテンプレートを使わず、`url`を直接開く
    url: str = ""
    values: dict[str, str] = field(default_factory=dict)  # テンプレート使用時の{置換項目名: 値}
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "template_id": self.template_id,
            "url": self.url,
            "values": dict(self.values),
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> ItemLink:
        return ItemLink(
            id=data.get("id") or uuid.uuid4().hex,
            name=data["name"],
            template_id=data.get("template_id"),
            url=data.get("url", ""),
            values=dict(data.get("values", {})),
        )


class Difficulty(str, Enum):
    EASY = "easy"
    NORMAL = "normal"
    HARD = "hard"


DIFFICULTY_LABELS = {Difficulty.EASY: "易", Difficulty.NORMAL: "中", Difficulty.HARD: "難"}
DIFFICULTY_UNSET_LABEL = "未設定"
# バッジ(Quasarの色名)と円グラフ(16進)の色。易=水色、中=薄緑色、難=赤色
DIFFICULTY_COLORS = {Difficulty.EASY: "light-blue", Difficulty.NORMAL: "light-green", Difficulty.HARD: "red"}
DIFFICULTY_CHART_COLORS = {Difficulty.EASY: "#03a9f4", Difficulty.NORMAL: "#8bc34a", Difficulty.HARD: "#f44336"}


def parse_difficulty(value: object) -> Difficulty | None:
    """保存値を難易度にする。無い・不明な値は未設定(`None`)。"""
    try:
        return Difficulty(value)
    except ValueError:
        return None


DIVIDER_DEFAULT_COLOR = "#ffe082"
_DIVIDER_COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{6}")


def validate_divider_color(color: str) -> str | None:
    """区切りの背景色(`#RRGGBB`)を検証する。問題があればその内容を、無ければNoneを返す。"""
    if _DIVIDER_COLOR_PATTERN.fullmatch(color) is None:
        return "区切りの色は#RRGGBBの形式で指定してください"
    return None


def divider_rgb(color: str) -> str:
    """`#RRGGBB`を`r, g, b`の文字列にする(CSSの`rgba(var(--x), 0.5)`用)。"""
    return ", ".join(str(int(color[i : i + 2], 16)) for i in (1, 3, 5))


def divider_text_color(
    color: str, alpha: float = 1.0, base: tuple[int, int, int] = (255, 255, 255)
) -> str:
    """背景色の明るさから、読みやすい文字色(黒か白)を選ぶ。

    `alpha`・`base`を渡すと、`base`の上に半透明で重ねた後の色の明るさで選ぶ(テーマ別の表示用)。
    """
    channels = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    red, green, blue = (c * alpha + b * (1 - alpha) for c, b in zip(channels, base, strict=True))
    luminance = 0.299 * red + 0.587 * green + 0.114 * blue
    return "#000000" if luminance >= 150 else "#ffffff"


def has_control_chars(text: str) -> bool:
    # 制御文字(Cc)・書式制御文字(Cf: ゼロ幅文字など)・行/段落区切り(Zl・Zp)を禁止する
    return any(unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") for ch in text)


def validate_item_name(name: str) -> str | None:
    """アイテム名を検証する。問題があればその内容(表示用メッセージ)を、無ければNoneを返す。"""
    if has_control_chars(name):
        return "アイテム名に制御文字は使えません"
    if len(name) > ITEM_NAME_MAX_LENGTH:
        return f"アイテム名は{ITEM_NAME_MAX_LENGTH}文字以内で入力してください"
    return None


def validate_manual_record(
    name: str, start: datetime, end: datetime, others: Iterable[tuple[datetime, datetime]]
) -> str | None:
    """手動で追加する記録を検証する。`others`は同日の既存記録の区間(実行中は現在時刻まで)。"""
    error = validate_item_name(name)
    if error is not None:
        return error
    if end <= start:
        return "終了時刻は開始時刻より後にしてください"
    if start.date() != end.date():
        return "0:00をまたぐ記録は追加できません"
    for other_start, other_end in others:
        if start < other_end and other_start < end:
            return "同じ日の他の記録と時間が重なっています"
    return None


def validate_group_name(name: str) -> str | None:
    """グループ名を検証する。問題があればその内容(表示用メッセージ)を、無ければNoneを返す。呼び出し側で前後の空白を除いた値を渡す。"""
    if not name:
        return "グループ名を入力してください"
    if has_control_chars(name):
        return "グループ名に制御文字は使えません"
    if len(name) > GROUP_NAME_MAX_LENGTH:
        return f"グループ名は{GROUP_NAME_MAX_LENGTH}文字以内で入力してください"
    return None


GROUP_PATH_SEPARATOR_INPUT = "/"  # 入力欄で階層を区切る文字。名前に使うときは`\/`と書く
GROUP_PATH_INPUT_MAX_LENGTH = (GROUP_NAME_MAX_LENGTH + 4) * GROUP_MAX_DEPTH  # 入力欄の長さ(区切り・エスケープの余裕込み)


def parse_group_path(text: str) -> list[str]:
    """`A / B / C`を段ごとの名前に分ける。`\\/`は文字の`/`、`\\\\`は`\\`。前後の空白は各段で除く(空の段は`""`のまま返す)。"""
    names: list[str] = []
    current: list[str] = []
    chars = iter(text)
    for char in chars:
        if char == "\\":
            nxt = next(chars, None)
            if nxt in ("/", "\\"):
                current.append(nxt)
            else:
                current.append(char)
                if nxt is not None:
                    current.append(nxt)
        elif char == GROUP_PATH_SEPARATOR_INPUT:
            names.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    names.append("".join(current).strip())
    return names


def group_parent_id(groups_by_id: dict[str, Group], group: Group) -> str | None:
    """存在する親だけを返す。自分自身・存在しない親は最上位(None)として扱う。"""
    parent_id = group.parent_id
    return parent_id if parent_id is not None and parent_id != group.id and parent_id in groups_by_id else None


def group_path(groups: list[Group], group_id: str) -> list[Group]:
    """最上位から自分までのグループ。循環があっても止まる。グループが無ければ空。"""
    by_id = {g.id: g for g in groups}
    path: list[Group] = []
    seen: set[str] = set()
    current = by_id.get(group_id)
    while current is not None and current.id not in seen:
        seen.add(current.id)
        path.append(current)
        parent_id = group_parent_id(by_id, current)
        current = by_id.get(parent_id) if parent_id is not None else None
    path.reverse()
    return path


def group_path_text(groups: list[Group], group_id: str) -> str:
    return GROUP_PATH_SEPARATOR.join(g.name for g in group_path(groups, group_id))


def group_depth(groups: list[Group], group_id: str) -> int:
    return len(group_path(groups, group_id))


def _group_children(groups: list[Group]) -> dict[str | None, list[Group]]:
    by_id = {g.id: g for g in groups}
    children: dict[str | None, list[Group]] = {}
    for group in groups:
        children.setdefault(group_parent_id(by_id, group), []).append(group)
    return children


def group_descendant_ids(groups: list[Group], group_id: str) -> set[str]:
    children = _group_children(groups)
    found: set[str] = set()
    stack = [group_id]
    while stack:
        for child in children.get(stack.pop(), []):
            if child.id not in found and child.id != group_id:
                found.add(child.id)
                stack.append(child.id)
    return found


def group_height(groups: list[Group], group_id: str) -> int:
    """そのグループを根とする部分木の段数(葉は1)。"""
    children = _group_children(groups)

    def height(gid: str, seen: frozenset[str]) -> int:
        seen = seen | {gid}
        return 1 + max((height(c.id, seen) for c in children.get(gid, []) if c.id not in seen), default=0)

    return height(group_id, frozenset())


def ordered_groups(groups: list[Group]) -> list[tuple[Group, int]]:
    """深さ優先(親→子(兄弟順)→孫)の並びと深さ(最上位が1)。循環などで到達できないグループは最上位として末尾に足す。"""
    children = _group_children(groups)
    result: list[tuple[Group, int]] = []
    seen: set[str] = set()

    def walk(parent_id: str | None, depth: int) -> None:
        for group in children.get(parent_id, []):
            if group.id in seen:
                continue
            seen.add(group.id)
            result.append((group, depth))
            walk(group.id, depth + 1)

    walk(None, 1)
    result.extend((g, 1) for g in groups if g.id not in seen)
    return result


def validate_group_parent(groups: list[Group], group_id: str | None, parent_id: str | None) -> str | None:
    """親グループの指定を検証する。`group_id`が`None`は新規。問題があれば表示用メッセージ、無ければNone。"""
    if parent_id is None:
        return None
    if not any(g.id == parent_id for g in groups):
        return "親グループが見つかりません"
    if group_id is not None and (parent_id == group_id or parent_id in group_descendant_ids(groups, group_id)):
        return "自分自身や自分の子孫は親にできません"
    height = group_height(groups, group_id) if group_id is not None else 1
    if group_depth(groups, parent_id) + height > GROUP_MAX_DEPTH:
        return f"グループは{GROUP_MAX_DEPTH}階層までです"
    return None


def selectable_group_parents(groups: list[Group], group_id: str | None) -> list[tuple[Group, int]]:
    """親に選べるグループ(深さ優先の並びと深さ)。自分・子孫・上限を超えるグループを除く。"""
    return [(g, depth) for g, depth in ordered_groups(groups) if validate_group_parent(groups, group_id, g.id) is None]


def validate_category_fields(name: str | None = None, kind: str | None = None, prj_code: str | None = None) -> str | None:
    """カテゴリの入力値を検証する。問題があればその内容(表示用メッセージ)を、無ければNoneを返す。
    検証するのは渡された項目だけ。呼び出し側で前後の空白を除いた値を渡す。"""
    for label, value, limit in (
        ("カテゴリ名", name, CATEGORY_NAME_MAX_LENGTH),
        ("種別", kind, CATEGORY_KIND_MAX_LENGTH),
        ("PRJコード", prj_code, CATEGORY_PRJ_CODE_MAX_LENGTH),
    ):
        if value is None:
            continue
        if has_control_chars(value):
            return f"{label}に制御文字は使えません"
        if len(value) > limit:
            return f"{label}は{limit}文字以内で入力してください"
    if prj_code is not None and not _PRJ_CODE_PATTERN.fullmatch(prj_code):
        return "PRJコードは半角英数字と - _ . のみ使えます"
    return None


def validate_interrupt_kinds(kinds: list[str]) -> str | None:
    """割り込みの種類の一覧を検証する。問題があればその内容(表示用メッセージ)を、無ければNoneを返す。
    呼び出し側で前後の空白を除いた値を渡す。"""
    if not kinds:
        return "割り込みの種類を1件以上設定してください"
    if len(kinds) > INTERRUPT_KINDS_MAX_COUNT:
        return f"割り込みの種類は{INTERRUPT_KINDS_MAX_COUNT}件までです"
    for kind in kinds:
        if not kind:
            return "割り込みの種類の名前を入力してください"
        if has_control_chars(kind):
            return "割り込みの種類に制御文字は使えません"
        if len(kind) > INTERRUPT_KIND_MAX_LENGTH:
            return f"割り込みの種類は{INTERRUPT_KIND_MAX_LENGTH}文字以内で入力してください"
        if kind == INTERRUPT_UNCLASSIFIED_LABEL:
            return f"「{INTERRUPT_UNCLASSIFIED_LABEL}」は割り込みの種類の名前に使えません"
    seen: set[str] = set()
    for kind in kinds:
        if kind in seen:
            return f"割り込みの種類「{kind}」が重複しています"
        seen.add(kind)
    return None


def is_category_expired(category: Category, today: date) -> bool:
    return category.expiry_date is not None and category.expiry_date < today


def expired_category_tooltip(category: Category) -> str:
    """期限切れのカテゴリの`❗️`にマウスオーバーしたときのチップの文言。"""
    expiry = category.expiry_date.isoformat() if category.expiry_date else ""
    return f"有効期限切れ({expiry})"


def template_placeholders(url_template: str) -> list[str]:
    """URL雛形の置換項目名を、最初に現れた順に重複なく返す。"""
    return list(dict.fromkeys(_PLACEHOLDER_PATTERN.findall(url_template)))


def _is_http_url(url: str) -> bool:
    return url.lower().startswith(_URL_SCHEMES)


def resolve_link_url(link: ItemLink, templates: Iterable[LinkTemplate]) -> str | None:
    """リンクを開くURLを返す。置換項目が未入力・テンプレートが無い・http(s)以外の場合は`None`。"""
    if link.template_id is None:
        url = link.url
    else:
        template = next((t for t in templates if t.id == link.template_id), None)
        if template is None:
            return None
        names = template_placeholders(template.url_template)
        if any(not link.values.get(name, "").strip() for name in names):
            return None
        url = _PLACEHOLDER_PATTERN.sub(lambda m: quote(link.values[m.group(1)], safe=""), template.url_template)
    return url if _is_http_url(url) else None


def _validate_url_text(label: str, url: str) -> str | None:
    if not url:
        return f"{label}を入力してください"
    if has_control_chars(url):
        return f"{label}に制御文字は使えません"
    if "｛" in url or "｝" in url:
        return f"{label}に全角の｛ ｝は使えません。半角の {{ }} を使ってください"
    if not url.isascii():
        return f"{label}に全角などASCII以外の文字は使えません(日本語はエンコード済みの形で入力してください)"
    if any(ch.isspace() for ch in url):
        return f"{label}に空白は使えません"
    if len(url) > LINK_URL_MAX_LENGTH:
        return f"{label}は{LINK_URL_MAX_LENGTH}文字以内で入力してください"
    if not _is_http_url(url):
        return f"{label}は http:// または https:// で始めてください"
    return None


def _validate_label_text(label: str, text: str, limit: int) -> str | None:
    if not text:
        return f"{label}を入力してください"
    if has_control_chars(text):
        return f"{label}に制御文字は使えません"
    if len(text) > limit:
        return f"{label}は{limit}文字以内で入力してください"
    return None


def validate_link_template_fields(name: str, url_template: str) -> str | None:
    """リンクテンプレートの入力値を検証する。問題があればその内容(表示用メッセージ)を、無ければNoneを返す。"""
    error = _validate_label_text("テンプレート名", name, LINK_TEMPLATE_NAME_MAX_LENGTH)
    if error is not None:
        return error
    error = _validate_url_text("URL雛形", url_template)
    if error is not None:
        return error
    leftover = _PLACEHOLDER_PATTERN.sub("", url_template)
    if "{" in leftover or "}" in leftover:
        return "置換項目は {名前}(名前は半角英数字と _ のみ)の形で書いてください"
    count = len(template_placeholders(url_template))
    if count == 0:
        return "置換項目 {名前} を1つ以上入れてください"
    if count > LINK_MAX_PLACEHOLDERS:
        return f"置換項目は{LINK_MAX_PLACEHOLDERS}個までです"
    return None


def validate_item_link_fields(
    name: str, template: LinkTemplate | None, url: str, values: dict[str, str]
) -> str | None:
    """アイテムのリンクの入力値を検証する。呼び出し側で前後の空白を除いた値を渡す。"""
    # 表示名は省略できる(省略時は一覧にURLを表示する)
    error = _validate_label_text("リンクの表示名", name, LINK_NAME_MAX_LENGTH) if name else None
    if error is not None:
        return error
    if template is None:
        return _validate_url_text("URL", url)
    for placeholder in template_placeholders(template.url_template):
        error = _validate_label_text(placeholder, values.get(placeholder, ""), LINK_VALUE_MAX_LENGTH)
        if error is not None:
            return error
    resolved = resolve_link_url(ItemLink(name=name, template_id=template.id, values=values), [template])
    if resolved is None:
        return "URLを組み立てられません。テンプレートのURL雛形を確認してください"
    if len(resolved) > LINK_RESOLVED_URL_MAX_LENGTH:
        return f"組み立てたURLは{LINK_RESOLVED_URL_MAX_LENGTH}文字以内にしてください"
    return None


MAX_SCHEDULE_INTERVAL = 99


@dataclass(frozen=True)
class NthWeekday:
    """`月次`の「第N曜日」指定。`nth`は1〜4か-1(最終)、`weekday`は0(月)〜6(日)。"""

    nth: int
    weekday: int

    def to_dict(self) -> dict[str, int]:
        return {"nth": self.nth, "weekday": self.weekday}

    @staticmethod
    def from_dict(data: object) -> NthWeekday | None:
        """保存値を読む。不正な値は未設定(`None`)。"""
        if not isinstance(data, dict):
            return None
        nth, weekday = data.get("nth"), data.get("weekday")
        if not isinstance(nth, int) or isinstance(nth, bool) or not isinstance(weekday, int) or isinstance(weekday, bool):
            return None
        candidate = NthWeekday(nth, weekday)
        return candidate if _nth_weekday_is_valid(candidate) else None


def _nth_weekday_is_valid(value: NthWeekday) -> bool:
    return value.nth in (1, 2, 3, 4, -1) and 0 <= value.weekday <= 6


def _parse_interval(value: object) -> int:
    """保存値を間隔にする。無い・不正な値(範囲外・整数以外)は1。"""
    if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_SCHEDULE_INTERVAL:
        return value
    return 1


def _parse_daily_estimate(value: object) -> float:
    """保存値を毎回の見積り(時間)にする。無い・不正な値(数値以外・0以下・非有限)は0。"""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0:
        return float(value)
    return 0.0


def nth_weekday_of_month(year: int, month: int, nth: int, weekday: int) -> date:
    """その月の第`nth`(`-1`は最終)の`weekday`の日付。"""
    if nth == -1:
        last = date(year, month, calendar.monthrange(year, month)[1])
        return last - timedelta(days=(last.weekday() - weekday) % 7)
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (nth - 1))


def _month_diff(anchor: date, today: date) -> int:
    return (today.year - anchor.year) * 12 + today.month - anchor.month


def _parse_divider_color(value: object) -> str | None:
    """保存値を区切りの色にする。無い・不正な値は通常のアイテム(`None`)として読む。"""
    if isinstance(value, str) and validate_divider_color(value) is None:
        return value
    return None


def is_divider(item: TodoItem) -> bool:
    return item.divider_color is not None


@dataclass
class TodoItem:
    name: str
    schedule_type: ScheduleType
    anchor_date: date
    estimate_hours: float = 0.0
    today_estimate_hours: float = 0.0  # 本日だけの限定見積り。有効かどうかはtoday_estimate_seconds()で判定する
    today_estimate_date: date | None = None  # 限定見積りを設定した日(0で解除した日も残す)
    daily_estimate_hours: float = 0.0  # 毎回の見積り(繰り返しのみ)。対象日ごとに本日の見積りへ入れる。0より大きいときだけ保存する
    today_estimate_auto: bool = False  # 本日の見積りが毎回の見積りから自動で入ったものか(対象日でなくなったら取り消すため)。Trueのときだけ保存する
    category_id: str | None = None
    group_id: str | None = None  # 所属するグループ(1つだけ。未設定はグループなし)
    done_date: date | None = None  # 完了した日(最後に完了にした日)。判定はis_done()を使う
    skip_date: date | None = None  # スキップした日(繰り返しのアイテムのみ有効)。判定はis_skipped()を使う
    carried_from: date | None = None  # 初めて繰り越したときの元の基準日(当日のアイテムのみ有効)
    end_date: date | None = None  # 繰り返しの最終日(この日まで実行対象。繰り返しのアイテムのみ有効)。判定はhas_ended()を使う
    difficulty: Difficulty | None = None  # 難易度(未設定は`None`)。見積りと実績の振り返りに使う
    divider_color: str | None = None  # 区切り行の背景色(`#RRGGBB`)。`None`は通常のアイテム。判定はis_divider()を使う
    interval: int = 1  # 繰り返しの間隔(毎日=N日おき・週次=N週おき・月次=Nか月おき)。1のときは保存しない
    nth_weekday: NthWeekday | None = None  # 月次の「第N曜日」指定。未設定は基準日と同じ日付
    workdays_only: bool = False  # 稼働日だけ表示する(繰り返しのアイテムのみ有効)。Trueのときだけ保存する
    links: list[ItemLink] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "schedule_type": self.schedule_type.value,
            "anchor_date": self.anchor_date.isoformat(),
            "estimate_hours": self.estimate_hours,
            "today_estimate_hours": self.today_estimate_hours,
            "today_estimate_date": self.today_estimate_date.isoformat() if self.today_estimate_date else None,
            "category_id": self.category_id,
            "group_id": self.group_id,
            "done_date": self.done_date.isoformat() if self.done_date else None,
            "skip_date": self.skip_date.isoformat() if self.skip_date else None,
            "carried_from": self.carried_from.isoformat() if self.carried_from else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "links": [link.to_dict() for link in self.links],
        }
        if self.difficulty is not None:
            data["difficulty"] = self.difficulty.value
        if self.divider_color is not None:
            data["divider_color"] = self.divider_color
        if self.interval != 1:
            data["interval"] = self.interval
        if self.nth_weekday is not None:
            data["nth_weekday"] = self.nth_weekday.to_dict()
        if self.daily_estimate_hours > 0:
            data["daily_estimate_hours"] = self.daily_estimate_hours
        if self.today_estimate_auto:
            data["today_estimate_auto"] = True
        if self.workdays_only:
            data["workdays_only"] = True
        return data

    @staticmethod
    def from_dict(data: dict[str, Any]) -> TodoItem:
        done_date = data.get("done_date")
        today_estimate_date = data.get("today_estimate_date")
        skip_date = data.get("skip_date")
        carried_from = data.get("carried_from")
        end_date = data.get("end_date")
        return TodoItem(
            id=data["id"],
            name=data["name"],
            schedule_type=ScheduleType(data["schedule_type"]),
            anchor_date=date.fromisoformat(data["anchor_date"]),
            estimate_hours=data["estimate_hours"],
            today_estimate_hours=data.get("today_estimate_hours", 0.0),
            today_estimate_date=date.fromisoformat(today_estimate_date) if today_estimate_date else None,
            daily_estimate_hours=_parse_daily_estimate(data.get("daily_estimate_hours")),
            today_estimate_auto=data.get("today_estimate_auto") is True,
            category_id=data.get("category_id"),
            group_id=data.get("group_id"),
            done_date=date.fromisoformat(done_date) if done_date else None,
            skip_date=date.fromisoformat(skip_date) if skip_date else None,
            carried_from=date.fromisoformat(carried_from) if carried_from else None,
            end_date=date.fromisoformat(end_date) if end_date else None,
            difficulty=parse_difficulty(data.get("difficulty")),
            divider_color=_parse_divider_color(data.get("divider_color")),
            interval=_parse_interval(data.get("interval")),
            nth_weekday=NthWeekday.from_dict(data.get("nth_weekday")),
            workdays_only=data.get("workdays_only") is True,
            links=[ItemLink.from_dict(link) for link in data.get("links", [])],
        )


@dataclass
class ExecutionRecord:
    item_id: str
    item_name: str
    start_time: datetime
    end_time: datetime | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    manual: bool = False  # 手動で追加した記録(アイテムを持たない)
    category_id: str | None = None  # 手動記録のカテゴリ。通常の記録はアイテムのカテゴリを使う
    interrupt_kind: str | None = None  # 割り込みの種類。Noneは割り込みでない、""は未分類の割り込み
    from_interrupt: bool = False  # 割り込みから予定タスクへ付け替えた記録(あとで振り分け直せるように残す印)

    @property
    def is_running(self) -> bool:
        return self.end_time is None

    def elapsed_seconds(self, now: datetime) -> float:
        end = self.end_time or now
        return (end - self.start_time).total_seconds()

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "item_id": self.item_id,
            "item_name": self.item_name,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
        }
        if self.manual:
            data["manual"] = True
            data["category_id"] = self.category_id
        if self.interrupt_kind is not None:
            data["interrupt_kind"] = self.interrupt_kind
        if self.from_interrupt:
            data["from_interrupt"] = True
        return data

    @staticmethod
    def from_dict(data: dict[str, Any]) -> ExecutionRecord:
        end_time = data["end_time"]
        return ExecutionRecord(
            id=data.get("id") or uuid.uuid4().hex,
            item_id=data["item_id"],
            item_name=data["item_name"],
            start_time=datetime.fromisoformat(data["start_time"]),
            end_time=datetime.fromisoformat(end_time) if end_time else None,
            manual=bool(data.get("manual", False)),
            category_id=data.get("category_id"),
            interrupt_kind=kind if isinstance(kind := data.get("interrupt_kind"), str) else None,
            from_interrupt=data.get("from_interrupt") is True,
        )


@dataclass
class DailyEstimate:
    """ある日に設定した`本日の見積り`の履歴(日付×アイテム×秒)。

    `TodoItem`の`本日の見積り`は最後に設定した1日分しか持たないため、過去日の集計用に残す。
    """

    day: date
    item_id: str
    seconds: int

    def to_dict(self) -> dict[str, Any]:
        return {"date": self.day.isoformat(), "item_id": self.item_id, "seconds": self.seconds}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DailyEstimate:
        return cls(day=date.fromisoformat(data["date"]), item_id=data["item_id"], seconds=int(data["seconds"]))


@dataclass
class AppData:
    items: list[TodoItem]
    records: list[ExecutionRecord]
    categories: list[Category] = field(default_factory=list)
    link_templates: list[LinkTemplate] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)
    estimate_history: list[DailyEstimate] = field(default_factory=list)
    workday_overrides: dict[date, bool] = field(default_factory=dict)  # 既定(曜日の既定・祝日以外)と違う稼働日の指定
    workweek: frozenset[int] = DEFAULT_WORKWEEK  # 稼働する曜日の既定(date.weekday()の番号)。既定のときは保存しない


def _clamped_day(anchor_day: int, target: date) -> int:
    last_day_of_target_month = calendar.monthrange(target.year, target.month)[1]
    return min(anchor_day, last_day_of_target_month)


class DoneFilter(str, Enum):
    ACTIVE = "active"
    ALL = "all"
    DONE = "done"
    SKIPPED = "skipped"


def is_done(item: TodoItem, today: date) -> bool:
    """完了済みか。繰り返し(毎日・週次・月次)は完了した日だけ、当日(one_time)・未定は永続的に完了とする。"""
    if item.done_date is None:
        return False
    if item.schedule_type in (ScheduleType.ONE_TIME, ScheduleType.UNDECIDED):
        return True
    return item.done_date == today


# 繰り返しのスケジュール(スキップ・終了日の対象)
REPEATING_SCHEDULES = (ScheduleType.DAILY, ScheduleType.WEEKLY, ScheduleType.MONTHLY)


def is_skipped(item: TodoItem, today: date) -> bool:
    """その日だけスキップ中か。繰り返し(毎日・週次・月次)のみ対象で、スキップした日の翌日には自動で解除される。"""
    return item.schedule_type in REPEATING_SCHEDULES and item.skip_date == today


@dataclass(frozen=True)
class BreakRule:
    """休憩の必要最低時間の決まり。作業時間の合計が`short_threshold_hours`ちょうどまでは不要、
    それを超え`long_threshold_hours`ちょうどまでは`short_break_minutes`、超えたら`long_break_minutes`。"""

    short_threshold_hours: float = 6.0
    long_threshold_hours: float = 8.0
    short_break_minutes: int = 45
    long_break_minutes: int = 60


DEFAULT_BREAK_RULE = BreakRule()
MAX_BREAK_THRESHOLD_HOURS = 24.0
MAX_BREAK_MINUTES = 480


def validate_break_rule(rule: BreakRule) -> str | None:
    """休憩の決まりの検証。問題があれば警告の文言、無ければ`None`。"""
    if not 0 < rule.short_threshold_hours <= MAX_BREAK_THRESHOLD_HOURS:
        return f"基準1は0より大きく{MAX_BREAK_THRESHOLD_HOURS:g}時間以下にしてください"
    if not 0 < rule.long_threshold_hours <= MAX_BREAK_THRESHOLD_HOURS:
        return f"基準2は0より大きく{MAX_BREAK_THRESHOLD_HOURS:g}時間以下にしてください"
    if rule.short_threshold_hours > rule.long_threshold_hours:
        return "基準1は基準2以下にしてください"
    for minutes in (rule.short_break_minutes, rule.long_break_minutes):
        if not 0 <= minutes <= MAX_BREAK_MINUTES:
            return f"休む時間は0以上{MAX_BREAK_MINUTES}分以下にしてください"
    if rule.short_break_minutes > rule.long_break_minutes:
        return "基準1を超えたときの休みは、基準2を超えたときの休み以下にしてください"
    return None


def required_break_seconds(work_seconds: float, rule: BreakRule = DEFAULT_BREAK_RULE) -> int:
    """作業時間の合計から、必要な休憩の最低時間(秒)を返す。基準ちょうどは下の区分に含める。"""
    if work_seconds > rule.long_threshold_hours * 3600:
        return rule.long_break_minutes * 60
    if work_seconds > rule.short_threshold_hours * 3600:
        return rule.short_break_minutes * 60
    return 0


def is_break_item(item: TodoItem | None, category: Category | None) -> bool:
    """休憩のアイテムか。区切り、または`経過時間のコピーに含めない`カテゴリのアイテム。"""
    return (item is not None and is_divider(item)) or (category is not None and category.exclude_from_copy)


def needs_estimate(item: TodoItem, today: date) -> bool:
    """見積りの付け忘れか。見積り・本日の見積り・毎回の見積りとも未設定で、完了・スキップ・区切り・未定・終了日経過のいずれでもないアイテム。"""
    return (
        item.estimate_hours <= 0
        and today_estimate_seconds(item, today) is None
        and item.daily_estimate_hours <= 0
        and not is_divider(item)
        and item.schedule_type is not ScheduleType.UNDECIDED
        and not is_done(item, today)
        and not is_skipped(item, today)
        and not has_ended(item, today)
    )


def today_estimate_seconds(item: TodoItem, today: date) -> int | None:
    """本日だけの限定見積り(秒)。設定した日以外、または未設定の場合は`None`。"""
    # 見積りは10分=0.1666…時間のような小数で保存されるため、秒に丸める
    seconds = round(item.today_estimate_hours * 3600)
    if item.today_estimate_date != today or seconds <= 0:
        return None
    return seconds


def can_carry_over(item: TodoItem, today: date, remaining_seconds: float) -> bool:
    """未完了で見積りが残っている当日のアイテムを、次の日へ繰り越せるか。見積りちょうど使い切った場合は対象外。"""
    return (
        item.schedule_type is ScheduleType.ONE_TIME
        and not is_done(item, today)
        and item.estimate_hours > 0
        and remaining_seconds > 0
        and item.anchor_date <= today
    )


def can_propose_carry_over(item: TodoItem, today: date) -> bool:
    """前日以前に終わらなかった当日のアイテムを、今日への繰越として提案できるか。見積りの有無は問わない。"""
    return (
        item.schedule_type is ScheduleType.ONE_TIME
        and not is_done(item, today)
        and not is_divider(item)
        and item.anchor_date < today
    )


def carry_over_target(item: TodoItem, today: date, next_workday: date) -> date:
    """繰越先の日。基準日が過去なら今日(休日でも)、今日なら`next_workday`(今日より後の最初の稼働日)。"""
    return today if item.anchor_date < today else next_workday


def matches_done_filter(item: TodoItem, today: date, done_filter: DoneFilter) -> bool:
    if done_filter is DoneFilter.ALL:
        return True
    if done_filter is DoneFilter.SKIPPED:
        return is_skipped(item, today)
    if done_filter is DoneFilter.DONE:
        return is_done(item, today)
    return not is_done(item, today) and not is_skipped(item, today)


def has_ended(item: TodoItem, today: date) -> bool:
    """繰り返しのアイテムが終了日を過ぎたか(終了日の当日は終了にしない)。当日・未定は終了日を使わない。"""
    return item.schedule_type in REPEATING_SCHEDULES and item.end_date is not None and today > item.end_date


def is_finished(item: TodoItem, today: date) -> bool:
    """終わったアイテムか(集計画面の絞り込み用)。完了した当日・未定と、終了日を過ぎた繰り返し。

    繰り返しの完了はその日だけ(翌日には未完了に戻る)なので、終わったには数えない。
    """
    if item.schedule_type in REPEATING_SCHEDULES:
        return has_ended(item, today)
    return is_done(item, today)


def validate_end_date(schedule_type: ScheduleType, anchor_date: date, end_date: date | None) -> str | None:
    """終了日の検証。問題があれば警告文、無ければ`None`。毎日は基準日を使わないため、基準日とは比べない。"""
    if end_date is None:
        return None
    if schedule_type not in REPEATING_SCHEDULES:
        return "終了日は繰り返し(毎日・週次・月次)のアイテムだけに設定できます"
    if schedule_type is not ScheduleType.DAILY and end_date < anchor_date:
        return "終了日は基準日以降の日付にしてください"
    return None


def is_due_today(item: TodoItem, today: date, is_workday: bool = True) -> bool:
    """`today`が実行対象日か。`is_workday`は呼び出し側が求めた`today`の稼働日判定(稼働日だけ表示のアイテムで使う)。"""
    if item.schedule_type is ScheduleType.UNDECIDED or has_ended(item, today):
        return False
    if item.schedule_type is ScheduleType.ONE_TIME:
        return today == item.anchor_date
    if item.workdays_only and not is_workday:
        return False  # 稼働日でない回は出さない(前後へずらさない)
    if item.schedule_type is ScheduleType.DAILY and item.interval == 1:
        return True  # 間隔1の毎日は基準日を使わない
    # それ以外は基準日から数える。基準日より前の日は対象外とする
    if today < item.anchor_date:
        return False
    days = (today - item.anchor_date).days
    if item.schedule_type is ScheduleType.DAILY:
        return days % item.interval == 0
    if item.schedule_type is ScheduleType.WEEKLY:
        return days % (7 * item.interval) == 0
    if _month_diff(item.anchor_date, today) % item.interval != 0:
        return False
    if item.nth_weekday is not None:
        return today == nth_weekday_of_month(today.year, today.month, item.nth_weekday.nth, item.nth_weekday.weekday)
    return today.day == _clamped_day(item.anchor_date.day, today)


NEXT_DUE_SEARCH_DAYS = 366 * 9  # 99か月おきでも次の対象日が見つかる範囲


def next_due_dates(
    item: TodoItem, start: date, count: int, is_workday: Callable[[date], bool] | None = None
) -> list[date]:
    """`start`(当日を含む)以降の対象日を、近い順に最大`count`件返す(編集フォームの確認表示用)。

    `is_workday`が`None`なら、全ての日を稼働日として扱う。
    """
    result: list[date] = []
    for offset in range(NEXT_DUE_SEARCH_DAYS):
        day = start + timedelta(days=offset)
        if is_due_today(item, day, is_workday(day) if is_workday is not None else True):
            result.append(day)
            if len(result) == count:
                break
    return result


def validate_schedule_interval(
    schedule_type: ScheduleType, interval: int, nth_weekday: NthWeekday | None
) -> str | None:
    """繰り返しの間隔・第N曜日を検証する。問題があれば警告文、無ければ`None`。"""
    if not 1 <= interval <= MAX_SCHEDULE_INTERVAL:
        return f"間隔は1〜{MAX_SCHEDULE_INTERVAL}の整数にしてください"
    if interval != 1 and schedule_type not in REPEATING_SCHEDULES:
        return "間隔は繰り返し(毎日・週次・月次)のアイテムだけに設定できます"
    if nth_weekday is not None:
        if schedule_type is not ScheduleType.MONTHLY:
            return "第N曜日は月次のアイテムだけに設定できます"
        if not _nth_weekday_is_valid(nth_weekday):
            return "第N曜日の指定が正しくありません"
    return None
