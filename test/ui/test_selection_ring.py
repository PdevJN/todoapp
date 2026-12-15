"""選択中を示す枠線(カーソル・色見本)がダークでも見えること。"""

from pathlib import Path

from todoapp.ui import selection_ring
from todoapp.ui.selection_ring import SELECTION_RING_CLASS, SELECTION_RING_CSS

UI_DIR = Path(selection_ring.__file__).parent


def test_css_switches_the_ring_color_for_dark() -> None:
    assert f".{SELECTION_RING_CLASS} {{" in SELECTION_RING_CSS
    assert f"body.body--dark .{SELECTION_RING_CLASS}" in SELECTION_RING_CSS


def test_no_ui_module_uses_the_black_only_ring() -> None:
    offenders = [path.name for path in UI_DIR.glob("*.py") if "ring-black" in path.read_text(encoding="utf-8")]

    assert offenders == []
