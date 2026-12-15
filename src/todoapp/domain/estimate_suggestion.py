"""実績からの本日の見積りの提案。アイテムの日ごとの実績(新しい順)から推奨値を求める純粋関数。"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

SUGGESTION_SAMPLE_COUNT = 5  # 直近何回の実績を使うか
SUGGESTION_ROUND_SECONDS = 5 * 60  # 推奨値の丸めの単位(最低値も兼ねる)


class EstimateSuggestion(NamedTuple):
    seconds: int  # 5分単位に丸めた推奨値
    samples: list[tuple[date, float]]  # 使った日と実績(秒)。新しい順


def suggest_today_estimate(daily_actuals: Sequence[tuple[date, float]]) -> EstimateSuggestion | None:
    """新しい順の日ごとの実績から、0秒の日を除いた直近5回の中央値を5分単位に四捨五入して返す。

    ちょうど半分は切り上げ(`round()`の偶数丸めは使わない)、最低5分。実績が1回も無ければ`None`。
    """
    samples = [(day, seconds) for day, seconds in daily_actuals if seconds > 0][:SUGGESTION_SAMPLE_COUNT]
    if not samples:
        return None
    median = statistics.median(seconds for _, seconds in samples)
    rounded = math.floor(median / SUGGESTION_ROUND_SECONDS + 0.5) * SUGGESTION_ROUND_SECONDS
    return EstimateSuggestion(max(int(rounded), SUGGESTION_ROUND_SECONDS), samples)
