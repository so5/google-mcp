"""Tool errors. Messages go to the agent: no secrets, with guidance where useful."""
import json

from mcp.server.mcpserver.exceptions import ToolError

__all__ = ["ToolError", "api_error_message"]

NO_QUOTA_GUIDANCE = (
    "A service account has no storage quota, so it cannot create (or copy) files in My Drive. "
    "Ask a human to create an empty file in the shared folder first (or make the copy), "
    "share it with the service account as Editor, then request an update of that file. "
    "Creating and copying work only inside a shared drive."
)


def _body(content) -> dict:
    try:
        if isinstance(content, bytes):
            content = content.decode("utf-8", "replace")
        data = json.loads(content)
        return data.get("error", {}) if isinstance(data, dict) else {}
    except (ValueError, AttributeError, TypeError):
        return {}


def api_error_message(e) -> str:
    """Message for a googleapiclient HttpError: status, reason, message (no credentials ever appear in them)."""
    status = getattr(getattr(e, "resp", None), "status", "?")
    err = _body(getattr(e, "content", b""))
    errors = err.get("errors") or []
    reason = (errors[0].get("reason") if errors else None) or err.get("status") or "unknown"
    message = err.get("message") or ""
    out = f"Google API error: status={status} reason={reason}"
    if message:
        out += f" message={message!r}"
    if reason == "storageQuotaExceeded":
        out += "\n" + NO_QUOTA_GUIDANCE
    elif reason == "exportSizeLimitExceeded":
        out += "\nThe file is too large to export (Google's limit is 10 MB). This is not a permission error."
    elif status in (403, 404):
        out += ("\nNot found, or not shared with this service account with enough permission "
                "(reading needs Viewer; editing needs Editor; commenting needs Commenter).")
    return out
