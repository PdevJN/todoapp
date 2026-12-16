# 作業状況メモ

最終更新: 2026-12-16(2026-12-14〜16時点: PR #85〜#105を`develop`へマージ済み(下記「直近の作業(2026-12-14〜16)」)。2026-12-13時点: 見積りなしバッジをPR #81、終了予定時刻をPR #83、区切り行とカテゴリのコピー除外をPR #76、繰り返しの間隔と第N曜日をPR #77、0時台に失敗するテストの修正をPR #78、付け替え済み割り込みの再割り振りをPR #79で`develop`へマージ済み。2026-12-12時点: グループ機能をPR #69・階層化をPR #70・カレンダー空き枠のダブルクリックをPR #71・グループ名の`/`区切り作成をPR #72・残課題をPR #73・難易度をPR #74・割り込みタスクをPR #75で`develop`へマージ済み。2026-12-11時点: 繰り返しアイテムの終了日をPR #67で`develop`へマージ済み。2026-12-01時点: 作業ログの時刻表示をPR #61、見積り超過の通知と音をPR #62、`Shift+R`の繰越ダイアログをPR #63、実行記録追加のタスク選択と前後ラベルをPR #64、未稼働日を飛ばす日付移動をPR #65で`develop`へマージ済み。2026-11-19時点: 手動追加の時刻の自動補正をPR #60で`develop`へマージ済み。2026-11-12時点: ドラッグできない不具合の修正をPR #56、有効期限切れカテゴリの扱いをPR #57、カテゴリ一覧・編集一覧の表の幅の調整をPR #58で`develop`へマージ済み。2026-11-09時点: `稼働集計`の直近3か月の表を追加(PR #54)。NiceGUI 4.0.0・httpx2への更新をPR #52で`develop`へマージ済み。2026-10-28時点: 実行記録の手動追加をPR #51で`develop`へマージ済み。2026-10-25時点: faviconの設定をPR #50で`develop`へマージ済み。2026-10-24時点: 起動オプション`--mode`をPR #48で`develop`へマージ済み。2026-10-22時点: 新規登録の基準日修正をPR #39、Undo/RedoをPR #40、Undoの見送りMinor対応をPR #42、作業ログの日付切り替えをPR #44、稼働集計をPR #46で`develop`へマージ済み。それ以前は下記「直近の作業(2026-10-21)」以降を参照。`main`へのPRはユーザーの指示があるまで作らない)

## 現在のブランチ

`develop`(`origin/develop`と同期・作業ツリーはクリーン)。featureブランチは残っていない(マージ済みのローカルブランチは削除済み)。

## 直近の作業(2026-12-14〜16)

すべて`develop`へマージ済み(pytest 1491件・mypy通過、GUIはユーザーが手動確認済み)。仕様は`CLAUDE.md`の各節に記載。確認用のデモデータ(`~/todoapp-demo-home`)は2026-12-15に削除済みで、残っていない。

- PR #85・#98・#101 実績からの本日の見積りの提案: 編集フォームの`本日の見積り`の下に、直近5回の日ごとの実績の中央値(5分単位)を`反映`ボタン付きで表示。#101で見送り分(区切り・`未定`から通常に戻すと出る・30秒未満は`1分未満`・日跨ぎは開始日の終わりまで・不要import)を修正
- PR #86・#87・#88 表示の修正: グループ割り当てダイアログのダーク表示と行の縮み、ダークで選択した区切り行の色、ヘルプの長いキーの重なり
- PR #89・#90 繰り返しアイテムの`稼働日だけ表示`(`TodoItem.workdays_only`)
- PR #91 編集一覧の`基準日`列のクリックで基準日を変更。間隔1の`毎日`は基準日の絞り込みで消えない
- PR #92・#93 稼働日の設定画面(`w`キー)と稼働する曜日の既定(`workweek`)
- PR #94〜#97 集計画面の見直し: グループの残りは見積りのあるアイテムだけで数える、各タブの集計範囲の表示、時分表示(`Shift`で秒)、日付の移動とグループ別・難易度別の絞り込み
- PR #99 メインパネルの区切り行を余白を詰めた帯にし、名前と時間(とスキップのバッジ)だけを出す
- PR #100 実行履歴カレンダーの背景を`is_workday()`で塗る(祝日は緑・日曜はピンク・土曜は青・その他の休みはグレー。稼働日にした土日祝は無色。曜日の見出しは塗らない)
- PR #102 繰越先を次の稼働日に(`r`は基準日が今日なら次の稼働日、過去なら休日でも今日。`Shift+R`の初期値も次の稼働日。`TodoService.carry_over_next_day()`)
- PR #103 設定ダイアログ(`o`)で割り込みの種類を編集(追加・削除・名前変更・並び替え。1〜10件・20文字・予約名`未分類`不可)。名前を変えると既存の記録も揃える(`rename_interrupt_kinds()`)
- PR #104 ダークで見えなかった選択中の枠線(割り込みのカーソル・色見本)を共通クラス`selection-ring`(`ui/selection_ring.py`)に統一
- PR #105 編集フォームに、メインパネルと同じ見た目の区切り行の見本を表示(区切り行のCSSは`ui/divider_style.py`へ共通化)
- 要望・検討候補(未着手、2026-12-16時点):
  - 日ごとに戻る見積り → `feature/daily-estimate`で`毎回の見積り`として実装済み(未マージ)
  - 編集フォームの見積り欄の整理: `見積り`・`毎回の見積り`・`本日の見積り`の3つが並び、入力が煩雑に見える(ユーザーの指摘、2026-12-16)。1つの欄に寄せる・切り替え式にするなどを検討
  - 終了予定の休憩のしきい値(6時間・8時間、45分・60分)を設定で変えられるようにする
  - 週の開始曜日の設定化(下の`未実施・今後の検討事項`の保留分)
  - 稼働集計の週表示に、その週のアイテム別・カテゴリ別の見積りと実績を出す(どの作業が膨らんだかを見直すため。週表示の検討時にユーザーが別の要望とした、2026-12-16)
  - 稼働集計の週表示の日別の表で、非稼働日の行を既定では隠し、`option`(Alt)キーを押すたびに表示/非表示を切り替える(押している間だけではなく、押すごとに固定で切り替わるトグル。週表示の確認時のユーザーの要望、2026-12-17)

## 直近の作業(2026-12-12〜13)

すべて`develop`へマージ済み(pytest 1305件・mypy通過、GUIはユーザーが手動確認済み)。仕様は`CLAUDE.md`の各節、設計・計画は`docs/superpowers/specs`・`plans`に記載。

- PR #69〜#73 グループ: アイテムを1つのグループへ(`Shift+G`一覧・`a`割り当て・集計の`グループ別`)。`Group.parent_id`で最大3段(`GROUP_MAX_DEPTH`)、親の合計は子孫を含む。グループ名の入力欄は`親 / 子 / 孫`の`/`区切りで階層をまとめて作成(`parse_group_path()`・`add_group_path()`)。実行履歴カレンダーの空き枠のダブルクリックで手動記録の追加フォーム(PR #71)
- PR #74 難易度: `易`・`中`・`難`(水色・薄緑・赤)。編集フォーム・バッジ・編集一覧の絞り込み・集計の`難易度別`タブ
- PR #75 割り込み: `i`で開始/終了、終了時に割り振りダイアログ(種類+カテゴリ、または予定タスクへ付け替え)。`ExecutionRecord.interrupt_kind`。集計の`割り込み別`タブ。種類は`config.json`の`interrupt_kinds`(設定ダイアログでの編集はPR #103)
- PR #76 区切り: `TodoItem.divider_color`(`#RRGGBB`)で、昼食・移動などを背景色で表示(ライト・ダークでテーマ別に調整)。見積り・難易度は持たない。カテゴリに`経過時間のコピーに含めない`設定(`Category.exclude_from_copy`)
- PR #77 繰り返しの間隔: `TodoItem.interval`(N日/N週/Nか月おき)と`月次`の第N曜日(`NthWeekday`)。判定は`is_due_today()`、`次の対象日`を編集フォームとバッジのマウスオーバーに表示
- PR #78 0時台に「N分前」の記録が日をまたいで失敗するテストを修正(`harness.minutes_ago()`)
- PR #79 付け替えた割り込み記録に`from_interrupt`の印を残し、作業ログの`割り振り`から別のアイテム・種類へ振り分け直せる(印を付ける前に付け替えた記録は対象外)
- PR #81 見積りなしバッジ: 見積り・有効な`本日の見積り`とも未設定のアイテムに、メインパネルと編集一覧の`アイテム名`列で`見積りなし`(オレンジの枠線)を表示。判定は`needs_estimate()`(完了・スキップ・区切り・`未定`・終了日経過は対象外)。メインパネルは表示日基準だが、`本日の見積り`は実際の今日だけ有効なため、別の日の表示でも設定済みなら出さない。タスクシュート(見積り・ログ・ルーチン)との比較から着想。残る候補: 終業予定時刻(現在時刻+残り見積り)の表示、ログからの見積り見直しの導線
- PR #83 終了予定時刻: メインパネルの`残り 5時間`ラベルの隣に`終了予定 18:30`(日またぎは`翌01:00`)。`TodoService.projected_end()`・`format_projected_end()`・`required_break_seconds()`。残りの作業は`本日の見積り − 本日の実行時間`だけで数え、通常の見積りは全期間の累積で今日中に終わる量と限らないため使わない。今日すでに実行して止めたアイテムは実績優先で残り0(実行中のみ見積りの残りを数える)。休憩(区切り・コピー除外カテゴリ)は、作業の合計が6時間1秒〜8時間で45分、8時間1秒以上で60分の最低時間に足りない分だけを足す(休憩のアイテムが無い日も足す)。`本日の見積り`が無い未完了があれば`-(本日の見積りなし)`。タスクシュートの候補(終業予定時刻)を実装。残る候補: ログからの見積り・ルーチン見直しの導線。設定でのしきい値変更は未対応。教訓: ツールチップの文言(`通常`など)が画面テストの文字検索に当たる
- 2026-12-13時点の要望・検討候補は、上の「直近の作業(2026-12-14〜16)」で対応済み・整理済み

## 直近の作業(2026-12-11)

`develop`へマージ済み(pytest 969件、GUIはユーザーが手動確認済み)。

- PR #67 `feature/schedule-end-date`: `毎日`・`週次`・`月次`に任意の`終了日`(`end_date`)。終了日の翌日以降はメインパネルに表示しない(記録は残り、延ばす・消すと再開)。判定は`has_ended()`、検証は`validate_end_date()`。編集一覧の`終了日`列のクリック(`ui/end_date_dialog.py`)と編集フォームで変更、`TodoService.set_item_end_date()`(Undo対象)。任意項目のためスキーマ`version`は上げない
- 検討候補(未着手): 繰り返しタスクの通常の見積りは全期間累積と比べる「全体予算」で日ごとに戻らない。「毎日1時間」のような日ごとに戻る見積りは別機能として提案のみ

## 直近の作業(2026-12-01)

すべて`develop`へマージ済み(pytest 950件パス・mypy(`src`)通過、GUIはユーザーが手動確認済み)。

- PR #61 `feature/log-time-compact`: 作業ログ`実行順`の時刻を通常`HH:MM`表示にし、マウスオーバーまたは`Shift`押下中は秒まで表示。ダイアログ幅を35remに(`カテゴリ別`は32rem)。狭い窓では時刻を2段目へ折り返す(左側の最小幅12rem)
- PR #62 `feature/over-estimate-alert`: 実行中のアイテムが見積り(通常・本日の見積り)を超えた瞬間に警告通知と音(`afplay`、サーバー側、`ui/alert_sound.py`)。超過状態での開始・別アイテムへの切替は通知しない。設定`見積り超過の音`(既定有効、`over_estimate_sound`)
- PR #63 `feature/carry-over-dialog`: `Shift+R`で繰越先を日数後(0〜365)または日付で指定するダイアログ(`ui/carry_over_dialog.py`)。繰越できるものが無ければ開かず警告。`TodoService.carry_over(..., target)`・`carry_over_candidates()`
- PR #64 `feature/manual-record-task-select`: 実行記録の追加で、その日の実施済みタスク名のセレクトと、開始の直前・終了の直後のタスクのラベル(クリックで入力)。範囲は設定`前後のタスクの表示範囲`(既定30分、0で非表示、`nearby_task_minutes`)。`executed_task_names()`・`record_before()`・`record_after()`
- PR #65 `feature/skip-non-workdays`: `←`/`→`・`◀`/`▶`は前後の稼働日へ移動(メインパネル・作業ログ)、`Shift`付きは全日。`TodoService.next_workday()`。作業ログの既存テストは曜日に依存しないよう前後の日を稼働日に固定した
- 注意: `ui.button`の`on_click`は`Shift`等の修飾キーを取れないため、`.on("click", handler, args=["shiftKey"])`を使う(`e.args`はdict)
- 動作確認用に`~/.todoapp`へ追記した`【検証】`のテストデータは削除済み。バックアップ(`~/.todoapp.bak-20261201*`)も2026-12-03に削除済み

## 直近の作業(2026-11-19)

- PR #60 `feature/manual-record-snap`: 実行記録の手動追加で、`開始時刻`・`終了時刻`が既存の記録と重なる場合に境界の時刻へ自動で補正する(入力時と`追加`時。補正後は再度の`追加`で確定)。`domain/record_layout.py`の`snap_start_out()`・`snap_end_out()`・`fit_to_gap()`。仕様は`CLAUDE.md`の「実行履歴(カレンダー)」に記載

## 直近の作業(2026-11-12)

すべて`develop`へマージ済み(pytest 886件パス・mypy(`src`)通過、GUIはユーザーが手動確認済み)。

- PR #56 `fix/drag-start-and-table-html-id`: ドラッグできない不具合を2つ修正した
  - 編集一覧・カテゴリ一覧: NiceGUI 4.0.0で要素のDOM IDが`c<id>`から`ng-<id>`に変わり(PR #52以降)、`sortable_table.js`が`"c" + tableId`と決め打ちして表を見つけられず、SortableJSが一度も付いていなかった。Python側から`table.html_id`を渡す形にした
  - メインパネル・一覧: `delay: 150`中に動くとドラッグ開始が取り消される。SafariとWKWebViewでは`touchStartThreshold`が4へ上書きされ、`devicePixelRatio`で割られて実質2pxだった。`forceFallback: true`と`touchStartThreshold: 10`で約10pxのブレを許容する。押した位置・選択状態は無関係(診断ログで確認)
- PR #57 `feature/hide-expired-categories`: 有効期限切れのカテゴリを、選択肢(`カテゴリを選択`・編集フォーム・手動記録の追加・`カテゴリを変更`)から隠した(現在の割り当て済みだけ残す。`TodoService.selectable_categories()`)。`❗️`のマウスオーバーでチップ表示。作業ログの`カテゴリ別`は、表示日に記録が無い期限切れカテゴリを出さず(コピーにも含めない)、`実行順`は記録をそのまま表示して`❗️`を付ける。仕様は`CLAUDE.md`のカテゴリ機能・作業ログに記載
- PR #58 `fix/category-list-layout`: カテゴリ一覧・編集一覧の表がネイティブ(幅620px)で外枠より広くなり横スクロールが出ていた。`table-layout: fixed`を内側の`<table>`にCSSで指定した(QTableの`table-style`は外枠に付くため効かない)。共通部品は`ui/table_layout.py`(`FIT_TABLE_CSS`・`fixed_width()`)。長い文字は`...`で省略しチップで全文表示。カテゴリ一覧のカテゴリ名のチップは「カテゴリ」と「本日のタスク」の2区画に分けた
- 注意: 自動テストは`reorder`イベントの擬似送信方式のため、DOM IDの変更やCSSの効き方は検出できない。表のレイアウトを変えたときは、ネイティブ(既定幅620px)で実機確認する。ポートが8001で起動したときは別のインスタンスが動いているので、1つにして確認する(`todos.json`を互いに上書きするため)

## 直近の作業(2026-11-09)

- PR #54 `feature/recent-months-summary`: `稼働集計`タブに`直近3か月の稼働`の表を追加した(`develop`へマージ済み、pytest 871件パス・mypy通過、GUI確認はユーザーが実施済み)
  - 基準は表示中の月(`月`表示)または`期間`の終了日で、その月より前の3か月(基準の月は含めない)。表示を切り替えると連動する。月ごとの稼働日数・合計・実績・残業時間と、`平均`・`最大`・`最小`の行。`domain/work_summary.py`の`recent_complete_months()`・`recent_months_stats()`、`ui/work_summary_panel.py`の`_render_recent_months()`
  - 残業時間がマイナスの月は`00:00`表示にしてマウスオーバーで実際の値を出す。`平均`・`最大`・`最小`も0として計算(同値は古い月)。上部の数字・月別の内訳・通算は従来どおりマイナス表示
  - 基準が今日を含む月以降になると`(途中)`付きの過不足時間になる。仕様は`CLAUDE.md`の「稼働集計」に記載
  - 確認用のテストデータは、`HOME`を差し替えたコピー(`~/.todoapp`のコピー)に8〜10月の記録を足して起動した(実データは触らない)。作業用コピーは削除済み

- PR #52 `feature/nicegui-4`: NiceGUIを4.0.0へ、`httpx`を`httpx2`へ更新した(`develop`へマージ済み、pytest 861件パス・mypy strict通過、GUI確認はユーザーが実施済み)
  - `pyproject.toml`を`nicegui>=4.0.0`・`httpx2>=2.12.0`に変更。NiceGUI 4が`httpx2`に依存するため。`httpx`・`httpcore`は環境と`uv.lock`から削除済み。`import httpx2`へ置換したのは`main.py`・`repository/holiday_repository.py`・`test/repository/test_holiday_repository.py`
  - NiceGUI 4で`ui.input`の`on_change`の型が`ValueChangeEventArguments[str]`固定になったため、`main_view.py`・`log_view.py`・`work_summary_panel.py`の日付入力ハンドラの注釈を`[str | None]`から`[str]`へ修正(本体は`not e.value`で空判定しており挙動は不変)
  - 祝日CSVの実取得(`httpx2`経由)は、テストではモックのみだが、ユーザーが実機で確認済み

## 直近の作業(2026-10-28)

- PR #51 `feature/manual-record`: 実行履歴カレンダーの`+`ボタンから、アイテムを持たない記録を手動追加できるようにした(`develop`へマージ済み、pytest 861件パス、GUI確認はユーザーが実施済み)
  - 薄い赤で表示、作業ログの`実行順`に`手動`の印、カテゴリ別・種別別・`アイテム別`・稼働集計に反映。手動記録の右クリックでカテゴリ変更。`ExecutionRecord.manual`・`category_id`を持ち、`item_id`は`manual:<記録ID>`の合成キー。カテゴリの解決は`TodoService.category_for_record()`に集約。追加・カテゴリ変更はUndo対象外
  - 右クリックメニューは、QMenuの`show(evt)`に座標を渡しても位置が決まらないため、クリック位置へ動かす大きさ0の`position: fixed`要素を親にして`open()`する方式(`ui/calendar_view.py`)
  - 範囲外: 手動記録の名前変更、複数日にまたがる記録、作業ログ画面からの追加。設計書・実装計画は`docs/superpowers/specs/`・`plans/`の`2026-10-28-manual-record`

## 直近の作業(2026-10-25)

- PR #50 `feature/favicon`: `ui.run()`にfaviconを設定した(`develop`へマージ済み、GUI確認はユーザーが実施済み)
  - 青い角丸にチェックマークのSVG(`ui/static/favicon.svg`)を`main.py`の`FAVICON_PATH`で渡す。`native`・`web`共通。`test/test_main.py`に存在確認テストを追加

## 直近の作業(2026-10-24)

- PR #48 `feature/launch-mode`: 起動オプション`--mode {native,web}`(既定`native`)と`--port`を追加(`develop`へマージ済み、pytest 828件パス・mypy通過、GUI確認はユーザーが実施済み)
  - `main.py`の`parse_args()`・`run_options()`で起動方法ごとの`ui.run()`引数を決める。`web`は`native=False, show=True`。`--port`省略時は`web`が8080、`native`は空きポート
  - `both`(ネイティブ+ブラウザ)は設けない。`native`でもサーバーは起動していてブラウザからアクセスできるため(ユーザー判断)
  - `README.md`の起動方法を更新

## 直近の作業(2026-10-22)

- PR #39 `fix/new-item-anchor-view-date`: 翌日以降を表示中に新規アイテムを登録すると基準日が今日になり、表示中の一覧に出なかった問題を修正した(`develop`へマージ済み)。`main_view.py`の`_add_item`で基準日を表示日(`view_date`)にした(過去日の表示中も同様)。`CLAUDE.md`の記述も更新
- PR #40 `feature/undo-redo`: アイテム・カテゴリ・リンクテンプレートの編集系操作のUndo/Redo(`develop`へマージ済み、pytest 736件パス・mypy通過、GUI確認はユーザーが実施済み)
  - `Cmd/Ctrl+Z`で取り消し、`Shift+Cmd/Ctrl+Z`または`Ctrl+Y`でやり直し。メイン画面・編集一覧・カテゴリ一覧で有効(カテゴリ一覧の上に別のダイアログが重なっている間と、それ以外のダイアログ表示中は無効)。実行後に`元に戻しました: 〇〇`などを通知し、履歴が空なら警告
  - スナップショット方式。`domain/undo.py`の`Snapshot`(`items`・`categories`・`link_templates`)と`UndoHistory`(取り消し・やり直しとも50件、メモリのみ)、`domain/service.py`の`@undoable("操作名")`デコレータと`undo()`/`redo()`。変化のない操作は積まず、入れ子の呼び出しは一番外側の1件だけを積む。編集系のメソッドを追加するときはこのデコレータを付ける
  - 対象外は、実行の開始/停止/キャンセルと実行記録の編集・削除(時間計測は実時間なので巻き戻さない)。復元後は存在するアイテムの記録名をアイテム名に揃え、実行中のアイテムが無い・完了・スキップ・`未定`になった場合は記録を残して停止する(最終レビューの指摘を修正)
  - キーは`e.key == "KeyZ"`のように`code`で判定。`SHORTCUT_KEYS`には追加せず、`main.py`のJSで入力欄にフォーカスが無いときだけ`preventDefault()`する。取り消し後は`AppState.prune_selection()`で存在しない選択を外す
  - 仕様は`CLAUDE.md`の「Undo/Redo」、設計書・実装計画は`docs/superpowers/specs/`・`plans/`に記載
- PR #42 `fix/undo-minor-followups`: PR #40の見送りMinorのうち2件に対応した(`develop`へマージ済み、pytest 741件パス・mypy通過、GUI確認はユーザーが実施済み)
  - `TodoService.undo_group(label)`で複数の編集を1件のUndoにまとめる(`@undoable`も内部で使用)。アイテム編集フォームの保存(名前・スケジュール・見積り・カテゴリ・リンク)を`Cmd+Z`1回で戻せる
  - アイテム削除後に`selected_item_id`と編集一覧の表の選択も解除する(Undoで戻した行だけがチェック済みになるのを防ぐ。メインパネルで削除済みのアイテムが選択中のまま残る問題も解消)
- PR #44 `feature/log-view-date-nav`: 作業ログ画面の見直し(`develop`へマージ済み、pytest 752件パス・mypy通過、GUI確認はユーザーが実施済み)
  - タイトルを`本日の作業ログ`から`作業ログ`に変更。上部に`◀`・日付入力・`▶`(曜日付き)を置き、過去の日の記録を表示できる。作業ログの表示中は`←`/`→`キーでも前日・翌日へ移動できる(修飾キー付きは対象外。`Shift+←/→`は従来どおりメインパネル専用)
  - `実行順`・`カテゴリ別`(合計・ツールチップ・経過時間のコピー)とも表示日で表示・集計。表示日は`LogView`が持ち、開くたびに当日から始まり保存しない(メインパネルの表示日とは連動しない)。`カテゴリ別`の毎秒更新は当日表示中のみ。過去日でも選択・削除・カレンダー編集は使える
  - 記録が無い日は`この日の記録はありません`。`keyboard.py`に`shift_log_date`を追加。仕様は`CLAUDE.md`の「作業ログ」に記載。ブレインストーミングはbounded(チャット内の短い設計)で進めた
- PR #46 `feature/work-summary`: 集計画面に`稼働集計`タブを追加(`develop`へマージ済み、pytest 824件パス・mypy通過、GUI確認はユーザーが実施済み)
  - 月または指定期間の`稼働日数`・`合計`(稼働日数×標準労働時間)・`実績`・`残業時間`・`見積り`・`見積りGAP`を数字と日別グラフ(見積り・実績の棒、GAPの折れ線)で表示。`残業時間 = 実績 − 今日以前の稼働日数×標準労働時間`(月の途中でも目標と比べられるよう、未来の稼働日は引かない)。終わっていない期間(終了日が今日より後)は`過不足時間`と表示。期間指定では月別の内訳と通算(通算は色なし)を表示
  - 稼働日は平日(土日・祝日を除く)が既定。`稼働日を選ぶ`の格子で日ごとに切り替え、既定と違う日だけ`workday_overrides`に保存(Undo対象外)。日ごとの`本日の見積り`は`estimate_history`に記録(Undo対象)。スキーマ`version`を3に上げ、`MIGRATIONS[2]`で移行(導入日の有効な見積りは履歴へ)
  - 設定に`残業時間の目標`(既定20時間、0〜744)を追加。残業時間の文字色は目標を上回ると赤、そうでなければ緑(ちょうどは含まない)
  - 実装は`domain/work_summary.py`(純粋関数)、`TodoService.work_summary()`・`set_workday()`、`ui/work_summary_panel.py`(`WorkSummaryPanel`)。仕様は`CLAUDE.md`の「稼働集計」、設計書・実装計画は`docs/superpowers/specs|plans/2026-10-22-work-summary*`
  - 稼働日の格子が下端でクリップされて押せない不具合は、`tab_panels`が縮められて内容が隠れていたのが原因。`flex-none`で縮めず、ダイアログ側をスクロールさせて修正
  - 全体レビュー(opus)のImportant1件(変更の無い保存でUndoの履歴が積まれる)を修正。見送りMinor: 期間入力が1文字ごとに反映され警告が連続する / 不正な期間を入れても入力欄が元に戻らない / 日のボタンを押すたびに格子全体を作り直す
  - 進め方: ブレインストーミング→設計書→実装計画→Native実行→別セッション(opus)の全体レビュー
- 見送りのMinor(残り): 何も変えずに保存しても履歴が積まれることがある(毎日・未定の基準日更新と期限切れの本日見積りの整理は実際にデータが変わるため現状のまま。基準日を更新しないと`未定`→`当日`変更時に古い基準日が出る) / ボタンにフォーカスがあると`Cmd+Z`が効かない(既存ショートカットと同じ制約) / AZERTY配列で効かない / 画面をまたぐ履歴の同期(スコープ外)
- 検証用のテストデータ: `HOME`を差し替えて起動すると実データ(`~/.todoapp`)に触れずに確認できる(生成スクリプトはセッションのscratchpad内のため、リポジトリには含めない)
- PR #38（docs）: 作業状況メモへのPR #35〜#37の反映を`develop`へマージ済み
- 進め方: ブレインストーミング→設計書→実装計画→Native実行(superpowers)。最終レビューは別セッション(opus)による全体レビューで、Important 3件を修正した
- 注意: 全体テスト中に日付が跨ぐと`test_midnight_rollover`など数件が一時的に失敗する(再実行で全件パス)

## 直近の作業(2026-10-21)

- PR #37 `feature/carry-over`: 未完了で見積りが残っている`当日`アイテムを、`r`キーで次の日へ繰り越せるようにした(`develop`へマージ済み、pytest 695件パス・mypy通過、GUI確認はユーザーが実施済み)
  - 対象は`当日`・未完了・見積り設定済みで残りが0より大きい・基準日が今日以前。判定は`domain/models.py`の`can_carry_over()`に集約。繰越先は`carry_over_target()`(基準日が過去なら今日、今日なら翌日)
  - 基準日を移すだけで見積りと累積が続くため、残りの完了時間は変わらない。初回の元の基準日を`TodoItem.carried_from`に記録し、メインパネル・編集一覧に`繰越 MM/DD〜`バッジを表示。実行中は停止し、`本日の見積り`は引き継がない。過去日の表示でも使える
  - `TodoService.carry_over(item_ids, today)`が繰り越したidを返す。UIは`main.py`の`carry_over_selected_items()`で、対象が無ければ警告、メインパネルでは選択を解除する。スキーマ`version`は据え置き
  - 仕様は`CLAUDE.md`の「繰越」、設計書・実装計画は`docs/superpowers/specs/`・`plans/`に記載
- 未対応(別扱い): `当日`アイテムの基準日を翌日へ変えても、`本日の見積り`の有効日は保存日のままで翌日に無効になる。繰越で代替できるため見送り
- 進め方: ブレインストーミング→設計書→実装計画→Native実行(superpowers)。コミットはユーザー確認後に1つにまとめた。最終レビューは自己レビュー(作成者本人のため弱い)

## 直近の作業(2026-10-19)

- PR #34 `feature/item-links`: アイテムに複数のリンクを設定できるようにした(`develop`へマージ済み、pytest 668件パス・mypy通過、GUI確認はユーザーが実施済み)
  - リンクテンプレート(`LinkTemplate`): URL雛形の`{名前}`(半角英数字と`_`、1〜5個)を値で置換する。`u`キー(メイン画面のみ)の専用ダイアログ(`ui/link_template_dialog.py`)で追加・編集・削除。使われているテンプレートの削除は確認のうえ、そのリンクもアイテムから削除する
  - アイテムのリンク(`ItemLink`): `表示名`(省略可。省略時は置換後のURLを表示、60文字超は`…`)・`テンプレート`(未使用ならURLを直接入力)・`URLまたは置換項目の値`。編集フォームのリンク欄(`ui/link_rows_editor.py`)は、選んだテンプレートの置換項目ごとに入力欄を出す
  - メインパネル・編集一覧のアイテム名の隣にリンクアイコン(`ui/item_links.py`)。1件はクリックで直接、2件以上はメニューで選び、`webbrowser.open()`で既定のブラウザを開く。メニューは`dense`+小さめの文字。未入力のリンクは`(未入力)`表示で、クリックすると警告
  - URL組み立ては`domain/models.py`の`resolve_link_url()`に集約(`http(s)`以外・未入力・削除済みテンプレートは開かない)。URL雛形・直接入力のURLはASCIIのみ(全角の`｛｝`は専用の警告)。値はURLエンコードし、組み立てたURLは2000文字以内
  - 保存データのスキーマを`version` 2にし、`MIGRATIONS[1]`で`link_templates`と`links`を補う(移行前は`todos.json.v1.bak`)
  - 仕様は`CLAUDE.md`の「リンク機能」・「入力規則」、設計書・実装計画は`docs/superpowers/specs/`・`plans/`に記載
- PR #35・#36（docs）: 作業状況メモへのPR #34の反映、READMEのリンク機能の説明（`u`キーのテンプレート・複数の置換項目・表示名の省略）と保存先の表の更新、不要なローカルブランチ3つの削除を`develop`へマージ済み
- 進め方: ブレインストーミング→設計書→実装計画→inline実行(superpowers)。コミットは規約どおりユーザー確認後に1つにまとめた。最終レビューはsubagentを使わない自己レビュー(作成者本人のため弱い)

## 直近の作業(2026-10-15〜16)

- PR #31 `feature/suspend-detection-option`: スリープ検知を設定でオプション化し、正常終了時に実行中の記録を停止するようにした
  - 設定ダイアログ(`o`)に`スリープ検知`を追加し`config.json`へ保存(既定は無効)。無効のときはタイマーが止まっても実行を止めず、スリープ中の時間も作業時間に含む。日跨ぎの分割は設定に関わらず行う
  - 正常終了時は、実行中の記録を終了時点で停止する(0:00を跨ぐ場合は日ごとに分割)。強制終了・クラッシュは従来どおり次回起動時に復旧する
  - 仕様は`CLAUDE.md`の「実行と時間計測」・「設定」に記載
- PR #32 `feature/view-date-weekday`: メインパネルの日付入力の右隣に、表示日の曜日を`(月)`の形式で表示する
  - `ui/formatting.py`の`format_weekday()`。`◀`/`▶`・`Shift+←/→`・日付入力の直接変更・日跨ぎの追従のいずれでも`_on_view_date_change()`で更新する
  - 仕様は`CLAUDE.md`の「完了」(表示日の切り替え)に記載。pytest 600件パス、mypy通過。GUI確認はユーザーが実施済み
- 調査(対応なし): 日付の前後切り替えでフローティング表示の`残り時間`が`0:00:00`に落ちるとの報告。コード上は表示日の影響を受けず、画面テストでも診断ログを入れた手動確認でも再現せず、調査を打ち切った。再発したら、見積りの種類(通常/本日の見積り)と1秒後に戻るかを確認したうえで診断ログから再開する
- 調査(継続): スリープ無しで実行中アイテムが停止する現象は、未再現・原因不明のまま(`~/.claude/projects/-Users-jun-Documents-opt-work-todoapp/memory/`の`investigation-unexpected-stop`を参照)

## 直近の作業(2026-10-14)

- PR #20 `feature/undecided-schedule`: 実行日が決まっていないタスクを`未定`スケジュール(`ScheduleType.UNDECIDED`)として設定できるようにした
  - メインパネルには出さず(`is_due_today()`が常に`False`)、`編集一覧`でだけ見える。基準日は使わず、編集フォームでは基準日の欄を隠す。編集一覧の基準日の絞り込みでは除外せず、基準日列は`-`
  - 完了(`is_done()`)は`当日`と同じく永続的。項目名`実行の曜日`は`スケジュール`に改名
  - 仕様は`CLAUDE.md`の「アイテムとスケジュール」に記載。pytest 553件パス、mypy通過
- PR #22 `feature/log-category-hhmm`: 作業ログ`カテゴリ別`の合計時間を`HH:MM`表示にした(`ui/formatting.py`の`format_hhmm()`。秒は30秒で繰り上げる四捨五入)
  - `経過時間をコピー`も`HH:MM`。表示が`00:00`になる(記録が無い、または30秒未満の)カテゴリは、並びがずれないよう空行にする。全て空行ならボタンを無効にする
  - ツールチップのタスクごとの時間は丸めず`HH:MM:SS`のまま。`実行順`表示と集計画面は変更なし
  - 仕様は`CLAUDE.md`の「作業ログ」に記載。pytest 559件パス、mypy通過
- PR #24 `feature/main-work-balance`: メインパネルの日付切り替え(`▶`)の右隣に、標準労働時間から表示日の`本日の見積り`合計を引いた`残り 5時間`/`超過 1時間`(赤字)を表示
  - 表示日の実行対象アイテムに有効な`本日の見積り`が無ければ非表示。計算は編集フォームと同じ(完了済みを含み、通常の見積りは含めない)。ツールチップに計算式
  - `MainView`に`get_standard_work_hours`を追加(`main.py`で`config.standard_work_hours`を渡す)。`MainView._update_work_balance()`が`render()`の中で更新する
  - 仕様は`CLAUDE.md`の「見積り」に記載。pytest 562件パス、mypy通過
- PR #26 `feature/skip-item`: 繰り返し(`毎日`・`週次`・`月次`)のアイテムを`Shift+S`でその日だけスキップ/解除できるようにした
  - `TodoItem.skip_date`と`is_skipped()`(`domain/models.py`)、`TodoService.set_skipped()`・`toggle_skipped()`。翌日は自動で解除。完了とは両立せず、実行中なら停止する。`当日`・`未定`は対象外(警告)
  - メインパネルのトグルに`スキップのみ`を追加(`DoneFilter.SKIPPED`)。`未完了のみ`(既定)はスキップ済みを隠し、`すべて`・`スキップのみ`ではグレー+`スキップ`バッジ(編集一覧も同様)
  - スキップ中のアイテムの`本日の見積り`は、残り時間の合計(編集フォーム・メインパネルのラベル)から除外。集計画面・作業ログは変更なし
  - 仕様は`CLAUDE.md`の「スキップ」に記載。pytest 580件パス、mypy通過
- PR #28 `feature/table-drag-reorder`: 編集一覧とカテゴリ一覧の行をドラッグ&ドロップで並び替えられるようにした(メインパネルは対応済み)
  - 自作要素`ui/vendor/sortable_table/`(`ui.table`の行にSortableJS)。ドロップした行はいったん元の位置へ戻し、サーバー側で並び替えて再描画する。遅延150msで選択と干渉せず、チェックボックスと固定行からはドラッグしない
  - 編集一覧は`move_item_to()`、カテゴリ一覧は新規の`TodoService.move_category_to()`。カテゴリ一覧の先頭`未定`行は固定(`ListView`は`refresh_all`を受け取る)
  - 実際のドラッグは自動テストで再現できず、ドロップのイベントを疑似的に送って検証。GUI確認はユーザーが実施済み
- PR #29 `fix/log-category-overflow`: 作業ログのカテゴリ名が長いと見切れる不具合を修正。原因はダイアログ幅固定(`w-[32rem]`)に対し、`実行順`のカテゴリバッジが`shrink-0`で省略されず時刻側を押し出していたこと
  - `実行順`はバッジに`max-w-[7rem] truncate`+全文ツールチップ。`カテゴリ別`はカテゴリ名・PRJコードを省略し、合計時間は`shrink-0`、全文はツールチップ先頭に表示
  - pytest 588件パス、mypy通過
- 以前の作業(入力規則PR #18、長いアイテム名の表示PR #19)もマージ済み。詳細は`~/.claude/projects/-Users-jun-Documents-opt-work-todoapp/memory/`の作業記録を参照

## 未対応・見送り

- `test/`配下のmypyエラー9件(`Element.text`など、`nicegui`更新の影響と思われる)は`develop`でも同じで、別件として未対応(`mypy src`は通る)
- 既存データは読み込み時に検証しない。メインパネルの新規入力欄は一行のまま
- `main`へのPR(develop→main)は指示待ち

## これまでの作業

CLAUDE.mdの機能仕様(TODOリスト表示・タイマー計測・キー操作)に基づき、コア機能のMVP実装を完了した。`develop`ブランチとの差分は以下5コミット:

1. `chore`: srcレイアウトへの再構成とnicegui依存の追加(RULE.md準拠のディレクトリ構成整備)
2. `feat`: TODOドメインモデル(`TodoItem`/`ExecutionRecord`/`TodoService`)とJSON永続化リポジトリを追加(NiceGUI非依存、独自JSONファイル永続化を採用)
3. `feat`: NiceGUIによるUI層(メイン画面/編集フォーム/編集一覧/ログ画面/キーボード操作)とpywebviewによるネイティブウィンドウ化を実装
4. `docs`: README整備
5. `fix`: 編集一覧の「残りの完了時間」が実質変化しない表示不具合を修正(時間の丸め誤差が原因。HH:MM:SS形式に変更し、定期再描画も追加)

## モジュール構成

```
src/todoapp/
├── domain/        # NiceGUI非依存のドメインロジック(models.py, service.py)
├── repository/     # JSON永続化(~/.todoapp/todos.json)
├── ui/              # NiceGUI画面(main_view/edit_dialog/list_view/log_view/keyboard/app_state/formatting)
└── main.py          # エントリーポイント(pywebviewネイティブウィンドウ)
```

## 動作確認状況

- `uv run pytest --cov=todoapp` : 22件全パス
- `uv run mypy src test` : strict型チェック通過
- `uv run todoapp`を実機で起動し、ネイティブウィンドウの表示・アイテム追加・実行計測・編集一覧の表示を目視確認済み(画面2/セカンダリモニターでのスクリーンショットで確認。ユーザーの個人的な画面を写さないよう`screencapture -x -D2`を使用すること)

## 今回(2026-08-30 再開分)の作業

- 実機でのキー操作確認を実施しようとしたが、`ui.keyboard`(NiceGUI)は入力欄/select/button/textareaがフォーカスされている間はグローバルキー(`e`/`c`/`l`/`ESC`/`Enter`)を無視する仕様であり、AppleScript(System Events)からの合成クリックでは確実にフォーカスを外せず自動化検証が不安定だったため、ユーザーによる手動検証に切り替えた
- ユーザーの手動検証で発見: 新規アイテム登録時、日本語IME変換確定のEnterでもアイテムが登録されてしまう不具合を報告受領
  - 原因: `main_view.py`の`ui.input.on("keydown.enter", self._add_item)`がVueの`withKeys`(`event.key === 'Enter'`のみ判定)を使っており、IME変換確定時のEnterキーダウンでも`isComposing`を無視して発火していた
  - 修正: `js_handler`で`event.isComposing`および`event.keyCode === 229`をチェックし、IME変換中のEnterはサーバーに送信しない(`emit`しない)ように変更(`src/todoapp/ui/main_view.py`)
  - ユーザーが実機で再現しないことを確認済み
  - 修正前に発生した重複データ(「新規アイテム」2件)は、ユーザーの指示で当面`~/.todoapp/todos.json`に残したまま運用中

- 編集一覧(`list_view.py`)に「実行の曜日」「基準日」列を追加(基準日はMM/DD表記)。列増加でネイティブウィンドウ幅(480px)から溢れたため、`main.py`のウィンドウ幅を620pxに拡大
- ユーザーの手動検証で発見: 編集一覧でテーブルの行をクリックしても選択されず(QTableは既定でチェックボックスクリックでしか`selection`イベントが発火しない)、その結果一度もメインパネルで選択していない状態だと編集一覧で`e`キーを押しても何も表示されない不具合を報告受領
  - 修正: `self.table.on("rowClick", self._on_row_click, ...)`を追加し、行のどこをクリックしても`state.selected_item_id`と`table.selected`(チェックボックス見た目)の両方を更新するようにした(`list_view.py`)
  - ユーザーが実機で選択・`e`キーとも動作することを確認済み
- ユーザー要望により、編集一覧の「実行の曜日」列を削除し、代わりにメインパネルと同じ`q-badge outline`スタイルでアイテム名の右にスケジュール種別を併記するよう変更(QTableの`body-cell-name`スロットをカスタムテンプレートで上書き)。ユーザー確認済み

- ユーザー要望により「本日の作業ログ」画面に、記録の選択・編集・削除機能を追加
  - `ExecutionRecord`(`domain/models.py`)にUUID採番の`id`フィールドを追加(既存データとの後方互換のため`from_dict`は`id`欠落時に新規採番)
  - `TodoService`(`domain/service.py`)に`edit_record(record_id, *, start_time, end_time)`と`delete_record(record_id)`を追加
  - `AppState`(`ui/app_state.py`)に`selected_record_id`とその選択メソッドを追加(アイテム選択とは独立)
  - `LogView`(`ui/log_view.py`)の各記録行をクリックで選択・ハイライトできるようにし、新規`RecordEditDialog`(`ui/record_edit_dialog.py`)で開始時刻・終了時刻の編集と記録の削除ができるようにした
  - `KeyboardController`(`ui/keyboard.py`)の`e`キー処理を拡張し、作業ログが開いていて記録が選択されている場合はアイテム編集ではなく記録編集ダイアログを開くよう分岐
  - ドメイン層のテストを追加(`test/domain/test_service.py`の`edit_record`/`delete_record`、`test/domain/test_models.py`の`id`ラウンドトリップ・後方互換)。`uv run pytest` 26件全パス、`uv run mypy src test`通過
  - ユーザーの手動検証で選択ハイライトが薄いとの指摘を受け`bg-blue-50`→`bg-blue-200`に強調。また時刻入力を`ui.input(type=time)`から`ui.time_input`(ピッカー付き、`with-seconds`で秒まで選択可)に変更
  - ユーザー確認済み。コミット済み(`a658443`)

- ユーザー要望により「カテゴリ」機能を追加(計画は`/Users/jun/.claude/plans/tranquil-petting-squirrel.md`に保存、EnterPlanMode経由で要件を事前確認)。要件確認事項:
  - 「種別」はカテゴリ自身が持つ自由入力の分類項目(選択式ではない)
  - 新規アイテム登録(最下部入力欄+`Enter`)は従来どおり「未定」カテゴリで即登録。`Shift+Enter`の場合のみ登録直後にカテゴリ選択フォームが続けて開く
  - 「カテゴリ一覧」「カテゴリ別集計」は本日の作業ログと同じ`ui.dialog()`形式で表示
  - `Category`(`domain/models.py`): `name`/`kind`(種別)/`expiry_date`/`color`(作成時に固定パレットからランダム割当)。`TodoItem`に`category_id`を追加(`None`=「未定」)。`AppData`に`categories`を追加、JSON永続化も後方互換で対応
  - `TodoService`に`add_category`/`edit_category`/`delete_category`(削除時は紐づくアイテムの`category_id`を`None`に戻す)/`set_item_category`/`category_for_item`/`category_today_totals`/`kind_today_totals`を追加
  - 新規ダイアログ4つ: `CategoryListDialog`(`g`キー、メインパネルのみ、行クリック選択+`e`で編集)、`CategoryEditDialog`(名前/種別/有効期限日+削除ボタン)、`CategorySummaryDialog`(`T`=Shift+Tキー、メインパネル・編集一覧両方、本日のカテゴリ別累積時間+種別ごとの集計ラベル)、`CategoryPickDialog`(Shift+Enter登録時の軽量カテゴリ選択/新規作成ピッカー)
  - `list_view.py`の`body-cell-name`スロットにカテゴリバッジを追加(期限切れは`❗️`付き)。メインパネルには要件どおりカテゴリバッジを表示しない
  - `main_view.py`の新規登録入力欄は、プレーン`Enter`用(`keydown.enter.exact`)とShift+Enter用(`keydown.enter.shift`)の2リスナーに分離(Vueの`.exact`修飾子で同時発火を防止)。既存のIME`isComposing`ガードは両方に適用
  - `keyboard.py`の`e`キー分岐にカテゴリ一覧の優先順位を追加、`g`(メイン画面限定)・`T`(メイン/編集一覧)を新設
  - ドメイン層テストを追加(`Category`のラウンドトリップ・期限切れ判定、カテゴリCRUD、集計関数)。`uv run pytest` 37件全パス、`uv run mypy src test`通過
  - ユーザーが実機で全機能(Shift+Enter登録、カテゴリ一覧/編集/削除、カテゴリ別集計、編集一覧バッジ、メインパネル非表示)を確認済み
  - 追加要望: カテゴリ削除時、紐づくアイテムがある場合は「未定」に戻る旨の確認ダイアログを挟むよう`CategoryEditDialog`に確認用の`ui.dialog()`を追加(`_confirm_delete`で紐付き件数を数え、0件なら即削除・1件以上なら確認ダイアログ経由)。ユーザー確認済み。コミット済み(`f2a2afc`)

- ユーザー要望により、メインパネル・編集一覧・作業ログ・カテゴリ一覧の4画面すべてで全選択(`Cmd+A`)・複数選択・`DEL`キー削除に対応(計画は同じ`tranquil-petting-squirrel.md`を上書きして保存、EnterPlanMode経由で操作方法を事前確認)。要件確認事項:
  - メインパネル・作業ログ(自作の行一覧)は`Cmd/Ctrl+click`で個別トグル、`Shift+click`で範囲選択
  - 編集一覧・カテゴリ一覧(QTable)は`selection="multiple"`に変更し、チェックボックス・ヘッダーの全選択チェックボックスを使う
  - 既存の単一選択フィールド(`selected_item_id`等、Enter/e/cが参照)はそのまま維持し、新たに複数選択マーク用の`set`フィールド(`selected_item_ids`等)を`AppState`に追加。プレーンクリックはこの集合を`{そのid}`にリセットするため、修飾キーを使わない操作でも`DEL`削除は違和感なく機能する
  - メインパネルと編集一覧は同じ`TodoItem`集合の選択状態を共有するため、`delete_items`(アイテム)/`delete_records`(記録)/`delete_categories`(カテゴリ、`linked_item_count`で紐付き件数を事前取得)を`TodoService`に追加し、削除ロジックは`main.py`のクロージャに一本化
  - 共通の`ConfirmDialog`(`ui/confirm_dialog.py`)を新設し、複数選択削除(2件以上)とカテゴリ編集フォームの既存の単一削除確認の両方で再利用するようリファクタリング
  - ブラウザ既定のCmd/Ctrl+A(ページ全体のテキスト選択)を`ui.add_body_html`の小さなスクリプトで`preventDefault`し、見た目のちらつきを防止
  - 追加要望: メインパネルの`Cmd+A`全選択状態のときのみ`ESC`で選択解除できるようにした(通常のクリック選択やLIST/ログ/カテゴリ画面のESC挙動は変更せず)。`MainView`に`_select_all_active`フラグを追加し、`keyboard.py`のESC処理で分岐
  - **不具合修正**: `DEL`キーが効かない不具合を発見。原因はmacOSキーボードの主要な「delete」キー(Backspace位置)がDOM上では`event.key === "Backspace"`として送られ、`"Delete"`(Fn+Delete、フォワードデリート)とは別物であること。`keyboard.py`で`e.key.delete`のみを見ていたため反応していなかった。`e.key.delete or e.key.backspace`に修正
  - ドメイン層テストを追加(`delete_items`/`delete_records`/`linked_item_count`/`delete_categories`)。`uv run pytest` 41件全パス、`uv run mypy src test`通過
  - ユーザーが実機で全機能(Cmd/Ctrl+click個別トグル、Shift+click範囲選択、チェックボックス複数選択、Cmd+A全選択、DEL単一/複数削除、確認ダイアログ、ESC全選択解除、カテゴリ複数削除の紐付き復帰)を確認済み。コミット済み(`9d872cf`)

- ユーザー要望により、カテゴリ一覧(`category_list_dialog.py`)でカテゴリ名にマウスオーバーすると、そのカテゴリに属する本日のアイテム名一覧を`q-tooltip`で表示するよう追加(0件のときは「本日のアイテムはありません」と表示)。`body-cell-name`スロットに`<q-tooltip>`を追加し、`refresh()`で`self._service.items_due_today(date.today())`を`category_id`でフィルタして各行に`today_items`(名前のリスト)を持たせた。新規のTodoServiceメソッドは追加せず、UI層でのフィルタのみで対応。ユーザー確認済み

- ユーザー要望により、カテゴリ一覧の先頭に実体を持たない「未定」の擬似行(`id="__uncategorized__"`)を追加表示(本日の未分類アイテムのホバー表示も同様に対応)。ユーザーから追加で「編集もできないことを期待している」との指摘があり、`_on_select`/`_on_row_click`で`UNCATEGORIZED_ID`を明示的に除外することで選択自体をブロックし、`e`キー編集・`DEL`削除のどちらも一切トリガーされないようにした(`select_all`用の`_rendered_ids`からも除外)。ユーザーが実機で「未定」の表示・編集不可・削除不可を確認済み。コミットはこれから

## 今回(2026-08-30 再々開分)の作業

- 前回セッション終了時点で作業ツリーはクリーン、直前コミット(`c9ba578`)まで反映済みであることを確認(MEMORY.mdには「コミットはこれから」と書かれていたが実際は反映済みだった)。`uv run pytest`(41件)・`uv run mypy`とも問題なし
- 「未実施・今後の検討事項」にあった、Enter/ダブルクリック/`c`/`l`キー操作の実機手動確認を再開。`manual-gui-verification-preferred`メモリの方針どおりアプリを起動しユーザーに手動確認を依頼したところ、**メインパネルでアイテムをクリックしても選択状態にならない**不具合を報告受領
  - 原因調査: アプリのターミナルログに`KeyError: 0`の例外が出ていた。`main_view.py`の`_on_row_click`で`modifiers = e.args[0]`としていたが、NiceGUI 3.16.0では`row.on("click", handler, args=["ctrlKey","metaKey","shiftKey"])`のように単一のイベント引数グループしか指定しない場合、サーバー側で受け取る`e.args`は`client.py`の`if len(msg['args']) == 1: msg['args'] = msg['args'][0]`により自動的に`[dict]`ではなく`dict`そのものへ展開される。そのため`e.args[0]`は存在しないキー`0`へのアクセスとなり例外が発生し、クリックによる選択処理(`_on_row_click`)が実行されていなかった(ダブルクリックによる実行・停止トグルは別ハンドラのため影響なし)
  - 同一パターンの不具合が`log_view.py`(作業ログの記録クリック)にも存在したため、両方とも`modifiers = e.args[0]` → `modifiers = e.args`に修正。コミット済み(`224ea14`)
  - 教訓: NiceGUIで`.on(..., args=[...])`を使う際、リクエストする引数グループが1つだけの場合は`e.args`がその中身そのもの(list展開されない)になる点に注意。今後同様のクリックハンドラを追加する際は同じ罠に注意する
- ユーザー要望により、メインパネルでアイテム選択中に`ESC`キーで選択解除できるよう追加(`keyboard.py`)。編集一覧・ログ・カテゴリ一覧画面のESC挙動(画面切り替え/ダイアログ)は、以前ユーザーからの指示で変更しない方針だったため今回も維持し、メインパネルのみのスコープとした。README.mdのキー操作表も更新。ユーザー確認済み。コミット済み(`7a0d3c4`)
- Enter/ダブルクリック/`c`/`l`の一部キー操作について、ユーザーが実機で手動確認し問題ないことを確認済み(前述のクリック選択不具合修正・ESC選択解除追加後の状態で確認)
- ユーザー要望により、ESCキーによる選択解除の対象を編集一覧・カテゴリ一覧にも拡大
  - 編集一覧(`list_view.py`)・カテゴリ一覧(`category_list_dialog.py`)はQTableの`selected`プロパティで選択の見た目を管理しており、`AppState`側の集合をクリアするだけでは画面に反映されない(`render()`/`refresh()`は`table.update_rows(rows, clear_selection=False)`を使っているため)。そのため両クラスに`has_selection()`/`clear_selection()`を追加し、`table.selected = []`も明示的にリセットするようにした
  - カテゴリ一覧は`ui.dialog()`で、素のESCキーはQuasarの既定動作でダイアログ自体を閉じてしまう。「選択があれば選択解除、なければ閉じる」の2段階挙動にするため、ダイアログに`.props("persistent")`を付けてESCでの自動クローズを止め、`close()`メソッドを追加して`keyboard.py`側で明示的に制御するようにした
  - `keyboard.py`のESC分岐は「カテゴリ一覧が開いていれば最優先で処理→他のダイアログが開いていれば何もしない(既存どおり)→メイン画面/編集一覧それぞれで選択があれば解除、なければ画面切り替え」の順に整理
  - README.mdのESCキーの説明も更新。ユーザーが実機で編集一覧・カテゴリ一覧それぞれの選択解除とダイアログクローズの2段階挙動を確認済み。コミット済み(`189caaf`)

- ユーザーから「メインパネルでのダブルクリックによる実行が動かないことがある」と報告受領
  - 最初にSortableJS(`make_sortable`)の既定`delay: 0`により、素早いクリック時のわずかなカーソルのブレがドラッグ開始と誤判定されclick/dblclickイベントが奪われる可能性を疑い、`options={"delay": 150}`を設定したが改善せず
  - ユーザーから「選択状態にしたことでダブルクリックが効かなくなったのでは」との指摘を受け再調査。真因は、`main_view.py`の`_on_row_click`(単一クリックのハンドラ)が選択のたびに`self.render.refresh()`でリスト全体を作り直していたこと。ダブルクリックの1回目のクリックでこの全体再描画(サーバーとの非同期往復を伴う)が走り、対象行のDOM要素が入れ替わってしまうため、2回目のクリックとの間でブラウザの`dblclick`判定が成立するかどうかがタイミング依存になっていた
  - 修正: クリックによる選択変更は行のDOM要素を作り直さず、選択状態が変化した行だけ`row.classes(add=..., remove=...)`でCSSクラスを差分更新するように変更(`_update_selection_classes`を新設、`_row_elements`で`item_id`→行要素のマッピングを保持)。ダブルクリック(`_toggle`)による実行トグルは従来通り`_refresh_all()`で全体再描画するが、これは2回のクリックが確定した後のアクションなので競合しない
  - 教訓: NiceGUIで単一クリックのたびに`@ui.refreshable_method`の全体再描画を呼ぶと、同じ要素への連続クリック(ダブルクリック等)が再描画のタイミングと競合してイベントを取りこぼすことがある。選択状態のような軽微な見た目の変化は、全体再描画ではなくクラスの差分更新で済ませる方が安全
  - ユーザーが実機で改善を確認済み。コミット済み(`620aba2`)。なお`make_sortable`の`delay: 150`は根本原因ではなかったが、ドラッグ誤判定対策として有用なため残している

- ユーザー要望により、ログ表示時に`Enter`キーでメインパネルの選択中アイテムが実行トグルされてしまう不具合を修正
  - 原因: 作業ログダイアログはフォーカス可能な入力欄を持たない行クリック選択のため、`Enter`キーがどこにもフォーカスされず`keyboard.py`のグローバル`Enter`ハンドラまで届いていた
  - 修正: `Enter`ハンドラに既存の`_is_dialog_open()`(ESCキーで使っているのと同じ判定)によるガードを追加。この判定は作業ログに限らずアイテム編集・カテゴリ一覧・カテゴリ集計など全ダイアログを含むため、いずれかのダイアログが開いている間はメインパネルのアイテム実行トグルが抑制されるようになった(ユーザーには「ログのときだけで良いか」を確認した上でこの範囲で実施)
  - ユーザー確認済み。コミット済み(`ac1dc0f`)

- ユーザー要望により、カテゴリ一覧のカテゴリ編集フォーム(`category_edit_dialog.py`)でカラーも編集できるように追加
  - `TodoService.edit_category`に`color`パラメータを追加(キーワード専用、必須)
  - フォームに`CATEGORY_COLORS`(固定パレット)の丸いスウォッチボタンを並べ、クリックで選択(選択中は黒枠でハイライト、上部バッジでプレビュー)。既存の色はランダム割当のみだったが、これで手動変更が可能になった
  - `test/domain/test_service.py`の`test_edit_category_updates_fields`に`color`引数と検証を追加
  - ユーザー確認済み。コミット済み(`65b3907`)

- ユーザーより、`edit_dialog.py`で「当日(ONE_TIME)」もスケジュール変更時に基準日を編集可能にした拡張(元プランでは週次/月次のみ言及だったが、当日も基準日が必須なため実装時に拡張していたもの)について承認を受け、CLAUDE.mdの「機能の詳細」に`基準日`の概念(週次=同じ曜日、月次=同じ日で月末調整あり、当日=基準日そのものの日付が対象日になること、`毎日`以外は編集フォームで設定・変更できること)を追記した

## 今回(2026-08-30 三度目の再開分)の作業

- ユーザー要望により、カテゴリ一覧画面(`category_list_dialog.py`)にカテゴリ登録機能を追加
  - 最下部にカテゴリ名のみの入力欄を追加(メインパネルの新規アイテム登録欄と同じ`keydown.enter.exact`/`keydown.enter.shift`の2リスナー分離+IME`isComposing`/`keyCode===229`ガードのパターンを踏襲)
  - プレーン`Enter`で種別なし(`kind=""`)のカテゴリを即登録
  - `Shift+Enter`で登録後、新規`CategoryKindDialog`(`ui/category_kind_dialog.py`)を開き、種別のみを入力するフォームを表示。保存時は`TodoService.edit_category`に既存の`name`/`expiry_date`/`color`をそのまま渡し`kind`だけを更新する(既存カテゴリ編集フォームとは別の軽量ダイアログとして新設)
  - `main.py`に`category_kind_dialog`を配線し、`KeyboardController`の`is_dialog_open`判定にも追加(開いている間は他のグローバルキー操作を抑制)
  - ドメイン層(`add_category`/`edit_category`)は既存のものをそのまま利用したため、新規のドメインテストは追加していない。`uv run pytest`(41件)・`uv run mypy src test`とも問題なし
  - ユーザーが実機で「Enter即登録」「Shift+Enterでの種別入力フォーム表示・保存反映」「IME変換中のEnter無反応」を確認済み

## 今回(2026-08-30 四度目の再開分)の作業

- セッション冒頭で`.claude/MEMORY.md`の記述が古いことに気づき整理。実際には`feature/todo-app-mvp`は既に`develop`へマージ済み(`9ead194`)で、その後もテスト拡充・ダークモードFAB・カテゴリ登録機能などが追加されていた。`uv run pytest`(79件)・`uv run mypy`とも問題なし

- ユーザー要望により、`カテゴリ`の概念に`PRJコード`(自由入力の文字列)を追加。要件確認事項:
  - カテゴリ一覧画面はテーブルに列を追加し、カテゴリ編集フォームにも入力欄を追加
  - カテゴリ一覧最下部の新規登録欄(Enter/Shift+Enter)では登録時は空のまま、後から編集フォームで設定
  - `Category`(`domain/models.py`)に`prj_code: str = ""`を追加(to_dict/from_dict・永続化も対応)、`TodoService.edit_category`に`prj_code`を必須キーワードとして追加(`category_kind_dialog.py`など既存の呼び出し元もすべて追随)
  - `category_edit_dialog.py`に「PRJコード」入力欄を追加、`category_list_dialog.py`のテーブルに「PRJコード」列を追加(未定行は「-」)
  - `category_summary_dialog.py`(カテゴリ別集計、Shift+T)の各カテゴリ行で、カテゴリ名の横にPRJコードを`q-badge`表示(未設定時は非表示)
  - ドメイン層テストを追加。`uv run pytest`(79件)・`uv run mypy`とも問題なし。ユーザー確認済み。コミット済み(`48af499`)
  - 余談: このやり取りの中で、`uv run todoapp`実行時に出る`_valueForTIProperty`/`imkxpc_getApplicationProperty`ログについて質問を受けた。調査の結果、macOSのIMKit(日本語入力システム)と`pywebview`が使う`WKWebView`間の既知の相互作用によるもので、他の多数のmacOSアプリ(Flutter・Java Swing・scrcpyなど)でも同様の報告がある無害なシステムログと判断(アプリのバグではなく対応不要)

- ユーザー要望により、メインパネル・編集一覧どちらの`e`キー編集からも共通で開くアイテム編集フォーム(`edit_dialog.py`)の「カテゴリ」選択欄(`ui.select`)で、その選択肢自体(ドロップダウンの各項目)にPRJコード→種別の順でバッジ表示するよう追加(値が空のカテゴリは非表示)。要件確認の経緯:
  - 当初、ダイアログ内の別行にバッジを表示する実装をしたが、ユーザーから「編集画面の中ではなく、カテゴリの選択アイテムに表示する」と指摘を受け、`ui.select`の`option`スロット(ドロップダウンの各選択肢)自体にバッジを出す方式に作り直した
  - 最初の`option`スロット実装は、NiceGUI内部の`_props["options"]`に`prj_code`/`kind`を直接追加する方式だったが、ユーザーが実機で「1回目は表示されるが2回目は表示されないことがある」を発見。原因はNiceGUIの`ChoiceElement.update()`(`ui.select`の内部実装)が`_props["options"]`を毎回`{value,label}`のみへ再構築してしまうことで、`suspend_updates()`+ベースクラスの`Element.update()`直接呼び出しでこれを回避する応急処置をいったん入れたが、非同期の更新処理と競合しうる不安定な実装だった
  - 最終的に、カテゴリ名・PRJコード・種別を1つのラベル文字列に区切り文字(`\x1f`)で埋め込み、`option`スロット・`selected-item`スロットの両方でラベルを分解して表示する方式に変更。NiceGUI標準の`set_options()`フローにそのまま乗るため、内部実装への介入が不要になり安定した
  - 教訓: NiceGUIの`ui.select`で選択肢にカスタムメタデータ(バッジ表示用の追加情報など)を持たせたい場合、`_props["options"]`への直接介入は`ChoiceElement.update()`と競合し不安定になる。ラベル文字列に区切り文字で埋め込みスロット側で分解する方式の方が安全
  - `nicegui.testing.User`を使った一時テストで、同一ダイアログに`open_for()`を複数回連続で呼んでも毎回正しくラベルにメタデータが含まれることを検証(検証用の一時ファイルは削除済み)
  - `uv run pytest`(79件)・`uv run mypy`とも問題なし。ユーザーが実機で複数回の表示安定性を確認済み

- ユーザー要望により、`編集一覧`画面に3種類のフィルタを追加(表示位置は「編集一覧」タイトルと一覧テーブルの間)。要件確認事項:
  - `実行の曜日`フィルタは複数選択可能(未選択なら全種別表示)
  - `基準日`フィルタはデフォルトで本日の日付が入っており、変更すればその日付で絞り込む(空にすれば絞り込みなし)
  - `list_view.py`の`ListView.build()`にフィルタ用の`ui.input`(アイテム名、部分一致)・`ui.select(multiple=True)`(実行の曜日)・`ui.input(type=date)`(基準日、初期値は本日)を追加し、いずれの値変更でも`render.refresh()`を呼んで再描画するようにした。`render()`内で3条件をAND評価してから行を構築する
  - `nicegui.testing.User`を使った一時テストで検証。その過程で「`view.render.refresh()`を呼んだ直後に`_rendered_ids`を読むと、まだ再描画が完了しておらず古い値が見える」という`@ui.refreshable_method`の非同期な挙動に気づいた。これはテストコード側で`await`を挟む必要があるだけで、実装自体のバグではなかった(実際のブラウザ操作では問題にならない)。教訓として、NiceGUIの`refreshable`メソッドの効果をテストで確認する際は、`refresh()`呼び出し直後に同期的に結果を読まず、`asyncio.sleep(0)`を数回挟むなどして完了を待つ必要がある
  - `uv run pytest`(79件)・`uv run mypy`とも問題なし。ユーザーが実機で3種類のフィルタの動作を確認済み

- 上記2件をユーザー確認後、意味のある単位で2つに分けてコミット済み: カテゴリ選択バッジ修正(`9f15d51`)、編集一覧フィルタ追加(`1d86044`)

## 今回(2026-09-02、feature/todo-app-mvpブランチでの作業とdevelopへの再マージ)

- (`feature/todo-app-mvp`ブランチ側で実施。上記の`develop`側の作業とは別セッションで並行して進んでいたため、両ブランチが分岐していた)
- ユーザー要望により、メインパネル・編集一覧・作業ログ・カテゴリ一覧の4画面すべてで`↑`/`↓`キーによる単一選択の切り替えに対応
  - `MainView`/`ListView`/`LogView`/`CategoryListDialog`それぞれに`move_selection(delta: int)`を追加。表示順リスト(`_rendered_item_ids`等)の中で現在の単一選択の位置を求め、±1した位置(先頭・末尾でクランプ、範囲外に出ない)の1件のみを新たな単一選択にする。未選択の状態から`↓`を押すと先頭、`↑`を押すと末尾を選択する
  - `MainView.move_selection`は既存の`_on_row_click`と同様、選択中の`_select_all_active`解除・`_select_anchor_index`更新・`_update_selection_classes`によるCSSクラス差分更新(全体再描画を避けてダブルクリック等との競合を防ぐ既存パターン)を踏襲
  - `KeyboardController`に`e.key.arrow_up`/`arrow_down`の分岐を新設。ESCキーと同じ優先順位(カテゴリ一覧が開いていれば最優先→作業ログが開いていれば次→他のダイアログが開いていれば何もしない→編集一覧/メイン画面)で呼び分ける
  - `NiceGUI`の`ui.keyboard`は入力欄・select・button・textareaにフォーカスがある間グローバルキーを無視する既存仕様により、最下部の新規登録入力欄にフォーカス中は矢印キーがこのハンドラに届かず、テキストカーソル移動と衝突しない
  - `help_dialog.py`・`README.md`・`CLAUDE.md`(todoapp直下、`複数選択・削除`節)にも操作を追記。`uv run pytest`(79件)・`uv run mypy src test`とも問題なし。ドメイン層のロジックは変更していないため新規のドメインテストは追加していない
  - ユーザー要望により、`j`(下)/`k`(上)キーでも同じ選択切り替えができるよう追加(`e.key == "j"`/`"k"`を矢印キー分岐に合流)。`help_dialog.py`・`README.md`・`CLAUDE.md`も追記。`uv run pytest`(79件)・`uv run mypy src test`とも問題なし
  - ユーザーから「`j`/`k`キーを押すと音が鳴る」との報告受領
    - 原因: NiceGUIの`ui.keyboard`(`keyboard.js`)はキーイベントをサーバーに転送するのみで`preventDefault()`を呼ばない。pywebviewのネイティブウィンドウ(WKWebView)ではフォーカス先が無い状態で`j`/`k`等の文字キーを押すと、ブラウザ側の既定動作(テキスト挿入)が処理先を見つけられず、AppKit側でシステム警告音(NSBeep)が鳴ると見られる。矢印キーはカーソル移動系のコマンドとして扱われるため鳴らない
    - 修正: `main.py`の既存のCmd/Ctrl+A抑止スクリプト(`ui.add_body_html`)に、`j`/`k`キー用の`preventDefault()`を追加。`ui.keyboard`がグローバルキーを無視する対象(`input`/`select`/`button`/`textarea`)と同じ判定で、フォーカスが無い間だけ抑止するようにした(テキスト入力欄内での`j`/`k`の通常入力は妨げない)
    - `uv run pytest`(79件)・`uv run mypy src test`とも問題なし
  - ユーザーから続けて「メインパネルの上下キー入力でも音が鳴る」との報告受領。`j`/`k`と同じ原因(WKWebViewでフォーカス先が無い未処理キーがOS側の警告音を鳴らす)と判断し、`main.py`の抑止対象キー(`beepKeys`)に`ArrowUp`/`ArrowDown`を追加
  - ユーザーから「全ての画面でショートカットされているキー入力(`ESC`/`e`/`T`/`DEL`等)で音が鳴らないようにしてほしい」との要望を受け、その場しのぎの追加ではなく`main.py`のpreventDefault対象を`KeyboardController`(`keyboard.py`)がグローバルに処理する全キー(`Escape`/`Enter`/`Backspace`/`Delete`/`ArrowUp`/`ArrowDown`/`e`/`c`/`l`/`g`/`T`/`j`/`k`)に揃えて一元管理するよう整理。あわせて`Cmd/Ctrl+A`以外はmeta/ctrl/altキー併用時を除外する条件を追加(他の修飾キー併用のブラウザ標準ショートカットを誤って奪わないため)
  - ユーザーの実機確認・コミット(`35e8063`)まで完了

- 未追跡だった`.DS_Store`を`.gitignore`に追加(`82a3d21`)

- `develop`側で先行していたPRJコード機能・編集一覧フィルタ(上記「四度目の再開分」まで)と、`feature/todo-app-mvp`側の↑/↓・j/kキー選択切替+ショートカットキーのシステム警告音修正が別々に進んでいたため、`develop`へ`feature/todo-app-mvp`を再マージ。競合したのは本ファイル(`.claude/MEMORY.md`、両ブランチのセッション記録が同じ節に追記されていたため)のみで、コード側(`category_list_dialog.py`・`list_view.py`)はPRJコード列/フィルタ機能行と`move_selection`追加が別箇所のため自動マージされた

## 今回(2026-09-29〜09-30、実行履歴カレンダー機能の追加)の作業

- ユーザー要望により、実行履歴を週次カレンダー表示できる機能を新規追加。NiceGUIには標準のカレンダー要素が無いため、公式リポジトリの`examples/fullcalendar/`(FullCalendarライブラリのVueラッパー)を`src/todoapp/ui/vendor/fullcalendar/`に無改変でベンダリングし(pipパッケージ化はされていないため)、`calendar_view.py`(新規)から利用する方式を採用。`main.py`に`CalendarView`を配線し、`Shift+L`キーでダイアログとして開く
- 開いた直後だけ週7日分のうち1日分しか正しく描画されない不具合が繰り返し発生し、複数回の当てずっぽうなタイミング調整(requestAnimationFrame・ResizeObserver等)では再現性なく解消しなかった。ユーザーから「遅延を微調整という仕様でよいのか」との指摘を受け、方針を転換して`fullcalendar.js`に一時的な計測ログ(要素の幅・クラス名・経過時間等)を仕込み、実測データから原因を特定
  - 真因は2つの独立した非同期処理の競合(レースコンディション): (1)FullCalendar本体(280KB)のロード完了と、(2)NiceGUIのダイアログ(Quasarの`QDialog`)を開いた際の表示アニメーション完了(祖先要素に`transform: scale(0)`相当の`q-dialog__inner--minimized`クラスが一時的に付与される)。カレンダーの構築をダイアログを開いた直後の`on_open`メソッドに一本化し、ライブラリのロード完了と、ダイアログの`transitionend`(アニメーション完了、保険として500msのタイムアウトも用意)の両方を確実に待ってから構築するよう修正して解消した
  - 教訓は`.claude/memory`(auto-memory)の`diagnose-before-guessing-timing-fixes.md`に記録済み
- ダイアログ幅を当初`w-[56rem]`にしていたが、ネイティブウィンドウ(`window_size=(620, 720)`)に対して大きすぎ列が見切れる不具合が発生。他のダイアログと同程度の`w-[36rem]`に修正
- 曜日ヘッダーの折り返しが列ごとに不揃いだったため、`.fc-col-header-cell-cushion`に`white-space: nowrap`を追加して統一
- ユーザー要望により、週次カレンダーに「日曜始まり」「月曜始まり」を切り替えるトグルを追加。`config_repository.py`の`AppConfig`に`week_start`を追加し`~/.todoapp/config.json`に永続化。この際、既存の`_on_theme_change`がconfig全体を毎回新規生成して保存しており、他の設定を上書き消去してしまう潜在バグを発見・修正(共有の`config`オブジェクトを直接書き換える方式に変更)
- ユーザー要望により、土曜を薄い青・日曜を薄いピンクの背景で表示(FullCalendar既定の`fc-day-sat`/`fc-day-sun`クラスを使ったCSS)
- ユーザー要望により、内閣府配布の祝日CSV(`https://www8.cao.go.jp/chosei/shukujitsu/syukujitsu.csv`)から祝日情報を取得し薄い緑の背景(背景イベント)で表示する機能を追加(`holiday_repository.py`新規)。キャッシュ(`~/.todoapp/holidays.json`)が無い初回起動時のみ自動取得、以降はカレンダーダイアログのボタンで手動更新
  - 実装当初`urllib`を使ったところ、この実行環境(uv管理のCPython)ではOSのCA証明書ストアを参照できずSSL証明書検証エラーが発生。`certifi`を明示指定して解消した後、ユーザーからの提案で`httpx`(証明書に`certifi`を既定で使う)に切り替え、手動のssl/certifi配線を削除してシンプルにした(`pyproject.toml`の依存も`httpx`に変更)
- ユーザー要望により、祝日の日付にマウスオーバーすると祝日名をツールチップ表示。当初は日付ヘッダーへの常時テキスト追記だったが、フォントが小さく視認性が悪いとの指摘で撤回し、ホバー時のみのネイティブツールチップ(title属性)に変更
- ユーザー要望により、カレンダーを`当日`/`週`/`月`の3形式で切り替えられるようFullCalendarのheaderToolbarにビュー切替ボタンを追加(`timeGridDay`/`timeGridWeek`/`dayGridMonth`)。月表示で日付をクリックするとその日の当日表示に切り替わる`navLinks`も有効化(クリックした日付が基準になるのが標準動作)
- ユーザー要望により、カレンダー上のブロックはタスク名のみ表示(`displayEventTime: false`)とし、マウスオーバーで「開始/終了/経過時間」をツールチップ表示するよう変更(`format_duration`を再利用、カテゴリの色付けは変更せず維持)
- ユーザー要望により、祝日名ツールチップの表示範囲を統一。当初は日付ヘッダーの文字部分のみに`title`を設定していたため、週表示・日表示では色付き列の大部分でホバーしても出ず月表示と不一致だった。FullCalendarが日付を表す全要素に付与する`data-date`属性を目印に、`datesSet`イベント発火のたびに一括で`title`を反映する方式に統一し、月表示と同じ体験になるよう修正
- `pytest`(90件)・`mypy src test`とも問題なし。ユーザーが実機で各機能を確認済み。`develop`から`feature/execution-calendar`ブランチを新規作成し、コミット済み(`7b3107e`)
- (2026-09-30)ユーザー確認の上、`feature/execution-calendar`を`develop`へ`--no-ff`でマージ(`fe6b899`)し、featureブランチを削除

## 今回(2026-09-30、作業ログのカテゴリ別集計とメインパネルのカテゴリ表示)の作業

- `develop`から`feature/log-category-summary`ブランチを作成して実施。各機能はユーザーが実機で確認後、確認の上コミット
- **作業ログのカテゴリ別集計ビュー**(`3f243a6`): 作業ログ(`l`キー)のタイトル右に`実行順`/`カテゴリ別`の`ui.toggle`を追加(開くたびに`実行順`へ戻る)
  - `カテゴリ別`は登録済みの全カテゴリを登録順に表示(本日の記録が無いものは`00:00:00`)し、最後に`未定`をグレー背景(`bg-gray-100`、ダーク時は`main.py`のCSSで半透明グレーに差し替え)で表示。有効期限切れのカテゴリも表示する
  - ドメインに`TodoService.category_today_all_totals()`を追加。存在しないカテゴリIDに紐づく記録は`未定`へ合算
  - `カテゴリ別`表示中は記録を選択できないため、切り替え時に記録の選択を解除し、全選択・↑↓・j/k・削除を無効化
  - 当初`LogView`に定期更新のタイマーが無く、実行中でも合計時間が増えない不具合をユーザーが発見。`ui.timer(1.0)`を追加して解消。なお既存の`実行順`表示も実行中の経過時間は開いた時点で止まったまま。ユーザーの判断により、これは不具合ではなく仕様として`CLAUDE.md`に明記した(将来リアルタイム更新する場合は、行の再描画ではなく時間ラベルのみの更新にすること)
- **カテゴリ行のツールチップ**(`9c230a6`): 各カテゴリ行(`未定`含む)のマウスオーバーで、当日のタスクを`・タスク名 HH:MM:SS`で列挙
  - ドメインに`category_today_item_totals()`を追加。本日の実行対象アイテム(一覧順、未実行は0秒)の後ろに、対象外だが本日実行したアイテムを初回実行順で並べる。削除済みアイテムの記録は記録上の名前で`未定`に入る
  - 毎秒の行再描画ではツールチップがマウスオーバー中に消えるため、構成(カテゴリID・タスク名の並び)が同じなら時間ラベルの`set_text`のみ更新し、構成が変わったときだけ全体を再描画する方式に変更
- **経過時間のコピーボタン**(`98b8d9e`): `カテゴリ別`表示中のみ「経過時間をコピー」ボタンを表示。登録済みカテゴリの経過時間のみを表示順に1行ずつ(`HH:MM:SS`、`未定`とカテゴリ名は含めない)クリップボードへコピー
  - WebKit(pywebview)はサーバー往復後のクリップボード書き込みを拒否しうるため、コピー文字列をボタンの`data-copy-text`属性に毎回埋め込み、`js_handler`(`js_handlers.py`の`CLIPBOARD_COPY_HANDLER`)でクリック時にクライアント側から書き込む方式とした。成否のみ`emit`してサーバー側で`ui.notify`
  - 文字列生成は`log_view.py`の`category_durations_text()`に切り出し、`test/ui/test_log_view.py`(新規)でテスト
- **メインパネルのカテゴリ表示**(`6870325`): TODOの各行でタスク名の手前にカテゴリのバッジを表示(編集一覧と同じくカテゴリ色の枠線付き、`未定`はグレー、有効期限切れは`❗️`付き)
- 作業中の反省: 1件目のコミットで`CLAUDE.md`に同じ説明行を2回追加してしまっていた(`sed`の追記は成功していたが、差分確認の`grep`条件が`- `始まりの追加行を除外しており失敗と誤判断し、Editで再追加したため)。2件目のコミットで削除済み
- `pytest`(101件)・`mypy src test`とも問題なし

- 上記の作業は`develop`へマージ済み(`1d8c619`)。続けて、作業ログの`実行順`表示で実行中の経過時間をリアルタイム更新しない件を、ユーザーの判断で不具合ではなく仕様として`CLAUDE.md`に明記(`feature/log-order-elapsed-spec`、マージ`0d9e88b`)

## 今回(2026-09-30、見積り時間の分単位入力と超過時の赤色表示)の作業

- `develop`から`feature/estimate-improvements`ブランチを作成して実施し、1コミット(`a4cb573`)にまとめて`develop`へマージ(`77c1875`)、featureブランチは削除
- **見積り超過時の赤色表示**: 累積経過時間(全日分、実行中の時間を含む)が見積りを超えたら、メインパネルの実行中の経過時間と`本日合計`を`text-negative`(赤)で表示。実行中は`_tick`で毎秒判定する。フローティング表示・編集一覧は対象外(ユーザー選択)
  - ドメインに`TodoService.is_over_estimate()`を追加。見積りちょうどは超過扱いにしない、見積り未設定は常に`False`。見積りは`10/60`時間のような小数で保存されるため、秒に丸めてから比較する
- **見積りの分単位入力**: 編集フォームの見積りを`時間`(小数可、0以上)と`分`(0〜59の整数)の2欄に変更(ユーザーが入力方式を選択)。保存時は分単位に丸めて`estimate_hours`(時間の小数)へ変換するため、保存形式は変わらず既存データはそのまま使える
  - `formatting.py`に`estimate_to_hours_minutes()`・`hours_minutes_to_estimate()`・`format_estimate()`を追加し、メインパネルの見積り表示を`見積り 1時間30分`形式にした
- `pytest`(109件)・`mypy src test`とも問題なし。ユーザーが実機で確認済み
- 確認用に`~/.todoapp/todos.json`の一部アイテム(`test1`・`test2`)の見積りを一時的に1分へ書き換えて確認した(事前にバックアップを取り、アプリを終了してから編集)。確認後はユーザーの指示でバックアップから完全に復元し、バックアップは削除済み。復元により確認中に作成した`test5`と実行記録4件は消えている

## 今回(2026-09-30、作業ログの記録をカレンダーのドラッグ&ドロップで編集)の作業

- `develop`から`feature/record-timeline-edit`ブランチを作成して実施。ユーザーが実機で確認済み
- **仕様(ユーザーが選択)**: バー全体の移動(所要時間維持)+上下端のリサイズ、隣接記録の境界(秒精度)へ吸着、同日の他記録は淡色で固定表示、実行中の記録は編集不可(ボタン無効)、`保存`で確定(ドラッグ即保存ではない)
- **吸着ロジック**(`domain/record_layout.py`、新規): `truncate_to_minute`・`snap_move`・`snap_resize`の純粋関数。移動は所要時間を維持して近い側の境界へ寄せ、収まらなければ反対側を試し、どちらも不可なら`None`(元に戻す)。1分未満の記録は移動時に元の所要時間を使う。リサイズは動かした端のみ寄せ、所要時間が1分未満なら`None`。`test/domain/test_record_layout.py`(18件)でテスト
- **FullCalendarラッパー拡張**(`ui/vendor/fullcalendar/`): `on_change`引数を追加。JS側は`eventDrop`/`eventResize`で`{id, kind, edge, start, end}`(ローカル時刻文字列)をemitし、FullCalendarが動かした位置は必ず`revert`する。表示位置はPython側が吸着を計算後にeventsを再設定して更新するため。既存の`Shift+L`カレンダーは`editable`未指定のため影響なし
- **`RecordTimelineDialog`**(`ui/record_timeline_dialog.py`、新規): `timeGridDay`・ヘッダーなし・`snapDuration`1分。作業ログの`実行順`の各行にカレンダーアイコンのボタン(`click.stop`で行選択を発火させない)から起動
- **吸着ガイド線**(ユーザー要望で追加): ドラッグ・リサイズ中にバーが他の記録と重なったら、密着する境界(バー中心が相手の上半分なら上端、下半分なら下端)に濃い赤(`#b71c1c`)の線を表示。`fullcalendar.js`の`_startSnapGuide`等で画面上の位置から求める目安表示であり、Python側の吸着計算(収まらず元に戻すケース)とは一致しない場合がある。JSの変更はアプリ再起動で反映される
- `pytest`(127件)・`mypy src test`とも問題なし

## 今回(2026-09-30、カテゴリ別集計の円グラフ表示)の作業

- `develop`から`feature/category-summary-pie`ブランチを作成して実施。対象は`Shift+T`の`カテゴリ別集計`ダイアログ(作業ログのカテゴリ別表示ではない。ユーザーが選択)
- タイトル行の右端に`pie_chart`アイコンのボタンを配置し、押すと一覧の上に円グラフ(NiceGUIの`ui.echart`)を表示/非表示(ユーザーが「一覧の上に追加表示」を選択)。表示中はボタンをprimary色にし、ダイアログを開くたびに非表示から始める
- 系列データは`pie_chart_data()`(純粋関数、`test/ui/test_category_summary_dialog.py`でテスト)。カテゴリ色を使い、`未定`はグレー、0秒は除外。既存の`category_today_all_totals()`を利用し新しいドメイン関数は追加していない。ツールチップは`名前 HH:MM:SS (割合%)`(`:formatter`でJS関数を渡す)、ラベル文字色は`inherit`でテーマに依らず読めるようにした
- `pytest`(131件)・`mypy src test`とも問題なし

## 今回(2026-09-30、集計画面へのアイテム別GAP集計)の作業

- `develop`から`feature/summary-item-gap`ブランチを作成して実施
- **リネーム**: `Shift+T`の`カテゴリ別集計`ダイアログの名称を`集計画面`に変更(タイトル・`README.md`・ヘルプ・`CLAUDE.md`)。クラス名・ファイル名(`CategorySummaryDialog`・`category_summary_dialog.py`)は変更していない
- **タブ化**: `カテゴリ別`(既存の円グラフ・カテゴリ一覧・種別ごとの集計)と`アイテム別`をタブで切り替え(ユーザーが選択)。開くたびに`カテゴリ別`から始め、円グラフのアイコンボタンは`カテゴリ別`タブの間だけ表示。列が増えるため幅を`w-[28rem]`から`w-[36rem]`に広げた
- **GAP**: `累積経過時間 - 見積り`(全期間の累積、超過が`+`、余りが`-`。既存の残り時間・赤色表示と同じ基準でユーザーが選択)。見積り未設定・削除済みアイテムは累積・見積り・GAPが`-`。対象は本日の実行対象と本日実行したアイテム(カテゴリ行のツールチップと同じ範囲・並び)
  - ドメインに`TodoService.item_gap_rows()`と`ItemGapRow`を追加。並び順の決定を`_today_item_order()`に切り出し`category_today_item_totals()`と共有。見積りは秒に丸めてから比較
- **色の濃淡**(ユーザーが方針を選択): GAPセルの背景を、超過は赤`rgba(229, 57, 53, α)`・余りは青`rgba(30, 136, 229, α)`で表す。`α = 0.08 + 0.52 × min(|GAP| / 見積り, 1)`(±100%で最大0.6)、秒に丸めてGAPが0なら無色。`formatting.py`の`gap_background()`・`format_gap()`(純粋関数、テスト済み)
- 途中の躓き: macOSのBSD `sed -i`は引数の書き方がGNUと異なりインポート修正が失敗したため、Pythonで書き換えた
- `pytest`(145件)・`mypy src test`とも問題なし

## 今回(2026-09-30、アイテム別タブのGAP円グラフ)の作業

- `feature/summary-item-gap`(未マージ)から`feature/summary-gap-pie`ブランチを作成して実施。`develop`へのマージは明示の承認が無かったため行わず、積み重ねたブランチで進めた(マージ順は`feature/summary-item-gap`→`feature/summary-gap-pie`)
- **円グラフの表現**(ユーザーが選択): 各アイテムの`|GAP|`で扇の大きさを決め、色は表のGAPセルと同じ赤/青の濃淡(`gap_background`を再利用)。GAPが無い(見積り未設定・削除済み)アイテムと、秒に丸めてGAPが0のアイテムは含めない。系列データは純粋関数`gap_pie_data()`(`test/ui/test_category_summary_dialog.py`でテスト)
- **切り替え**(ユーザーが選択): 右上の円グラフアイコンを両タブで共用し、表示状態は`_pie_visible`(タブ名→bool)でタブごとに独立して保持。開くたびに両タブとも非表示から始める。アイコンは`アイテム別`タブでも表示する(以前は`カテゴリ別`の間だけだった)
- ツールチップは、`アイテム別`ではPython側で整形した文字列(系列データの`tooltip`)にJS側で割合(%)を添える方式、`カテゴリ別`は従来どおりJS側で`HH:MM:SS`に整形。`_pie_options()`にツールチップの整形関数を渡して共用
- **ツールチップのはみ出し対策**(ユーザー要望): `_pie_options()`のツールチップに`confine: true`(円グラフの領域内へ寄せる)と、`extraCssText`による`max-width: 90%`・折り返しを追加。両タブの円グラフに効く。収まるのは円グラフの領域(=ダイアログ幅)までで、ウィンドウ全体ではない
- `pytest`(149件)・`mypy src test`とも問題なし

## 今回(2026-09-30、TODOアイテムの完了チェック)の作業

- `develop`から`feature/item-done`ブランチを作成して実施
- **完了の仕様**(ユーザーが選択): 選択アイテムを`d`キーで完了/未完了に切り替え(複数選択は、1件でも未完了があれば全て完了、全て完了なら全て未完了)。当初は永続フラグ案だったが、ユーザーの指示で`毎日`・`週次`・`月次`(繰り返し)は完了にした当日だけ完了、`当日`(one_time)のみ永続的に完了とした
- **データ**: `TodoItem.done_date`(完了した日)を追加。キー無しの既存JSONは未完了。判定は`is_done(item, today)`に集約(one_timeは`done_date`があれば完了、繰り返しは`done_date == today`)。`DoneFilter`(`ACTIVE`/`ALL`/`DONE`)と`matches_done_filter()`を追加
- **ドメイン**: `TodoService.set_done()`・`toggle_done()`・`move_item_to()`を追加、`items_due_today()`に`done_filter`引数(既定`ALL`)を追加。実行中のアイテムを完了にすると停止し記録は残す。`ItemGapRow.done`を追加し、`category_today_item_totals()`の各要素を`(名前, 秒, 完了)`の3要素にした
- **メインパネル**: 上部に`未完了のみ`/`すべて`/`完了のみ`のトグル(既定は未完了のみ、`AppState.done_filter`、保存しない)。切り替え時は選択を解除。実行中のアイテムは絞り込みに関わらず元の並びの位置で表示。`d`で完了にして絞り込みから外れたアイテムの選択も解除する
- **既存不具合の修正**: 並べ替え(`reorder`)は、表示上の位置をそのまま全アイテムの位置として使っていたため、絞り込みで一部が非表示だとずれる。メインパネルは移動したアイテムを「移動先に居たアイテムの位置」へ動かす`move_item_to()`に変更した(`reorder()`自体は残している)
- **表示**: 取り消し線とグレー(`formatting.DONE_TEXT_CLASSES`)を、メインパネル・編集一覧(列スロットのインラインstyle)・集計画面のアイテム別タブ・作業ログのカテゴリ別ツールチップに適用。ツールチップは、完了状態が変わったときも行を作り直せるよう`_signature`に完了状態を含める
- **`d`キーで警告音が鳴る不具合**(ユーザーが発見): 原因は、WKWebViewでフォーカス先が無いときに処理されないキーがシステム警告音を鳴らすのを防ぐため、`main.py`のJSが`shortcutKeys`のリストに載るキーだけ`preventDefault()`していたのに、新しい`d`をそのリストへ追加し忘れていたこと。リストを`keyboard.py`の`SHORTCUT_KEYS`に一本化し(`main.py`はこれをJSへ埋め込む)、`test/ui/test_keyboard.py`で`KeyboardController`が処理する単一文字キーの登録漏れを検出する(`Cmd/Ctrl+A`は別処理のため除外)。今後キー操作を追加するときは`SHORTCUT_KEYS`にも追加すること
- `pytest`(168件)・`mypy src test`とも問題なし

## 今回(2026-09-30、CLAUDE.mdとdocs/development.mdの現状反映)の作業

- `develop`上で、ここまでの実装(作業ログの時間編集・集計画面のアイテム別/GAP/円グラフ・完了機能など)に合わせてドキュメントを更新
- **`CLAUDE.md`**: 約50項目が並んでいた「機能の詳細」を、`アイテムとスケジュール`・`実行と時間計測`・`見積り`・`完了`・`作業ログ`・`作業ログの時間編集(カレンダー)`・`実行履歴(カレンダー)`の見出しに並べ直し、集計画面は独立したセクションにした。既存の記述は、実装に合わせて書き換えた2項目(編集一覧の列に`基準日`を追加、カテゴリの属性に`PRJコード`を追加)以外は削っていない(元の項目との突き合わせで確認)
  - 記載が抜けていた点を補った: `PRJコード`と表示先、期限切れカテゴリの`❗️`、編集一覧の`基準日`列と絞り込み(`基準日`の既定は当日)、見積りは累積と比べること、カレンダー編集の密着ガイド線、円グラフのツールチップの収まり、並べ替えが絞り込み中も正しく動くこと
  - 新セクション`データの保存先`・`実装上の注意`を追加。`実装上の注意`には、キー操作を追加するときは`SHORTCUT_KEYS`・ヘルプ・`README.md`も更新すること、完了判定は`is_done()`に集約すること、ベンダリングしたFullCalendarに手を加えていることを記載
- **`docs/development.md`**: モジュール構成を現状に更新(`domain/record_layout.py`・`ui/record_timeline_dialog.py`・`js_handlers.py`・`dialog_base.py`の追加、FullCalendarを「無改変」としていた誤りの訂正、集計画面・完了状態の絞り込みの説明)、テストの配置方針、`todos.json`に完了日を含むこと、`キー操作を追加するとき`の手順を追記
- 親ディレクトリの`/Users/jun/Documents/opt/work/CLAUDE.md`は、リポジトリの外にある古いコピー(カテゴリ機能以降の記述が無い)で、今回は更新していない

## 今回(2026-10-03、日本語IME使用時のmacOS警告ログの抑制)の作業

- 日本語入力まわりを調査: 新規アイテム・カテゴリ一覧の入力欄のEnter登録は、すでに`IME_SAFE_ENTER_HANDLER`でIME確定のEnterを除外済み(今回変更なし)
- ユーザー報告: IME使用時にmacOS(AppKit)が出す次の警告がコンソールに表示される。アプリの動作には影響しない無害なNSLog
  - `Text input context does not respond to _valueForTIProperty`
  - `_TIPropertyValueIsValid called with 4 on nil context!`
  - `imkxpc_getApplicationProperty:reply: called with incorrect property value 4, bailing.`
- 対応: `src/todoapp/stderr_filter.py`を追加。`main()`の`ui.run`の前に`install_stderr_filter()`でfd 2をパイプに差し替え、上記3種を含む行だけを捨てて元のstderrへ流す(WKWebViewを持つ子プロセスにも継承される)。`test/test_stderr_filter.py`で検証(pytest 171件・mypy通過)
- 実機確認済み。`feature/stderr-filter`としてPR #1で`develop`へマージ済み

## 今回(2026-10-06、リリースとカテゴリ色・キー修正・入力補完の検討)の作業

- **v0.2.0リリース**: `pyproject.toml`・`uv.lock`を`0.1.0`→`0.2.0`に更新し、`develop`→`main`のPR #2を出してマージ済み。タグ`v0.2.0`を`main`のマージコミット`8002792`に作成し、`origin`へプッシュ済み(2026-10-07)
- **PR #3(`feature/category-color-select`)**: アイテム編集フォームのカテゴリ選択で、選択肢は行全体をカテゴリ色の背景、選択中はカテゴリ色のバッジで表示。`category_pick_dialog.py`も各カテゴリを色付きの全幅の行にした。実機確認は未実施(`amber`の白文字の読みにくさが懸念)
- **PR #4(`fix/dialog-key-passthrough`)**: カテゴリ一覧で`未定`(選択対象外)を選択中に`e`を押すと、メインパネルで選択中のアイテムの編集が開く不具合を修正。`e`と`c`を`not self._is_dialog_open()`で抑制(`ui/keyboard.py`)。実機確認済み
- **確認済みの仕様**: 同名のアイテムでも`id`(uuid)で別々に扱われ、見積り・累積・GAP・名前変更時の記録同期はすべて`item_id`単位。同名は画面上で区別できない
- **検討中(未実装)**: 新規アイテム名の入力補完。候補は既存アイテムと実行記録の名前(重複除く)。方法1は`ui.input`の`autocomplete`(最小実装、前方一致・候補1件)、方法2はドロップダウンへの置き換え(`Enter`が登録と衝突し、IME確定のEnterの調整が必要)。補完の対象(名前のみ/カテゴリ・見積りも引き継ぐ)はユーザーの回答待ち。おすすめは方法1で名前のみ
- 開発環境: `ruff`は未導入(型チェックは`uv run mypy src`)

## 今回(2026-10-07、v0.3.0リリース)の作業

- **PR #5(`feature/today-estimate`)**: 本日だけの限定見積り(`本日の見積り`)を追加。`TodoItem`に`today_estimate_hours`・`today_estimate_date`を持ち、設定した日だけ有効(判定は`models.py`の`today_estimate_seconds()`に集約)。実行中のフローティング表示の`残り時間`は「本日の見積り − 本日の実行時間」、集計画面`アイテム別`の見積り欄は括弧書きで併記(`03:00:00 (01:30:00)`)。`GAP`・赤表示・`残りの完了時間`は従来どおり通常の見積りと累積が基準
- **PR #5(同)**: メイン画面の`o`キーで設定ダイアログ(`ui/settings_dialog.py`)を開き、`標準労働時間`(既定8.0h、0超24以下、上下ボタンは0.1刻み)を`config.json`に保存。編集フォームに「標準労働時間 − 本日の見積り合計」を`残り`/`超過`(赤字)で表示(合計は本日の実行対象・完了済み含む・通常の見積りは含めない)
- **PR #6(`feature/view-date`)**: メインパネルの表示日を`◀`・日付入力・`▶`と`Shift+←/→`で切り替え(`AppState.view_date`、保存しない)。今日以外はメインパネルのみ閲覧用で、実行・停止・`c`・`d`は無効(`is_read_only_view`)
- **PR #7(`feature/repeat-from-anchor`)**: 週次・月次を基準日以降の日だけ対象にした(`is_due_today()`)。毎日・当日は従来どおり。編集一覧は`is_due_today()`を使わず全アイテムを出すため影響しない
- **リリース**: PR #8でバージョンを`0.3.0`に更新、PR #9で`develop`→`main`、タグ`v0.3.0`を`main`のマージコミット`e0bc1ee`に作成してプッシュ済み
- **確認済みの現状**: 集計は当日のみで、土日祝の判定は集計・グラフに無い(祝日データはカレンダーの色分けだけに使用)。休日扱い(毎日アイテムの除外・標準労働時間の0扱い等)は未対応で、必要になったら設計する
- **作業環境の注意**: サンドボックスが`.venv`のPython実行を拒否するため、`uv run pytest`・`uv run mypy src`は`dangerouslyDisableSandbox`で実行する。`git push`・`gh`は認証の都合でサンドボックスから使えないため、プッシュはユーザーが`! git push ...`で実行し、PR作成の`gh`はサンドボックス外で実行する。`git fetch`は`allowed_domains`に`github.com`・`*.github.com`を付けると通る(時々403になるが再試行で通る)

## 今回(2026-10-07、テスト強化: ドメイン分析・UIカバレッジ)の作業

依頼: 「UIカバレッジ強化」「同値クラス・境界値分析」「ドメイン分析」の観点でテストを拡張する(順番はドメイン→UI。`pytest-asyncio`の追加は承認済み。`python-xdist`は導入、プロファイリングは依存を増やさず`cProfile`・`--durations`で調査)。

**ステップ1(完了・コミット`e490cf1`)**: ドメイン・リポジトリ層
- 追加: `test/domain/test_models_equivalence.py`・`test_service_boundary.py`・`test_record_layout_boundary.py`、`test/repository/`への追記(テーマ・標準労働時間・祝日CSV・`fetch_holiday_csv`)。201件→365件
- ドメイン層は行・ブランチとも既に100%だったため、方針は「カバレッジを上げる」ではなく「入力の同値クラスと境界値の網羅」。`pyproject.toml`に`[tool.coverage.run] branch = true`を追加
- 判明した仕様: 本日の見積りの秒への丸めはPythonの`round`(偶数丸め)で、0.5秒→0秒、1.5秒→2秒。テストで固定した(不具合ではない)

**ステップ2(作業中・未コミット)**: UI層
- `test/ui/test_keyboard_controller.py`(75件): `KeyboardController._on_key`に本物の`KeyEventArguments`を渡し、Escape・↑↓/j/k・Shift+←→・Enter・e・d・c・l/L/g/T/o・Delete・Cmd/Ctrl+Aを画面状態ごとの判断表で網羅。`keyboard.py`は8%→99%。変異テスト6本すべて検出
- 画面テストの土台: NiceGUIの`user`フィクスチャ(ブラウザ無し)。`pyproject.toml`に`addopts = "-p nicegui.testing.user_plugin"`・`main_file = ""`・`asyncio_mode = "auto"`を追加
- 小さなリファクタリング(挙動は不変): `main.py`の`build_app()`を、保存先リポジトリを引数で受け取る`build_app_ui(repository, config_repository, holiday_repository)`へ分離し、`build_app()`はそれを呼ぶだけにした(テストで`~/.todoapp`を汚さないため)
- `test/ui/conftest.py`(`app_env`・`app_user`フィクスチャ)、`test/ui/harness.py`(`AppEnv`・`make_item`・`press`・`click_row`・`double_click_row`・`shows`/`hides`・`click_displayed`・`select_toggle`)、`test/ui/test_app_flows.py`(31件: 表示・絞り込み・新規登録・Tab補完・実行/停止/キャンセル・完了・削除・複数選択・表示日の切り替えと閲覧用・画面切り替え・各ダイアログ)、`test_app_smoke.py`
- 画面テストの変異テスト8本はすべて検出

**画面テストで分かった`user`シミュレーションの落とし穴(次回以降も有効)**
- `should_see`/`should_not_see`は、**閉じているダイアログの中身や、非表示の祖先の下の要素も「見える」と判定する**(要素自身の`visible`しか見ない)。そのままだと「ダイアログが開く」テストが空振りで通る。祖先をたどって、閉じた`ui.dialog`・`visible=False`が無いことまで確かめる`shows`/`hides`を使うこと
- `user.find(text)`は該当が無いと例外を出す。`user.click()`は子のラベルにしか届かず、親の行に付けたクリック処理は呼ばれない(`click_row`で行へ直接送る)
- 同じ名前のラベルが複数ある(実行中は画面下部のフローティング表示にも出る)。`find`の結果から任意の1つを選ぶと、集合の順序しだいで失敗する不安定なテストになる(実際に起きて修正済み)
- 1文字のアイテム名(`A`等)はヘルプの`Cmd/Ctrl + A`などにも一致して誤爆する。`ui.toggle`は`user`のクリック非対応なので値を直接設定する。複数のダイアログに同名ボタン(`キャンセル`等)があるため、表示中のものだけを対象にする

**時間の計測**: 逐次は約1.1〜1.4秒(365件時点)で、時間の大半は`nicegui`のimport。`-n auto`は約2.95秒と逆に遅い(ワーカー起動とimportの重複)。画面テストが増えた後で再計測する。画面テスト31件は約9秒

**未完了・次の作業**
- UI層のカバレッジ強化の続き: `list_view`(編集一覧)・`edit_dialog`・`log_view`・カテゴリ関連ダイアログ・`settings_dialog`の画面テストと、必要に応じた純粋関数への切り出し
- 全体テスト・mypy strict・カバレッジの再計測と、`-n`の効果の再計測。完了したらコミット(実行前にユーザーへ確認)
- ユーザー確認済みの方針: `main`への反映(`develop`→`main`のPR)は、指示があるまで作らない

## 未実施・今後の検討事項

- 新規アイテム名の入力補完は、PR #12で`develop`へマージ済み(`Tab`で名前のみ確定、`Enter`は従来どおり登録。手動確認済み)。`main`へは未反映
- 検討中の要望(保留・未着手、2026-10-22): 曜日の始まり(日曜/月曜)を設定ダイアログ(`o`キー)の設定項目にする
  - 背景: 稼働集計の`稼働日を選ぶ`の格子は月曜始まりで固定。実行履歴カレンダー(`Shift+L`)の週表示には、すでに日曜/月曜の切り替えがあり`config.json`の`week_start`に保存している
  - 案: 設定ダイアログに`週の開始曜日`を追加して`week_start`を一元化し、実行履歴カレンダーと稼働日の格子(曜日の見出し・月初の空きの数)の両方に使う。実行履歴カレンダー内のトグルは、設定へ移すか残すかを決める。稼働日の格子だけ別の設定(`workday_week_start`)にする案は、「曜日の始まりは1つ」の方が自然なため非推奨
  - 実装の目安: `SettingsDialog`の引数と`on_save`、`main.py`の`_on_settings_save`、`WorkSummaryPanel`の格子(日曜始まりは月初の空きが`(曜日番号+1)%7`、見出しは日〜土)、`CLAUDE.md`の設定・稼働集計の記述を更新する
- 検討中の要望(未着手): 基準日が未来のとき、保存時に「◯月◯日から表示されます」と通知する。`毎日`にも基準日を持たせるかは未決定。`年次`の種別は取り下げ
- PR #3(カテゴリ選択の色付け)の`amber`の白文字の読みにくさは、実機で未確認
- 繰り返しの基準日が無い`毎日`アイテムは、過去へ遡ると常に表示される(基準日・作成日を持たせるかは未決定)

## 運用ルール(このセッションで確定した方針)

- **コミットは実行前に必ずユーザーへ確認を取ること**(以前はタスクの区切りごとに自律的にコミットしていたが、ユーザーからの指示によりこの方針に変更)
- GUIアプリの動作確認スクリーンショットは、デスクトップ全体ではなく`screencapture -x -D2`でセカンダリモニター(画面2)のみを撮影すること
- **`main`へのPR(`develop`→`main`)は、ユーザーが指示するまで作成・提案しない**
