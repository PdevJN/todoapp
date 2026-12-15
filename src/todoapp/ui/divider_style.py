"""区切り行(背景色つき)の見た目。メインパネルの行と、編集フォームの見本で共通にする。"""

from todoapp.domain.models import divider_rgb, divider_text_color

DIVIDER_CLASS = "todo-divider"
# 区切り行(背景色つき)は、選んだ色をライトでは明るめ・ダークでは暗めの半透明にし、文字色もテーマに合わせる。
# 灰色の文字・枠だけのバッジにも行の文字色を使う
DIVIDER_CSS = """
.todo-divider { background-color: rgba(var(--divider-rgb), 0.6); color: var(--divider-text-light); }
body.body--dark .todo-divider {
    background-color: rgba(var(--divider-rgb), 0.85);
    color: var(--divider-text-dark);
    outline: 1px solid rgba(255, 255, 255, 0.35);
}
/* ダークの選択色(main.pyの`body.body--dark .bg-blue-50`、!important)が区切りの色を青で上書きしないよう、区切りの色を保つ。
   選択は背景ではなく、明るい青の太い枠で示す(1pxの枠(primary)は薄い白枠に紛れるため) */
body.body--dark .todo-divider.bg-blue-50 { background-color: rgba(var(--divider-rgb), 0.85) !important; }
body.body--dark .todo-divider.border-primary { outline: 2px solid #90caf9; outline-offset: 1px; }
.todo-divider > .text-gray-400, .todo-divider > .text-gray-500, .todo-divider > .text-gray-600,
.todo-divider > .text-primary, .todo-divider .q-badge--outline { color: inherit !important; }
"""


def divider_style(color: str) -> str:
    """区切りの色(`#RRGGBB`)から、`DIVIDER_CSS`が使うCSS変数(色・ライト/ダークの文字色)を作る。"""
    return (
        f"--divider-rgb: {divider_rgb(color)};"
        f" --divider-text-light: {divider_text_color(color, 0.6)};"
        f" --divider-text-dark: {divider_text_color(color, 0.85, (30, 30, 30))}"
    )
