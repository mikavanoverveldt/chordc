"""The Google Drive library: sign-in, REST calls and :class:`DriveService`.

Only the ``drive.file`` scope is used, so Drive shows chordc the files it
created and the files the user picked, nothing else.  Tokens are never logged
or returned to the page.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import http.client
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .breaks import shift_breaks
from .preferences import (PREFERENCES_FILENAME, default_preferences,
                          save_preferences)
from .service import (TEXT_SUFFIXES, ConflictError, EditorService,
                      ServiceError, _locked, decode_chart, revision_of)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API_URL = "https://www.googleapis.com/drive/v3"
UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3"
SCOPE = "https://www.googleapis.com/auth/drive.file"

CLIENT_FILE = "google-client.json"
TOKEN_FILE = "google-token"
TIMEOUT = 20
RETRY_DELAYS = (0.5, 1.0, 2.0)
SIGN_IN_SECONDS = 600
#: how long our own changes override a listing that may not show them yet
OVERLAY_SECONDS = 60
#: creating trusts a listing this recent, so copying many charts stays quick
LISTING_SECONDS = 5
MAX_CHART_BYTES = 4 * 1024 * 1024
ROOT_NAME = "chordc"
#: false under Pyodide (the browser build), which cannot start threads
THREADS = sys.platform != "emscripten"

FOLDER_TYPE = "application/vnd.google-apps.folder"
ITEM_FIELDS = ("id,name,mimeType,parents,size,modifiedTime,createdTime,"
               "sha256Checksum,trashed,appProperties,"
               "capabilities(canAddChildren)")


class DriveError(OSError):
    """A Drive failure; ``status`` is what the editor answers with."""

    status = 502


class SignInRequired(DriveError):
    status = 401

    def __init__(self, message: str = "Sign in to Google Drive again."):
        super().__init__(message)


class DriveOffline(DriveError):
    status = 503

    def __init__(self, message: str = "Google Drive cannot be reached. Check "
                                      "your internet connection."):
        super().__init__(message)


# -- HTTP and the token file -------------------------------------------
def _http(method: str, url: str, *, body: Optional[bytes] = None,
          content_type: str = "", token: str = "") -> tuple[int, bytes]:
    if sys.platform == "emscripten":  # no sockets: ask the browser
        from .browser_drive import xhr_http
        return xhr_http(method, url, body=body, content_type=content_type,
                        token=token, timeout=TIMEOUT)
    request = urllib.request.Request(url, data=body, method=method)
    if content_type:
        request.add_header("Content-Type", content_type)
    if token:  # never forwarded to another host by a redirect
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
    except (OSError, http.client.HTTPException):
        raise DriveOffline() from None


def _error_of(data: bytes) -> tuple[str, str]:
    """``(reason, message)`` of a Google API error body."""
    try:
        error = json.loads(data)["error"]
        errors = error.get("errors") or [{}]
        return str(errors[0].get("reason", "")), str(error.get("message", ""))
    except (ValueError, KeyError, TypeError, AttributeError):
        return "", ""


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _dpapi(data: bytes, protect: bool) -> bytes:
    """Windows data protection: only this user can decrypt the result."""
    buffer = ctypes.create_string_buffer(data, len(data))
    source = _Blob(len(data), ctypes.cast(buffer, ctypes.c_void_p))
    out = _Blob()
    crypt32 = ctypes.windll.crypt32
    call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    # 0x1: never show a prompt
    if not call(ctypes.byref(source), None, None, None, None, 0x1,
                ctypes.byref(out)):
        raise OSError("Windows could not protect the Google sign-in")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(out.data)


def _write_private(path: Path, data: bytes) -> None:
    """Atomic replace; the file is owner-only from the moment it exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        with os.fdopen(os.open(temp, flags, 0o600), "wb") as handle:
            handle.write(data)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


class DriveAccount:
    """The one signed-in Google account, stored in the app-data folder."""

    def __init__(self, directory: Path | str):
        self.directory = Path(directory)
        self.client_path = self.directory / CLIENT_FILE
        self.token_path = self.directory / TOKEN_FILE
        self._access = ""
        self._expires = 0.0
        self._refresh_lock = threading.Lock()
        self._state_lock = threading.RLock()
        self._pending: Optional[dict] = None
        self._attempt = 0
        self._state, self._message = "idle", ""
        self._picked: list[str] = []
        self._skipped: list[str] = []

    # -- stored files ----------------------------------------------------
    def client(self) -> dict:
        try:
            data = json.loads(self.client_path.read_text("utf-8-sig"))
        except FileNotFoundError:
            raise ServiceError(
                f"Google Drive is not set up: {self.client_path} is missing "
                "(see the README).") from None
        except (OSError, ValueError):
            raise ServiceError(
                f"{self.client_path} could not be read") from None
        if isinstance(data, dict) and "web" in data:
            raise ServiceError(
                f"{self.client_path} is for a web application; create a "
                "Desktop app client in the Google Cloud console instead.")
        client = data.get("installed") if isinstance(data, dict) else None
        if not isinstance(client, dict) or not client.get("client_id"):
            raise ServiceError(
                f"{self.client_path} is not a Google OAuth client file")
        return client

    def stored(self) -> dict:
        """The saved sign-in, or ``{}``.  Holds the refresh token."""
        try:
            data = self.token_path.read_bytes()
            if sys.platform == "win32":
                data = _dpapi(data, False)
            token = json.loads(data)
            return token if token.get("refresh_token") else {}
        except (OSError, ValueError, AttributeError):
            return {}

    @property
    def connected(self) -> bool:
        return bool(self.stored())

    @property
    def email(self) -> str:
        return self.stored().get("email", "")

    def disconnect(self) -> None:
        self.cancel()
        token = self.stored().get("refresh_token")
        if token:
            try:
                _http("POST", REVOKE_URL,
                      body=urllib.parse.urlencode({"token": token}).encode(),
                      content_type="application/x-www-form-urlencoded")
            except DriveOffline:
                pass  # best effort
        with self._refresh_lock:
            self.token_path.unlink(missing_ok=True)
            self._access = ""

    # -- tokens and requests --------------------------------------------
    def _token_call(self, values: dict) -> dict:
        client = self.client()
        values = {**values, "client_id": client["client_id"]}
        if client.get("client_secret"):
            values["client_secret"] = client["client_secret"]
        status, data = _http(
            "POST", TOKEN_URL, body=urllib.parse.urlencode(values).encode(),
            content_type="application/x-www-form-urlencoded")
        try:
            payload = json.loads(data)
        except ValueError:
            payload = {}
        if status == 200 and payload.get("access_token"):
            return payload
        if payload.get("error") == "invalid_grant":
            raise SignInRequired()
        raise DriveError("Google refused the sign-in "
                         f"({payload.get('error') or f'HTTP {status}'})")

    def access_token(self, stale: str = "") -> str:
        with self._refresh_lock:
            stored = self.stored()
            if not stored:
                raise SignInRequired()
            if (not self._access or self._access == stale
                    or time.time() > self._expires):
                self._keep(self._token_call({
                    "grant_type": "refresh_token",
                    "refresh_token": stored["refresh_token"]}))
            return self._access

    def _keep(self, payload: dict) -> None:
        self._access = payload["access_token"]
        self._expires = time.time() + int(payload.get("expires_in", 3600)) - 60

    def request(self, method: str, url: str, *,
                params: Optional[dict] = None, body: Optional[bytes] = None,
                content_type: str = "", creating: bool = False
                ) -> Optional[bytes]:
        """One Drive call; every call made here is safe to repeat.

        ``creating`` marks a create that carries its own id: it may also be
        repeated after a dropped connection, and "already exists" (``None``)
        then means an earlier attempt worked.
        """
        if params:
            url += "?" + urllib.parse.urlencode(params)
        token = self.access_token()
        refreshed, attempt = False, 0
        while True:
            try:
                status, data = _http(method, url, body=body,
                                     content_type=content_type, token=token)
            except DriveOffline:
                if not creating or attempt >= len(RETRY_DELAYS):
                    raise
                status, data = 0, b""
            if 200 <= status < 300:
                return data
            if status == 401:
                if refreshed:
                    raise SignInRequired()
                refreshed, token = True, self.access_token(stale=token)
                continue
            if status == 409 and creating and attempt:
                return None
            reason, message = _error_of(data)
            transient = (status in (0, 429) or status >= 500
                         or (status == 403 and reason in (
                             "rateLimitExceeded", "userRateLimitExceeded")))
            if transient and attempt < len(RETRY_DELAYS):
                time.sleep(RETRY_DELAYS[attempt])
                attempt += 1
                continue
            if status == 404:
                raise FileNotFoundError(
                    "that file no longer exists in Google Drive")
            raise DriveError(
                f"Google Drive refused the request: {message or status}")

    # -- sign-in ---------------------------------------------------------
    def status(self) -> dict:
        try:
            self.client()
            configured, problem = True, ""
        except ServiceError as exc:
            configured = False
            problem = str(exc) if self.client_path.exists() else ""
        with self._state_lock:
            if self._pending and time.time() > self._pending["expires"]:
                self._pending = None
                self._state = "error"
                self._message = "The sign-in took too long; try again."
            stored = self.stored()
            return {
                "ok": True, "available": True, "configured": configured,
                "configPath": str(self.client_path),
                "connected": bool(stored), "email": stored.get("email", ""),
                "state": self._state, "error": self._message or problem,
                "picked": list(self._picked), "skipped": list(self._skipped),
            }

    def start_sign_in(self, port: int, *, pick: bool,
                      library_is_drive: bool) -> None:
        client = self.client()
        # While Drive is in use, only the same account may sign in again.
        same = self.stored() if (library_is_drive or pick) else {}
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = secrets.token_urlsafe(24)
        redirect = f"http://127.0.0.1:{port}/api/drive/callback"
        values = {
            "client_id": client["client_id"], "redirect_uri": redirect,
            "response_type": "code", "scope": SCOPE, "state": state,
            "code_challenge": challenge, "code_challenge_method": "S256",
            "access_type": "offline", "prompt": "consent",
        }
        if pick:
            values.update(trigger_onepick="true", allow_multiple="true",
                          mimetypes="text/plain")
        if same.get("email"):
            values["login_hint"] = same["email"]
        with self._state_lock:
            self._attempt += 1
            self._pending = {
                "state": state, "verifier": verifier, "redirect": redirect,
                "expires": time.time() + SIGN_IN_SECONDS, "pick": pick,
                "account": same.get("permissionId", ""),
                "email": same.get("email", ""), "attempt": self._attempt,
            }
            self._state, self._message = "waiting", ""
            self._picked, self._skipped = [], []
        try:
            opened = webbrowser.open(
                f"{AUTH_URL}?{urllib.parse.urlencode(values)}")
        except Exception:
            opened = False
        if not opened:
            self.cancel()
            raise ServiceError("Could not open a web browser to sign in")

    def cancel(self) -> None:
        with self._state_lock:
            self._attempt += 1
            self._pending = None
            self._state, self._message = "idle", ""

    def finish_sign_in(self, query: dict[str, str],
                       on_picked: Callable[[list[str]], tuple[list, list]]
                       ) -> tuple[bool, str]:
        """Handle Google's redirect; ``(ok, text for the browser tab)``."""
        with self._state_lock:
            pending = self._pending
            given = query.get("state", "").encode()
            if (not pending or time.time() > pending["expires"]
                    or not secrets.compare_digest(
                        given, pending["state"].encode())):
                return False, ("This sign-in link is no longer valid. Start "
                               "again from chordc.")
            self._pending = None  # one use only

        picked: list[str] = []
        skipped: list[str] = []
        try:
            if query.get("error"):
                raise ServiceError(
                    "Google sign-in was cancelled or access was denied."
                    if query["error"] == "access_denied" else
                    f"Google sign-in failed ({query['error'][:100]})")
            self._exchange(pending, query)
            ids = [i for i in query.get("picked_file_ids", "").split(",") if i]
            if pending["pick"] and ids:
                picked, skipped = on_picked(ids)
        except Exception as exc:
            if isinstance(exc, (ServiceError, DriveError)):
                message = str(exc)
            else:
                message = "The Google sign-in could not be completed"
                print(f"chordc: sign-in failed: {type(exc).__name__}",
                      file=sys.stderr)
            with self._state_lock:
                if pending["attempt"] == self._attempt:
                    self._state, self._message = "error", message
            return False, message
        with self._state_lock:
            if pending["attempt"] == self._attempt:
                self._state, self._message = "idle", ""
                self._picked, self._skipped = picked, skipped
        return True, "You can close this tab and return to chordc."

    def _exchange(self, pending: dict, query: dict[str, str]) -> None:
        payload = self._token_call({
            "grant_type": "authorization_code", "code": query.get("code", ""),
            "code_verifier": pending["verifier"],
            "redirect_uri": pending["redirect"]})
        email, ident = self._identify(pending, payload["access_token"],
                                      payload.get("scope", ""))
        if not payload.get("refresh_token"):
            raise ServiceError("Google did not return a lasting sign-in")
        token = json.dumps({
            "refresh_token": payload["refresh_token"], "email": email,
            "permissionId": ident}).encode("utf-8")
        with self._state_lock:
            if pending["attempt"] != self._attempt:
                raise ServiceError("The sign-in was cancelled")
            with self._refresh_lock:
                if sys.platform == "win32":
                    token = _dpapi(token, True)
                _write_private(self.token_path, token)
                self._keep(payload)

    def _identify(self, pending: dict, token: str,
                  scope: str) -> tuple[str, str]:
        """``(email, permissionId)`` of a new token that may be used."""
        if SCOPE not in scope.split():
            raise ServiceError(
                "chordc was not given access to its Drive files. Sign in "
                "again and allow it.")
        status, data = _http("GET", f"{API_URL}/about?fields=user",
                             token=token)
        if status != 200:
            raise DriveError("Google Drive refused the request: "
                             f"{_error_of(data)[1] or status}")
        user = json.loads(data)["user"]
        email, ident = user.get("emailAddress", ""), user["permissionId"]
        if pending["account"] and pending["account"] != ident:
            raise ServiceError(
                f"That was a different Google account ({email}). Sign in as "
                f"{pending['email']}, or switch to this device and disconnect "
                "first.")
        return email, ident


# -- the library ---------------------------------------------------------
def _safe_name(name: str) -> str:
    """A Drive name as one path component (Drive allows slashes)."""
    name = name.replace("/", "-").replace("\\", "-").replace("\0", "").strip()
    # "A: song" reads as a Windows drive, which no compilation would accept.
    return re.sub(r"^([A-Za-z]):", r"\1-", name)


def _is_folder(item: dict) -> bool:
    return item.get("mimeType") == FOLDER_TYPE


def _listed(item: dict) -> bool:
    """The same filter as the local folder listing."""
    name = _safe_name(item.get("name", ""))
    if not name or name.startswith("."):
        return False
    if _is_folder(item):
        return not name.startswith("__")
    return (not item.get("mimeType", "").startswith("application/vnd.google-")
            and not name.startswith("~$")
            and os.path.splitext(name)[1].lower() in TEXT_SUFFIXES)


def _age(item: dict) -> tuple[str, str]:
    return item.get("createdTime", ""), item["id"]


def _mtime(item: dict) -> float:
    try:
        return datetime.fromisoformat(
            item["modifiedTime"].replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError):
        return 0.0


def _parent_of(rel: str) -> str:
    return rel.rpartition("/")[0]


def _name_of(rel: str) -> str:
    return rel.rpartition("/")[2]


def _pdf_name(chart: dict) -> str:
    return os.path.splitext(chart["name"])[0] + ".pdf"


def _url(file_id: str, base: str = "") -> str:
    return f"{base or API_URL}/files/{urllib.parse.quote(file_id, safe='')}"


def _note(what: str, exc: Exception) -> None:
    print(f"chordc: Google Drive: {what}: {exc}", file=sys.stderr)


class DriveService(EditorService):
    """The editor service over Google Drive.

    ``self.folder`` is a real local directory, for preferences and the content
    cache only.  Charts are addressed through a path -> Drive item map.
    """

    storage = "drive"

    def __init__(self, account: DriveAccount, settings=None,
                 config_path: Optional[str] = None):
        folder = account.directory / "drive"
        folder.mkdir(parents=True, exist_ok=True)
        preferences = folder / PREFERENCES_FILENAME
        if not preferences.exists():  # like draw.io, save automatically
            save_preferences(preferences,
                             {**default_preferences(), "autosave": "file"})
        super().__init__(folder, settings, config_path)
        self.account = account
        self.cache = self.folder / ".cache"
        self._state = threading.RLock()
        self._jobs_changed = threading.Condition()
        self._jobs: dict[str, tuple[str, Any]] = {}
        self._working = False
        self._worker: Optional[threading.Thread] = None
        self._owner = ""
        #: per thread: the compilations file as this thread last read it
        self._books = threading.local()
        self._forget_all()

    def _forget_all(self) -> None:
        self._raw: dict[str, dict] = {}
        self._recent: dict[str, tuple[float, Optional[dict]]] = {}
        self._paths: dict[str, dict] = {}
        self._root = ""
        self._listed_at = float("-inf")
        self._trashed: dict[str, dict] = {}
        #: the next entries() uses the listing downloads() has just made
        self._just_listed = False
        with self._jobs_changed:
            self._jobs.clear()

    def _sync_account(self) -> None:
        """Require a sign-in, and drop everything if the account changed."""
        stored = self.account.stored()
        if not stored:
            raise SignInRequired()
        with self._state:
            if stored.get("permissionId") != self._owner:
                if self._owner:
                    self._forget_all()
                self._owner = stored.get("permissionId", "")

    @property
    def label(self) -> str:
        email = self.account.email
        return f"Google Drive ({email})" if email else "Google Drive"

    # -- Drive calls ------------------------------------------------------
    def _call(self, method: str, url: str, **kwargs) -> Optional[bytes]:
        return self.account.request(method, url, **kwargs)

    def _get(self, file_id: str) -> Optional[dict]:
        """Current metadata, or ``None`` when gone or trashed."""
        try:
            data = self._call("GET", _url(file_id),
                              params={"fields": ITEM_FIELDS})
        except FileNotFoundError:
            return None
        item = json.loads(data)
        return None if item.get("trashed") else item

    def _list_all(self) -> dict[str, dict]:
        items: dict[str, dict] = {}
        params = {"q": "trashed=false", "spaces": "drive", "pageSize": 1000,
                  "fields": f"nextPageToken,files({ITEM_FIELDS})"}
        while True:
            page = json.loads(self._call("GET", f"{API_URL}/files",
                                         params=params))
            items.update((item["id"], item) for item in page.get("files", []))
            if not page.get("nextPageToken"):
                return items
            params["pageToken"] = page["nextPageToken"]

    def _patch(self, file_id: str, body: dict, **params) -> dict:
        item = json.loads(self._call(
            "PATCH", _url(file_id),
            params={**params, "fields": ITEM_FIELDS},
            body=json.dumps(body).encode("utf-8"),
            content_type="application/json"))
        self._apply(file_id, None if item.get("trashed") else item)
        return item

    def _new_item(self, meta: dict, data: Optional[bytes] = None,
                  mime: str = "text/plain") -> dict:
        """Create a folder (no ``data``) or a file, without duplicates."""
        ids = self._call("GET", f"{API_URL}/files/generateIds",
                         params={"count": 1})
        meta = {**meta, "id": json.loads(ids)["ids"][0]}
        params = {"fields": ITEM_FIELDS}
        if data is None:
            url, content_type = f"{API_URL}/files", "application/json"
            body = json.dumps(meta).encode("utf-8")
        else:
            boundary = secrets.token_hex(16)
            url = f"{UPLOAD_URL}/files"
            params["uploadType"] = "multipart"
            content_type = f"multipart/related; boundary={boundary}"
            body = b"".join([
                f"--{boundary}\r\nContent-Type: application/json; "
                "charset=UTF-8\r\n\r\n".encode(),
                json.dumps(meta).encode("utf-8"),
                f"\r\n--{boundary}\r\nContent-Type: {mime}\r\n\r\n".encode(),
                data, f"\r\n--{boundary}--\r\n".encode()])
        result = self._call("POST", url, params=params, body=body,
                            content_type=content_type, creating=True)
        item = self._get(meta["id"]) if result is None else json.loads(result)
        if item is None:
            raise DriveError("Google Drive did not keep the new file")
        self._apply(item["id"], item)
        return item

    def _upload(self, file_id: str, data: bytes, mime: str) -> None:
        item = json.loads(self._call(
            "PATCH", _url(file_id, UPLOAD_URL),
            params={"uploadType": "media", "fields": ITEM_FIELDS},
            body=data, content_type=mime))
        if item.get("sha256Checksum", revision_of(data)) != revision_of(data):
            raise DriveError("Google Drive stored something else than was "
                             "sent; save again")
        self._apply(file_id, item)

    # -- the path map -----------------------------------------------------
    def _refresh(self) -> None:
        items = self._list_all()
        with self._state:
            self._raw = items
            self._listed_at = time.monotonic()
            self._build()

    def _apply(self, file_id: str, item: Optional[dict]) -> None:
        """Remember a change of ours (``None``: removed)."""
        with self._state:
            self._recent[file_id] = (time.monotonic(), item)
            if item is None:
                self._raw.pop(file_id, None)
            else:
                self._raw[file_id] = item
            self._build()

    def _current(self) -> dict[str, dict]:
        """The last listing with our recent changes on top."""
        with self._state:
            items = dict(self._raw)
            now = time.monotonic()
            for file_id, (when, item) in list(self._recent.items()):
                if now - when > OVERLAY_SECONDS:
                    del self._recent[file_id]
                elif item is None:
                    items.pop(file_id, None)
                elif (file_id not in items
                      or items[file_id].get("modifiedTime", "")
                      <= item.get("modifiedTime", "")):
                    items[file_id] = item
            return items

    def _build(self) -> None:
        items = self._current()
        roots = [item for item in items.values() if _is_folder(item)
                 and item.get("appProperties", {}).get("chordc") == "library"]
        self._root = min(roots, key=_age)["id"] if roots else ""
        items.pop(self._root, None)

        def parent(item: dict) -> str:
            return (item.get("parents") or [""])[0]

        def placed(item: dict) -> str:
            """Parent id, or "" for the top level (unseen parent or cycle)."""
            seen, above = {item["id"]}, parent(item)
            while above in items:
                if above in seen:
                    return ""
                seen.add(above)
                above = parent(items[above])
            direct = parent(item)
            return direct if direct in items and _is_folder(
                items[direct]) else ""

        children: dict[str, list[dict]] = {}
        for item in items.values():
            if _listed(item):
                children.setdefault(placed(item), []).append(item)

        paths: dict[str, dict] = {}

        def walk(parent_id: str, prefix: str) -> None:
            used: set[str] = set()
            for item in sorted(children.get(parent_id, []), key=_age):
                name = wanted = _safe_name(item["name"])
                stem, suffix = ((wanted, "") if _is_folder(item)
                                else os.path.splitext(wanted))
                number = 2
                while name in used:
                    name = f"{stem} ({number}){suffix}"
                    number += 1
                used.add(name)
                paths[prefix + name] = item
                if _is_folder(item):
                    walk(item["id"], f"{prefix}{name}/")

        walk("", "")
        self._paths = paths

    def _freshen(self) -> None:
        if time.monotonic() - self._listed_at > LISTING_SECONDS:
            self._refresh()

    def _path_of(self, file_id: str) -> str:
        with self._state:
            for path, item in self._paths.items():
                if item["id"] == file_id:
                    return path
        raise FileNotFoundError("that file no longer exists in Google Drive")

    def _root_id(self) -> str:
        """The "chordc" folder in My Drive, created when first needed."""
        if not self._root:
            self._refresh()
        if not self._root:
            self._new_item({"name": ROOT_NAME, "mimeType": FOLDER_TYPE,
                            "parents": ["root"],
                            "appProperties": {"chordc": "library"}})
        return self._root

    def _folder_id(self, rel: str) -> str:
        if not rel:
            return self._root_id()
        item = self._paths.get(rel)
        if item is None or not _is_folder(item):
            raise ServiceError("parent folder does not exist")
        return item["id"]

    def _existing(self, rel: str) -> dict:
        item = self._paths.get(rel)
        if item is None:
            raise FileNotFoundError("that file does not exist")
        return item

    def _live(self, rel: str) -> Optional[dict]:
        """Fresh metadata of the chart at ``rel``, or ``None``."""
        relisted = False
        for _ in range(4):
            item = self._paths.get(rel)
            if item is None or _is_folder(item):
                if relisted:
                    return None
                self._refresh()
                relisted = True
                continue
            meta = self._get(item["id"])
            if meta and (meta.get("name"), meta.get("parents")) == (
                    item.get("name"), item.get("parents")):
                return meta
            self._apply(item["id"], meta)  # renamed, moved or gone
        return None

    def _chart_rel(self, rel: Any) -> str:
        clean = self.clean_rel(rel)
        self.check_suffix(_name_of(clean))
        return clean

    # -- reading ----------------------------------------------------------
    def entries(self) -> list[dict]:
        self._sync_account()
        if not self._just_listed:
            self._refresh()
        self._just_listed = False
        with self._state:
            paths = dict(self._paths)
        children: dict[str, list[str]] = {}
        for path in sorted(paths, key=str.lower):
            children.setdefault(_parent_of(path), []).append(path)
        out: list[dict] = []

        def emit(folder: str) -> None:
            for path in children.get(folder, []):
                item = paths[path]
                if not _is_folder(item):
                    out.append({
                        "path": path, "name": _name_of(path), "kind": "file",
                        "size": int(item.get("size") or 0),
                        "mtime": _mtime(item),
                        "revision": item.get("sha256Checksum")
                        or item.get("modifiedTime", "")})
            for path in children.get(folder, []):
                if _is_folder(paths[path]):
                    out.append({"path": path, "name": _name_of(path),
                                "kind": "folder"})
                    emit(path)

        emit("")
        return out

    def downloads(self) -> list[str]:
        """Chart URLs not cached yet, for the browser build to fetch side by
        side (Python cannot there) before asking for the library."""
        self._sync_account()
        self._refresh()
        self._just_listed = True
        with self._state:
            items = list(self._paths.values())
        missing = {}
        for item in items:
            checksum = item.get("sha256Checksum")
            if (checksum and int(item.get("size") or 0) <= MAX_CHART_BYTES
                    and self._cached(checksum) is None):
                missing[checksum] = _url(item["id"]) + "?alt=media"
        return list(missing.values())

    def _cached(self, checksum: str) -> Optional[bytes]:
        try:
            data = (self.cache / checksum).read_bytes()
        except OSError:
            return None
        return data if revision_of(data) == checksum else None

    def _remember(self, data: bytes) -> None:
        temp = self.cache / f"{secrets.token_hex(8)}.tmp"
        try:
            self.cache.mkdir(exist_ok=True)
            temp.write_bytes(data)
            temp.replace(self.cache / revision_of(data))
        except OSError:
            pass  # only a cache
        finally:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass

    def _content(self, item: dict) -> bytes:
        if int(item.get("size") or 0) > MAX_CHART_BYTES:
            raise ServiceError("file is too large to open in the editor")
        checksum = item.get("sha256Checksum") or ""
        data = self._cached(checksum) if checksum else None
        if data is None:
            data = self._call("GET", _url(item["id"]),
                              params={"alt": "media"})
            self._remember(data)
        return data

    def read_data(self, rel: Any) -> tuple[str, bytes]:
        clean = self._chart_rel(rel)
        self._sync_account()
        item = self._live(clean)
        if item is None:
            raise FileNotFoundError(f"file not found: {_name_of(clean)}")
        return clean, self._content(item)

    def read_chart(self, rel: Any) -> tuple[str, str]:
        path, source, _revision = self.read_revision(rel)
        return path, source

    def _search_entries(self) -> list[dict]:
        self._sync_account()
        return super()._search_entries()

    def _library_source(self, entry: dict) -> str:
        return decode_chart(self._content(self._existing(entry["path"])))

    def _prefetch(self, entries: list[dict]) -> None:
        """Download what is missing side by side, then prune the cache."""
        def fetch(entry: dict) -> None:
            try:
                self._content(self._existing(entry["path"]))
            except (SignInRequired, DriveOffline):
                raise
            except (OSError, ServiceError):
                pass  # summarised, with its error, later

        missing = [
            entry for entry in entries
            if entry["kind"] == "file"
            and (entry["path"], entry["revision"], entry["mtime"])
            not in self._library_cache]
        if THREADS:
            with ThreadPoolExecutor(8) as pool:
                list(pool.map(fetch, missing))
        else:
            for entry in missing:
                fetch(entry)
        with self._state:
            books = self._compilations_item()
            wanted = {item.get("sha256Checksum")
                      for item in [*self._paths.values(), books or {}]}
        if self.cache.is_dir():
            for path in self.cache.iterdir():
                if path.suffix != ".tmp" and path.name not in wanted:
                    try:
                        path.unlink()
                    except OSError:
                        pass

    # -- changing ---------------------------------------------------------
    @_locked
    def write_chart(self, rel: Any, source: Any,
                    base_revision: Any = None) -> str:
        data = self._check_source(source).encode("utf-8")
        if base_revision is not None and not isinstance(base_revision, str):
            raise ServiceError("baseRevision must be text")
        clean = self._chart_rel(rel)
        name = _name_of(clean)
        self._sync_account()
        item = self._live(clean)
        if item is None:
            if base_revision is not None:
                raise ConflictError(
                    f"{name} was deleted or moved outside this editor", None)
            parent = self._folder_id(_parent_of(clean))
            self._new_item({"name": name, "parents": [parent]}, data)
        else:
            current = (item.get("sha256Checksum")
                       or revision_of(self._content(item)))
            if current != revision_of(data):
                if base_revision is not None and current != base_revision:
                    raise ConflictError(
                        f"{name} was changed outside this editor", current)
                self._upload(item["id"], data, "text/plain")
        self._remember(data)
        return clean

    @_locked
    def create(self, rel: Any, source: str = "", *,
               folder: bool = False) -> dict:
        clean = self.clean_rel(rel) if folder else self._chart_rel(rel)
        if not clean:
            raise ServiceError("a path is required")
        data = None if folder else self._check_source(source).encode("utf-8")
        self._sync_account()
        self._freshen()
        if clean in self._paths:
            raise ServiceError("a file or folder with that name exists")
        meta = {"name": _name_of(clean),
                "parents": [self._folder_id(_parent_of(clean))]}
        if folder:
            meta["mimeType"] = FOLDER_TYPE
        self._new_item(meta, data)
        if data is not None:
            self._remember(data)
        return {"ok": True, "path": clean,
                "kind": "folder" if folder else "file"}

    @_locked
    def rename(self, old: Any, new: Any) -> dict:
        source, target = self.clean_rel(old), self.clean_rel(new)
        self._sync_account()
        self._refresh()
        item = self._existing(source)
        if not target:
            raise ServiceError("a path is required")
        if target in self._paths:
            raise ServiceError("a file or folder with that name exists")
        if target.startswith(source + "/"):
            raise ServiceError("a folder cannot be moved into itself")
        if not _is_folder(item):
            self.check_suffix(_name_of(target))
        body, params = {}, {}
        if _name_of(source) != _name_of(target):
            body["name"] = _name_of(target)
        if _parent_of(source) != _parent_of(target):
            params["addParents"] = self._folder_id(_parent_of(target))
            if item.get("parents"):
                params["removeParents"] = ",".join(item["parents"])
        item = self._patch(item["id"], body, **params)
        if not _is_folder(item):
            self._follow_pdf(item)
        return {"ok": True, "path": self._path_of(item["id"])}

    @_locked
    def delete(self, rel: Any) -> dict:
        clean = self.clean_rel(rel)
        self._sync_account()
        self._refresh()
        item = self._existing(clean)
        # Drive trashes a folder's contents with it; forget them as well.
        inside = {child["id"]: child for path, child in self._paths.items()
                  if path == clean or path.startswith(clean + "/")}
        pdfs = [pdf["id"] for file_id in inside for pdf in self._pdfs(file_id)]
        self._patch(item["id"], {"trashed": True})
        for file_id in inside:
            self._apply(file_id, None)
        trashed_pdfs = []
        for pdf_id in pdfs:  # including any kept in the library root
            try:
                self._patch(pdf_id, {"trashed": True})
                trashed_pdfs.append(pdf_id)
            except OSError as exc:
                _note("PDF not deleted", exc)
        self._trashed[item["id"]] = {
            "path": clean, "items": inside, "pdfs": trashed_pdfs}
        return {"ok": True, "path": rel, "trash_id": item["id"]}

    @_locked
    def restore(self, trash_id: Any) -> dict:
        if not isinstance(trash_id, str) or not trash_id.strip():
            raise ServiceError("a trash id is required")
        trash_id = trash_id.strip()
        self._sync_account()
        record = self._trashed.get(trash_id)
        if record is None:
            raise FileNotFoundError("that deleted file is no longer available")
        self._refresh()
        item = record["items"][trash_id]
        original = record["path"]
        parents = item.get("parents") or []
        orphaned = bool(_parent_of(original)) and self._get(parents[0]) is None
        wanted = _name_of(original) if orphaned else original
        body: dict = {"trashed": False}
        params = {}
        if orphaned:  # its folder is gone: back into the library root
            params = {"addParents": self._root_id(),
                      "removeParents": ",".join(parents)}
        if wanted in self._paths:
            name = _name_of(wanted)
            stem, suffix = ((name, "") if _is_folder(item)
                            else os.path.splitext(name))
            prefix = wanted[:len(wanted) - len(name)]
            name, number = f"{stem} (restored){suffix}", 2
            while prefix + name in self._paths:
                name = f"{stem} (restored {number}){suffix}"
                number += 1
            body["name"] = name
        restored = self._patch(trash_id, body, **params)
        for file_id, child in record["items"].items():
            if file_id != trash_id:
                self._apply(file_id, child)
        for pdf_id in record["pdfs"]:
            try:
                self._patch(pdf_id, {"trashed": False})
            except OSError as exc:
                _note("PDF not restored", exc)
        if not _is_folder(restored):
            self._follow_pdf(restored)
        del self._trashed[trash_id]
        renamed = "name" in body
        return {"ok": True, "trash_id": trash_id, "renamed": renamed,
                "restored": [{"original": original,
                              "path": self._path_of(trash_id),
                              "renamed": renamed}]}

    def add_picked(self, ids: list[str]) -> tuple[list[str], list[str]]:
        """``(paths, names that are not charts)`` of files just picked."""
        self._sync_account()
        found, skipped = [], []
        for file_id in ids:
            item = self._get(file_id)
            if item is None or _is_folder(item) or not _listed(item):
                skipped.append(item["name"] if item else "an unreadable file")
            else:
                self._apply(file_id, item)
                found.append(file_id)
        self._refresh()
        return [self._path_of(file_id) for file_id in found], skipped

    # -- compilations -------------------------------------------------------
    # The same document as a local folder's, kept in Drive.  Members also hold
    # the file id, which follows renames and moves made anywhere.
    def _compilations_item(self) -> Optional[dict]:
        found = [item for item in self._current().values()
                 if item.get("appProperties", {}).get("chordc")
                 == "compilations" and not _is_folder(item)]
        return min(found, key=_age) if found else None

    def _read_compilations(self) -> Optional[bytes]:
        self._sync_account()
        self._freshen()
        self._books.read = None
        while (item := self._compilations_item()) is not None:
            meta = self._get(item["id"])  # another computer may have saved
            if meta is not None:
                checksum = meta.get("sha256Checksum", "")
                data = self._cached(checksum) if checksum else None
                try:
                    if data is None:
                        data = self._call("GET", _url(meta["id"]),
                                          params={"alt": "media"})
                        self._remember(data)
                    self._books.read = (meta["id"], checksum)
                    return data
                except FileNotFoundError:
                    pass
            self._apply(item["id"], None)
        return None

    def _write_compilations(self, payload: bytes) -> None:
        """Replace what this thread read, unless it changed since."""
        changed = ServiceError("The compilations were changed somewhere else; "
                               "nothing was saved. Try again.")
        if self._books.read is None:
            self._refresh()
            if self._compilations_item() is not None:
                raise changed
            self._new_item(
                {"name": self.COMPILATIONS, "parents": [self._root_id()],
                 "mimeType": "application/json",
                 "appProperties": {"chordc": "compilations"}},
                payload, "application/json")
        else:
            file_id, checksum = self._books.read
            meta = self._get(file_id)
            if meta is None or meta.get("sha256Checksum", "") != checksum:
                raise changed
            self._upload(file_id, payload, "application/json")
        self._remember(payload)

    def _chart_paths(self) -> dict[str, str]:
        """``{file id: path}`` of the charts."""
        with self._state:
            return {item["id"]: path for path, item in self._paths.items()
                    if not _is_folder(item)}

    def _load_compilations(self) -> dict:
        data = super()._load_compilations()
        paths = self._chart_paths()

        def replaced(chart: dict) -> bool:
            """Its file is gone and another one has taken its path."""
            item = self._paths.get(chart["path"])
            return (isinstance(chart.get("id"), str) and chart["id"] not in paths
                    and item is not None and not _is_folder(item))

        if any(replaced(chart) for book in data["compilations"]
               for chart in book["charts"]):
            self._refresh()  # never drop a member on an old listing
            paths = self._chart_paths()
        for book in data["compilations"]:
            charts: dict[str, dict] = {}
            stays = []
            for chart in book["charts"]:
                stays.append(False)
                ident = chart.get("id")
                if isinstance(ident, str) and ident in paths:
                    chart = {**chart, "path": paths[ident]}
                elif replaced(chart):
                    continue
                stays[-1] = chart["path"] not in charts
                charts.setdefault(chart["path"], chart)
            shift_breaks(book, stays)
            book["charts"] = list(charts.values())
        return data

    def _save_compilations(self, data: dict) -> None:
        for book in data["compilations"]:
            for chart in book["charts"]:
                item = self._paths.get(chart["path"])
                if item is not None and not _is_folder(item):
                    chart["id"] = item["id"]
        super()._save_compilations(data)

    def _reference_path(self, rel: Any) -> str:
        return self._chart_rel(rel)

    def _new_reference(self, rel: Any) -> str:
        clean = self._chart_rel(rel)
        self._sync_account()
        self._freshen()
        if clean not in self._paths:
            self._refresh()
        item = self._paths.get(clean)
        if item is None or _is_folder(item):
            raise FileNotFoundError(f"file not found: {_name_of(clean)}")
        return clean

    def _create_copy(self, stem: str, suffix: str, payload: bytes) -> str:
        self._sync_account()
        self._refresh()
        root = self._root_id()
        taken = {path.casefold() for path in self._paths}
        name, counter = stem + suffix, 2
        while name.casefold() in taken:
            name = f"{stem} {counter}{suffix}"
            counter += 1
        item = self._new_item({"name": name, "parents": [root]}, payload)
        self._remember(payload)
        return self._path_of(item["id"])

    def _discard_copy(self, path: str) -> None:
        item = self._paths.get(path)
        if item is None:
            return
        try:
            self._patch(item["id"], {"trashed": True})
        except OSError as exc:
            _note("unused copy not deleted", exc)

    # -- PDFs ---------------------------------------------------------------
    def _pdfs(self, chart_id: str) -> list[dict]:
        return sorted(
            (item for item in self._current().values()
             if item.get("appProperties", {}).get("chordcPdf") == chart_id),
            key=_age)

    def _pdf_place(self, chart: dict) -> str:
        """The chart's folder if a PDF can go there, else the library root."""
        parent = (chart.get("parents") or [""])[0]
        folder = self._current().get(parent)
        if folder and folder.get("capabilities", {}).get("canAddChildren",
                                                         True):
            return parent
        return self._root_id()

    def _move_pdf(self, pdf: dict, chart: dict) -> None:
        name, place = _pdf_name(chart), self._pdf_place(chart)
        params = {}
        if pdf.get("parents") != [place]:
            params["addParents"] = place
            if pdf.get("parents"):
                params["removeParents"] = ",".join(pdf["parents"])
        if params or pdf.get("name") != name:
            self._patch(pdf["id"], {"name": name}, **params)

    def _follow_pdf(self, chart: dict) -> None:
        try:
            for pdf in self._pdfs(chart["id"]):
                self._move_pdf(pdf, chart)
        except OSError as exc:
            _note("PDF not moved", exc)

    def after_save(self, rel: str, source: str, options: Any,
                   pdf: bool) -> None:
        item = self._paths.get(rel)
        if not pdf or item is None:
            return
        with self._jobs_changed:
            self._jobs[item["id"]] = (source, options)  # the latest wins
            if THREADS and self._worker is None:
                self._worker = threading.Thread(target=self._work,
                                                daemon=True)
                self._worker.start()
            self._jobs_changed.notify_all()

    def flush(self, timeout: float = 0) -> None:
        if not THREADS:  # nobody else will run them
            while self.run_job():
                pass
            return
        with self._jobs_changed:
            self._jobs_changed.wait_for(
                lambda: not self._jobs and not self._working, timeout)

    def run_job(self) -> bool:
        """Write one queued PDF; true if more are waiting."""
        with self._jobs_changed:
            if not self._jobs:
                return False
            chart_id = next(iter(self._jobs))
            job = self._jobs.pop(chart_id)
            self._working = True
        try:
            self._write_pdf(chart_id, *job)
        except Exception as exc:  # never breaks a save
            _note("PDF not written", exc)
        finally:
            with self._jobs_changed:
                self._working = False
                self._jobs_changed.notify_all()
        with self._jobs_changed:
            return bool(self._jobs)

    def _work(self) -> None:
        while True:
            with self._jobs_changed:
                self._jobs_changed.wait_for(lambda: self._jobs)
            self.run_job()

    def _write_pdf(self, chart_id: str, source: str, options: Any) -> None:
        data = self.export_bytes(source, options, "pdf")[0]
        with self._lock:
            chart = self._get(chart_id)
            if chart is None:
                return
            self._refresh()
            existing = self._pdfs(chart_id)
            if existing:
                self._upload(existing[0]["id"], data, "application/pdf")
                self._follow_pdf(chart)
            else:
                self._new_item(
                    {"name": _pdf_name(chart),
                     "parents": [self._pdf_place(chart)],
                     "mimeType": "application/pdf",
                     "appProperties": {"chordcPdf": chart_id}},
                    data, "application/pdf")


# -- copying between libraries ---------------------------------------------
def copy_charts(source: EditorService, target: EditorService,
                paths: Any) -> dict:
    """Copy charts to the other library, never overwriting one."""
    if not isinstance(paths, list) or not all(isinstance(p, str)
                                              for p in paths):
        raise ServiceError("paths must be a list of chart paths")
    # casefold: a Windows folder cannot hold names differing only in case
    taken = {entry["path"].casefold(): entry["kind"]
             for entry in target.entries()}
    copied: list[str] = []
    failures: list[str] = []
    for path in paths:
        try:
            rel, data = source.read_data(path)
            parts = rel.split("/")
            if target.storage == "local":  # Drive allows more than Windows
                parts = ["".join("-" if c in '<>:"|?*' or c < " " else c
                                 for c in part).rstrip(". ") or "-"
                         for part in parts]
            folder = ""
            for part in parts[:-1]:
                folder = f"{folder}/{part}" if folder else part
                if taken.get(folder.casefold()) != "folder":
                    target.create(folder, folder=True)
                    taken[folder.casefold()] = "folder"
            stem, suffix = os.path.splitext(parts[-1])
            prefix = f"{folder}/" if folder else ""
            name, number = prefix + parts[-1], 2
            while name.casefold() in taken:
                name = f"{prefix}{stem} ({number}){suffix}"
                number += 1
            copied.append(target.create(name, data.decode("utf-8"))["path"])
            taken[name.casefold()] = "file"
        except (SignInRequired, DriveOffline):
            raise
        except (OSError, ValueError) as exc:
            failures.append(f"{path}: {exc}")
    return {"ok": True, "copied": copied, "failures": failures}
