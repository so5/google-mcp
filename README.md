# agy-google-mcp

Antigravity CLI (`agy`) 用の、Google 操作の MCP サーバー(開発の初期段階)。
[agy-slack-bridge](https://github.com/so5/agy-slack-bridge) に同梱している、Google 操作のスクリプト(`gdrive_cli.py` など)を、
MCP のツールとして、順次移行するためのリポジトリです。

- 最初の対象は Google Drive(サービスアカウント。共有されたフォルダだけを扱う)。
- 範囲の制限(許可するフォルダ、使えるコマンドなど)は、サーバーのコードが強制します。
- 送信・削除など、取り返しのつかない操作は実装しません。

設計はこれから決めます。まだ動くものはありません。

(English: an MCP server for Google operations, for the Antigravity CLI. Early stage; no working code yet.
It will replace the Google scripts bundled with agy-slack-bridge step by step, starting with Google Drive via service accounts.)

## License
MIT
