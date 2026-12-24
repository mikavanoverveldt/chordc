"""The Google Drive sign-in and HTTP of the browser (Pyodide) build.

The page signs in with Google's own script and hands over a short-lived access
token.  It is kept in memory only; the disk holds just whose library this is.
There is no refresh token: when the token expires, the user signs in again.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import Any, Optional

from . import drive
from .drive import DriveAccount, DriveError, DriveOffline, SignInRequired
from .service import ServiceError

IDENTITY_FILE = "google-account.json"


def xhr_http(method: str, url: str, *, body: Optional[bytes], content_type: str,
         token: str, timeout: float) -> tuple[int, bytes]:
    """``drive._http`` as a synchronous request; only works in a Web Worker."""
    from js import XMLHttpRequest
    from pyodide.ffi import JsException, to_js

    xhr = XMLHttpRequest.new()
    try:
        xhr.open(method, url, False)
        xhr.responseType = "arraybuffer"
        xhr.timeout = int(timeout * 1000)
        if content_type:
            xhr.setRequestHeader("Content-Type", content_type)
        if token:
            xhr.setRequestHeader("Authorization", f"Bearer {token}")
        if body is None:
            xhr.send()
        else:
            xhr.send(to_js(body))  # a Uint8Array copy, no proxy to free
    except JsException:
        raise DriveOffline() from None
    if not xhr.status:
        raise DriveOffline()
    data = xhr.response
    return int(xhr.status), data.to_bytes() if data else b""


class BrowserDriveAccount(DriveAccount):
    """The account of a page that gets its tokens from Google itself."""

    def __init__(self, directory: Path | str, configured: bool,
                 session: Optional[dict]):
        super().__init__(directory)
        self.identity_path = self.directory / IDENTITY_FILE
        self.configured = configured
        # A token we cannot put a name to is dropped: sign in again.
        if session and self.stored():
            try:
                self._keep({
                    "access_token": str(session["access_token"]),
                    "expires_in": float(session["expires_at"]) - time.time()})
            except (KeyError, TypeError, ValueError, OverflowError):
                pass

    def client(self) -> dict:
        if not self.configured:
            raise ServiceError("Google Drive is not set up in this build")
        return {}

    def stored(self) -> dict:
        """Who the library belongs to, or ``{}``.  Holds no token."""
        try:
            data = json.loads(self.identity_path.read_text("utf-8"))
            return data if data.get("permissionId") else {}
        except (OSError, ValueError, AttributeError):
            return {}

    def status(self) -> dict:
        return {**super().status(), "configPath": ""}

    def access_token(self, stale: str = "") -> str:
        if (not self.stored() or not self._access or self._access == stale
                or time.time() > self._expires):
            self._access = ""
            raise SignInRequired()
        return self._access

    def disconnect(self) -> None:
        self.cancel()
        if self._access:
            try:  # best effort; Google may not let the page read the answer
                drive._http(
                    "POST", drive.REVOKE_URL,
                    body=urllib.parse.urlencode(
                        {"token": self._access}).encode(),
                    content_type="application/x-www-form-urlencoded")
            except DriveOffline:
                pass
        self._access = ""
        self.identity_path.unlink(missing_ok=True)

    # -- sign-in, driven by the page ---------------------------------------
    def begin(self, pick: bool, library_is_drive: bool) -> None:
        self.client()
        # While Drive is in use, only the same account may sign in again.
        same = self.stored() if (library_is_drive or pick) else {}
        with self._state_lock:
            self._attempt += 1
            self._pending = {
                "expires": time.time() + drive.SIGN_IN_SECONDS, "pick": pick,
                "account": same.get("permissionId", ""),
                "email": same.get("email", "")}
            self._state, self._message = "waiting", ""
            self._picked, self._skipped = [], []

    def _waiting(self) -> dict:
        pending = self._pending
        if not pending:
            raise ServiceError("The sign-in was cancelled")
        if time.time() > pending["expires"]:
            raise ServiceError("The sign-in took too long; try again.")
        return pending

    def accept_token(self, access_token: Any, expires_in: Any,
                     scope: Any) -> None:
        def accept() -> None:
            pending = self._waiting()
            if not isinstance(access_token, str) or not access_token:
                raise ServiceError("Google did not return a sign-in")
            try:
                seconds = int(expires_in)
            except (TypeError, ValueError, OverflowError):
                raise ServiceError("Google did not return a sign-in") from None
            email, ident = self._identify(pending, access_token, str(scope))
            drive._write_private(self.identity_path, json.dumps(
                {"email": email, "permissionId": ident}).encode("utf-8"))
            self._keep({"access_token": access_token, "expires_in": seconds})
            if not pending["pick"]:  # a pick still waits for its files
                self._pending, self._state = None, "idle"

        self._step(accept)

    def finish_pick(self, ids: Any,
                    add_picked: Callable[[list[str]], tuple[list, list]]
                    ) -> None:
        def finish() -> None:
            self._waiting()
            if not isinstance(ids, list) or not all(
                    isinstance(i, str) and i for i in ids):
                raise ServiceError("ids must be a list of file ids")
            picked, skipped = add_picked(ids) if ids else ([], [])
            self._pending, self._state = None, "idle"
            self._picked, self._skipped = picked, skipped

        self._step(finish)

    def fail(self, message: Any) -> None:
        with self._state_lock:
            self.cancel()
            self._state = "error"
            self._message = str(message or "The Google sign-in failed")[:300]

    def _step(self, action: Callable[[], None]) -> None:
        """Run one step of a sign-in; an error also ends it."""
        attempt = self._attempt
        try:
            action()
        except Exception as exc:
            # after a cancel there is no sign-in left to mark as failed
            if self._pending and attempt == self._attempt:
                if isinstance(exc, (ServiceError, DriveError)):
                    self.fail(str(exc))
                else:
                    self.fail("The Google sign-in could not be completed")
                    print(f"chordc: sign-in failed: {type(exc).__name__}",
                          file=sys.stderr)
            raise
