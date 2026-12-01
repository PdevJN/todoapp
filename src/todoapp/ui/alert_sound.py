from __future__ import annotations

import subprocess
import sys

_MACOS_SOUND = "/System/Library/Sounds/Glass.aiff"


def play_alert_sound() -> None:
    """通知音を鳴らす(macOSのみ。待たずに戻り、失敗しても何もしない)。

    サーバー側で鳴らすため、ネイティブ・ブラウザのどちらの表示でも、ブラウザの自動再生の制限を受けない。
    """
    if sys.platform != "darwin":
        return
    try:
        subprocess.Popen(["afplay", _MACOS_SOUND], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
