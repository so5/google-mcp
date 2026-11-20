# 設計(草案)

スコープは [scope.md](scope.md) を参照。この文書は、ツール、設定、拒否の条件の設計です。草案で、実装はまだありません。
[agy-slack-bridge](https://github.com/so5/agy-slack-bridge) の `tools/gdrive_cli.py` の挙動を、MCP のツールとして移すことを出発点にしています。

## 実装の前提(案)

- Python と公式の `mcp` SDK、stdio。既存のコード(Drive API の呼び出し、ID の取り出し、拒否リスト)を再利用するため。
- 起動: `google-mcp --profile NAME [--workspace DIR]`。環境変数 `GOOGLE_MCP_CONFIG_DIR` で設定ディレクトリを上書きする。
- `--workspace` は、ローカルのファイルを読み書きしてよい範囲(既定は、サーバーのカレントディレクトリ)。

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
- 削除、移動、共有の権限の変更は、実装しない。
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
| `drive_mkdir` | `parent_id`、`name` | フォルダを作る。同名があれば、それを返す。マイドライブでも通る |
| `drive_upload` | `folder_id`、`local_path`、`name`(任意) | ファイルを新規作成。**保存先の親が共有ドライブの外なら、Google に依頼せず拒否する**(案内つき) |
| `drive_update` | `file_id`、`local_path` | 既存ファイルの中身を置き換える。**ネイティブ形式(ドキュメント、スプレッドシート、スライド)とフォルダは拒否する**(案内つき) |

- アップロード元(`local_path`)は、`--workspace` の中の通常ファイルで、`upload_deny` に当たらないもの。
- 拒否の案内(例):
  - マイドライブへの新規作成: 「サービスアカウントは自分の容量を持たないため、マイドライブにはファイルを新規作成できません。共有フォルダに、人が空のファイルを作成してから、そのファイルの更新を依頼してください。」
  - ネイティブ形式の更新: 「ドキュメント、スプレッドシート、スライドは、Drive の更新ではなく、Docs、Sheets、Slides のツールで編集してください。」

## 段階 2: Docs、Sheets、Slides のツール(案。操作の一覧は未決)

共通: 共有された既存の文書だけが対象。新規作成のツールは、共有ドライブの条件(scope.md)を満たす場合に限る。文書の削除、タブやスライドの削除は、実装しない。汎用の一括更新(`batchUpdate` をそのまま渡す)は、範囲を絞れないので、提供しない。

| サービス | ツール(案) | 内容 |
|---|---|---|
| ドキュメント | `docs_read` | 本文を、見出しと段落の構造を保ったテキストで返す |
| | `docs_append_text` | 末尾にテキストを追加 |
| | `docs_replace_text` | 文字列を置換(全体、または最初の 1 件) |
| | `docs_insert_text` | 指定の位置にテキストを挿入 |
| スプレッドシート | `sheets_info` | シート(タブ)の名前、大きさ |
| | `sheets_read` | 範囲の値を読む |
| | `sheets_write` | 範囲に値を書く(`RAW` か `USER_ENTERED`) |
| | `sheets_append` | 末尾に行を追加 |
| スライド | `slides_read` | スライドの一覧と、各スライドのテキストと、オブジェクトの ID |
| | `slides_replace_text` | 文字列を置換 |
| | `slides_insert_text` | 指定のオブジェクトにテキストを挿入 |

- 画像、表、書式、図形、グラフ、新しいスライドの追加は、最初のリリースの対象外とする(案)。必要になったら、個別のツールとして足す。
- 範囲の値の書き込みは、元の値を上書きする。Docs と Sheets と Slides は、Google 側の版の履歴で戻せる(MCP は、版の復元のツールを持たない)。

## ブリッジとの契約(agy-slack-bridge 側の作業の前提)

- ブリッジは、プロジェクトごとの MCP 登録に `--profile NAME`(と、必要なら `--workspace`)を書く。
- 許可の単位は、`mcp(サーバー名/ツール名)`。読み取りのツール(`drive_list`、`drive_search`、`drive_meta`、`drive_read`、`drive_download`、`docs_read`、`sheets_info`、`sheets_read`、`slides_read`)は、恒久許可にでき、書き込みのツールは、都度の承認にできる。
- ツール名と引数名(`folder_id`、`file_id`、`local_path` など)は、ブリッジが承認のボタンの表示に使う。変えるときは、ブリッジ側に伝える。
- MCP の設定ディレクトリ、インストール先、プロジェクトの設定ファイルの保護は、ブリッジが行う。

## 未決の事項

- 段階 2 の操作の一覧の確定(上の表は案)。
- プロファイルで、`credentials.file` に対応するか(`credentials.command` だけにするか)。
- `config.json` の置き場所と形式(`upload_deny` だけか、ほかの設定も入れるか)。
- `--workspace` の既定値(サーバーのカレントディレクトリ)が、各エージェントで、プロジェクトのディレクトリになるか(agy で確認が要る)。
- 大きなファイルの扱い(`drive_read` の上限、`drive_download` の大きさの上限)。
- Google API の一時的なエラーの再試行。
