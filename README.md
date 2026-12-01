# google-sa-mcp

(コマンドとパッケージの名前は `google-mcp` のままです。リポジトリ名だけ `google-sa-mcp` です。)

Google Drive、ドキュメント、スプレッドシート、スライドの MCP サーバー(サービスアカウント専用)。Antigravity CLI(`agy`)向けに作っていますが、stdio の MCP に対応する他の AI エージェントでも使えます。
[agy-slack-bridge](https://github.com/so5/agy-slack-bridge)(Slack から agy を操作するブリッジ)と組み合わせて使えます。

- **特徴:** アクセスの境界は、Google ドライブの共有です。サービスアカウント(SA)に共有したものだけが見えます。閲覧者なら読み取りだけ、コメント可ならコメントだけ、編集者なら編集もできます。
- 取り返しのつかない操作(削除、共有権限の変更、メール送信)は実装しません。
- 紹介: [docs/overview.md](docs/overview.md)(English: [overview.en.md](docs/overview.en.md))。
- 設計は [docs/scope.md](docs/scope.md)、[docs/design.md](docs/design.md)。ツールは 30 個(Drive 15、Docs 4、Sheets 6、Slides 4 など)。

## 使い方

```
pip install .            # または python -m venv .venv && .venv/bin/pip install .
google-mcp --profile NAME --workspace /absolute/path/of/the/project
```

- `--profile`: `~/.config/google-mcp/profiles/NAME.json`(環境変数 `GOOGLE_MCP_CONFIG_DIR` で場所を変更)。
- `--workspace`: ローカルのファイルを読み書きしてよい範囲(絶対パス、必須)。ダウンロードは `<workspace>/scratch/gdrive/` に保存します。
- プロファイル: `{"credentials": {"file": "/path/to/sa-key.json"}}` または `{"credentials": {"command": ["op", "read", "..."]}}`(標準出力に SA の鍵の JSON を出すコマンド)。
- `config.json`(任意): `upload_deny`、`max_read_chars`、`max_download_bytes`、`max_upload_bytes`、`batch_max_requests`。
- エージェントへの登録の例(agy の `.agents/mcp_config.json`): `{"mcpServers": {"google": {"command": "/path/to/.venv/bin/google-mcp", "args": ["--profile", "NAME", "--workspace", "/path/to/project"]}}}`

SA は自分の容量を持たないため、**マイドライブには新規作成とコピーができません**(共有ドライブの中だけ)。人が空のファイルを作って SA に編集者で共有し、SA が更新する使い方が基本です。詳しくは [docs/scope.md](docs/scope.md)。

テスト: `pip install -e '.[test]' && pytest`。

(English: a service-account-only MCP server for Google Drive, Docs, Sheets and Slides. Access is bounded by Drive sharing. Run `google-mcp --profile NAME --workspace /abs/path` over stdio; see docs/design.en.md. An SA cannot create or copy files in My Drive, only inside shared drives.)

## License
MIT
