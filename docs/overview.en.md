# google-sa-mcp at a glance

**An MCP server that lets you decide how much of your Google Drive an AI agent can see, using nothing but Drive's own sharing settings.**

It offers 30 tools for Google Drive, Docs, Sheets and Slides over stdio MCP. It is built for the Antigravity CLI (`agy`), but works with any agent that speaks stdio MCP.

## Why

The usual way to let an AI agent touch Google files is to hand it a person's OAuth token. That token reaches the person's whole Drive, so "just this folder" is impossible, and you take on consent screens, app verification and `refresh_token` expiry.

google-mcp runs on a **service account (SA) key alone**.

- The agent sees only what you shared with the SA's email address.
- Share as Viewer for read-only, Commenter for comments only, Editor for editing.
- To change the scope, change the sharing in Drive. No server configuration is touched. Use one SA per project to get one scope per project.
- The agent cannot widen its own scope: the SA in use is fixed by the startup argument (`--profile`) and is not a tool parameter.

## What it can do

| Area | Main operations |
|---|---|
| Drive (15 tools) | list, search (shared drives included), read, download, export to PDF, make folders, upload, update, rename, move, copy, read/write/resolve comments |
| Docs (4) | read, replace text, `batchUpdate` (formatting, tables, headings, headers/footers, ...), create |
| Sheets (6) | tab info, read, write, append, `batchUpdate` (add tabs, conditional formatting, charts, pivot tables, data validation, ...), create |
| Slides (4) | read, replace text, `batchUpdate` (add/reorder slides, shapes, tables, speaker notes, ...), create |

11 tools are read-only and 19 write. Tools are registered with that distinction, so an agent can auto-allow reads and require approval for every write.

## Safety by design

- **Nothing irreversible is implemented.** No file deletion, no permission changes, no sending mail.
- **Out-of-scope operations fail with a clear error, never silently.** This keeps the agent from guessing wrong and retrying. Errors never contain keys or tokens.
- **The local side is bounded too.** Local files can be read or written only inside `--workspace` (an absolute path given at startup). Files likely to hold secrets (keys, `.env`, ...) are refused for upload.
- **No accidental overwrites of native files.** Writing plain text over a Doc via Drive update would destroy its formatting, so it is refused and the agent is pointed at the Docs/Sheets tools.

## Limitations

- An SA has no storage quota, so it **cannot create or copy files in My Drive** (it can inside shared drives). In My Drive the pattern is: a person creates an empty file, shares it with the SA as Editor, and the SA updates it.
- Suggesting-mode edits in Docs cannot be created through the API; use comments instead.
- Gmail and Calendar are out of scope (they need a user OAuth token).

## Quick start

```
pip install .
google-mcp --profile NAME --workspace /absolute/path/of/the/project
```

1. Create an SA in Google Cloud, issue a JSON key, and enable the Drive, Docs, Sheets and Slides APIs.
2. Share the folders or files you want the agent to see with the SA's email address.
3. Put the key location in the profile `~/.config/google-mcp/profiles/NAME.json`: `{"credentials": {"file": "/path/to/sa-key.json"}}`. The key can also come from a command (e.g. a password manager).
4. Register it with your agent as an MCP server. For agy (`<project>/.agents/mcp_config.json`):
   `{"mcpServers": {"google": {"command": "/path/to/.venv/bin/google-mcp", "args": ["--profile", "NAME", "--workspace", "/path/to/project"]}}}`

See the [README](../README.md), [scope.en.md](scope.en.md) and [design.en.md](design.en.md) for details.

## With agy-slack-bridge

[agy-slack-bridge](https://github.com/so5/agy-slack-bridge) drives agy from Slack. Its `setup_agy_project.py` configures the google-mcp registration, permissions and key location per project. A write tool runs once, and only when you press the approval button in Slack.

## License

MIT
