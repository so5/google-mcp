"""Drive operations. Each function takes a context `app` (services, config, workspace) and returns text."""
import io
import json
import mimetypes
import os

from .errors import NO_QUOTA_GUIDANCE, ToolError
from .ids import extract_id

FOLDER_MIME = "application/vnd.google-apps.folder"
NATIVE_MIMES = {
    "document": "application/vnd.google-apps.document",
    "spreadsheet": "application/vnd.google-apps.spreadsheet",
    "presentation": "application/vnd.google-apps.presentation",
}
TEXT_EXPORT = {NATIVE_MIMES["document"]: "text/plain", NATIVE_MIMES["spreadsheet"]: "text/csv",
               NATIVE_MIMES["presentation"]: "text/plain"}
DOWNLOAD_EXPORT = {
    NATIVE_MIMES["document"]: ("application/pdf", ".pdf"),
    NATIVE_MIMES["spreadsheet"]: ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    NATIVE_MIMES["presentation"]: ("application/pdf", ".pdf"),
}
FIELDS = "id,name,mimeType,modifiedTime,size,parents,driveId"


def fmt(f: dict) -> str:
    size = f.get("size")
    return "\t".join([f["id"], f.get("mimeType", ""), f.get("modifiedTime", ""),
                      size if size is not None else "-", f.get("name", "")])


def q_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _list(service, query, limit=200, corpora=None):
    """corpora="allDrives" is needed to find files by name across shared drives (the default, user, misses them)."""
    extra = {"corpora": corpora} if corpora else {}
    out, token = [], None
    while len(out) < limit:
        res = service.files().list(q=query, spaces="drive", pageSize=100, pageToken=token,
                                   fields=f"nextPageToken,files({FIELDS})", supportsAllDrives=True,
                                   includeItemsFromAllDrives=True, **extra).execute()
        out += res.get("files", [])
        token = res.get("nextPageToken")
        if not token:
            break
    return out[:limit]


def _get(service, file_id, fields):
    return service.files().get(fileId=file_id, fields=fields, supportsAllDrives=True).execute()


def _download(request) -> bytes:
    from googleapiclient.http import MediaIoBaseDownload

    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buf.getvalue()


def _require_shared_drive(service, parent_id: str, what: str) -> None:
    """Creating or copying files is possible only where the parent is inside a shared drive (SA has no quota)."""
    meta = _get(service, parent_id, "id,mimeType,driveId")
    if meta.get("mimeType") != FOLDER_MIME:
        raise ToolError(f"the destination {parent_id} is not a folder")
    if not meta.get("driveId"):
        raise ToolError(f"cannot {what} here: the destination folder is in My Drive, not in a shared drive.\n"
                        + NO_QUOTA_GUIDANCE)


def list_folder(app, folder_id: str) -> str:
    folder = extract_id(folder_id)
    files = _list(app.services.get("drive"), f"'{folder}' in parents and trashed = false")
    return "\n".join(fmt(f) for f in files) or "(empty)"


def search(app, name: str, in_folder: "str | None" = None) -> str:
    query = f"name contains '{q_escape(name)}' and trashed = false"
    if in_folder:
        query += f" and '{extract_id(in_folder)}' in parents"
    return "\n".join(fmt(f) for f in _list(app.services.get("drive"), query, limit=50, corpora="allDrives")) or "(no match)"


def meta(app, file_id: str) -> str:
    f = _get(app.services.get("drive"), extract_id(file_id),
             FIELDS + ",webViewLink,owners(emailAddress),capabilities(canEdit,canComment)")
    return json.dumps(f, ensure_ascii=False, indent=2)


def read(app, file_id: str) -> str:
    service, fid = app.services.get("drive"), extract_id(file_id)
    m = _get(service, fid, "name,mimeType")
    mime = m["mimeType"]
    if mime in TEXT_EXPORT:
        data = _download(service.files().export_media(fileId=fid, mimeType=TEXT_EXPORT[mime]))
    elif mime.startswith("text/") or mime in ("application/json", "application/xml"):
        data = _download(service.files().get_media(fileId=fid, supportsAllDrives=True))
    else:
        raise ToolError(f"{m['name']!r} is {mime}, not readable as text; use drive_download instead")
    text = data.decode("utf-8", errors="replace")
    limit = app.config.max_read_chars
    if len(text) > limit:
        return text[:limit] + f"\n... (truncated: {len(text)} chars in total, showing {limit})"
    return text


def download(app, file_id: str) -> str:
    service, fid = app.services.get("drive"), extract_id(file_id)
    m = _get(service, fid, "name,mimeType,size")
    mime, name = m["mimeType"], m["name"]
    _check_size(app, m.get("size"))
    if mime in DOWNLOAD_EXPORT:
        target, ext = DOWNLOAD_EXPORT[mime]
        data = _download(service.files().export_media(fileId=fid, mimeType=target))
        if not name.endswith(ext):
            name += ext
    elif mime.startswith("application/vnd.google-apps."):
        raise ToolError(f"{mime} cannot be downloaded")
    else:
        data = _download(service.files().get_media(fileId=fid, supportsAllDrives=True))
    _check_size(app, len(data))
    return app.workspace.save_download(name, data)


def _check_size(app, size) -> None:
    if size is not None and int(size) > app.config.max_download_bytes:
        raise ToolError(f"file is {size} bytes, over the limit max_download_bytes={app.config.max_download_bytes}")


def export_pdf(app, file_id: str) -> str:
    service, fid = app.services.get("drive"), extract_id(file_id)
    m = _get(service, fid, "name,mimeType")
    if m["mimeType"] not in NATIVE_MIMES.values():
        raise ToolError(f"{m['name']!r} ({m['mimeType']}) is not a Google Doc, Sheet or Slides file; "
                        "use drive_download instead")
    data = _download(service.files().export_media(fileId=fid, mimeType="application/pdf"))
    _check_size(app, len(data))
    name = m["name"] if m["name"].lower().endswith(".pdf") else m["name"] + ".pdf"
    return app.workspace.save_download(name, data)


_COMMENT_FIELDS = ("comments(id,content,resolved,createdTime,author(displayName),quotedFileContent(value),"
                   "replies(id,content,action,createdTime,author(displayName))),nextPageToken")


def comments_list(app, file_id: str) -> str:
    service, fid = app.services.get("drive"), extract_id(file_id)
    out, token = [], None
    while True:
        res = service.comments().list(fileId=fid, fields=_COMMENT_FIELDS, includeDeleted=False,
                                      pageSize=100, pageToken=token).execute()
        out += res.get("comments", [])
        token = res.get("nextPageToken")
        if not token:
            break
    return json.dumps(out, ensure_ascii=False, indent=2) if out else "(no comments)"


def comment_add(app, file_id: str, content: str) -> str:
    c = app.services.get("drive", write=True).comments().create(
        fileId=extract_id(file_id), body={"content": content}, fields="id,content").execute()
    return f"comment added: {c['id']}"


def comment_reply(app, file_id: str, comment_id: str, content: str) -> str:
    r = app.services.get("drive", write=True).replies().create(
        fileId=extract_id(file_id), commentId=comment_id, body={"content": content}, fields="id").execute()
    return f"reply added: {r['id']}"


def comment_resolve(app, file_id: str, comment_id: str) -> str:
    r = app.services.get("drive", write=True).replies().create(
        fileId=extract_id(file_id), commentId=comment_id, body={"action": "resolve"}, fields="id").execute()
    return f"resolved: comment {comment_id} (reply {r['id']})"


def mkdir(app, parent_id: str, name: str) -> str:
    service, parent = app.services.get("drive", write=True), extract_id(parent_id)
    existing = _list(service, f"name = '{q_escape(name)}' and '{parent}' in parents "
                              f"and mimeType = '{FOLDER_MIME}' and trashed = false", limit=1)
    if existing:
        return fmt(existing[0]) + "\t(already exists)"
    f = service.files().create(body={"name": name, "mimeType": FOLDER_MIME, "parents": [parent]},
                               fields=FIELDS, supportsAllDrives=True).execute()
    return fmt(f)


def rename(app, file_id: str, name: str) -> str:
    if not name.strip():
        raise ToolError("name must not be empty")
    f = app.services.get("drive", write=True).files().update(
        fileId=extract_id(file_id), body={"name": name}, fields=FIELDS, supportsAllDrives=True).execute()
    return fmt(f)


def move(app, file_id: str, new_parent_id: str) -> str:
    service, fid, dest = app.services.get("drive", write=True), extract_id(file_id), extract_id(new_parent_id)
    if fid == dest:
        raise ToolError("cannot move a folder into itself")
    current = _get(service, fid, "parents").get("parents") or []
    f = service.files().update(fileId=fid, addParents=dest, removeParents=",".join(current),
                               fields=FIELDS, supportsAllDrives=True).execute()
    return fmt(f)


def copy(app, file_id: str, folder_id: str, name: "str | None" = None) -> str:
    service, fid, dest = app.services.get("drive", write=True), extract_id(file_id), extract_id(folder_id)
    _require_shared_drive(service, dest, "copy a file")
    body = {"parents": [dest]}
    if name:
        body["name"] = name
    f = service.files().copy(fileId=fid, body=body, fields=FIELDS, supportsAllDrives=True).execute()
    return fmt(f)


def upload(app, folder_id: str, local_path: str, name: "str | None" = None) -> str:
    from googleapiclient.http import MediaFileUpload

    local = app.workspace.resolve_upload_source(local_path, app.config)
    service, folder = app.services.get("drive", write=True), extract_id(folder_id)
    _require_shared_drive(service, folder, "upload a new file")
    media = MediaFileUpload(local, mimetype=_guess_mime(local), resumable=True)
    f = service.files().create(body={"name": name or os.path.basename(local), "parents": [folder]},
                               media_body=media, fields=FIELDS, supportsAllDrives=True).execute()
    return fmt(f)


def update(app, file_id: str, local_path: str) -> str:
    from googleapiclient.http import MediaFileUpload

    local = app.workspace.resolve_upload_source(local_path, app.config)
    service, fid = app.services.get("drive", write=True), extract_id(file_id)
    m = _get(service, fid, "name,mimeType")
    if m["mimeType"] == FOLDER_MIME:
        raise ToolError("that ID is a folder")
    if m["mimeType"].startswith("application/vnd.google-apps."):
        raise ToolError("Docs, Sheets and Slides files cannot be updated with drive_update (it would replace the "
                        "whole content and lose formatting). Edit them with the docs_*, sheets_* and slides_* tools.")
    media = MediaFileUpload(local, mimetype=_guess_mime(local), resumable=True)
    f = service.files().update(fileId=fid, media_body=media, fields=FIELDS, supportsAllDrives=True).execute()
    return fmt(f)


def create_native(app, kind: str, folder_id: str, name: str) -> str:
    """Create an empty Doc/Sheet/Slides file with Drive files.create (shared drives only)."""
    service, folder = app.services.get("drive", write=True), extract_id(folder_id)
    _require_shared_drive(service, folder, f"create a new {kind}")
    f = service.files().create(body={"name": name, "mimeType": NATIVE_MIMES[kind], "parents": [folder]},
                               fields=FIELDS, supportsAllDrives=True).execute()
    return fmt(f)


def _guess_mime(path: str) -> str:
    return mimetypes.guess_type(path)[0] or "application/octet-stream"
