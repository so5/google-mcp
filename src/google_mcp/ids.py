"""Drive IDs (also accepted as URLs)."""
import re

from .errors import ToolError

ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,}$")
_URL_RES = (re.compile(r"/folders/([A-Za-z0-9_-]+)"), re.compile(r"[?&]id=([A-Za-z0-9_-]+)"),
            re.compile(r"/d/([A-Za-z0-9_-]+)"))


def extract_id(text: str) -> str:
    text = (text or "").strip()
    if ID_RE.match(text):
        return text
    if text.startswith("https://"):
        for rx in _URL_RES:
            m = rx.search(text)
            if m and ID_RE.match(m.group(1)):
                return m.group(1)
    raise ToolError(f"not a valid Drive ID or URL: {text[:80]!r}")
