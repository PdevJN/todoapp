import json
from pathlib import Path

import pytest

from todoapp.repository.config_repository import (
    AppConfig,
    ConfigRepository,
    Theme,
    dark_mode_value_to_theme,
    theme_to_dark_mode_value,
)


def test_load_returns_auto_theme_by_default_when_file_missing(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    config = repository.load()
    assert config == AppConfig(theme="auto")


def test_save_then_load_roundtrips_theme(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    repository.save(AppConfig(theme="dark"))

    loaded = repository.load()

    assert loaded == AppConfig(theme="dark")


def test_load_falls_back_to_auto_for_unknown_theme_value(tmp_path: Path) -> None:
    # 同値分析: スキーマ外の不正な値(異常系)は「auto」に丸められる
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"theme": "unknown"}), encoding="utf-8")
    repository = ConfigRepository(path=path)

    assert repository.load() == AppConfig(theme="auto")


def test_load_falls_back_to_auto_when_theme_key_is_missing(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({}), encoding="utf-8")
    repository = ConfigRepository(path=path)

    assert repository.load() == AppConfig(theme="auto")


def test_load_returns_sunday_week_start_by_default_when_file_missing(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    assert repository.load().week_start == "sunday"


def test_save_then_load_roundtrips_week_start(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    repository.save(AppConfig(theme="auto", week_start="monday"))

    loaded = repository.load()

    assert loaded == AppConfig(theme="auto", week_start="monday")


def test_load_falls_back_to_sunday_for_unknown_week_start_value(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"week_start": "unknown"}), encoding="utf-8")
    repository = ConfigRepository(path=path)

    assert repository.load().week_start == "sunday"


def test_save_preserves_both_theme_and_week_start_together(tmp_path: Path) -> None:
    # テーマ・週の開始曜日いずれか一方だけを変更して保存しても、
    # もう一方の設定を消してしまわないことを確認する
    repository = ConfigRepository(path=tmp_path / "config.json")
    repository.save(AppConfig(theme="dark", week_start="monday"))

    loaded = repository.load()

    assert loaded == AppConfig(theme="dark", week_start="monday")


def test_load_returns_eight_hours_standard_work_hours_by_default(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    assert repository.load().standard_work_hours == 8.0

    path = tmp_path / "legacy.json"
    path.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    assert ConfigRepository(path=path).load().standard_work_hours == 8.0


def test_save_then_load_roundtrips_standard_work_hours(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    repository.save(AppConfig(standard_work_hours=7.5))

    assert repository.load().standard_work_hours == 7.5


def test_load_falls_back_to_default_for_invalid_standard_work_hours(tmp_path: Path) -> None:
    # 同値分析: 数値以外・0以下・真偽値(異常系)は既定の8.0に丸められる
    for invalid in ("8", 0, -1, None, True):
        path = tmp_path / "config.json"
        path.write_text(json.dumps({"standard_work_hours": invalid}), encoding="utf-8")
        assert ConfigRepository(path=path).load().standard_work_hours == 8.0


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("light", "light"), ("dark", "dark"), ("auto", "auto"), ("", "auto"), (None, "auto"), (1, "auto")],
)
def test_load_parses_theme_equivalence_classes(tmp_path: Path, raw: object, expected: str) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"theme": raw}), encoding="utf-8")

    assert ConfigRepository(path=path).load().theme == expected


@pytest.mark.parametrize(
    ("theme", "dark_mode"),
    [("light", False), ("dark", True), ("auto", None)],
)
def test_theme_and_dark_mode_value_convert_both_ways(theme: Theme, dark_mode: bool | None) -> None:
    assert theme_to_dark_mode_value(theme) is dark_mode
    assert dark_mode_value_to_theme(dark_mode) == theme


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(0.1, 0.1), (24, 24.0), (8, 8.0), (0, 8.0), (-0.1, 8.0), ("8", 8.0), (None, 8.0), (True, 8.0), (False, 8.0)],
)
def test_load_standard_work_hours_boundaries(tmp_path: Path, raw: object, expected: float) -> None:
    # 0以下は既定値、0より大きい最小側の値と整数はそのまま採用する。真偽値は数値として扱わない
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"standard_work_hours": raw}), encoding="utf-8")

    assert ConfigRepository(path=path).load().standard_work_hours == expected


def test_load_returns_defaults_and_quarantines_when_corrupt(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{broken", encoding="utf-8")

    config = ConfigRepository(path=path).load()

    assert config == AppConfig()
    assert list(tmp_path.glob("config.json.corrupt-*"))


def test_suspend_detection_is_disabled_by_default(tmp_path: Path) -> None:
    assert ConfigRepository(path=tmp_path / "config.json").load().suspend_detection is False
    assert AppConfig().suspend_detection is False


def test_save_then_load_roundtrips_suspend_detection(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    repository.save(AppConfig(suspend_detection=True))

    assert repository.load().suspend_detection is True


def test_load_falls_back_to_disabled_for_invalid_suspend_detection(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    invalid_values: list[object] = ["true", 1, None, [], {}]
    for invalid in invalid_values:
        path.write_text(json.dumps({"suspend_detection": invalid}), encoding="utf-8")
        assert ConfigRepository(path=path).load().suspend_detection is False


def test_overtime_target_hours_defaults_to_twenty(tmp_path: Path) -> None:
    assert ConfigRepository(path=tmp_path / "config.json").load().overtime_target_hours == 20.0


def test_save_then_load_roundtrips_overtime_target_hours(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    repository.save(AppConfig(overtime_target_hours=30.5))

    assert repository.load().overtime_target_hours == 30.5


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(0, 0.0), (20, 20.0), (744, 744.0), (744.1, 20.0), (-0.1, 20.0), ("30", 20.0), (None, 20.0), (True, 20.0)],
)
def test_load_overtime_target_hours_boundaries(tmp_path: Path, raw: object, expected: float) -> None:
    # 0は「残業なし」を目標にする有効な値。範囲外・数値以外・真偽値は既定値に戻す
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"overtime_target_hours": raw}), encoding="utf-8")

    assert ConfigRepository(path=path).load().overtime_target_hours == expected


def test_over_estimate_sound_is_enabled_by_default(tmp_path: Path) -> None:
    assert ConfigRepository(path=tmp_path / "config.json").load().over_estimate_sound is True
    assert AppConfig().over_estimate_sound is True


def test_save_then_load_roundtrips_over_estimate_sound(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    repository.save(AppConfig(over_estimate_sound=False))

    assert repository.load().over_estimate_sound is False


def test_load_falls_back_to_enabled_for_invalid_over_estimate_sound(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    invalid: object
    for invalid in ("no", 0, None, []):
        path.write_text(json.dumps({"over_estimate_sound": invalid}), encoding="utf-8")
        assert ConfigRepository(path=path).load().over_estimate_sound is True


def test_nearby_task_minutes_defaults_to_30(tmp_path: Path) -> None:
    assert ConfigRepository(path=tmp_path / "config.json").load().nearby_task_minutes == 30
    assert AppConfig().nearby_task_minutes == 30


def test_save_then_load_roundtrips_nearby_task_minutes_including_zero(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    for minutes in (0, 45, 1440):
        repository.save(AppConfig(nearby_task_minutes=minutes))
        assert repository.load().nearby_task_minutes == minutes


def test_load_falls_back_to_30_for_invalid_nearby_task_minutes(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    for invalid in (-1, 1441, 1.5, "30", True, None):
        path.write_text(json.dumps({"nearby_task_minutes": invalid}), encoding="utf-8")
        assert ConfigRepository(path=path).load().nearby_task_minutes == 30


def test_interrupt_kinds_default_and_round_trip(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    assert repository.load().interrupt_kinds == ["会議", "仕事", "調整", "会話"]

    repository.save(AppConfig(interrupt_kinds=["会議", "電話"]))

    assert repository.load().interrupt_kinds == ["会議", "電話"]


def test_invalid_interrupt_kinds_fall_back_to_default(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    invalid: object
    for invalid in ("会議", [], [""], ["a", 3], ["a", "a"], None, 5):
        path.write_text(json.dumps({"interrupt_kinds": invalid}), encoding="utf-8")
        assert ConfigRepository(path=path).load().interrupt_kinds == ["会議", "仕事", "調整", "会話"]


def test_carry_over_proposal_is_enabled_by_default_and_roundtrips(tmp_path: Path) -> None:
    repository = ConfigRepository(path=tmp_path / "config.json")
    assert repository.load().carry_over_proposal is True
    repository.save(AppConfig(carry_over_proposal=False))
    assert repository.load().carry_over_proposal is False


def test_load_falls_back_to_enabled_for_invalid_carry_over_proposal(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    invalid: object
    for invalid in ("no", 0, None, []):
        path.write_text(json.dumps({"carry_over_proposal": invalid}), encoding="utf-8")
        assert ConfigRepository(path=path).load().carry_over_proposal is True


def test_break_rule_defaults_and_roundtrips(tmp_path: Path) -> None:
    from todoapp.domain.models import DEFAULT_BREAK_RULE, BreakRule

    repository = ConfigRepository(path=tmp_path / "config.json")
    assert repository.load().break_rule == DEFAULT_BREAK_RULE
    rule = BreakRule(5.5, 9.0, 30, 90)
    repository.save(AppConfig(break_rule=rule))
    assert repository.load().break_rule == rule


def test_load_falls_back_to_default_break_rule_for_invalid_values(tmp_path: Path) -> None:
    from todoapp.domain.models import DEFAULT_BREAK_RULE

    path = tmp_path / "config.json"
    valid = {
        "break_short_threshold_hours": 5,
        "break_long_threshold_hours": 9,
        "break_short_minutes": 30,
        "break_long_minutes": 60,
    }
    cases: list[dict[str, object]] = [
        {**valid, "break_short_threshold_hours": 10},  # 基準1 > 基準2
        {**valid, "break_long_minutes": 20},  # 休みの大小が逆
        {**valid, "break_short_minutes": 1.5},  # 分は整数
        {**valid, "break_long_threshold_hours": True},
        {**valid, "break_long_threshold_hours": 25},
        {k: v for k, v in valid.items() if k != "break_short_minutes"},  # 欠け
    ]
    for raw in cases:
        path.write_text(json.dumps(raw), encoding="utf-8")
        assert ConfigRepository(path=path).load().break_rule == DEFAULT_BREAK_RULE
