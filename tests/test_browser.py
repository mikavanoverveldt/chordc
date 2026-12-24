"""The browser build's routes, called without a server."""

import base64
import json
import subprocess
import sys
import urllib.parse

import pytest

from chordc.web import browser, drive

CHART = "title: Song\n\n[Verse]\nC G Am F\n"


def start(tmp_path, role="library", storage="local", session=None):
    browser.start(json.dumps({
        "role": role, "storage": storage,
        "folder": str(tmp_path / "library"), "appData": str(tmp_path / "app"),
        "googleConfigured": True, "session": session}))


def call(method, url, body=None):
    raw = "" if body is None else json.dumps(body)
    status, headers, data = browser.handle(method, url, raw)
    if headers["Content-Type"].startswith("application/json"):
        data = json.loads(data)
    return status, data


def test_files(tmp_path):
    start(tmp_path)
    status, made = call("POST", "/api/file/new",
                        {"path": "a b.txt", "source": CHART})
    assert status == 200
    url = "/api/file?" + urllib.parse.urlencode({"path": "a b.txt"})
    revision = call("GET", url)[1]["revision"]
    assert call("GET", f"{url}&revision={revision}")[1]["unchanged"]
    status, saved = call("POST", "/api/file", {
        "path": "a b.txt", "source": "D\n", "baseRevision": revision})
    assert status == 200 and saved["revision"] != revision
    status, conflict = call("POST", "/api/file", {
        "path": "a b.txt", "source": "E\n", "baseRevision": revision})
    assert status == 409 and conflict["revision"] == saved["revision"]

    assert call("POST", "/api/file/rename",
                {"path": "a b.txt", "newPath": "b.txt"})[0] == 200
    status, gone = call("DELETE", "/api/file", {"path": "b.txt"})
    assert status == 200 and not (tmp_path / "library" / "b.txt").exists()
    assert call("POST", "/api/file/restore",
                {"trash_id": gone["trash_id"]})[0] == 200
    assert call("GET", "/api/library")[1]["charts"][0]["path"] == "b.txt"
    assert browser.idle() is False


def test_compute_compiles_and_exports_without_drive(tmp_path):
    start(tmp_path, role="compute")
    status, compiled = call("POST", "/api/compile", {"source": CHART})
    assert status == 200
    assert base64.b64decode(compiled["pdf_base64"]).startswith(b"%PDF")
    status, headers, data = browser.handle("POST", "/api/export", json.dumps(
        {"source": CHART, "format": "pdf", "filename": "Song.txt"}))
    assert status == 200 and data.startswith(b"%PDF")
    assert headers == {
        "Content-Type": "application/pdf",
        "Content-Disposition": 'attachment; filename="Song.pdf"'}
    assert call("GET", "/api/drive/status")[1]["available"] is False


def test_errors(tmp_path):
    start(tmp_path)
    assert call("GET", "/api/nothing") == (
        404, {"ok": False, "error": "not found"})
    assert call("GET", "/api/session")[0] == 404
    assert call("PATCH", "/api/file")[0] == 404
    for body, message in (("{", "invalid JSON request body"),
                          ("[]", "JSON body must be an object"),
                          ("", "request body is empty"),
                          (" " * (5 * 1024 * 1024),
                           "request body is too large")):
        status, _headers, data = browser.handle("POST", "/api/compile", body)
        assert (status, json.loads(data)["error"]) == (400, message)
    assert call("POST", "/api/compile", {
        "source": "a" * (2 * 1024 * 1024 + 1)})[0] == 400


def test_drive_sign_in(tmp_path, monkeypatch):
    def google(method, url, **_kwargs):
        return 200, json.dumps({"user": {"emailAddress": "a@example.test",
                                         "permissionId": "1"}}).encode()

    monkeypatch.setattr(drive, "_http", google)
    start(tmp_path, storage="drive")
    assert call("GET", "/api/library")[0] == 401
    assert call("POST", "/api/drive/connect", {"pick": False}) == (
        200, {"ok": True})
    assert call("GET", "/api/drive/status")[1]["state"] == "waiting"
    assert call("POST", "/api/drive/token", {
        "access_token": "t", "expires_in": 3600,
        "scope": drive.SCOPE}) == (200, {"ok": True})
    status = call("GET", "/api/drive/status")[1]
    assert status["connected"] and status["email"] == "a@example.test"
    assert call("POST", "/api/drive/disconnect")[0] == 400  # Drive is open

    assert call("POST", "/api/drive/fail", {"message": "popup closed"})[0] == 200
    status = call("GET", "/api/drive/status")[1]
    assert (status["state"], status["error"]) == ("error", "popup closed")


@pytest.mark.parametrize("role", ["compute", "library"])
def test_starting_loads_no_server(tmp_path, role):
    # Drive's own imports are only paid for by the library worker.
    unwanted = ["http.server", "chordc.web.app"]
    if role == "compute":
        unwanted += ["socket", "webbrowser", "chordc.web.drive",
                     "chordc.web.browser_drive"]
    options = {"role": role, "storage": "local", "folder": str(tmp_path / "l"),
               "appData": str(tmp_path / "a"), "session": None}
    code = ("import sys\nbefore = set(sys.modules)\n"  # site hooks import some
            "from chordc.web import browser\n"
            f"browser.start({json.dumps(options)!r})\n"
            f"print([m for m in {unwanted!r} "
            "if m in sys.modules and m not in before])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, check=True)
    assert out.stdout.strip() == "[]"
