# Design (draft)

See [scope.en.md](scope.en.md) for the scope. This document covers tools, configuration and refusal conditions. It is a draft; nothing is implemented yet.
The starting point is to carry the behavior of `tools/gdrive_cli.py` in [agy-slack-bridge](https://github.com/so5/agy-slack-bridge) over to MCP tools.

## Implementation assumptions (proposal)

- Python with the official `mcp` SDK, over stdio, to reuse the existing code (Drive API calls, ID extraction, deny list).
- Launch: `google-mcp --profile NAME [--workspace DIR]`. The environment variable `GOOGLE_MCP_CONFIG_DIR` overrides the config directory.
- `--workspace` is the range in which local files may be read or written (default: the server's current directory).

## Configuration

Layout of the config directory (default `~/.config/google-mcp/`), proposed:

```
<config>/
  config.json            # global settings: upload_deny
  profiles/NAME.json     # profiles (how to obtain the SA key)
  actions.log            # action log (JSON Lines, 0600)
```

- **Profile** (`profiles/NAME.json`; unknown keys are errors):
  - `credentials.file`: path to the SA key (JSON), or
  - `credentials.command`: a command that prints the key to stdout (e.g. a password-manager CLI). Its stdout and stderr are never shown anywhere.
  - `credentials.paths` (optional): key files whose permissions are warned about.
  - No allowed-folder or command restrictions (the boundary is Drive sharing; see scope).
- **`config.json`:** `upload_deny.names` / `upload_deny.dirs`. Defaults are the same as `gdrive_cli.py` (`.env*`, `*.pem`, `*.key`, `*.p12`, `id_rsa*`, `id_ed25519*`, `token*.json`, `*credentials*.json`, `*secret*`, `*.kdbx`, and `.git`, `.venv`, `node_modules`, `.ssh`, `.aws`, `.gnupg`). Setting a value replaces the default rather than adding to it.
- Files and directories writable by others are refused; merely readable ones produce a warning.
- Scopes: read tools use read-only scopes (e.g. `drive.readonly`); only write tools use write scopes (same as today's `gdrive_cli.py`).

## Common rules

- IDs are also accepted as Drive URLs (the ID is extracted); malformed IDs are refused.
- Local files are read and written only inside `--workspace` (symlinks resolved before checking). Downloads go to `<workspace>/scratch/gdrive/`, fixed and not selectable.
- Delete, move and changing sharing permissions are not implemented.
- Failures are returned with `isError`. For Google API errors, status, `reason` and `message` are returned, minus secrets (scope).
- Every call appends one line to `actions.log` (time, profile, tool, success, target ID). Content such as bodies is not recorded.
- Read tools carry the MCP tool annotation `readOnlyHint: true` (information for client display, not a safety basis).
- Returned text is cut at `MAX_READ_CHARS` (default 200,000) and the cut is stated.
- Tool names carry a service prefix (`drive_`, `docs_`, `sheets_`, `slides_`).

## Stage 1: Drive tools

| Tool | Arguments | What it does |
|---|---|---|
| `drive_list` | `folder_id` | list a folder (ID, type, modified time, size, name) |
| `drive_search` | `name`, `in_folder` (optional) | substring search by name |
| `drive_meta` | `file_id` | metadata |
| `drive_read` | `file_id` | return as text (Docs and Slides as text, Sheets as CSV, otherwise readable text) |
| `drive_download` | `file_id` | save under `<workspace>/scratch/gdrive/` and return the path |
| `drive_mkdir` | `parent_id`, `name` | create a folder; return the existing one if the name exists. Works in My Drive |
| `drive_upload` | `folder_id`, `local_path`, `name` (optional) | create a new file. **Refused, without asking Google, if the destination parent is outside a shared drive** (with guidance) |
| `drive_update` | `file_id`, `local_path` | replace the content of an existing file. **Native formats (Docs, Sheets, Slides) and folders are refused** (with guidance) |

- The upload source (`local_path`) must be a regular file inside `--workspace` that does not match `upload_deny`.
- Example guidance:
  - Creating in My Drive: "A service account has no storage quota, so it cannot create new files in My Drive. Ask a human to create an empty file in the shared folder first, then request an update of that file."
  - Updating a native format: "Edit Docs, Sheets and Slides with the Docs, Sheets and Slides tools, not Drive update."

## Stage 2: Docs, Sheets and Slides tools (proposal; the operation list is open)

Common: only existing shared documents are targeted. Any creation tool is limited to cases that meet the shared-drive condition (scope). Deleting documents, tabs or slides is not implemented. A generic batch update (passing `batchUpdate` straight through) is not offered, because it cannot be narrowed.

| Service | Tool (proposal) | What it does |
|---|---|---|
| Docs | `docs_read` | body as text, keeping heading and paragraph structure |
| | `docs_append_text` | append text at the end |
| | `docs_replace_text` | replace a string (all, or the first match) |
| | `docs_insert_text` | insert text at a position |
| Sheets | `sheets_info` | sheet (tab) names and sizes |
| | `sheets_read` | read values of a range |
| | `sheets_write` | write values to a range (`RAW` or `USER_ENTERED`) |
| | `sheets_append` | append rows at the end |
| Slides | `slides_read` | list slides with each slide's text and object IDs |
| | `slides_replace_text` | replace a string |
| | `slides_insert_text` | insert text into a given object |

- Images, tables, formatting, shapes, charts and adding new slides are out of scope for the first release (proposal); add them as separate tools when needed.
- Writing values overwrites the previous ones. Docs, Sheets and Slides can be rolled back through Google's version history (the MCP has no tool to restore versions).

## Contract with the bridge (assumptions for agy-slack-bridge work)

- The bridge writes `--profile NAME` (and `--workspace` if needed) into each project's MCP registration.
- The permission unit is `mcp(server-name/tool-name)`. Read tools (`drive_list`, `drive_search`, `drive_meta`, `drive_read`, `drive_download`, `docs_read`, `sheets_info`, `sheets_read`, `slides_read`) can be permanently allowed; write tools can require per-call approval.
- Tool and argument names (`folder_id`, `file_id`, `local_path`, ...) are used by the bridge for approval-button text. Changes must be communicated to the bridge side.
- Protecting the MCP config directory, the install directory and the project config files is done by the bridge.

## Open items

- Finalizing the stage 2 operation list (the table above is a proposal).
- Whether profiles support `credentials.file` (or only `credentials.command`).
- Location and format of `config.json` (only `upload_deny`, or other settings too).
- Whether `--workspace`'s default (the server's current directory) is the project directory in each agent (needs checking in agy).
- Large-file handling (limits for `drive_read` and `drive_download`).
- Retrying transient Google API errors.
