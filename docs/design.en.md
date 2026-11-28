# Design (draft)

See [scope.en.md](scope.en.md) for the scope. This document covers tools, configuration and refusal conditions. It is a draft; nothing is implemented yet.
The starting point is to carry the behavior of `tools/gdrive_cli.py` in [agy-slack-bridge](https://github.com/so5/agy-slack-bridge) over to MCP tools.

## Implementation assumptions (proposal)

- Python with the official `mcp` SDK, over stdio, to reuse the existing code (Drive API calls, ID extraction, deny list).
- Launch: `google-mcp --profile NAME [--workspace DIR]`. The environment variable `GOOGLE_MCP_CONFIG_DIR` overrides the config directory.
- `--workspace` is the range in which local files may be read or written. **A required argument (absolute path)**: agy starts MCP servers in agy's own current directory, not the project directory (verified on a real agy, 2026-11-28), so the current directory is not relied on.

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
- Delete and changing sharing permissions are not implemented (move is).
- Failures are returned with `isError`. For Google API errors, status, `reason` and `message` are returned, minus secrets (scope).
- Every call appends one line to `actions.log` (time, profile, tool, success, target ID). Content such as bodies is not recorded.
- Read tools carry the MCP tool annotation `readOnlyHint: true` (information for client display, not a safety basis).
- Returned text is cut at `MAX_READ_CHARS` (default 200,000) and the cut is stated.
- Tool names carry a service prefix (`drive_`, `docs_`, `sheets_`, `slides_`).

## Stage 1: Drive tools

| Tool | Arguments | What it does |
|---|---|---|
| `drive_list` | `folder_id` | List a folder (ID, type, modified time, size, name) |
| `drive_search` | `name`, `in_folder` (optional) | Substring search by name |
| `drive_meta` | `file_id` | Metadata |
| `drive_read` | `file_id` | Return as text (Docs and Slides as text, Sheets as CSV; otherwise anything readable as text) |
| `drive_download` | `file_id` | Save to `<workspace>/scratch/gdrive/` and return the path |
| `drive_export_pdf` | `file_id` | Export a Doc, Sheet or Slides file to PDF, save to `<workspace>/scratch/gdrive/` and return the path. A spreadsheet includes all tabs (exporting a single sheet is not provided; if needed, the agent cuts pages out of the returned PDF. A small sheet is one page per tab, a large sheet spans several pages). Google refuses above 10 MB (`exportSizeLimitExceeded`; explain that it is not a permission error) |
| `drive_comments_list` | `file_id` | List comments and replies (including whether resolved) |
| `drive_comment_add` | `file_id`, `content` | Add a comment. Stands in for suggestion mode. Works with "Commenter" sharing |
| `drive_comment_reply` | `file_id`, `comment_id`, `content` | Reply |
| `drive_comment_resolve` | `file_id`, `comment_id` | Mark resolved (`replies.create` with `action=resolve`) |
| `drive_mkdir` | `parent_id`, `name` | Create a folder; return the existing one if the name exists. Works in My Drive |
| `drive_rename` | `file_id`, `name` | Rename |
| `drive_move` | `file_id`, `new_parent_id` | Move between folders (verified to work on human-owned files in My Drive; the owner does not change) |
| `drive_copy` | `file_id`, `folder_id`, `name` (optional) | Copy. The copy would be SA-owned, so **if the destination parent is outside a shared drive it is refused without asking Google** (with guidance; verified to work inside a shared drive on a real account) |
| `drive_upload` | `folder_id`, `local_path`, `name` (optional) | Create a new file. **Refused without asking Google if the destination parent is outside a shared drive** (with guidance) |
| `drive_update` | `file_id`, `local_path` | Replace the content of an existing file. **Native formats (Docs, Sheets, Slides) and folders are refused** (with guidance) |

- Comments are a Drive API feature, so they work as-is on Docs, Sheets and Slides too.
- The upload source (`local_path`) must be a regular file inside `--workspace` that does not match `upload_deny`.
- Refusal guidance (examples):
  - Creating or copying in My Drive: "A service account has no storage quota, so it cannot create (copy) files in My Drive. Ask a human to create (copy) an empty file in the shared folder first, then request an update of that file."
  - Updating native formats: "Edit Docs, Sheets and Slides with the Docs, Sheets and Slides tools, not with Drive update."

## Stage 2: Docs, Sheets and Slides tools

They target existing shared documents. Deleting documents, and deleting tabs, sheets or slides, is not implemented. Images are out of scope for the first release (MVP) (scope.md).

**Tool shape (decided 2026-11-23):** reads and common simple operations are individual tools. Detailed edits (formatting, tables, charts, adding slides, ...) go through one `*_batch_update` tool per service. It takes an array of Google `batchUpdate` requests, and **the server checks the request types against an allowlist** before sending.

| Service | Tool | What it does |
|---|---|---|
| Docs | `docs_read` | Return the body as text that keeps heading and paragraph structure |
| | `docs_replace_text` | Replace every occurrence of a string (`replaceAllText`; there is no first-match-only replacement) |
| | `docs_batch_update` | `document_id`, `requests`. Apply allowed request types together |
| | `docs_create` | `folder_id`, `name`. Shared drives only. Created through Drive `files.create` with a `mimeType` (verified on a real account; the Docs `documents.create` returns `403` for an SA) |
| Sheets | `sheets_info` | Sheet (tab) names, IDs, sizes |
| | `sheets_read` | Read the values of a range |
| | `sheets_write` | Write values to a range (`RAW` or `USER_ENTERED`) |
| | `sheets_append` | Append rows |
| | `sheets_batch_update` | `spreadsheet_id`, `requests`. Apply allowed request types together |
| | `sheets_create` | `folder_id`, `name`. Shared drives only |
| Slides | `slides_read` | List slides with each slide's text and object IDs |
| | `slides_replace_text` | Replace a string |
| | `slides_batch_update` | `presentation_id`, `requests`. Apply allowed request types together |
| | `slides_create` | `folder_id`, `name`. Shared drives only |

- **Checks in `*_batch_update`:**
  - Only request types (the key of each element of `requests[]`) on the allowlist pass. **Every type not on the list is refused** (a request type Google adds later does not pass silently).
  - Allowed: adding and changing text and values, formatting (text, paragraph, cell, conditional formatting, column width, merge), headings and bullets, creating and editing tables, page breaks, headers and footers, named ranges, data validation, creating and updating charts, adding, renaming, reordering and duplicating sheets, adding and reordering slides and adding shapes and tables, deleting rows, columns and range contents (editing the document's content).
  - Refused: deleting a file, tab, sheet or slide itself (`deleteSheet`, `deleteTab`, `deleteObject` aimed at a slide; for `deleteObject` the server reads the document to decide whether the target is a slide). Types that make Google fetch an external URL (`insertInlineImage`, `createImage`, `replaceImage`, `replaceAllShapesWithImage`). Adding or changing protected ranges (`addProtectedRange`, `updateProtectedRange`). Types about external data sources.
  - Any string in a Sheets request or value that holds a formula (a function name appearing after an `=`) calling a function that fetches external URLs (`IMAGE`, `IMPORTDATA`, `IMPORTXML`, `IMPORTHTML`, `IMPORTFEED`, `IMPORTRANGE`) are refused (same reason images are out of scope: no route to carry information out in a URL).
  - A refusal is returned with `isError`, the reason and the list of allowed types.
  - The number of `requests` per call is capped (proposal: 100).
- **Not in the APIs, or unconfirmed:** suggestion-mode edits (not creatable via the API; comments instead). Pivot tables (to be tried through `pivotTable` in `updateCells`), speaker notes, and changing an existing slide's layout or theme (no matching request found): check on a real account and state them as out of scope if they cannot be done.
- **Where the allowlist lives:** built into the server. It cannot be changed in the config file (so that an agent or a config mistake cannot widen the range).
- Overwriting values and formatting cannot be undone by the MCP. Docs, Sheets and Slides can be restored through Google's version history (the MCP has no restore tool).

## `*_batch_update` allowlist (proposal)

Request type names are the ones in Google's API reference. At implementation time, compare against Google's Discovery document; types not on the list are refused (unknown types never pass).

**Docs (`docs_batch_update`)**

- Allowed: `insertText`, `replaceAllText`, `deleteContentRange`, `updateTextStyle`, `updateParagraphStyle`, `createParagraphBullets`, `deleteParagraphBullets`, `insertTable`, `insertTableRow`, `insertTableColumn`, `deleteTableRow`, `deleteTableColumn`, `mergeTableCells`, `unmergeTableCells`, `updateTableCellStyle`, `updateTableRowStyle`, `updateTableColumnProperties`, `pinTableHeaderRows`, `insertPageBreak`, `insertSectionBreak`, `updateSectionStyle`, `updateDocumentStyle`, `createHeader`, `createFooter`, `deleteHeader`, `deleteFooter`, `createFootnote`, `createNamedRange`, `deleteNamedRange`, `replaceNamedRangeContent`, `addDocumentTab`, `updateDocumentTabProperties`
- Refused: `deleteTab` (deleting a tab), `insertInlineImage`, `replaceImage` (external URL fetch), `deletePositionedObject` (follows images being out of scope). Everything not listed is refused.

**Sheets (`sheets_batch_update`)**

- Allowed: `updateCells` (including pivot tables; formula check applies), `repeatCell`, `appendCells`, `appendDimension`, `insertDimension`, `insertRange`, `deleteDimension`, `deleteRange`, `updateDimensionProperties`, `moveDimension`, `autoResizeDimensions`, `mergeCells`, `unmergeCells`, `updateBorders`, `setDataValidation`, `addConditionalFormatRule`, `updateConditionalFormatRule`, `deleteConditionalFormatRule`, `addNamedRange`, `updateNamedRange`, `deleteNamedRange`, `addSheet`, `updateSheetProperties`, `duplicateSheet`, `addChart`, `updateChartSpec`, `updateEmbeddedObjectPosition`, `updateEmbeddedObjectBorder`, `deleteEmbeddedObject`, `updateSpreadsheetProperties`, `sortRange`, `findReplace` (formula check applies), `copyPaste`, `cutPaste`, `pasteData` (formula check applies), `textToColumns`, `trimWhitespace`, `deleteDuplicates`, `addBanding`, `updateBanding`, `deleteBanding`, `setBasicFilter`, `clearBasicFilter`, `addFilterView`, `updateFilterView`, `deleteFilterView`, `addSlicer`, `updateSlicerSpec`, `addDimensionGroup`, `updateDimensionGroup`, `deleteDimensionGroup`
- Refused: `deleteSheet`, `addProtectedRange`, `updateProtectedRange`, `deleteProtectedRange`, data-source types (`addDataSource`, `updateDataSource`, `deleteDataSource`, `refreshDataSource`, `cancelDataSourceRefresh`). Everything not listed is refused.

**Slides (`slides_batch_update`)**

- Allowed: `createSlide`, `updateSlidesPosition`, `duplicateObject`, `createShape`, `createTable`, `createLine`, `createSheetsChart`, `replaceAllShapesWithSheetsChart`, `refreshSheetsChart`, `insertText`, `deleteText`, `replaceAllText`, `updateTextStyle`, `updateParagraphStyle`, `createParagraphBullets`, `deleteParagraphBullets`, `updateShapeProperties`, `updateLineProperties`, `updateLineCategory`, `rerouteLine`, `updatePageProperties`, `updateSlideProperties`, `updatePageElementTransform`, `updatePageElementAltText`, `updatePageElementsZOrder`, `groupObjects`, `ungroupObjects`, `insertTableRows`, `insertTableColumns`, `deleteTableRow`, `deleteTableColumn`, `mergeTableCells`, `unmergeTableCells`, `updateTableCellProperties`, `updateTableBorderProperties`, `updateTableColumnProperties`, `updateTableRowProperties`
- Conditional: `deleteObject` is refused when the target is a slide (page) and allowed for page elements such as shapes.
- Refused: `createImage`, `replaceAllShapesWithImage`, `updateImageProperties`, `createVideo`, `updateVideoProperties`. Everything not listed is refused.
- `createSheetsChart` and `replaceAllShapesWithSheetsChart` take another spreadsheet's ID. They can only read within what the SA can access (Drive sharing), so they are allowed.

**Formula check (Sheets)**: among string values written by `updateCells`, `findReplace`, `pasteData`, `sheets_write` and `sheets_append`, any that start with `=` and contain the function names `IMAGE`, `IMPORTDATA`, `IMPORTXML`, `IMPORTHTML`, `IMPORTFEED` or `IMPORTRANGE` (case-insensitive) are refused.

## Contract with the bridge (assumptions for agy-slack-bridge work)

- The bridge writes `--profile NAME` and `--workspace <absolute project path>` into each project's MCP registration (agy starts MCP servers in agy's own current directory).
- The permission unit is `mcp(server-name/tool-name)`. Read tools (`drive_list`, `drive_search`, `drive_meta`, `drive_read`, `drive_download`, `drive_export_pdf`, `drive_comments_list`, `docs_read`, `sheets_info`, `sheets_read`, `slides_read`) can be permanently allowed; write tools can require per-call approval.
- `*_batch_update` makes `requests` long. How the bridge's approval button shows long arguments (character limit) is the bridge's problem (e.g. show the full text in the thread).
- Tool and argument names (`folder_id`, `file_id`, `local_path`, ...) are used by the bridge for approval-button text. Changes must be communicated to the bridge side.
- Protecting the MCP config directory, the install directory and the project config files is done by the bridge.

## Open items

- Finalizing the `*_batch_update` allowlist (compare the proposal above against the Discovery document). Whether the formula check catches every shape of `userEnteredValue` in `updateCells`.
- To verify on a real account: changing an existing slide's theme (changing its layout is confirmed impossible).

## Proposed decisions (awaiting approval; treated as defaults at implementation time)

- **Credentials:** support both `credentials.file` and `credentials.command` (exactly one; both or neither is refused). A file readable by group/other triggers a warning.
- **`config.json`:** besides `upload_deny`, it holds limits. All optional (with defaults).
  - `max_read_chars` (default 200,000): cap on returned text.
  - `max_download_bytes` (default 50 MB): cap for saving by `drive_download` and `drive_export_pdf`; above it, refuse without saving.
  - `max_upload_bytes` (default 50 MB): cap for `drive_upload` and `drive_update`.
  - `batch_max_requests` (default 100): `requests` per `*_batch_update` call.
  - The `*_batch_update` allowlist is not here (stays built in).
- **Retries:** reads retry on `429` and `5xx` with exponential backoff (up to 3 times). Writes are not retried (`batchUpdate` etc. could be applied twice). Failures are returned as errors as they are.
- **`--workspace`:** required (absolute path). Bridge contract: registration writes the project's absolute path into `--workspace`.
