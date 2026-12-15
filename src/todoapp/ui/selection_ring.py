"""選択中を示す枠線(割り振り・グループ選択のカーソル、カラーの色見本)。

Tailwindの黒い枠(ring-とblackのクラス)はダークで背景に埋もれて見えないため、ライトは黒・ダークは白の枠線にする
(ダークは`body--dark`を起点にする)。使う画面は`build()`で`ui.add_css(SELECTION_RING_CSS)`を呼ぶ。
"""

SELECTION_RING_CLASS = "selection-ring"
SELECTION_RING_CSS = """
.selection-ring { outline: 2px solid #000000; outline-offset: 1px; }
body.body--dark .selection-ring { outline-color: #ffffff; }
"""
