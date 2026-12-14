"""時間を通常は時分(HH:MM)で表示し、`Shift`を押している間だけ秒まで(HH:MM:SS)表示する部品。

両方の表記を持たせ、`body`の`shift-held`クラスでCSSだけで切り替える(サーバー往復なし)。
ウィンドウが非アクティブになったら解除する。作業ログの`実行順`と集計画面で使う。
"""

from __future__ import annotations

from nicegui import ui

SHIFT_SECONDS_CSS = """
.time-short { display: inline; }
.time-full { display: none; }
body.shift-held .time-full { display: inline; }
body.shift-held .time-short { display: none; }
"""

SHIFT_SECONDS_SCRIPT = (
    "<script>(() => {"
    "const set = (on) => document.body.classList.toggle('shift-held', on);"
    "document.addEventListener('keydown', (e) => { if (e.key === 'Shift') set(true); });"
    "document.addEventListener('keyup', (e) => { if (e.key === 'Shift') set(false); });"
    "window.addEventListener('blur', () => set(false));"
    "})();</script>"
)


def install() -> None:
    """画面(ページ)ごとに1回だけ呼ぶ。"""
    ui.add_css(SHIFT_SECONDS_CSS)
    ui.add_body_html(SHIFT_SECONDS_SCRIPT)


def time_pair(short: str, full: str) -> None:
    """今の描画先に、時分の表記と秒までの表記の2つのラベルを置く。"""
    ui.label(short).classes("time-short")
    ui.label(full).classes("time-full")
