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

- Restrictions are enforced by the server's code, not by the agent's permission system.
- Agent-neutral: runs over stdio, configured by files and environment variables. The MCP owns its default config location.
- Out-of-range operations are refused with an explanatory error, never silently ignored.

## SA limitations (verified / unverified)

- Verified: an SA has no storage quota of its own, so it cannot create files in a folder in a personal My Drive (`storageQuotaExceeded`). Creating folders works. In a shared drive, creating files works too.
- Unverified: whether updating existing files works in a personal My Drive; whether creating native documents (Docs, Sheets, Slides) works.

## Open items

- The operation list for stage 2 (which Docs, Sheets and Slides operations become tools).
- Whether a profile (allowed folders, allowed commands) layers on top of Google sharing.
- Whether to limit creation to shared drives.
