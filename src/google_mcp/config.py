"""Config directory, config.json (limits, upload_deny) and profiles (how to get the SA key)."""
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass, field

from .errors import ToolError

PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")
CREDENTIAL_COMMAND_TIMEOUT_SEC = 30

DENY_UPLOAD_NAMES_DEFAULT = [".env*", "*.pem", "*.key", "*.p12", "id_rsa*", "id_ed25519*",
                             "token*.json", "*credentials*.json", "*secret*", "*.kdbx"]
DENY_UPLOAD_DIRS_DEFAULT = [".git", ".venv", "node_modules", ".ssh", ".aws", ".gnupg"]


class ConfigError(Exception):
    """Config/profile/credential problems. Messages never contain secrets."""


@dataclass
class Config:
    upload_deny_names: list = field(default_factory=lambda: list(DENY_UPLOAD_NAMES_DEFAULT))
    upload_deny_dirs: list = field(default_factory=lambda: list(DENY_UPLOAD_DIRS_DEFAULT))
    max_read_chars: int = 200_000
    max_download_bytes: int = 50 * 1024 * 1024
    max_upload_bytes: int = 50 * 1024 * 1024
    batch_max_requests: int = 100


@dataclass
class Profile:
    name: str
    credentials_file: "str | None"
    credentials_command: "list | None"
    credentials_paths: list


def config_dir() -> str:
    return os.environ.get("GOOGLE_MCP_CONFIG_DIR") or os.path.join(
        os.path.expanduser("~"), ".config", "google-mcp")


def _check_not_writable_by_others(path: str) -> None:
    for p in (path, os.path.dirname(path)):
        if os.stat(p).st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise ConfigError(f"{p} is writable by group/other; run chmod go-w")


def _read_json(path: str, what: str) -> dict:
    try:
        _check_not_writable_by_others(path)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise
    except (OSError, ValueError):
        raise ConfigError(f"cannot read {what} (invalid JSON?): {path}") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{what} must be a JSON object: {path}")
    return data


def _str_list(value, what: str) -> list:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{what} must be a list of non-empty strings")
    return value


def _pos_int(value, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ConfigError(f"{what} must be a positive integer")
    return value


def parse_config(data: dict) -> Config:
    known = {"upload_deny", "max_read_chars", "max_download_bytes", "max_upload_bytes", "batch_max_requests"}
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"config.json has unknown keys: {sorted(unknown)}")
    cfg = Config()
    deny = data.get("upload_deny", {})
    if not isinstance(deny, dict) or set(deny) - {"names", "dirs"}:
        raise ConfigError("config.json upload_deny must be {names, dirs}")
    if "names" in deny:
        cfg.upload_deny_names = _str_list(deny["names"], "upload_deny.names")
    if "dirs" in deny:
        cfg.upload_deny_dirs = _str_list(deny["dirs"], "upload_deny.dirs")
    for key in ("max_read_chars", "max_download_bytes", "max_upload_bytes", "batch_max_requests"):
        if key in data:
            setattr(cfg, key, _pos_int(data[key], key))
    return cfg


def load_config(cdir: str) -> Config:
    path = os.path.join(cdir, "config.json")
    try:
        data = _read_json(path, "config.json")
    except FileNotFoundError:
        return Config()
    return parse_config(data)


def parse_profile(name: str, data: dict) -> Profile:
    unknown = set(data) - {"credentials"}
    if unknown:
        raise ConfigError(f"profile has unknown keys: {sorted(unknown)}")
    cred = data.get("credentials")
    if not isinstance(cred, dict) or set(cred) - {"file", "command", "paths"}:
        raise ConfigError("profile credentials must be {file | command, paths (optional)}")
    if ("file" in cred) == ("command" in cred):
        raise ConfigError("profile credentials needs exactly one of file or command")
    file = cred.get("file")
    if file is not None and (not isinstance(file, str) or not file):
        raise ConfigError("profile credentials.file must be a path string")
    command = _str_list(cred["command"], "credentials.command") if "command" in cred else None
    if command is not None and not command:
        raise ConfigError("profile credentials.command is empty")
    return Profile(name, file, command, _str_list(cred.get("paths", []), "credentials.paths"))


def load_profile(cdir: str, name: str) -> Profile:
    if not PROFILE_NAME_RE.match(name):
        raise ConfigError("profile name may contain only letters, digits, _ and -")
    path = os.path.join(cdir, "profiles", f"{name}.json")
    try:
        data = _read_json(path, "profile")
    except FileNotFoundError:
        raise ConfigError(f"profile not found: {path}") from None
    return parse_profile(name, data)


def _warn_loose(path: str) -> None:
    try:
        if os.stat(path).st_mode & (stat.S_IRGRP | stat.S_IROTH | stat.S_IWGRP | stat.S_IWOTH):
            print(f"warning: credential file {path} is accessible by group/other (chmod 600 recommended)",
                  file=sys.stderr)
    except OSError:
        pass


def fetch_credential_info(profile: Profile, cdir: str) -> dict:
    """Service-account key (dict). Output/errors of the command are never shown."""
    if profile.credentials_file is not None:
        path = os.path.expanduser(profile.credentials_file)
        if not os.path.isabs(path):
            path = os.path.join(cdir, path)
        _warn_loose(path)
        try:
            with open(path, encoding="utf-8") as f:
                info = json.load(f)
        except FileNotFoundError:
            raise ConfigError(f"credential file not found: {path}") from None
        except (OSError, ValueError):
            raise ConfigError(f"cannot read credential file (invalid JSON?): {path}") from None
    else:
        argv = profile.credentials_command
        for p in profile.credentials_paths:
            _warn_loose(os.path.expanduser(p))
        try:
            res = subprocess.run(argv, capture_output=True, text=True,
                                 timeout=CREDENTIAL_COMMAND_TIMEOUT_SEC, stdin=subprocess.DEVNULL)
        except FileNotFoundError:
            raise ConfigError(f"credential command not found: {argv[0]}") from None
        except subprocess.TimeoutExpired:
            raise ConfigError(f"credential command did not finish in {CREDENTIAL_COMMAND_TIMEOUT_SEC}s: {argv[0]}") from None
        except OSError:
            raise ConfigError(f"cannot run credential command: {argv[0]}") from None
        if res.returncode != 0:
            raise ConfigError(f"credential command failed (exit {res.returncode}): {argv[0]}")
        try:
            info = json.loads(res.stdout)
        except ValueError:
            raise ConfigError("credential command output is not JSON") from None
    if not isinstance(info, dict):
        raise ConfigError("credential is not a JSON object")
    missing = [k for k in ("private_key", "client_email") if not info.get(k)]
    if info.get("type") != "service_account":
        missing.insert(0, "type=service_account")
    if missing:
        raise ConfigError(f"credential is not a service account key (missing/invalid: {', '.join(missing)})")
    return info


__all__ = ["Config", "Profile", "ConfigError", "config_dir", "load_config", "load_profile",
           "fetch_credential_info", "parse_config", "parse_profile", "ToolError"]
