# 開発者向け情報

エンドユーザー向けの説明は [README.md](../README.md) を参照。ここには開発時にしか使わない情報のみをまとめる。

## テスト・型チェック

```bash
uv run pytest --cov=todoapp   # テスト + カバレッジ
uv run mypy src test           # 型チェック(strict)
```

## モジュール構成

```
src/todoapp/
├── domain/        # NiceGUIに依存しないドメインロジック
│   ├── models.py            # TodoItem(完了日・グループ・難易度・区切りの色・繰り返しの間隔interval/NthWeekdayを含む。見積りの付け忘れ判定needs_estimate()も)・Category・Group・LinkTemplate・ItemLink(URL組み立てresolve_link_url()・検証)・ExecutionRecord(手動記録・割り込みinterrupt_kind・from_interrupt)・is_done()/is_due_today()/DoneFilter等
│   ├── service.py           # TodoService(実行・完了・集計・GAP・グループ・難易度・割り込み・繰り返しの設定等のユースケース)
│   ├── undo.py              # Undo/Redoの履歴(Snapshot・UndoHistory。編集系の操作を50件まで)
│   ├── estimate_suggestion.py # 日ごとの実績から本日の見積りの推奨値(直近5回の中央値を5分単位に丸める)を求める純粋関数
│   ├── record_layout.py     # 作業ログの時間編集の吸着ロジック(1分単位・隣接記録の境界へ密着)の純粋関数
│   └── work_summary.py      # 稼働集計の純粋関数(稼働日判定・期間検証・稼働日数/合計/残業時間/見積りGAPの集計)
├── repository/     # JSON永続化(json_repository.py: todos.json / config_repository.py: config.json / holiday_repository.py: holidays.json・祝日CSV取得 / alive_repository.py: alive.json・実行中の生存時刻)
├── ui/              # NiceGUI画面
│   ├── carry_over_dialog.py     # 繰越先(日数後・日付)を選ぶダイアログ(`Shift+R`)
│   ├── carry_over_proposal_dialog.py # 前日までの未完了を今日へ繰り越すか提案するダイアログ(起動時・日付変更時)
│   ├── settings_dialog.py       # 設定ダイアログ(`o`キー。標準労働時間・残業時間の目標・スリープ検知・見積り超過の音・繰越の提案・前後のタスクの表示範囲)
│   ├── item_links.py            # 一覧のリンクアイコン(1件は直接、2件以上はメニューで開く。webbrowser.open)
│   ├── link_rows_editor.py      # アイテム編集フォームのリンク欄(テンプレートの置換項目ごとの入力欄)
│   ├── link_template_dialog.py  # リンクテンプレートの管理ダイアログ(`u`キー)
│   ├── main_view.py             # メインパネル(一覧・完了状態の絞り込み・新規登録・テーマFAB・実行中フローティング表示)
│   ├── list_view.py             # 編集一覧
│   ├── log_view.py              # 作業ログ(実行順/カテゴリ別・日付切り替え)
│   ├── date_nav.py              # 表示日を切り替える◀・日付入力・▶の行(作業ログ・集計画面)
│   ├── shift_seconds.py         # 時分で表示し、Shiftを押している間だけ秒まで表示する部品(作業ログ・集計画面)
│   ├── manual_record_dialog.py  # 実行記録の手動追加フォーム(実行履歴カレンダーの+ボタン)
│   ├── record_timeline_dialog.py # 作業ログの時間編集(日表示カレンダー上のドラッグ&ドロップ)
│   ├── calendar_view.py         # 実行履歴のカレンダー表示(当日/週/月、FullCalendar)
│   ├── vendor/fullcalendar/     # FullCalendarのベンダリング(NiceGUI公式exampleを元に、ドラッグ&ドロップの通知・祝日ツールチップ・密着ガイド線などを追加。`lib/ja.global.min.js`は日本語locale)
│   ├── category_summary_dialog.py # 集計画面(カテゴリ別/アイテム別/グループ別/難易度別/割り込み別/稼働集計、円グラフ・GAP)
│   ├── work_summary_panel.py    # 集計画面の稼働集計タブ(月/期間・残業時間・日別グラフ・稼働日の選択)
│   ├── category_*.py            # カテゴリ一覧/編集/種別入力/選択の各ダイアログ
│   ├── group_*.py               # グループ一覧/編集/選択/作成の各ダイアログと、選択の検索(group_pick_filter.py)・名前の検証(group_name_check.py)
│   ├── interrupt_dialog.py      # 割り込みの割り振りダイアログ(`i`キーで終了時・作業ログの`割り振り`)
│   ├── end_date_dialog.py       # 繰り返しアイテムの終了日を選ぶダイアログ(編集一覧の`終了日`列)
│   ├── workday_dialog.py        # 稼働日の設定画面(`w`キー。曜日の既定・カレンダー・期間でまとめて設定・変更した日の一覧)
│   ├── table_layout.py          # 表をウィンドウ幅に収めるCSS(編集一覧・カテゴリ一覧・グループ一覧)
│   ├── selection_ring.py        # 選択中を示す枠線のCSS(カーソル・色見本。ライトは黒・ダークは白)
│   ├── divider_style.py         # 区切り行の見た目のCSS(メインパネルの行・編集フォームの見本)
│   ├── alert_sound.py           # 見積り超過の音(macOSのafplay)
│   ├── edit_dialog.py           # アイテム編集フォーム
│   ├── record_edit_dialog.py    # 記録編集フォーム
│   ├── help_dialog.py           # キー操作ヘルプ
│   ├── confirm_dialog.py        # 共通の削除確認ダイアログ
│   ├── keyboard.py              # グローバルキー操作の振り分け(SHORTCUT_KEYSもここ)
│   ├── js_handlers.py           # クライアント側(JS)で処理するイベントハンドラの文字列
│   ├── dialog_base.py           # ダイアログ共通(DialogMixin)
│   └── app_state.py / formatting.py
└── main.py          # エントリーポイント(画面・ダイアログの組み立て、警告音対策のJS)
```

テストは`test/`配下に`src/todoapp/`と同じ構成(`domain`・`repository`・`ui`)で置く。画面テストで「N分前」の記録を作るときは、0時台に日をまたがないよう`test/ui/harness.py`の`minutes_ago()`を使う。UI部品は、NiceGUIに依存しない純粋関数(系列データの組み立て・色や書式の計算など)に切り出してテストする。

## 保存先ファイル

| ファイル | 内容 |
|---|---|
| `~/.todoapp/todos.json` | アイテム(完了日・リンク・グループ・難易度・区切りの色・繰り返しの間隔を含む)・実行記録・カテゴリ・グループ・リンクテンプレート・日ごとの見積り履歴・稼働日の上書き(スキーマ`version` 3。任意項目の追加では上げない) |
| `~/.todoapp/config.json` | テーマ設定(`auto`/`light`/`dark`)・週次カレンダーの週の開始曜日・標準労働時間・スリープ検知・見積り超過の音・繰越の提案・前後のタスクの表示範囲・割り込みの種類(`interrupt_kinds`) |
| `~/.todoapp/holidays.json` | 祝日データのキャッシュ(内閣府CSVから取得) |
| `~/.todoapp/alive.json` | 実行中の最後に動作していた時刻(約2秒ごとに更新。再起動時の停止時刻に使う) |

## キー操作を追加するとき

1. `ui/keyboard.py`の`KeyboardController`に処理を追加する
2. `ui/keyboard.py`の`SHORTCUT_KEYS`にそのキーを追加する(`main.py`がこれをJSへ埋め込み、フォーカスが無い間のキーを`preventDefault()`する。漏れると、ネイティブウィンドウ(WKWebView)でシステム警告音が鳴る。`test/ui/test_keyboard.py`が単一文字キーの登録漏れを検出する)
3. `ui/help_dialog.py`のキー一覧と、`README.md`のキー操作表、`CLAUDE.md`の仕様を更新する

## 規約

- `.claude/RULE.md` を参照
