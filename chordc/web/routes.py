"""The editor's JSON routes, shared by the HTTP server and the browser build.

``host`` is whatever holds the open library: ``app``, ``drive`` (the account,
or None), ``drive_library()``, ``local_folder``, ``settings``, ``config`` and
``connect(account, pick, library_is_drive)``.
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from typing import Any, Callable, Optional

from . import backup
from .preferences import (PREFERENCES_FILENAME, load_preferences,
                          save_preferences)
from .service import (ConflictError, EditorService, ServiceError,
                      effective_options, revision_of, tokens, vocabulary)

MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_BODY_BYTES = MAX_FILE_BYTES + 64 * 1024

#: ``(data, content type, status, extra headers)``
Response = tuple[bytes, str, int, Optional[dict]]
#: ``read_json(allow_empty=False)``: called only once the route is known
ReadJson = Callable[..., dict]


def body_limit(path: str) -> int:
    """A restore uploads a whole library; everything else is one chart."""
    return backup.MAX_BODY_BYTES if path == "/api/backup" else MAX_BODY_BYTES


class RequestError(ServiceError):
    """A client error that should be reported as HTTP 400."""


def parse_json(raw: bytes, allow_empty: bool = False) -> dict:
    if not raw and allow_empty:
        return {}
    if not raw:
        raise RequestError("request body is empty")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RequestError("invalid JSON request body") from None
    if not isinstance(data, dict):
        raise RequestError("JSON body must be an object")
    return data


def json_response(payload: dict, status: int = 200) -> Response:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return data, "application/json; charset=utf-8", status, None


def failure(exc: Exception) -> Response:
    """The answer for a request that raised."""
    payload = {"ok": False, "error": str(exc)}
    # Not imported here: without Drive loaded, nothing can raise a DriveError.
    drive = sys.modules.get(f"{__package__}.drive")
    if drive and isinstance(exc, drive.DriveError):
        status = exc.status
    elif isinstance(exc, ConflictError):
        payload["revision"] = exc.revision
        status = 409
    elif isinstance(exc, ServiceError):
        status = 400
    elif isinstance(exc, FileNotFoundError):
        status = 404
    elif isinstance(exc, PermissionError):
        status = 403
    elif isinstance(exc, ValueError):
        status = 400
    else:
        traceback.print_exception(exc)
        payload["error"] = f"{type(exc).__name__}: {exc}"
        status = 500
    return json_response(payload, status)


def require_drive(host):
    if host.drive is None:
        raise ServiceError("Google Drive is not available here")
    return host.drive


def answer(host, method: str, path: str, query: dict[str, list[str]],
           read_json: ReadJson) -> Response:
    """Answer one request; errors are raised, see :func:`failure`."""
    def q(name: str, default: str = "") -> str:
        return (query.get(name) or [default])[0]

    if method == "GET":
        return _get(host, path, q)
    if method == "POST":
        return _post(host, path, read_json)
    if method == "PUT":
        return _put(host, path, read_json)
    if method == "DELETE":
        return _delete(host, path, read_json)
    raise FileNotFoundError("not found")


def _get(host, path: str, q) -> Response:
    if path == "/api/health":
        return json_response({"ok": True, "version": 2})
    if path == "/api/drive/status":
        if host.drive is None:
            return json_response(
                {"ok": True, "available": False, "configured": False,
                 "configPath": "", "connected": False, "email": "",
                 "state": "idle", "error": "", "picked": [], "skipped": []})
        return json_response(host.drive.status())
    if path == "/api/tree":
        return json_response(host.app.list_tree())
    if path == "/api/library":
        return json_response(host.app.library())
    if path == "/api/compilations/setlist":
        return (host.app.setlist_pdf(q("id")), "application/pdf", 200,
                {"Content-Disposition": 'attachment; filename="set-list.pdf"'})
    if path == "/api/backup":
        name = f"chordc-backup-{time.strftime('%Y-%m-%d')}.zip"
        return (backup.backup_zip(host.app), "application/zip", 200,
                {"Content-Disposition": f'attachment; filename="{name}"'})
    if path == "/api/search":
        return json_response(host.app.search_chords(q("chords")))
    if path == "/api/file":
        rel, source, revision = host.app.read_revision(q("path"))
        payload = {"ok": True, "path": rel, "revision": revision}
        # Polling an open chart: skip the text it already has.
        if q("revision") == revision:
            payload["unchanged"] = True
        else:
            payload["source"] = source
        return json_response(payload)
    if path == "/api/vocabulary":
        return json_response(vocabulary())
    if path == "/api/preferences":
        target = host.app.folder / PREFERENCES_FILENAME
        preferences, issues = load_preferences(target)
        return json_response({"ok": True, "preferences": preferences,
                              "issues": issues, "exists": target.exists(),
                              "path": PREFERENCES_FILENAME})
    raise FileNotFoundError("not found")


def _drive_post(host, path: str, read_json: ReadJson) -> Response:
    data = read_json(allow_empty=True)
    account = require_drive(host)
    is_drive = host.app.storage == "drive"
    if path == "/api/drive/connect":
        pick = bool(data.get("pick"))
        if pick and not is_drive:
            raise ServiceError("Switch to Google Drive before picking files")
        host.connect(account, pick, is_drive)
    elif path == "/api/drive/cancel":
        account.cancel()
    elif path == "/api/drive/disconnect":
        if is_drive:
            raise ServiceError(
                "Switch to this device before disconnecting Google Drive")
        account.disconnect()
    elif path == "/api/drive/copy":
        if not account.connected:
            raise ServiceError("Connect Google Drive first")
        source = host.app
        if is_drive:
            folder = host.local_folder
            if folder is None or not folder.is_dir():
                raise ServiceError("There is no local folder to copy to")
            target = EditorService(folder, host.settings,
                                   config_path=host.config)
        else:
            target = host.drive_library()
        from .drive import copy_charts
        return json_response(copy_charts(source, target, data.get("paths")))
    else:
        raise FileNotFoundError("not found")
    return json_response({"ok": True})


def _post(host, path: str, read_json: ReadJson) -> Response:
    if path.startswith("/api/drive/"):
        return _drive_post(host, path, read_json)
    if path == "/api/compile":
        data = read_json()
        return json_response(host.app.compile_payload(
            data.get("source", ""), data.get("options") or {}))
    if path == "/api/tokens":
        data = read_json()
        return json_response(tokens(data.get("source", "")))
    if path == "/api/transpose":
        data = read_json()
        semitones, lines = data.get("semitones"), data.get("lines")
        if type(semitones) is not int or not -11 <= semitones <= 11:
            raise RequestError("semitones must be an integer from -11 to 11")
        if lines is not None and not isinstance(lines, list):
            raise RequestError("lines must be a list of line numbers")
        from ..api import _split_options
        from ..transpose_selection import transpose_lines
        # Sheet options can switch note reading to German (B is B-flat).
        settings = _split_options(host.app._options(data.get("options")),
                                  host.app.base_settings)[0]
        return json_response({"ok": True, "source": transpose_lines(
            host.app._check_source(data.get("source")), semitones, lines,
            settings.german_read())})
    if path == "/api/chord-card":
        from ..chord_hover import chord_card
        data = read_json()
        return json_response(chord_card(
            data.get("source", ""), data.get("line"), data.get("col"),
            host.app._options(data.get("options")), host.app.base_settings))
    if path == "/api/effective-options":
        data = read_json()
        return json_response(effective_options(
            data.get("source", ""),
            host.app._options(data.get("options")),
            host.app.base_settings))
    if path == "/api/file":
        data = read_json()
        source = data.get("source")
        app = host.app  # the library may be switched meanwhile
        rel = app.write_chart(data.get("path"), source,
                              data.get("baseRevision"))
        app.after_save(rel, source, data.get("options") or {},
                       data.get("pdf") is True)
        return json_response({"ok": True, "path": rel,
                              "revision": revision_of(source.encode("utf-8"))})
    if path == "/api/file/new":
        data = read_json()
        return json_response(host.app.create(
            data.get("path"), data.get("source") or "",
            folder=bool(data.get("folder"))))
    if path == "/api/file/rename":
        data = read_json()
        return json_response(host.app.rename(data.get("path"),
                                             data.get("newPath")))
    if path == "/api/backup":
        data = read_json()
        return json_response(backup.restore_zip(host.app, data.get("zip")))
    if path == "/api/file/restore":
        data = read_json()
        return json_response(host.app.restore(data.get("trash_id")))
    if path == "/api/compilations":
        data = read_json()
        return json_response(host.app.create_compilation(data.get("name"),
                                                         data.get("charts"),
                                                         data.get("breaks")))
    if path == "/api/compilations/copy":
        data = read_json()
        return json_response(host.app.copy_for_compilation(
            data.get("id"), data.get("path"), data.get("source")))
    if path == "/api/export":
        data = read_json()
        if "charts" in data:    # a whole set as one PDF
            payload, content_type, filename = host.app.export_set(
                data.get("charts"), data.get("options") or {},
                data.get("contents"), data.get("title"), data.get("breaks"),
                cover=data.get("cover") is True, odd=data.get("odd") is True)
        else:
            payload, content_type, filename = host.app.export_bytes(
                data.get("source", ""), data.get("options") or {},
                data.get("format"), data.get("filename"))
        disposition = "inline" if data.get("inline") else "attachment"
        return payload, content_type, 200, {
            "Content-Disposition": f'{disposition}; filename="{filename}"'}
    raise FileNotFoundError("not found")


def _put(host, path: str, read_json: ReadJson) -> Response:
    if path == "/api/preferences":
        data = read_json()
        raw: Any = data.get("preferences", data)
        if not isinstance(raw, dict):
            raise RequestError("preferences must be a JSON object")
        # The client can never choose the file: these control keys are
        # dropped before validation, whatever the request contains.
        raw = {key: value for key, value in raw.items()
               if key not in ("path", "file", "filename")}
        preferences, issues = save_preferences(
            host.app.folder / PREFERENCES_FILENAME, raw)
        return json_response({"ok": True, "preferences": preferences,
                              "issues": issues, "path": PREFERENCES_FILENAME})
    if path == "/api/compilations":
        data = read_json()
        return json_response(host.app.update_compilation(
            data.get("id"), data.get("name"),
            data.get("add"), data.get("remove"), data.get("order"),
            data.get("breaks")))
    raise FileNotFoundError("not found")


def _delete(host, path: str, read_json: ReadJson) -> Response:
    if path in ("/api/file", "/api/folder"):
        data = read_json()
        return json_response(host.app.delete(data.get("path")))
    if path == "/api/compilations":
        data = read_json()
        return json_response(host.app.delete_compilation(data.get("id")))
    raise FileNotFoundError("not found")
