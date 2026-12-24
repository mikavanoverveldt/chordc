"""The browser build's Drive sign-in, against the fake Google."""

from __future__ import annotations

import json
import sys
import time
import types

import pytest

from chordc.web import browser, drive
from chordc.web.browser_drive import BrowserDriveAccount
from chordc.web.service import ServiceError

from test_drive import CHART, google, paths, pdfs  # noqa: F401  (fixture)

TOKEN = "browser-access-secret"


@pytest.fixture(autouse=True)
def no_threads(monkeypatch):
    def refuse(*args, **kwargs):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(drive, "THREADS", False)
    monkeypatch.setattr(drive, "ThreadPoolExecutor", refuse)


def sign_in(account, google, user="alice", token=TOKEN, *, pick=False,
            in_drive=False, scope=drive.SCOPE):
    google.access[token] = user
    account.begin(pick, in_drive)
    account.accept_token(token, 3600, scope)


@pytest.fixture()
def account(tmp_path, google):  # noqa: F811
    return BrowserDriveAccount(tmp_path / "app", True, None)


@pytest.fixture()
def library(account, google):  # noqa: F811
    sign_in(account, google)
    return drive.DriveService(account, config_path=None)


def on_disk(directory):
    return b"".join(p.read_bytes() for p in directory.rglob("*")
                    if p.is_file())


def test_sign_in_keeps_the_token_off_disk(account, library, google):  # noqa: F811
    status = account.status()
    assert status["connected"] and status["configured"]
    assert status["email"] == "alice@example.test"
    assert (status["state"], status["configPath"]) == ("idle", "")
    library.create("song.txt", CHART)
    assert paths(library) == ["song.txt"]
    assert TOKEN.encode() not in on_disk(account.directory)
    assert TOKEN not in str(account.status())


def test_waiting_cancel_fail_and_not_configured(account, google, tmp_path):  # noqa: F811
    account.begin(False, False)
    assert account.status()["state"] == "waiting"
    account.cancel()
    google.access[TOKEN] = "alice"
    with pytest.raises(ServiceError, match="cancelled"):
        account.accept_token(TOKEN, 3600, drive.SCOPE)
    assert account.status()["state"] == "idle" and not account.connected

    account.begin(False, False)
    account.fail("popup closed")
    assert account.status()["error"] == "popup closed"

    plain = BrowserDriveAccount(tmp_path / "off", False, None)
    assert plain.status()["configured"] is False
    with pytest.raises(ServiceError, match="not set up"):
        plain.begin(False, False)


def test_wrong_account_and_missing_scope(account, library, google):  # noqa: F811
    with pytest.raises(ServiceError, match="different Google account"):
        sign_in(account, google, "mallory", "other", in_drive=True)
    assert account.status()["state"] == "error"
    assert account.email == "alice@example.test"
    assert account.access_token() == TOKEN

    with pytest.raises(ServiceError, match="not given access"):
        sign_in(account, google, token="narrow", scope="openid")
    assert account.access_token() == TOKEN

    # on "this device" another account may take over
    sign_in(account, google, "mallory", "other")
    assert account.email == "mallory@example.test"


def test_expiry_is_401_and_keeps_the_library(account, library, google):  # noqa: F811
    library.create("song.txt", CHART)
    account._expires = time.time() - 1
    calls = len(google.requests)
    with pytest.raises(drive.SignInRequired) as error:
        library.entries()
    assert error.value.status == 401 and len(google.requests) == calls
    assert account.connected and account.status()["connected"]

    sign_in(account, google, token="second", in_drive=True)
    del google.access["second"]  # revoked: Google answers 401
    with pytest.raises(drive.SignInRequired):
        library.write_chart("song.txt", CHART + "F\n")
    assert google.named("song.txt")[0]["content"] == CHART.encode()


def test_session_from_the_page(account, library, google, tmp_path):  # noqa: F811
    session = {"access_token": TOKEN, "expires_at": time.time() + 3600}
    again = BrowserDriveAccount(account.directory, True, session)
    assert again.access_token() == TOKEN
    old = BrowserDriveAccount(account.directory, True,
                              {**session, "expires_at": time.time() - 5})
    with pytest.raises(drive.SignInRequired):
        old.access_token()
    assert old.connected
    nameless = BrowserDriveAccount(tmp_path / "new", True, session)
    assert not nameless.connected
    with pytest.raises(drive.SignInRequired):
        nameless.access_token()


def test_pick(account, library, google):  # noqa: F811
    song = google.add("picked.txt", CHART.encode(), visible=False)
    image = google.add("cover.png", b"x", mime="image/png")
    account.begin(True, True)
    account.accept_token(TOKEN, "3600", drive.SCOPE)
    assert account.status()["state"] == "waiting"
    google.files[song]["visible"] = True
    account.finish_pick([song, image], library.add_picked)
    status = account.status()
    assert status["state"] == "idle"
    assert status["picked"] == ["picked.txt"]
    assert status["skipped"] == ["cover.png"]

    account.begin(True, True)
    account._expires = 0
    with pytest.raises(drive.SignInRequired):
        account.finish_pick([song], library.add_picked)
    assert account.status()["state"] == "error"


def test_jobs_wait_for_run_job(account, library, google):  # noqa: F811
    for name in ("a.txt", "b.txt"):
        library.create(name, CHART)
        library.after_save(name, CHART, {}, True)
    assert library._worker is None and not pdfs(google)
    assert library.run_job() is True
    assert len(pdfs(google)) == 1
    assert library.run_job() is False
    assert library.run_job() is False
    assert len(pdfs(google)) == 2

    library.after_save("a.txt", CHART, {}, True)
    library.flush(15)
    assert not library._jobs
    assert {entry["path"] for entry in library.library()["charts"]} == {
        "a.txt", "b.txt"}
    assert library._worker is None


def test_downloaded_charts_are_not_fetched_again(account, library, google,  # noqa: F811
                                                 monkeypatch):
    class Bytes(bytes):  # stands for the worker's Uint8Array
        def to_bytes(self):
            return bytes(self)

    contents = [CHART.encode() + b"F\n" * n for n in range(3)]
    for number, content in enumerate(contents):
        google.add(f"{number}.txt", content)
    monkeypatch.setattr(browser, "_host", types.SimpleNamespace(
        app=library, drive_service=library))
    wanted = json.loads(browser.downloads())
    assert wanted["token"] == TOKEN and len(wanted["urls"]) == 3
    assert all(url.endswith("?alt=media") for url in wanted["urls"])
    for content in contents[:2]:  # the third download failed
        browser.keep(Bytes(content))

    google.requests.clear()
    assert len(library.library()["charts"]) == 3
    sent = [path for _method, path in google.requests]
    # no second listing, and only the chart that did not arrive
    assert len(sent) == 1 and sent[0].startswith("/drive/v3/files/")
    assert browser.downloads() == ""

    account._expires = 0  # nothing to hand over; the request says why
    assert browser.downloads() == ""


def test_disconnect(account, library, google):  # noqa: F811
    account.disconnect()
    assert google.revoked == [f"token={TOKEN}"]
    assert not account.connected and not account.identity_path.exists()
    with pytest.raises(drive.SignInRequired):
        library.entries()


def test_emscripten_requests_go_through_xhr(monkeypatch):
    sent = []

    class JsException(Exception):
        pass

    class Buffer:
        def to_bytes(self):
            return b"\x00\xff"

    class Request:
        status, response, broken = 404, Buffer(), False

        @classmethod
        def new(cls):
            return cls()

        def open(self, *args):
            sent.append(args)

        def setRequestHeader(self, *args):
            sent.append(args)

        def send(self, *args):
            if self.broken:
                raise JsException("NetworkError")
            sent.append(args)

    ffi = types.SimpleNamespace(JsException=JsException, to_js=lambda b: b)
    monkeypatch.setitem(sys.modules, "js",
                        types.SimpleNamespace(XMLHttpRequest=Request))
    monkeypatch.setitem(sys.modules, "pyodide", types.SimpleNamespace(ffi=ffi))
    monkeypatch.setitem(sys.modules, "pyodide.ffi", ffi)
    monkeypatch.setattr(sys, "platform", "emscripten")

    assert drive._http("PATCH", "u", body=b"\x01", content_type="text/plain",
                       token="t") == (404, b"\x00\xff")
    assert sent == [("PATCH", "u", False), ("Content-Type", "text/plain"),
                    ("Authorization", "Bearer t"), (b"\x01",)]
    for attribute, value in (("broken", True), ("status", 0)):
        monkeypatch.setattr(Request, attribute, value)
        with pytest.raises(drive.DriveOffline):
            drive._http("GET", "u")
        monkeypatch.setattr(Request, "broken", False)
