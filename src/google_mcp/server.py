"""MCP server: tool registration. Logic lives in drive.py / office.py; checks in policy.py."""
import functools
from dataclasses import dataclass

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import drive, office
from .actions_log import log_action
from .auth import Services
from .config import Config, ConfigError
from .errors import ToolError, api_error_message
from .workspace import Workspace


@dataclass
class App:
    services: Services
    config: Config
    workspace: Workspace
    config_dir: str
    profile_name: str


def _guarded(app: App, name: str, fn):
    """Turn failures into agent-readable ToolErrors (no secrets) and record every call."""

    @functools.wraps(fn)
    def inner(*args, **kwargs):
        target = {k: v for k, v in kwargs.items() if k.endswith("_id") and isinstance(v, str)}
        try:
            result = fn(*args, **kwargs)
        except ToolError:
            log_action(app.config_dir, app.profile_name, name, False, target)
            raise
        except ConfigError as e:
            log_action(app.config_dir, app.profile_name, name, False, target)
            raise ToolError(f"configuration problem: {e}") from None
        except Exception as e:  # noqa: BLE001 - mapped below, anything unknown is re-raised as a crash
            from google.auth.exceptions import RefreshError
            from googleapiclient.errors import HttpError

            log_action(app.config_dir, app.profile_name, name, False, target)
            if isinstance(e, HttpError):
                raise ToolError(api_error_message(e)) from None
            if isinstance(e, RefreshError):
                raise ToolError("could not get an access token for the service account; check the key in the "
                                "profile (it may be disabled or deleted)") from None
            raise
        log_action(app.config_dir, app.profile_name, name, True, target)
        return result

    return inner


def build_server(app: App) -> MCPServer:
    mcp = MCPServer("google-mcp", instructions=(
        "Google Drive, Docs, Sheets and Slides for a service account. The service account sees only what a human "
        "shared with it. It has no storage quota: it cannot create files in My Drive (creating/copying works only "
        "in a shared drive); ask a human to create an empty file and share it as Editor. Docs, Sheets and Slides "
        "files are edited with the docs_*, sheets_* and slides_* tools, not drive_update."))

    def tool(fn=None, *, read: bool):
        def register(f):
            wrapped = _guarded(app, f.__name__, f)
            mcp.tool(annotations=ToolAnnotations(read_only_hint=read, destructive_hint=False if read else None))(
                wrapped)
            return f

        return register(fn) if fn else register

    # --- Drive ---
    @tool(read=True)
    def drive_list(folder_id: str) -> str:
        """List a Drive folder (ID, type, modified time, size, name). folder_id may be a Drive URL."""
        return drive.list_folder(app, folder_id)

    @tool(read=True)
    def drive_search(name: str, in_folder: str | None = None) -> str:
        """Search files by a substring of the name, optionally inside one folder."""
        return drive.search(app, name, in_folder)

    @tool(read=True)
    def drive_meta(file_id: str) -> str:
        """Metadata of a file or folder."""
        return drive.meta(app, file_id)

    @tool(read=True)
    def drive_read(file_id: str) -> str:
        """Read a file as text (Docs and Slides as text, Sheets as CSV (first tab only), other text files as is)."""
        return drive.read(app, file_id)

    @tool(read=True)
    def drive_download(file_id: str) -> str:
        """Save a file into <workspace>/scratch/gdrive/ and return the path (Docs/Slides as PDF, Sheets as xlsx)."""
        return drive.download(app, file_id)

    @tool(read=True)
    def drive_export_pdf(file_id: str) -> str:
        """Export a Google Doc, Sheet or Slides file to PDF in <workspace>/scratch/gdrive/ and return the path.
        A spreadsheet includes all tabs (no per-sheet export; cut the pages you need from the PDF). Google refuses above 10 MB."""
        return drive.export_pdf(app, file_id)

    @tool(read=True)
    def drive_comments_list(file_id: str) -> str:
        """List the comments and replies of a file (including resolved ones)."""
        return drive.comments_list(app, file_id)

    @tool(read=False)
    def drive_comment_add(file_id: str, content: str) -> str:
        """Add a comment to a file (use this instead of suggestion-mode edits). Works with Commenter sharing.
        Returns the comment ID (e.g. "doco.XXXX"); pass the whole ID, prefix included, to reply/resolve."""
        return drive.comment_add(app, file_id, content)

    @tool(read=False)
    def drive_comment_reply(file_id: str, comment_id: str, content: str) -> str:
        """Reply to a comment. comment_id is the full ID from drive_comments_list or drive_comment_add (with its prefix)."""
        return drive.comment_reply(app, file_id, comment_id, content)

    @tool(read=False)
    def drive_comment_resolve(file_id: str, comment_id: str) -> str:
        """Mark a comment as resolved."""
        return drive.comment_resolve(app, file_id, comment_id)

    @tool(read=False)
    def drive_mkdir(parent_id: str, name: str) -> str:
        """Create a folder (returns the existing one if the name exists). Works in My Drive too."""
        return drive.mkdir(app, parent_id, name)

    @tool(read=False)
    def drive_rename(file_id: str, name: str) -> str:
        """Rename a file or folder."""
        return drive.rename(app, file_id, name)

    @tool(read=False)
    def drive_move(file_id: str, new_parent_id: str) -> str:
        """Move a file or folder to another folder."""
        return drive.move(app, file_id, new_parent_id)

    @tool(read=False)
    def drive_copy(file_id: str, folder_id: str, name: str | None = None) -> str:
        """Copy a file into a folder of a shared drive (the copy is owned by the service account, which has no
        storage quota, so copying into My Drive fails)."""
        return drive.copy(app, file_id, folder_id, name)

    @tool(read=False)
    def drive_upload(folder_id: str, local_path: str, name: str | None = None) -> str:
        """Upload a new file from the workspace. Works only when the folder is in a shared drive."""
        return drive.upload(app, folder_id, local_path, name)

    @tool(read=False)
    def drive_update(file_id: str, local_path: str) -> str:
        """Replace the content of an existing non-Google-format file with a file from the workspace."""
        return drive.update(app, file_id, local_path)

    # --- Docs ---
    @tool(read=True)
    def docs_read(document_id: str, with_indexes: bool = False) -> str:
        """Read a Google Doc as text keeping headings (#), bullets (-) and tables. with_indexes adds [start-end]
        positions for use in docs_batch_update."""
        return office.docs_read(app, document_id, with_indexes)

    @tool(read=False)
    def docs_replace_text(document_id: str, find: str, replace: str, match_case: bool = True) -> str:
        """Replace every occurrence of a string in a Google Doc."""
        return office.docs_replace_text(app, document_id, find, replace, match_case)

    @tool(read=False)
    def docs_batch_update(document_id: str, requests: list[dict]) -> str:
        """Apply Docs API batchUpdate requests (formatting, tables, bullets, headers/footers, named ranges ...).
        Only an allowlist of request types is accepted; deleting tabs and images are refused."""
        return office.docs_batch_update(app, document_id, requests)

    @tool(read=False)
    def docs_create(folder_id: str, name: str) -> str:
        """Create an empty Google Doc in a shared-drive folder."""
        return drive.create_native(app, "document", folder_id, name)

    # --- Sheets ---
    @tool(read=True)
    def sheets_info(spreadsheet_id: str) -> str:
        """Title and sheets (tabs: ID, name, size) of a spreadsheet."""
        return office.sheets_info(app, spreadsheet_id)

    @tool(read=True)
    def sheets_read(spreadsheet_id: str, range: str) -> str:
        """Read values of an A1 range such as 'Sheet1!A1:C10'. Values come back as displayed text (numbers as strings)."""
        return office.sheets_read(app, spreadsheet_id, range)

    @tool(read=False)
    def sheets_write(spreadsheet_id: str, range: str, values: list[list], value_input_option: str = "RAW") -> str:
        """Write a 2-D list of values to an A1 range (RAW or USER_ENTERED). Formulas that fetch external URLs
        (IMAGE, IMPORT*) are refused."""
        return office.sheets_write(app, spreadsheet_id, range, values, value_input_option)

    @tool(read=False)
    def sheets_append(spreadsheet_id: str, range: str, values: list[list], value_input_option: str = "RAW") -> str:
        """Append rows after the table found at the range."""
        return office.sheets_append(app, spreadsheet_id, range, values, value_input_option)

    @tool(read=False)
    def sheets_batch_update(spreadsheet_id: str, requests: list[dict]) -> str:
        """Apply Sheets API batchUpdate requests (formatting, conditional formatting, merge, tabs, charts, named
        ranges, data validation, pivot tables via updateCells ...). Only an allowlist of request types is
        accepted; deleting sheets is refused."""
        return office.sheets_batch_update(app, spreadsheet_id, requests)

    @tool(read=False)
    def sheets_create(folder_id: str, name: str) -> str:
        """Create an empty Google Sheet in a shared-drive folder."""
        return drive.create_native(app, "spreadsheet", folder_id, name)

    # --- Slides ---
    @tool(read=True)
    def slides_read(presentation_id: str) -> str:
        """List the slides with object IDs and the text of each element."""
        return office.slides_read(app, presentation_id)

    @tool(read=False)
    def slides_replace_text(presentation_id: str, find: str, replace: str, match_case: bool = True) -> str:
        """Replace every occurrence of a string in a presentation."""
        return office.slides_replace_text(app, presentation_id, find, replace, match_case)

    @tool(read=False)
    def slides_batch_update(presentation_id: str, requests: list[dict]) -> str:
        """Apply Slides API batchUpdate requests (add/reorder slides, shapes, tables, text, charts ...). Only an
        allowlist of request types is accepted; deleting slides and images are refused."""
        return office.slides_batch_update(app, presentation_id, requests)

    @tool(read=False)
    def slides_create(folder_id: str, name: str) -> str:
        """Create an empty Google Slides file in a shared-drive folder."""
        return drive.create_native(app, "presentation", folder_id, name)

    return mcp
