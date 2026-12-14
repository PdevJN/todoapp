"""`Shift`を押している間だけ秒まで表示する部品。"""

from nicegui import ui
from nicegui.testing import User

from test.ui.harness import AppEnv, make_item, make_record, minutes_ago, press, select_tab, shows
from todoapp.domain.models import Group, ScheduleType


def _texts(user: User, css_class: str) -> list[str]:
    return [
        e.text for e in user.find(ui.label).elements if isinstance(e, ui.label) and css_class in e.classes
    ]


async def _open_summary(app_user: User) -> None:
    await app_user.open("/")
    await press(app_user, "T", shift=True)
    await shows(app_user, "集計画面")


async def test_category_tab_shows_hhmm_and_keeps_seconds_for_shift(app_user: User, app_env: AppEnv) -> None:
    item = make_item("設計")
    app_env.seed(items=[item], records=[make_record(item, minutes_ago(90.5), minutes_ago(0))])
    await _open_summary(app_user)

    assert "01:31" in _texts(app_user, "time-short")  # 90分30秒は四捨五入して91分
    assert "01:30:30" in _texts(app_user, "time-full")
    await shows(app_user, "合計")


async def test_item_tab_shows_today_estimate_on_a_second_line(app_user: User, app_env: AppEnv) -> None:
    from datetime import date

    item = make_item("設計", estimate_hours=3.0, today_estimate_hours=1.5, today_estimate_date=date.today())
    app_env.seed(items=[item])
    await _open_summary(app_user)
    select_tab(app_user, "アイテム別")

    await shows(app_user, "本日 01:30")
    assert "03:00" in _texts(app_user, "time-short")


async def test_group_tab_moves_the_counts_into_the_tooltip(app_user: User, app_env: AppEnv) -> None:
    group = Group(name="テスト設計")
    app_env.seed(
        items=[
            make_item("ログイン画面", ScheduleType.ONE_TIME, estimate_hours=2.0, group_id=group.id),
            make_item("一覧画面", ScheduleType.ONE_TIME, group_id=group.id),
        ],
        groups=[group],
    )
    await _open_summary(app_user)
    select_tab(app_user, "グループ別")

    assert "02:00" in _texts(app_user, "time-short")
    assert not [t for t in _texts(app_user, "time-short") if "見積りなし" in t]
    await shows(app_user, "見積りなし 1件")  # ツールチップ


async def test_summary_dialog_is_wider_and_fits_the_window(app_user: User, app_env: AppEnv) -> None:
    app_env.seed()
    await _open_summary(app_user)

    [card] = app_user.find(marker="summary-card").elements
    assert card.style.get("width") == "44rem"
    assert card.style.get("max-width") == "calc(100vw - 2rem)"
