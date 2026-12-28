"""Local editor server.

The browser UI talks to this process; every preview and export goes through
:func:`chordc.compile.compile_source`, so the editor cannot drift from the
CLI.  Only the Python standard library is used here (reportlab is already a
regular dependency for PDF export).

Security model: the server binds to loopback by default, validates ``Host`` and
``Origin``, never sends CORS headers, requires a per-process session token on
every write route, confines file access to ``--folder`` and caps request sizes.
"""

from __future__ import annotations

import html
import mimetypes
import os
import secrets
import socket
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional

from ..config import Settings, load_config
from .drive import DriveAccount, DriveService
from .routes import (MAX_BODY_BYTES, MAX_FILE_BYTES, MAX_SOURCE_BYTES,
                     RequestError, answer, body_limit, failure, json_response,
                     parse_json, require_drive)
from .service import EditorService, ServiceError

STATIC_DIR = Path(__file__).with_name("static")

#: chart file extensions the editor will list/open/save
TEXT_SUFFIXES = {".txt", ".text", ".chord", ".chart", ".crd", ".chords",
                 ".sheet"}

_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

#: JSON endpoints that must not be cached and are safe to call cross-process
_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "worker-src 'self' blob:; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'"
)


def _local_hosts(host: str) -> set[str]:
    hosts = {"localhost", "127.0.0.1", "::1", "[::1]", host}
    try:
        name = socket.gethostname()
        hosts.add(name)
        hosts.add(socket.getfqdn(name))
        for info in socket.getaddrinfo(name, None):
            hosts.add(str(info[4][0]))
    except OSError:
        pass
    if host in ("0.0.0.0", "::", ""):
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None):
                hosts.add(str(info[4][0]))
        except OSError:
            pass
    return {h for h in hosts if h}


class _EditorHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # A page load opens several connections at once; past the default 5 Windows
    # refuses them, and the page could come up without its stylesheet.
    request_queue_size = 128
    # On Windows this would allow binding a port that is already being served.
    allow_reuse_address = os.name != "nt"

    def __init__(self, address, app: Optional[EditorService],
                 token: Optional[str] = None,
                 drive: Optional[DriveAccount] = None,
                 settings: Optional[Settings] = None,
                 config: Optional[str] = None,
                 local_folder: Optional[Path] = None):
        self.drive = drive
        self.settings, self.config = settings, config
        #: the folder "This device" means while Drive is open
        self.local_folder = local_folder
        self._drive_library: Optional[DriveService] = None
        self._drive_lock = threading.Lock()
        self.app = app or self.drive_library()
        self.token = token or secrets.token_urlsafe(24)
        self.allowed_hosts = _local_hosts(str(address[0]))
        super().__init__(address, _EditorHandler)

    def drive_library(self) -> DriveService:
        """One instance, so that switching keeps its recent changes."""
        if self.drive is None:
            raise ServiceError("Google Drive is not available here")
        with self._drive_lock:
            if self._drive_library is None:
                self._drive_library = DriveService(self.drive, self.settings,
                                                   config_path=self.config)
            return self._drive_library

    def connect(self, account: DriveAccount, pick: bool,
                library_is_drive: bool) -> None:
        account.start_sign_in(self.server_port, pick=pick,
                              library_is_drive=library_is_drive)

    def server_close(self) -> None:
        super().server_close()
        if self._drive_library:
            self._drive_library.flush(15)  # PDFs still being written


class _EditorHandler(BaseHTTPRequestHandler):
    server: _EditorHTTPServer

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        # Request logs would drown the one useful start-up message.
        pass

    # -- responses -----------------------------------------------------
    def _send(self, data: bytes, content_type: str, status: int = 200,
              headers: Optional[dict] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("Cache-Control", "no-store")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    # -- request helpers ----------------------------------------------
    def _read_raw(self) -> bytes:
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            raise RequestError("invalid Content-Length") from None
        if length < 0:
            raise RequestError("invalid Content-Length")
        if length > body_limit(urllib.parse.urlparse(self.path).path):
            raise RequestError("request body is too large")
        return self.rfile.read(length) if length else b""

    def _read_json(self, *, allow_empty: bool = False) -> dict:
        content_type = (self.headers.get("Content-Type") or "").split(";")[0]
        if content_type.strip().lower() != "application/json":
            raise RequestError("expected an application/json request body")
        return parse_json(self._read_raw(), allow_empty)

    def _query(self) -> dict[str, list[str]]:
        return urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)

    def _check_host(self) -> None:
        host = self.headers.get("Host")
        if not host:
            return
        hostname = host
        if host.startswith("["):
            hostname = host.split("]")[0] + "]"
        elif ":" in host:
            hostname = host.rsplit(":", 1)[0]
        allowed = self.server.allowed_hosts
        if hostname not in allowed and host not in allowed:
            raise RequestError("unexpected Host header")

    def _check_origin(self) -> None:
        origin = self.headers.get("Origin")
        if not origin:
            return
        parsed = urllib.parse.urlparse(origin)
        if parsed.scheme not in ("http", "https"):
            raise RequestError("cross-origin requests are not allowed")
        host = self.headers.get("Host") or ""
        if parsed.netloc != host:
            raise RequestError("cross-origin requests are not allowed")

    def _check_token(self) -> None:
        token = self.headers.get("X-Chordc-Token") or ""
        if not secrets.compare_digest(token, self.server.token):
            raise RequestError("missing or invalid session token")

    def _serve_static(self, name: str, *, inject_token: bool = False) -> None:
        name = urllib.parse.unquote(name)
        if not name or name.startswith(".") or "\x00" in name:
            raise FileNotFoundError("not found")
        # Resolve the root as well: virtualenvs on some distributions expose
        # ``site-packages`` through a ``lib64`` symlink, so the resolved file
        # path is not relative to the unresolved constant.
        root = STATIC_DIR.resolve()
        path = (root / name).resolve()
        if path != root and not path.is_relative_to(root):
            raise FileNotFoundError("not found")
        if not path.is_file():
            raise FileNotFoundError("not found")
        content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        suffix = path.suffix
        if suffix in (".js", ".mjs"):
            content_type = "text/javascript; charset=utf-8"
        elif suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif suffix == ".html":
            content_type = "text/html; charset=utf-8"
        elif suffix == ".wasm":
            content_type = "application/wasm"
        elif suffix == ".json":
            content_type = "application/json; charset=utf-8"
        data = path.read_bytes()
        if inject_token and suffix == ".html":
            data = data.replace(b"__CHORDC_TOKEN__",
                                self.server.token.encode("ascii"))
        self._send(data, content_type)

    def _drive_callback(self) -> None:
        query = {name: values[0] for name, values in self._query().items()}
        ok, message = require_drive(self.server).finish_sign_in(
            query, lambda ids: self.server.drive_library().add_picked(ids))
        page = ("<!DOCTYPE html><html lang=en><meta charset=utf-8>"
                "<title>chordc</title><body style='font-family:sans-serif;"
                f"margin:3em'><h1>chordc</h1><p>{html.escape(message)}</p>")
        self._send(page.encode("utf-8"), "text/html; charset=utf-8",
                   200 if ok else 400)

    # -- routes --------------------------------------------------------
    def _route(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if self.command == "GET":
            if path in ("/", "/index.html"):
                return self._serve_static("index.html", inject_token=True)
            if path.startswith("/static/"):
                return self._serve_static(path[len("/static/"):])
            if path == "/api/drive/callback":
                return self._drive_callback()
            if path == "/api/session":
                return self._send(*json_response(
                    {"ok": True, "token": self.server.token}))
        self._send(*answer(self.server, self.command, path, self._query(),
                           self._read_json))

    def _handle(self) -> None:
        try:
            self._check_host()
            if self.command in _WRITE_METHODS:
                self._check_origin()
                self._check_token()
            self._route()
        except ConnectionError:
            pass
        except Exception as exc:  # keep the server alive on unexpected errors
            self._send(*failure(exc))

    do_GET = do_POST = do_PUT = do_DELETE = _handle  # noqa: N815


def create_server(folder: str = ".", host: str = "127.0.0.1",
                  port: int = 8080, config: Optional[str] = None,
                  token: Optional[str] = None, *,
                  app_data: Optional[Path] = None,
                  use_drive: bool = False) -> _EditorHTTPServer:
    """Build (but do not start) an editor server; useful for tests.

    Google Drive is offered only with ``app_data``, where its client file and
    token live.  ``use_drive`` opens the Drive library instead of ``folder``.
    """
    settings = load_config(config)
    app = local = None
    if not use_drive:
        app = EditorService(Path(folder), settings, config_path=config)
        local = app.folder
    elif Path(folder).is_dir():
        local = Path(folder).resolve()
    return _EditorHTTPServer(
        (host, port), app, token=token,
        drive=DriveAccount(app_data) if app_data else None,
        settings=settings, config=config, local_folder=local)


def _browser_url(host: str, port: int) -> str:
    display = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    if ":" in display and not display.startswith("["):
        display = f"[{display}]"
    return f"http://{display}:{port}/"


def run(folder: str = ".", host: str = "127.0.0.1", port: int = 8080,
        config: Optional[str] = None, show: bool = True,
        app_data: Optional[Path] = None, use_drive: bool = False) -> None:
    """Start the editor and block until Ctrl+C."""
    # Google redirects to 127.0.0.1, and a server open to the network must
    # not hand the Drive account to other machines.
    if host not in ("127.0.0.1", "localhost"):
        if use_drive:
            raise ValueError("--drive needs the default --host 127.0.0.1")
        app_data = None
    try:
        server = create_server(folder=folder, host=host, port=port,
                               config=config, app_data=app_data,
                               use_drive=use_drive)
    except OSError as exc:
        if getattr(exc, "errno", None) in (98, 48, 10048):
            raise OSError(
                f"port {port} is already in use; try --port {port + 1}"
            ) from None
        raise
    url = _browser_url(host, server.server_port)
    print(f"chordc editor: {server.app.label}", flush=True)
    print(f"listening at {url}  (Ctrl+C to stop)", flush=True)
    if show:
        def _open() -> None:
            import time as _time
            _time.sleep(0.4)
            try:
                webbrowser.open(url)
            except Exception:  # a headless machine has no browser
                pass

        threading.Thread(target=_open, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()


__all__ = ["EditorService", "create_server", "run",
           "MAX_SOURCE_BYTES", "MAX_FILE_BYTES", "MAX_BODY_BYTES",
           "STATIC_DIR", "TEXT_SUFFIXES"]
