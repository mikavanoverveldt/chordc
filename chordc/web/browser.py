"""The editor's routes without a server: the browser build, under Pyodide.

The page's worker calls :func:`start` once, then :func:`handle` per request and
:func:`idle` while there is background work.  There are no Host, Origin or
token checks: nothing but the page can call in.
"""

from __future__ import annotations

import json
import traceback
import urllib.parse
from pathlib import Path
from typing import Optional

from ..config import load_config
from .routes import (RequestError, answer, body_limit, failure, json_response,
                     parse_json, require_drive)
from .service import EditorService, ServiceError

_host: Optional[_Host] = None


class _Host:
    """What :func:`chordc.web.routes.answer` needs; see there."""

    config = None

    def __init__(self, options: dict):
        self.settings = load_config(None)
        folder = Path(options["folder"])
        folder.mkdir(parents=True, exist_ok=True)
        self.local_folder = folder.resolve()
        self.drive = None
        self.drive_service = None
        use_drive = False
        if options["role"] == "library":  # compute never loads Drive
            from .browser_drive import BrowserDriveAccount
            app_data = Path(options["appData"])
            app_data.mkdir(parents=True, exist_ok=True)
            self.drive = BrowserDriveAccount(
                app_data, bool(options.get("googleConfigured")),
                options.get("session"))
            use_drive = options["storage"] == "drive"
        self.app = (self.drive_library() if use_drive
                    else EditorService(self.local_folder, self.settings))

    def drive_library(self):
        """One instance, so that switching keeps its recent changes."""
        if self.drive is None:
            raise ServiceError("Google Drive is not available here")
        if self.drive_service is None:
            from .drive import DriveService
            self.drive_service = DriveService(self.drive, self.settings)
        return self.drive_service

    def connect(self, account, pick: bool, library_is_drive: bool) -> None:
        account.begin(pick, library_is_drive)  # the page opens the popup


def start(config_json: str) -> None:
    global _host
    _host = _Host(json.loads(config_json))


def _sign_in_step(path: str, data: dict):
    """The routes only the page has: what Google's popup or picker gave."""
    account = require_drive(_host)
    if path == "/api/drive/token":
        account.accept_token(data.get("access_token"), data.get("expires_in"),
                             data.get("scope"))
    elif path == "/api/drive/picked":
        account.finish_pick(
            data.get("ids"),
            lambda ids: _host.drive_library().add_picked(ids))
    else:
        account.fail(data.get("message"))
    return json_response({"ok": True})


def handle(method: str, url: str, body: str) -> tuple[int, dict, bytes]:
    """``(status, headers, data)`` for one request; never raises."""
    def read_json(*, allow_empty: bool = False) -> dict:
        raw = body.encode("utf-8")
        if len(raw) > body_limit(urllib.parse.urlparse(url).path):
            raise RequestError("request body is too large")
        return parse_json(raw, allow_empty)

    try:
        parsed = urllib.parse.urlparse(url)
        if method == "POST" and parsed.path in (
                "/api/drive/token", "/api/drive/picked", "/api/drive/fail"):
            response = _sign_in_step(parsed.path, read_json(allow_empty=True))
        else:
            response = answer(_host, method, parsed.path,
                              urllib.parse.parse_qs(parsed.query), read_json)
    except Exception as exc:
        response = failure(exc)
    data, content_type, status, extra = response
    return status, {"Content-Type": content_type, **(extra or {})}, data


def downloads() -> str:
    """What the worker should fetch before /api/library, as JSON."""
    service = _host and _host.app
    if not service or service.storage != "drive":
        return ""
    try:
        urls = service.downloads()
        return json.dumps({"token": service.account.access_token(),
                           "urls": urls}) if urls else ""
    except Exception:
        return ""  # the request itself meets the same problem and reports it


def keep(data) -> None:
    """Cache one downloaded chart, under the checksum of what arrived."""
    _host.drive_service._remember(data.to_bytes())


def idle() -> bool:
    """Run one pending background job; True if more remain."""
    service = _host and _host.drive_service
    if not service:
        return False
    try:
        return service.run_job()
    except Exception:
        traceback.print_exc()
        return False
