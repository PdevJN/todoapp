# 繰り返しアイテムを稼働日だけ表示する 設計

## 目的と使い方

仕事の繰り返しアイテム(毎朝のメール確認・週次の定例など)が、土日祝や休みにした日のメインパネルに出ないようにする。家事など休日も行うアイテムは出したままにできるよう、アイテムごとに選ぶ。

- 対象は繰り返し(`毎日`・`週次`・`月次`)のアイテム。既定はオフで、既存のアイテムの表示は変わらない
- 対象日が稼働日でない場合、その回は**出さない**(前後の稼働日へずらさない)。例: `毎月25日`が土曜なら、その月は出ない
- `間隔`(隔日・隔週・2か月おきなど)は、従来どおり**暦日で数える**。当たった日が稼働日でなければ出さないだけで、対象日の並びは変わらない

## 稼働日の判定

- 日付の移動(`←`・`→`)・稼働集計と同じ`domain/work_summary.py`の`is_workday(day, overrides, holidays)`を使う。既定は平日(土日・祝日を除く)で、`稼働日を選ぶ`の格子での上書き(`workday_overrides`)が優先される。例: 格子で稼働日にした土曜には出し、オフにした平日には出さない
- 祝日データ(`~/.todoapp/holidays.json`)が無い場合は、既存の判定どおり土日だけを除く

## 保存データ

- `TodoItem.workdays_only: bool`(既定`False`)を足す。`True`のときだけ`todos.json`へ保存し、無い・真偽値でない値は`False`として読む。任意項目のため、スキーマの`version`は上げない(3のまま)
- 繰り返し以外(`当日`・`未定`)のアイテムは`False`に揃える(スケジュールに合わない値は持たせない)

## 判定(`domain/models.py`)

- `is_due_today(item, today, is_workday: bool = True) -> bool`: 従来の判定に加えて、`item.workdays_only`がオンで`is_workday`が`False`なら`False`を返す。`is_workday`は呼び出し側が`today`について求めた値を渡す(関数の中で祝日などは調べない)。既定の`True`では従来と同じ結果になる
- `next_due_dates(item, start, count, is_workday: Callable[[date], bool] | None = None) -> list[date]`: 各日に`is_workday(day)`を求めて`is_due_today()`へ渡す。`None`なら全ての日を稼働日として扱う(従来どおり)

## サービス(`domain/service.py`)

- `TodoService.set_holidays(holidays: Mapping[date, str]) -> None`: 祝日データを持たせる。`TodoService`は全画面で共有するため、画面を開くとき(`main.py`で祝日を読み込んだ直後)と、祝日の手動更新(`_refresh_holidays()`)で取得に成功した後に呼ぶ。未設定の間は空(土日だけを除く)
- `TodoService.is_workday(day: date) -> bool`: `is_workday(day, self._data.workday_overrides, 持っている祝日データ)`
- `TodoService.items_due_today(today, done_filter)`: `is_due_today(item, today, self.is_workday(today))`で絞り込む。メインパネル・`本日の見積り`の合計・終了予定・見積りなし・割り込みの予定タスク候補・カテゴリ一覧の`本日のタスク`など、これを通る全ての画面に反映される
- `TodoService.set_item_workdays_only(item_id: str, workdays_only: bool) -> None`: `@undoable("稼働日だけ表示の設定")`。繰り返し以外のアイテムでは`False`にする。編集フォームの保存では、名前などの変更と同じ`undo_group`にまとめる(1件のUndo)

## 画面

### 編集フォーム(`ui/edit_dialog.py`)

- スケジュールが繰り返し(`毎日`・`週次`・`月次`)のときだけ、`稼働日だけ表示`のスイッチを出す(マーカー`edit-workdays-only`)。`当日`・`未定`に切り替えると隠し、保存すると`False`になる
- `次の対象日`は、入力中の設定と`TodoService.is_workday`で休日を飛ばして出す。従来は`毎日`の間隔1では出さないが、スイッチがオンなら毎日ではなくなるため出す(スイッチの切り替えで即時に出し入れする)

### スケジュールのバッジ(`ui/formatting.py`)

- `schedule_label(item)`は、`workdays_only`がオンのとき末尾に`・稼働日`を付ける。例: `毎日・稼働日`、`隔週・稼働日`、`2か月おき 第2水曜・稼働日`。メインパネルのバッジと編集一覧の`スケジュール`列の両方に出る
- `next_due_text(item, today, is_workday)`(マウスオーバーの`次の対象日`)は休日を飛ばす。`毎日`の間隔1でも、`workdays_only`がオンなら出す。呼び出し側(`main_view.py`・`list_view.py`)は`TodoService.is_workday`を渡す

## 変えないもの

- 実行中のアイテムは、従来どおり絞り込みに関わらずメインパネルに表示する(0:00の分割でも計測を続ける)
- 編集一覧は全てのアイテムを出す(スケジュールの絞り込みは種別のまま)
- 完了・スキップ・繰越・終了日・作業ログ・集計画面・稼働集計
- キー操作(`SHORTCUT_KEYS`・ヘルプのキー一覧は変更なし)
- 新規登録欄(新しいアイテムは常にオフ。設定は編集フォームから)

## テスト

- `is_due_today()`: オンで土曜・日曜・祝日は`False`、平日は`True`。格子で稼働日にした土曜は`True`、オフにした平日は`False`(呼び出し側の判定を渡す)。オフなら休日でも従来どおり。`当日`・`未定`は対象外のまま
- 間隔との組み合わせ: 隔日で、当たった日が土曜なら出さず、次の当たり(月曜)は暦日のまま出る。`毎月25日`が土曜の月は出ない(前後へずらさない)
- `next_due_dates()`: 休日を飛ばす。`is_workday`が`None`なら従来どおり
- `TodoService`: `items_due_today()`が祝日・格子の上書きを反映する。`set_holidays()`前は土日だけを除く。`set_item_workdays_only()`はUndoで戻り、繰り返し以外では`False`になる
- 保存: `True`のときだけ保存され、読み直しで戻る。無い・不正な値は`False`
- 整形: `schedule_label()`の`・稼働日`、`next_due_text()`が間隔1の毎日でもオンなら出す
- 画面: 編集フォームでスイッチが繰り返しのときだけ出る、保存・Undoで1件として戻る、`当日`に変えて保存するとオフになる。休日を表示日にしたメインパネルでオンのアイテムが出ず、オフのアイテムは出る。実行中のアイテムは休日でも出る。ヒント文の文言(`稼働日`など)が既存の画面テストの文字検索に当たらないことを確認する

## ドキュメント

- `CLAUDE.md`の`アイテムとスケジュール`の節に仕様を追記する
- `README.md`の機能一覧に1文足す
