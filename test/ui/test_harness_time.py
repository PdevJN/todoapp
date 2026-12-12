"""`minutes_ago`が、0時台でも本日の0:00より前(前日)にならないこと。"""

from datetime import datetime

import pytest

from test.ui import harness


class _FixedNow(datetime):
    fixed = datetime(2026, 12, 13, 0, 3, 20, 500)

    @classmethod
    def now(cls, tz: object = None) -> "_FixedNow":
        return cls.fixed  # type: ignore[return-value]


def test_minutes_ago_does_not_cross_midnight(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(harness, "datetime", _FixedNow)

    assert harness.minutes_ago(60) == datetime(2026, 12, 13, 0, 0, 0)  # 0:03の1時間前は前日だが、0:00に切り上げる
    assert harness.minutes_ago(1) == datetime(2026, 12, 13, 0, 2, 20)  # 収まる場合は秒未満を切り捨てて引くだけ
