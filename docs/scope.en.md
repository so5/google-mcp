# Scope

## What makes this MCP different

**With a service account (SA) alone, it enables fine-grained access control built on Google Drive's sharing.**

- Authentication is an SA key only. No OAuth user tokens (no consent screen, no app review, no refresh-token expiry).
- The boundary of what can be seen or written is Google's own sharing: only folders and files shared with the SA's email address are reachable; share as "Viewer" for read-only, "Editor" for writes.
- Within what is shared, an optional profile narrows access further, and the server's code enforces it.

An OAuth user token reaches the user's whole Drive, so it cannot be limited per folder. This MCP uses an SA instead.

## In scope

| Stage | Target | Operations |
|---|---|---|
| 1 | Google Drive | list, search, read, download, export, create folder, upload, update existing files, **rename, move between folders, copy, read and write comments (required), export to PDF (required)** |
| 2 | Google Docs, Sheets, Slides | read and edit existing shared documents: formatting, tables, images, page breaks, headers and footers, comments (required), export to PDF (required), adding and renaming spreadsheet tabs, conditional formatting, charts, adding and reordering slides, shapes, tables, speaker notes, etc. Creating new documents only inside shared drives |

- Request (2026-11-20): **everything in the following list is in scope except** Drive "revision history viewing and restore" and "trash listing": formatting, tables, images, headers and footers, suggestion-mode editing, heading-relative insertion, adding/renaming/reordering sheets, charts, pivot tables, named ranges, data validation, adding and reordering slides, shapes, speaker notes, layout and theme changes, creating new documents (shared drives only).
- **Constraints found in the APIs (Google's official docs; details in design.md):**
  - Suggestion-mode edits cannot be created through the API (only accepting and rejecting suggestions). Comments are used instead.
  - There is no dedicated pivot-table request, and no matching request was found for speaker notes or for changing an existing slide's layout or theme. Checked on a real account (2026-11-28): pivot tables (`updateCells`) and speaker notes (`insertText` into the notes-page shape) **work**. Changing an existing slide's layout is refused by Google (`layoutObjectId` cannot be updated through `updateSlideProperties`), so it **cannot be done** (create the slide again with the wanted layout).
  - Images need a publicly accessible URL that Google fetches. With no shared drive there is nowhere to store them, so **images are out of scope for the first release (MVP)** (decided 2026-11-20).
- **Verified on a real account (2026-11-20, personal My Drive, SA, folder shared as "Editor"):**
  - Move (`addParents`/`removeParents`): **works.** A human-owned txt and a native Doc moved back and forth (both `supportsAllDrives` true and false succeeded). The owner stays the human.
  - Copy (`files.copy`): **does not work.** Every format fails with `403 storageQuotaExceeded` (the copy would be SA-owned), also inside a shared folder. Unverified inside a shared drive. On failure, the same guidance as for creation is returned (a human makes the copy and shares it).
  - Comments (create, reply, resolve): **work.** They succeeded with both "Editor" and "Commenter" sharing (resolving is `replies.create` with `action=resolve`). With "Commenter", metadata updates are refused with `403`, so the SA can only comment without changing content.
  - PDF export (`files.export`): **works** for Docs, Sheets and Slides. A multi-tab spreadsheet exports **all tabs in one PDF** (one page per tab). How to export a single tab is unverified, above 10 MB it fails with `403 exportSizeLimitExceeded` ("This file is too large to be exported."; confirmed with a 30,000 rows x 12 columns sheet). It is not a permission error, so tell them apart by `reason` and report it as a size limit.
  - Creating native documents (`documents/spreadsheets/presentations.create`): **does not work.** All three return `403 PERMISSION_DENIED` in My Drive.

There is no release with stage 1 alone: **the first release comes after stage 2 is done**.

## Out of scope

- Gmail and Calendar (they need OAuth user tokens; the scripts bundled with agy-slack-bridge keep handling them).
- Sending or deleting mail, deleting Drive files, changing sharing permissions. Irreversible operations are not implemented.
- Domain-wide-delegation SAs.
- Other Google services (Chat, Contacts, Tasks, ...).
- Exposing over HTTP, multi-user hosting.

## Design principles

- The boundary is Google's sharing. The MCP has no extra narrowing feature (allowed folders, allowed commands). To separate scopes, use one SA per project and share only what that project needs. For read-only access, share with the SA as "Viewer".
- One exception: the MCP has a built-in deny list for local files that must not be uploaded (`upload_deny`). Its default is the same as agy-slack-bridge's `gdrive_cli.py`. It can be chosen in the config file (setting it replaces the default rather than adding to it).
- Irreversible operations are not implemented.
- Agent-neutral. Runs over stdio.
- Out-of-range operations are refused with an explanatory error, never silently ignored.

## Configuration

- **Config directory:** the MCP owns the default location (e.g. `~/.config/google-mcp/`), overridable with the environment variable `GOOGLE_MCP_CONFIG_DIR`. It holds profiles (SA key location, etc.) and the action log. The MCP defines the format.
- **Profile selection:** fixed at launch by an argument (`--profile NAME`). Tools do not take a profile argument, so the agent cannot switch profiles.
- **Binding to projects:** each agent's per-project MCP registration (agy: `<project>/.agents/mcp_config.json`; Claude Code: `.mcp.json`) carries `--profile NAME`. The same program is registered per project with a different profile. A project that needs several SAs registers them under different names (tool names differ, so permissions can differ).
- **UI-driven configuration:** distribution forms that use MCPB `user_config` or Claude Code plugin `userConfig` are a later-stage question. The server itself stays configurable by arguments and environment variables.
- **Split with the bridge:** protecting the config directory and the project config files, and automating the registration, are agy-slack-bridge's job. The MCP knows nothing about projects or the bridge.

## SA limitations (verified / unverified)

- Verified: an SA has no storage quota of its own, so it cannot create files in a folder in a personal My Drive (`storageQuotaExceeded`). Creating folders works. In a shared drive, creating files works too.
- Unverified: whether updating existing files works in a personal My Drive; whether creating native documents (Docs, Sheets, Slides) works.

## Creating files

- **Only file creation is blocked.** Outside shared drives (in My Drive), uploads and creating new documents are refused before asking Google. Creating folders (`mkdir`) is allowed everywhere (verified to work).
- **Detection:** check whether the destination parent folder is in a shared drive via the Drive API (`driveId`). A `storageQuotaExceeded` from Google is turned into the same guidance.
- **Guidance to the agent:** the refusal is returned as an error (`isError`), and the tool descriptions state the limit up front. The guidance centers on **a human creating a new empty file in the shared folder, after which the SA updates that file**. Shared drives need a supporting Google Workspace edition (Business Standard, Business Plus, Enterprise, Education, ...) and personal Gmail accounts cannot create them; whether users may create them is also up to the administrator (confirmed in Google's official docs). So the guidance mentions them only as a side note.
  - Example message: "A service account has no storage quota, so it cannot create new files in My Drive. Ask a human to create an empty file in the shared folder first, then request an update of that file."
- **Confirmed in Google's docs:** "Service accounts don't have storage quota and can't own files. Instead, they must upload files and folders into shared drives, or use OAuth 2.0 to upload items on behalf of a human user" (Drive API, about shared drives).
- **Unverified:** the name and default of the admin setting that lets users create shared drives; that an SA's email address can be added as a shared-drive member (the docs do not say so explicitly); whether Business Starter includes shared drives.
- **Verified (2026-11-20, real account):** in a personal My Drive, an SA could overwrite, with Drive `update`, an empty `.txt`, a short `.txt`, a Google Doc and a Google Sheet that a human had placed in a folder shared with the SA as "Editor". The owner stayed the human, storage was charged to the human, and no quota error occurred.
- **Caveat:** writing to a native document (Doc, Sheet) with Drive `update` replaces the whole content and loses formatting (it becomes plain text). Editing native documents is done through the Docs, Sheets and Slides APIs (stage 2), not Drive `update`.
- **Failed (2026-11-20, real account):** writing plain text to an empty Google Slides file with Drive `update` failed with `400` (the file was left unchanged). Presumably Slides cannot be converted from plain text (not confirmed; the error body was not captured). Slides must be edited through the Slides API.

## Drive update on native formats

Writing plain text to a Doc, Sheet or Slides file with Drive `update` either loses formatting or fails. So Drive `update` is refused for native-format files. The refusal is returned as an error (`isError`) with guidance telling the agent to use the Docs, Sheets and Slides tools to edit native formats.

## How errors are returned

Failures are returned as errors (`isError`). For Google API errors, the status, `reason` and `message` are returned to the agent, excluding anything secret (keys, tokens, auth headers), so that the agent does not retry blindly without knowing the cause.

## Open items

- The operation list for stage 2 (which Docs, Sheets and Slides operations become tools).
