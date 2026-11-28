"""Local file access confined to --workspace (symlinks resolved), and the upload deny list."""
import fnmatch
import os
import re

from .config import Config
from .errors import ToolError

DOWNLOAD_DIR = os.path.join("scratch", "gdrive")


def safe_name(name: str) -> str:
    name = os.path.basename(name.replace("\\", "/"))
    return re.sub(r"[^\w.\-()　-鿿]+", "_", name).strip("._") or "file"


class Workspace:
    def __init__(self, root: str):
        if not os.path.isabs(root):
            raise ValueError("--workspace must be an absolute path")
        self.root = os.path.realpath(root)

    def resolve_upload_source(self, path: str, cfg: Config) -> str:
        real = os.path.realpath(path if os.path.isabs(path) else os.path.join(self.root, path))
        if os.path.commonpath([self.root, real]) != self.root:
            raise ToolError(f"{path!r} is outside the workspace")
        if not os.path.isfile(real):
            raise ToolError(f"{path!r} is not a regular file")
        parts = os.path.relpath(real, self.root).split(os.sep)
        if set(cfg.upload_deny_dirs).intersection(parts[:-1]):
            raise ToolError(f"refusing to upload from {os.sep.join(parts[:-1])!r} (upload_deny)")
        base = os.path.basename(real).lower()
        if any(fnmatch.fnmatch(base, pat.lower()) for pat in cfg.upload_deny_names):
            raise ToolError(f"refusing to upload {base!r} (matches upload_deny)")
        size = os.path.getsize(real)
        if size > cfg.max_upload_bytes:
            raise ToolError(f"{path!r} is {size} bytes, over the limit max_upload_bytes={cfg.max_upload_bytes}")
        return real

    def save_download(self, name: str, data: bytes) -> str:
        out_dir = os.path.join(self.root, DOWNLOAD_DIR)
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, safe_name(name))
        with open(path, "wb") as f:
            f.write(data)
        return path
