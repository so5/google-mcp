# google-mcp

Google 操作の MCP サーバー(開発の初期段階)。Antigravity CLI(`agy`)向けに作っていますが、MCP に対応する他の AI エージェントでも使えることを目指します。
[agy-slack-bridge](https://github.com/so5/agy-slack-bridge) に同梱している、Google 操作のスクリプト(`gdrive_cli.py` など)を、
MCP のツールとして、順次移行するためのリポジトリです。

- 最初の対象は Google Drive(サービスアカウント。共有されたフォルダだけを扱う)。
- 範囲の制限(許可するフォルダ、使えるコマンドなど)は、サーバーのコードが強制します。
- 送信・削除など、取り返しのつかない操作は実装しません。

設計はこれから決めます。まだ動くものはありません。

(English: an MCP server for Google operations, built for the Antigravity CLI but meant to work with any MCP-capable agent. Early stage; no working code yet.
It will replace the Google scripts bundled with agy-slack-bridge step by step, starting with Google Drive via service accounts.)

## License
MIT
