# 設計(草案)

スコープは [scope.md](scope.md) を参照。この文書は、ツール、設定、拒否の条件の設計です。草案で、実装はまだありません。
[agy-slack-bridge](https://github.com/so5/agy-slack-bridge) の `tools/gdrive_cli.py` の挙動を、MCP のツールとして移すことを出発点にしています。

## 実装の前提(案)

- Python と公式の `mcp` SDK、stdio。既存のコード(Drive API の呼び出し、ID の取り出し、拒否リスト)を再利用するため。
- 起動: `google-mcp --profile NAME [--workspace DIR]`。環境変数 `GOOGLE_MCP_CONFIG_DIR` で設定ディレクトリを上書きする。
- `--workspace` は、ローカルのファイルを読み書きしてよい範囲。**必須の引数(絶対パス)**。agy は、MCP を、プロジェクトのディレクトリではなく、agy 自身のカレントディレクトリで起動するため(実機で確認、2026-11-28)、カレントディレクトリには頼らない。

## 設定

設定ディレクトリ(既定は `~/.config/google-mcp/`)の構成(案):

```
<config>/
  config.json            # 全体の設定。upload_deny(アップロード拒否リスト)
  profiles/NAME.json     # プロファイル(SA の鍵の取り方)
  actions.log            # 実行の記録(JSON Lines、0600)
```

- **プロファイル**(`profiles/NAME.json`、未知のキーはエラー):
  - `credentials.file`: SA の鍵(JSON)のパス。または
  - `credentials.command`: 鍵を標準出力に出すコマンド(例: パスワードマネージャーの CLI)。標準出力と標準エラーは、どこにも出さない。
  - `credentials.paths`(任意): 鍵のファイルの権限を警告する対象。
  - 許可フォルダやコマンドの制限は持たない(境界は Drive の共有。scope.md)。
- **`config.json`:** `upload_deny.names` / `upload_deny.dirs`。既定値は、`gdrive_cli.py` と同じ(`.env*`、`*.pem`、`*.key`、`*.p12`、`id_rsa*`、`id_ed25519*`、`token*.json`、`*credentials*.json`、`*secret*`、`*.kdbx` と、`.git`、`.venv`、`node_modules`、`.ssh`、`.aws`、`.gnupg`)。設定すると、既定値に足すのではなく、置き換える。
- 自分以外が書き込めるファイルとディレクトリは拒否する。読めるだけなら警告する。
- スコープ: 読み取りのツールは `drive.readonly` などの読み取り専用スコープ、書き込みのツールだけが書き込みスコープを使う(今の `gdrive_cli.py` と同じ)。

## 共通の規則

- ID は、Drive の URL でも受け付け、ID を取り出す。形が不正なら拒否する。
- ローカルのファイルは、`--workspace` の中だけを読み書きする(シンボリックリンクを解決した上で判定する)。ダウンロード先は、`<workspace>/scratch/gdrive/` に固定し、指定させない。
- 削除と、共有の権限の変更は、実装しない(移動は実装する)。
- 失敗は、`isError` で返す。Google API のエラーは、秘密を除いて、ステータス、`reason`、`message` を返す(scope.md)。
- 実行のたびに、`actions.log` に 1 行記録する(時刻、プロファイル、ツール名、成否、対象の ID)。本文などの中身は記録しない。
- 読み取りのツールには、MCP のツールの注釈 `readOnlyHint: true` を付ける(クライアントの表示のための情報で、安全の根拠にはしない)。
- テキストの返却は、`MAX_READ_CHARS`(既定 200,000 文字)で切り、切ったことを明記する。
- ツール名は、サービスの接頭辞を付ける(`drive_`、`docs_`、`sheets_`、`slides_`)。

## 段階 1: Drive のツール

| ツール | 引数 | 内容 |
|---|---|---|
| `drive_list` | `folder_id` | フォルダの中の一覧(ID、種類、更新日時、サイズ、名前) |
| `drive_search` | `name`、`in_folder`(任意) | 名前の部分一致で検索 |
| `drive_meta` | `file_id` | メタデータ |
| `drive_read` | `file_id` | テキスト化して返す(ドキュメントとスライドはテキスト、スプレッドシートは CSV。それ以外はテキストとして読めるもの) |
| `drive_download` | `file_id` | `<workspace>/scratch/gdrive/` に保存し、パスを返す |
| `drive_export_pdf` | `file_id` | ドキュメント、スプレッドシート、スライドを PDF に書き出し、`<workspace>/scratch/gdrive/` に保存してパスを返す。スプレッドシートは全タブが入る(シート単位の書き出しは提供しない。必要なら、エージェントが、返された PDF から、ページを切り出す。小さいシートは 1 タブ 1 ページだが、大きいシートは複数ページになる)。10 MB を超えると Google が拒否する(`exportSizeLimitExceeded`。権限のエラーではないと案内する) |
| `drive_comments_list` | `file_id` | コメントと返信の一覧(解決済みかどうかを含む) |
| `drive_comment_add` | `file_id`、`content` | コメントを付ける。提案モードの代わり。「コメント可」の共有でも通る |
| `drive_comment_reply` | `file_id`、`comment_id`、`content` | 返信する |
| `drive_comment_resolve` | `file_id`、`comment_id` | コメントを解決済みにする(`replies.create` の `action=resolve`) |
| `drive_mkdir` | `parent_id`、`name` | フォルダを作る。同名があれば、それを返す。マイドライブでも通る |
| `drive_rename` | `file_id`、`name` | 名前を変える |
| `drive_move` | `file_id`、`new_parent_id` | フォルダ間で移動する(マイドライブの人所有のファイルでも通ることを確認済み。所有者は変わらない) |
| `drive_copy` | `file_id`、`folder_id`、`name`(任意) | コピーを作る。コピーは SA 所有になるので、**保存先の親が共有ドライブの外なら、Google に依頼せず拒否する**(案内つき。共有ドライブ内では、実機で通ることを確認済み) |
| `drive_upload` | `folder_id`、`local_path`、`name`(任意) | ファイルを新規作成。**保存先の親が共有ドライブの外なら、Google に依頼せず拒否する**(案内つき) |
| `drive_update` | `file_id`、`local_path` | 既存ファイルの中身を置き換える。**ネイティブ形式(ドキュメント、スプレッドシート、スライド)とフォルダは拒否する**(案内つき) |

- コメントは、Drive API の機能なので、ドキュメント、スプレッドシート、スライドにも、そのまま使える。
- アップロード元(`local_path`)は、`--workspace` の中の通常ファイルで、`upload_deny` に当たらないもの。
- 拒否の案内(例):
  - マイドライブへの新規作成とコピー: 「サービスアカウントは自分の容量を持たないため、マイドライブにはファイルを新規作成(コピー)できません。共有フォルダに、人が空のファイルを作成(コピー)してから、そのファイルの更新を依頼してください。」
  - ネイティブ形式の更新: 「ドキュメント、スプレッドシート、スライドは、Drive の更新ではなく、Docs、Sheets、Slides のツールで編集してください。」

## 段階 2: Docs、Sheets、Slides のツール

共有された既存の文書が対象。文書の削除と、タブ、シート、スライドの削除は、実装しない。画像は、最初のリリース(MVP)の対象外(scope.md)。

**ツールの形(2026-11-23 決定):** 読み取りと、よく使う単純な操作は、個別のツール。書式、表、グラフ、スライドの追加などの細かい編集は、サービスごとに 1 つの `*_batch_update` ツールにする。このツールは、Google の `batchUpdate` のリクエストの配列を受け取り、**サーバーが、リクエストの種類を許可リストで検査**してから送る。

| サービス | ツール | 内容 |
|---|---|---|
| ドキュメント | `docs_read` | 本文を、見出しと段落の構造を保ったテキストで返す |
| | `docs_replace_text` | 文字列をすべて置換(`replaceAllText`。最初の 1 件だけの置換はない) |
| | `docs_batch_update` | `document_id`、`requests`。許可した種類のリクエストを、まとめて適用する |
| | `docs_create` | `folder_id`、`name`。共有ドライブの中だけ。Drive の `files.create`(`mimeType` 指定)で作る(実機で確認済み。Docs の `documents.create` は SA では `403`) |
| スプレッドシート | `sheets_info` | シート(タブ)の名前、ID、大きさ |
| | `sheets_read` | 範囲の値を読む |
| | `sheets_write` | 範囲に値を書く(`RAW` か `USER_ENTERED`) |
| | `sheets_append` | 末尾に行を追加 |
| | `sheets_batch_update` | `spreadsheet_id`、`requests`。許可した種類のリクエストを、まとめて適用する |
| | `sheets_create` | `folder_id`、`name`。共有ドライブの中だけ |
| スライド | `slides_read` | スライドの一覧と、各スライドのテキストと、オブジェクトの ID |
| | `slides_replace_text` | 文字列を置換 |
| | `slides_batch_update` | `presentation_id`、`requests`。許可した種類のリクエストを、まとめて適用する |
| | `slides_create` | `folder_id`、`name`。共有ドライブの中だけ |

- **`*_batch_update` の検査:**
  - リクエストの種類(`requests[]` の各要素のキー)が、許可リストにあるものだけを通す。**リストにない種類は、すべて拒否**する(新しい種類が Google に増えても、黙って通らない)。
  - 許可: 本文や値の追加と変更、書式(文字、段落、セル、条件付き書式、列幅、結合)、見出しと箇条書き、表の作成と編集、ページ区切り、ヘッダーとフッター、名前つき範囲、データの入力規則、グラフの作成と更新、シートの追加と名前の変更と並べ替えと複製、スライドの追加と並べ替えと、図形と表の追加、行や列、範囲の中身の削除など(文書の中身の編集)。
  - 拒否: ファイル、タブ、シート、スライドそのものの削除(`deleteSheet`、`deleteTab`、スライドを対象にした `deleteObject`。`deleteObject` は、対象がスライドかどうかを、文書を読んで判定する)。外部の URL を取りに行く種類(`insertInlineImage`、`createImage`、`replaceImage`、`replaceAllShapesWithImage`)。保護範囲の追加と変更(`addProtectedRange`、`updateProtectedRange`)。外部のデータソースに関する種類。
  - スプレッドシートのリクエストや値の、どこかの文字列に、外部の URL を取りに行く数式(`IMAGE`、`IMPORTDATA`、`IMPORTXML`、`IMPORTHTML`、`IMPORTFEED`、`IMPORTRANGE`。数式なので、文字列の中で `=` より後ろにあるもの)があれば、拒否する(画像を対象外にしたのと同じ理由。情報を URL に載せて外へ出す経路を作らない)。
  - 拒否は、`isError` で、理由と許可されている種類の一覧つきで返す。
  - 1 回の呼び出しの `requests` の数に上限を置く(案: 100)。
- **API にない、または確認できていないもの:** 提案モードでの編集(API で作れない。コメントで代替)。ピボットテーブル(`updateCells` の `pivotTable` で試す)、スピーカーノート、既存スライドのレイアウトやテーマの変更(API に該当が見つかっていない)は、実機で確認し、できなければ対象外と明記する。
- **許可リストの置き場所:** サーバーに組み込む。設定ファイルでは、変えられない(エージェントや設定の誤りで、範囲が広がらないようにするため)。
- 値と書式の上書きは、元に戻せない。Docs と Sheets と Slides は、Google 側の版の履歴で戻せる(MCP は、版の復元のツールを持たない)。

## `*_batch_update` の許可リスト(案)

リクエストの種類名は、Google の API リファレンスにある名前。実装のときに、Google の Discovery ドキュメントと突き合わせ、リストにない種類は拒否する(未知の種類を通さない)。

**ドキュメント(`docs_batch_update`)**

- 許可: `insertText`、`replaceAllText`、`deleteContentRange`、`updateTextStyle`、`updateParagraphStyle`、`createParagraphBullets`、`deleteParagraphBullets`、`insertTable`、`insertTableRow`、`insertTableColumn`、`deleteTableRow`、`deleteTableColumn`、`mergeTableCells`、`unmergeTableCells`、`updateTableCellStyle`、`updateTableRowStyle`、`updateTableColumnProperties`、`pinTableHeaderRows`、`insertPageBreak`、`insertSectionBreak`、`updateSectionStyle`、`updateDocumentStyle`、`createHeader`、`createFooter`、`deleteHeader`、`deleteFooter`、`createFootnote`、`createNamedRange`、`deleteNamedRange`、`replaceNamedRangeContent`、`addDocumentTab`、`updateDocumentTabProperties`
- 拒否: `deleteTab`(タブの削除)、`insertInlineImage`、`replaceImage`(外部 URL の取得)、`deletePositionedObject`(画像の対象外に合わせる)。上にない種類は、すべて拒否。

**スプレッドシート(`sheets_batch_update`)**

- 許可: `updateCells`(ピボットテーブルを含む。数式の検査あり)、`repeatCell`、`appendCells`、`appendDimension`、`insertDimension`、`insertRange`、`deleteDimension`、`deleteRange`、`updateDimensionProperties`、`moveDimension`、`autoResizeDimensions`、`mergeCells`、`unmergeCells`、`updateBorders`、`setDataValidation`、`addConditionalFormatRule`、`updateConditionalFormatRule`、`deleteConditionalFormatRule`、`addNamedRange`、`updateNamedRange`、`deleteNamedRange`、`addSheet`、`updateSheetProperties`、`duplicateSheet`、`addChart`、`updateChartSpec`、`updateEmbeddedObjectPosition`、`updateEmbeddedObjectBorder`、`deleteEmbeddedObject`、`updateSpreadsheetProperties`、`sortRange`、`findReplace`(数式の検査あり)、`copyPaste`、`cutPaste`、`pasteData`(数式の検査あり)、`textToColumns`、`trimWhitespace`、`deleteDuplicates`、`addBanding`、`updateBanding`、`deleteBanding`、`setBasicFilter`、`clearBasicFilter`、`addFilterView`、`updateFilterView`、`deleteFilterView`、`addSlicer`、`updateSlicerSpec`、`addDimensionGroup`、`updateDimensionGroup`、`deleteDimensionGroup`
- 拒否: `deleteSheet`、`addProtectedRange`、`updateProtectedRange`、`deleteProtectedRange`、データソース関連(`addDataSource`、`updateDataSource`、`deleteDataSource`、`refreshDataSource`、`cancelDataSourceRefresh`)。上にない種類は、すべて拒否。

**スライド(`slides_batch_update`)**

- 許可: `createSlide`、`updateSlidesPosition`、`duplicateObject`、`createShape`、`createTable`、`createLine`、`createSheetsChart`、`replaceAllShapesWithSheetsChart`、`refreshSheetsChart`、`insertText`、`deleteText`、`replaceAllText`、`updateTextStyle`、`updateParagraphStyle`、`createParagraphBullets`、`deleteParagraphBullets`、`updateShapeProperties`、`updateLineProperties`、`updateLineCategory`、`rerouteLine`、`updatePageProperties`、`updateSlideProperties`、`updatePageElementTransform`、`updatePageElementAltText`、`updatePageElementsZOrder`、`groupObjects`、`ungroupObjects`、`insertTableRows`、`insertTableColumns`、`deleteTableRow`、`deleteTableColumn`、`mergeTableCells`、`unmergeTableCells`、`updateTableCellProperties`、`updateTableBorderProperties`、`updateTableColumnProperties`、`updateTableRowProperties`
- 条件つき: `deleteObject` は、対象がスライド(ページ)なら拒否し、図形などのページ要素なら許可する。
- 拒否: `createImage`、`replaceAllShapesWithImage`、`updateImageProperties`、`createVideo`、`updateVideoProperties`。上にない種類は、すべて拒否。
- `createSheetsChart` と `replaceAllShapesWithSheetsChart` は、別のスプレッドシートの ID を取る。SA がアクセスできる範囲(Drive の共有)の中でしか読めないので、許可する。

**数式の検査(スプレッドシート)**: `updateCells`、`findReplace`、`pasteData`、`sheets_write`、`sheets_append` で書く文字列の値のうち、`=` で始まるものを見て、`IMAGE`、`IMPORTDATA`、`IMPORTXML`、`IMPORTHTML`、`IMPORTFEED`、`IMPORTRANGE` の関数名(大文字小文字を問わない)を含むものは拒否する。

## ブリッジとの契約(agy-slack-bridge 側の作業の前提)

- ブリッジは、プロジェクトごとの MCP 登録に `--profile NAME` と `--workspace <プロジェクトの絶対パス>` を書く(agy は MCP を agy 自身のカレントディレクトリで起動する)。
- 許可の単位は、`mcp(サーバー名/ツール名)`。読み取りのツール(`drive_list`、`drive_search`、`drive_meta`、`drive_read`、`drive_download`、`drive_export_pdf`、`drive_comments_list`、`docs_read`、`sheets_info`、`sheets_read`、`slides_read`)は、恒久許可にでき、書き込みのツールは、都度の承認にできる。
- `*_batch_update` は、`requests` が長くなる。ブリッジの承認ボタンの表示(文字数の上限)で、長い引数をどう見せるかは、ブリッジ側の課題(スレッドへの全文表示など)。
- ツール名と引数名(`folder_id`、`file_id`、`local_path` など)は、ブリッジが承認のボタンの表示に使う。変えるときは、ブリッジ側に伝える。
- MCP の設定ディレクトリ、インストール先、プロジェクトの設定ファイルの保護は、ブリッジが行う。

## 未決の事項

- `*_batch_update` の許可リストの確定(上の案を、Discovery ドキュメントと突き合わせる)。数式の検査が、`updateCells` の `rawValue` や `userEnteredValue` の形を、すべて拾えるか。
- 実機での確認: 既存スライドのテーマの変更(レイアウトの変更は、できないことを確認済み)。

## 決定案(承認待ち。実装時の既定として扱う)

- **鍵の取り方:** `credentials.file` と `credentials.command` の両方に対応する(どちらか一方だけを指定。両方や無指定は拒否)。ファイルは、権限が group/other から読める場合に警告する。
- **`config.json`:** `upload_deny` のほかに、上限の設定を置く。いずれも省略できる(既定値あり)。
  - `max_read_chars`(既定 200,000): テキストの返却の上限。
  - `max_download_bytes`(既定 50 MB): `drive_download` と `drive_export_pdf` の保存の上限。超えるときは、保存せずに拒否する。
  - `max_upload_bytes`(既定 50 MB): `drive_upload` と `drive_update` の上限。
  - `batch_max_requests`(既定 100): `*_batch_update` の 1 回あたりの `requests` の数。
  - 許可リスト(`*_batch_update`)は、ここに置かない(組み込みのまま)。
- **再試行:** 読み取りは、`429` と `5xx` で、指数バックオフ(最大 3 回)で再試行する。書き込みは、再試行しない(`batchUpdate` などは、二重に適用される恐れがあるため)。失敗は、そのままエラーで返す。
- **`--workspace`:** 必須(絶対パス)。ブリッジの契約: 登録時に、プロジェクトの絶対パスを `--workspace` に書く。
