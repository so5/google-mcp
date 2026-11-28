"""Action log (JSON Lines, 0600). One line per tool call; content such as bodies is never recorded."""
import json
import os
import sys
import time


def log_action(cdir: str, profile: str, tool: str, ok: bool, target: "dict | None" = None) -> None:
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "profile": profile, "tool": tool, "ok": ok,
             "target": target or {}}
    try:
        os.makedirs(cdir, mode=0o700, exist_ok=True)
        fd = os.open(os.path.join(cdir, "actions.log"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"warning: could not write the action log ({e.__class__.__name__})", file=sys.stderr)
