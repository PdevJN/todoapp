from __future__ import annotations

from nicegui import ui

from todoapp.ui.dialog_base import DialogMixin

_SHORTCUTS: list[tuple[str, str]] = [
    ("最下部入力欄 + Enter", "アイテム(カテゴリ一覧では新しいカテゴリ)の新規登録"),
    ("最下部入力欄 + Shift+Enter", "登録直後にカテゴリ選択(カテゴリ一覧では種別入力)を続けて表示"),
    ("Enter / ダブルクリック", "選択中アイテムの実行・停止トグル"),
    ("クリック", "アイテム・記録・カテゴリの選択"),
    ("↑ / ↓ (j / k)", "アイテム・記録・カテゴリの選択を前後に切り替え"),
    ("Cmd/Ctrl + クリック", "選択の個別トグル(複数選択)"),
    ("Shift + クリック", "選択の範囲選択"),
    ("Cmd/Ctrl + A", "表示中の一覧を全選択"),
    ("Cmd/Ctrl + Z", "直前の編集操作(アイテム・カテゴリ・リンクテンプレート)を取り消す(メイン画面・編集一覧・カテゴリ一覧)"),
    ("Shift + Cmd/Ctrl + Z / Ctrl + Y", "取り消した操作をやり直す"),
    ("DEL / Backspace", "選択中のアイテム・記録・カテゴリを削除"),
    ("e", "選択中のアイテム・記録・カテゴリの編集フォーム表示"),
    ("d", "選択中アイテムの完了/未完了の切り替え(メイン画面・編集一覧。上部のトグルで未完了のみ・すべて・完了のみを切り替え)"),
    ("Shift + S", "選択中の繰り返し(毎日・週次・月次)アイテムのその日だけのスキップ/解除(メイン画面・編集一覧。上部のトグルのスキップのみで確認)"),
    ("Shift+R", "選択中の当日アイテムを、ダイアログで指定した日数後・日付へ繰越(`r`と同じ対象。メイン画面・編集一覧。過去日の表示でも使える)"),
    ("r", "選択中の当日アイテムの繰越(未完了で見積りが残っているものを、基準日が過去なら今日へ、今日なら翌日へ移す。メイン画面・編集一覧。過去日の表示でも使える)"),
    ("c", "選択中アイテムの実行キャンセル"),
    ("l", "作業ログ表示(◀▶・日付入力・表示中の←/→(稼働日のみ。Shift付きは全日)で過去の日も表示。上部のトグルで実行順・カテゴリ別を切り替え。カテゴリにマウスオーバーで当日のタスクを表示、ボタンで経過時間をコピー)"),
    ("Shift + L", "実行履歴のカレンダー表示(当日/週/月。+で記録を手動追加、手動記録の右クリックでカテゴリ変更)"),
    ("← / →", "メインパネルの表示日を前後の稼働日へ移動(土日祝・稼働日の格子でオフにした日は飛ばす)。作業ログ表示中は作業ログの表示日"),
    ("Shift + ← / →", "表示日を前日・翌日へ1日ずつ移動(未稼働日も含む。今日以外は閲覧用で、実行・`c`・`d`は無効)。`◀`/`▶`はShiftを押しながらクリックでも同様"),
    ("g", "カテゴリ一覧表示(メイン画面のみ)"),
    ("Shift + G", "グループ一覧表示(メイン画面のみ。グループの追加・編集・削除・並び替えと、見積り・累積・残りの合計を確認)"),
    ("Shift + T", "集計画面表示(メイン画面・編集一覧)"),
    ("o", "設定ダイアログ表示(メイン画面のみ。標準労働時間・残業時間の目標・スリープ検知・見積り超過の音・前後のタスクの表示範囲を設定)"),
    ("u", "リンクテンプレートの管理ダイアログ表示(メイン画面のみ。置換項目{名前}を含むURL雛形を登録)"),
    ("ESC", "選択解除。未選択ならメイン画面⇔編集一覧の切り替え、またはダイアログを閉じる"),
]


class HelpDialog(DialogMixin):
    def build(self) -> None:
        with ui.dialog() as self.dialog, ui.card().classes("w-[32rem] gap-2"):
            ui.label("キー操作ヘルプ").classes("text-lg font-bold")
            with ui.column().classes("w-full gap-1"):
                for keys, description in _SHORTCUTS:
                    with ui.row().classes("w-full items-start gap-3 flex-nowrap"):
                        ui.label(keys).classes("font-mono text-sm whitespace-nowrap shrink-0 w-52")
                        ui.label(description).classes("text-sm text-gray-600")
            ui.button("閉じる", on_click=self.dialog.close).props("flat").classes("self-end")

    def open(self) -> None:
        self.dialog.open()
