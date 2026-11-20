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
| 1 | Google Drive | list, search, read, download, export, create folder, upload, update existing files |
| 2 | Google Docs, Sheets, Slides | read and edit existing shared documents |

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

## Open items

- The operation list for stage 2 (which Docs, Sheets and Slides operations become tools).
- Whether to limit creation to shared drives.
