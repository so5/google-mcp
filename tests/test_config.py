import json
import os
import sys

import pytest

from google_mcp import config as C
from google_mcp.ids import extract_id
from google_mcp.errors import ToolError
from google_mcp.workspace import Workspace


def write(path, data, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))
    os.chmod(path, mode)


def test_config_defaults_and_override(tmp_path):
    assert C.load_config(str(tmp_path)).max_read_chars == 200_000
    write(tmp_path / "config.json", {"upload_deny": {"names": ["*.x"]}, "batch_max_requests": 5})
    cfg = C.load_config(str(tmp_path))
    assert cfg.upload_deny_names == ["*.x"] and cfg.upload_deny_dirs == C.DENY_UPLOAD_DIRS_DEFAULT
    assert cfg.batch_max_requests == 5


@pytest.mark.parametrize("data", [{"typo": 1}, {"upload_deny": {"x": []}}, {"max_read_chars": 0},
                                  {"max_read_chars": True}, {"upload_deny": {"names": [""]}}])
def test_config_invalid(data):
    with pytest.raises(C.ConfigError):
        C.parse_config(data)


def test_profile_validation():
    ok = C.parse_profile("p", {"credentials": {"file": "k.json"}})
    assert ok.credentials_file == "k.json"
    for bad in ({}, {"credentials": {}}, {"credentials": {"file": "a", "command": ["b"]}},
                {"credentials": {"command": []}}, {"credentials": {"file": "a"}, "x": 1},
                {"credentials": {"file": "a", "extra": 1}}):
        with pytest.raises(C.ConfigError):
            C.parse_profile("p", bad)


def test_profile_group_writable_refused(tmp_path):
    write(tmp_path / "profiles" / "p.json", {"credentials": {"file": "k"}}, mode=0o666)
    with pytest.raises(C.ConfigError, match="writable"):
        C.load_profile(str(tmp_path), "p")
    with pytest.raises(C.ConfigError, match="profile name"):
        C.load_profile(str(tmp_path), "../x")


SA = {"type": "service_account", "private_key": "k", "client_email": "a@b.iam.gserviceaccount.com"}


def test_credentials_file_relative_to_config(tmp_path):
    write(tmp_path / "key.json", SA)
    p = C.Profile("p", "key.json", None, [])
    assert C.fetch_credential_info(p, str(tmp_path))["client_email"].startswith("a@")


def test_credentials_command_and_errors(tmp_path):
    p = C.Profile("p", None, [sys.executable, "-c", f"print({json.dumps(json.dumps(SA))})"], [])
    assert C.fetch_credential_info(p, str(tmp_path))["type"] == "service_account"
    bad = C.Profile("p", None, [sys.executable, "-c", "import sys;print('SECRET');sys.exit(3)"], [])
    with pytest.raises(C.ConfigError) as e:
        C.fetch_credential_info(bad, str(tmp_path))
    assert "SECRET" not in str(e.value) and "exit 3" in str(e.value)
    notjson = C.Profile("p", None, [sys.executable, "-c", "print('SECRET')"], [])
    with pytest.raises(C.ConfigError) as e:
        C.fetch_credential_info(notjson, str(tmp_path))
    assert "SECRET" not in str(e.value)
    write(tmp_path / "oauth.json", {"client_id": "x", "refresh_token": "y"})
    with pytest.raises(C.ConfigError, match="service account"):
        C.fetch_credential_info(C.Profile("p", "oauth.json", None, []), str(tmp_path))


def test_extract_id():
    i = "1AbCdEfGhIjKlMnOpQrStUv"
    assert extract_id(i) == i
    assert extract_id(f"https://drive.google.com/drive/folders/{i}?usp=sharing") == i
    assert extract_id(f"https://docs.google.com/document/d/{i}/edit") == i
    assert extract_id(f"https://drive.google.com/open?id={i}") == i
    for bad in ("short", "", "../etc/passwd", "https://example.com/x"):
        with pytest.raises(ToolError):
            extract_id(bad)


def test_workspace_upload_rules(tmp_path):
    ws = Workspace(str(tmp_path))
    cfg = C.Config()
    (tmp_path / "a.txt").write_text("x")
    (tmp_path / ".env").write_text("x")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "c.txt").write_text("x")
    (tmp_path / "my-secret-notes.txt").write_text("x")
    out = tmp_path.parent / "outside.txt"
    out.write_text("x")
    (tmp_path / "link").symlink_to(out)
    assert ws.resolve_upload_source("a.txt", cfg) == str(tmp_path / "a.txt")
    for bad in (".env", ".git/c.txt", "my-secret-notes.txt", "link", str(out), "../outside.txt", "nope.txt"):
        with pytest.raises(ToolError):
            ws.resolve_upload_source(bad, cfg)
    cfg.max_upload_bytes = 0 + 1
    (tmp_path / "big.txt").write_text("xx")
    with pytest.raises(ToolError, match="max_upload_bytes"):
        ws.resolve_upload_source("big.txt", cfg)


def test_workspace_must_be_absolute_and_download(tmp_path):
    with pytest.raises(ValueError):
        Workspace("rel")
    ws = Workspace(str(tmp_path))
    p = ws.save_download("../../evil name.pdf", b"x")
    assert p == str(tmp_path / "scratch" / "gdrive" / "evil_name.pdf")
