"""The Google Drive library, against an in-process fake Google."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from chordc import cli, desktop
from chordc.web import drive
from chordc.web.app import create_server
from chordc.web.service import ConflictError, ServiceError, revision_of

FOLDER = drive.FOLDER_TYPE
CHART = "---\ntitle: Song\nkey: C\n---\n\n: Verse\nC G Am F\n"


class FakeGoogle(ThreadingHTTPServer):
    """The subset of OAuth and Drive v3 that chordc calls."""

    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.files: dict[str, dict] = {}
        self.codes: dict[str, dict] = {}
        self.access: dict[str, str] = {}
        self.refresh: dict[str, str] = {}
        self.requests: list[tuple[str, str]] = []
        self.failures: list[dict] = []
        self.opened: list[str] = []
        self.revoked: list[str] = []
        self.stale = None  # a frozen listing: Drive lagging behind writes
        self.page_size = 1000
        self.clock = 0
        self.lock = threading.RLock()

    # -- store ---------------------------------------------------------
    def tick(self) -> str:
        self.clock += 1
        return f"2026-01-01T00:{self.clock // 60:02d}:{self.clock % 60:02d}Z"

    def add(self, name, content=b"", *, parents=("root",), mime="text/plain",
            ident=None, visible=True, props=None, writable=True) -> str:
        with self.lock:
            ident = ident or f"id{len(self.files) + 1}"
            now = self.tick()
            self.files[ident] = {
                "id": ident, "name": name, "mimeType": mime,
                "parents": list(parents), "createdTime": now,
                "modifiedTime": now, "trashed": False, "visible": visible,
                "appProperties": props or {}, "writable": writable,
                "content": None if mime == FOLDER else content}
            return ident

    def trashed(self, ident: str) -> bool:
        item, seen = self.files.get(ident), set()
        while item and item["id"] not in seen:
            seen.add(item["id"])
            if item["trashed"]:
                return True
            item = self.files.get((item["parents"] or [""])[0])
        return False

    def meta(self, ident: str) -> dict:
        item = self.files[ident]
        out = {key: item[key] for key in (
            "id", "name", "mimeType", "parents", "createdTime",
            "modifiedTime", "appProperties")}
        out["trashed"] = self.trashed(ident)
        out["capabilities"] = {"canAddChildren": item["writable"]}
        if item["content"] is not None:
            out["size"] = str(len(item["content"]))
            out["sha256Checksum"] = revision_of(item["content"])
        return out

    def listing(self) -> list[dict]:
        with self.lock:
            return [self.meta(i) for i, item in self.files.items()
                    if item["visible"] and not self.trashed(i)]

    def named(self, name: str) -> list[dict]:
        return [f for i, f in self.files.items()
                if f["name"] == name and not self.trashed(i)]

    def fail(self, method, pattern, status=503, *, times=1, apply=False):
        self.failures.append({"method": method, "pattern": pattern,
                              "status": status, "times": times,
                              "apply": apply})

    # -- the user in the browser ---------------------------------------
    def approve(self, user="alice", *, picked=None, error=None,
                scope=drive.SCOPE) -> str:
        """The redirect Google would send for the last opened sign-in."""
        query = dict(urllib.parse.parse_qsl(
            urllib.parse.urlparse(self.opened[-1]).query))
        back = {"state": query["state"]}
        if error:
            back["error"] = error
        else:
            code = f"code{len(self.codes)}"
            self.codes[code] = {**query, "user": user, "scope": scope}
            back.update(code=code, scope=scope)
        if picked:
            back["picked_file_ids"] = ",".join(picked)
            for ident in picked:
                if ident in self.files:
                    self.files[ident]["visible"] = True
        return f"{query['redirect_uri']}?{urllib.parse.urlencode(back)}"


class _Handler(BaseHTTPRequestHandler):
    server: FakeGoogle

    def log_message(self, *args):
        pass

    def reply(self, payload, status=200):
        data = (payload if isinstance(payload, bytes)
                else json.dumps(payload).encode())
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.route()

    do_POST = do_PATCH = do_GET

    def route(self):
        google = self.server
        url = urllib.parse.urlparse(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        with google.lock:
            google.requests.append((self.command, url.path))
            failure = next((f for f in google.failures if f["times"]
                            and f["method"] == self.command
                            and re.fullmatch(f["pattern"], url.path)), None)
            if failure:
                failure["times"] -= 1
                if failure["apply"]:
                    self.answer(url.path, query, body)
                if failure["status"]:
                    return self.reply({"error": {"message": "boom"}},
                                      failure["status"])
                self.close_connection = True  # the reply is lost
                return
            status, payload = self.answer(url.path, query, body)
        self.reply(payload, status)

    def answer(self, path, query, body):
        google = self.server
        if path == "/token":
            return self.token(dict(urllib.parse.parse_qsl(body.decode())))
        if path == "/revoke":
            google.revoked.append(body.decode())
            return 200, {}
        bearer = self.headers.get("Authorization", "")[len("Bearer "):]
        user = google.access.get(bearer)
        if not user:
            return 401, {"error": {"message": "bad token"}}
        if path == "/drive/v3/about":
            return 200, {"user": {"emailAddress": f"{user}@example.test",
                                  "permissionId": f"perm-{user}"}}
        if path == "/drive/v3/files/generateIds":
            return 200, {"ids": [f"gen{len(google.requests)}"]}
        if path == "/drive/v3/files" and self.command == "GET":
            items = (google.stale if google.stale is not None
                     else google.listing())
            start = int(query.get("pageToken", 0))
            end = start + google.page_size
            page = {"files": items[start:end]}
            if end < len(items):
                page["nextPageToken"] = str(end)
            return 200, page
        if path == "/drive/v3/files":
            return self.create(json.loads(body), None)
        if path == "/upload/drive/v3/files":
            boundary = self.headers["Content-Type"].split("boundary=")[1]
            parts = body.split(f"--{boundary}".encode())[1:3]
            meta, content = (p.split(b"\r\n\r\n", 1)[1][:-2] for p in parts)
            return self.create(json.loads(meta), content)

        ident = path.rsplit("/", 1)[1]
        item = google.files.get(ident)
        if not item or not item["visible"]:
            return 404, {"error": {"message": "not found"}}
        if self.command == "GET":
            if query.get("alt") == "media":
                return 200, item["content"]
            return 200, google.meta(ident)
        if path.startswith("/upload/"):
            item["content"] = body
        else:
            changes = json.loads(body)
            item.update({k: changes[k] for k in ("name", "trashed")
                         if k in changes})
            remove = query.get("removeParents", "").split(",")
            item["parents"] = [p for p in item["parents"] if p not in remove]
            if query.get("addParents"):
                item["parents"].append(query["addParents"])
        item["modifiedTime"] = google.tick()
        return 200, google.meta(ident)

    def create(self, meta, content):
        google = self.server
        if meta["id"] in google.files:
            return 409, {"error": {"message": "exists"}}
        google.add(meta["name"], content, parents=meta["parents"],
                   mime=meta.get("mimeType", "text/plain"), ident=meta["id"],
                   props=meta.get("appProperties"))
        return 200, google.meta(meta["id"])

    def token(self, form):
        google = self.server
        if form.get("client_id") != "client" or \
                form.get("client_secret") != "secret":
            return 401, {"error": "invalid_client"}
        if form["grant_type"] == "authorization_code":
            sent = google.codes.pop(form["code"], None)
            challenge = base64.urlsafe_b64encode(hashlib.sha256(
                form["code_verifier"].encode()).digest()).rstrip(b"=").decode()
            if (not sent or sent["code_challenge"] != challenge
                    or sent["redirect_uri"] != form["redirect_uri"]):
                return 400, {"error": "invalid_grant"}
            user, scope = sent["user"], sent["scope"]
            refresh = f"refresh-secret-{len(google.refresh)}"
            google.refresh[refresh] = user
            extra = {"refresh_token": refresh, "scope": scope}
        else:
            user = google.refresh.get(form["refresh_token"])
            if not user:
                return 400, {"error": "invalid_grant"}
            extra = {}
        access = f"access-{len(google.access)}"
        google.access[access] = user
        return 200, {"access_token": access, "expires_in": 3600, **extra}


@pytest.fixture()
def google(monkeypatch):
    fake = FakeGoogle()
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    for name, path in (("AUTH_URL", "/auth"), ("TOKEN_URL", "/token"),
                       ("REVOKE_URL", "/revoke"), ("API_URL", "/drive/v3"),
                       ("UPLOAD_URL", "/upload/drive/v3")):
        monkeypatch.setattr(drive, name, fake.url + path)
    monkeypatch.setattr(drive, "RETRY_DELAYS", (0, 0, 0))
    monkeypatch.setattr(drive.webbrowser, "open",
                        lambda url: fake.opened.append(url) or True)
    yield fake
    fake.shutdown()
    fake.server_close()


def client_file(directory, kind="installed"):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "google-client.json").write_text(json.dumps(
        {kind: {"client_id": "client", "client_secret": "secret"}}), "utf-8")


class Editor:
    def __init__(self, tmp_path, google):
        self.google = google
        self.data = tmp_path / "appdata"
        self.local = tmp_path / "local"
        self.local.mkdir()
        client_file(self.data)
        self.server = create_server(
            str(self.local), port=0, app_data=self.data,
            config=str(tmp_path / "missing.yaml"))
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def call(self, path, body=None, method=None):
        request = urllib.request.Request(
            self.base + path,
            data=None if body is None else json.dumps(body).encode(),
            method=method or ("GET" if body is None else "POST"))
        request.add_header("Content-Type", "application/json")
        request.add_header("X-Chordc-Token", self.server.token)
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                status, data = response.status, response.read()
        except urllib.error.HTTPError as exc:
            status, data = exc.code, exc.read()
        if data.startswith(b"{"):
            return status, json.loads(data)
        return status, data.decode()

    def redirect(self, url):
        return self.call(url[len(self.base):])

    def connect(self, user="alice", **kwargs):
        pick = "picked" in kwargs
        status, body = self.call("/api/drive/connect", {"pick": pick})
        assert status == 200, body
        return self.redirect(self.google.approve(user, **kwargs))

    def status(self):
        return self.call("/api/drive/status")[1]

    def open_drive(self):
        assert self.connect()[0] == 200
        self.server.app = self.server.drive_library()
        return self.server.app


@pytest.fixture()
def editor(tmp_path, google):
    instance = Editor(tmp_path, google)
    yield instance
    instance.server.shutdown()
    instance.server.server_close()


@pytest.fixture()
def library(editor):
    return editor.open_drive()


def paths(service):
    return [entry["path"] for entry in service.entries()]


def root_of(google):
    return next(f["id"] for f in google.files.values()
                if f["appProperties"].get("chordc") == "library")


# -- sign-in ------------------------------------------------------------
def test_sign_in_uses_pkce_and_a_one_time_state(editor, google):
    assert editor.status()["connected"] is False
    assert editor.call("/api/drive/connect", {})[0] == 200
    query = dict(urllib.parse.parse_qsl(
        urllib.parse.urlparse(google.opened[-1]).query))
    assert query["code_challenge_method"] == "S256"
    assert query["scope"] == drive.SCOPE
    assert query["redirect_uri"] == editor.base + "/api/drive/callback"
    assert "login_hint" not in query and "trigger_onepick" not in query
    assert editor.status()["state"] == "waiting"

    good = google.approve()
    forged = good.replace("state=" + query["state"], "state=forged")
    status, page = editor.redirect(forged)
    assert status == 400 and "no longer valid" in page
    assert editor.status()["state"] == "waiting"  # the real one still works

    status, page = editor.redirect(good)
    assert status == 200 and "close this tab" in page
    result = editor.status()
    assert result["connected"] and result["email"] == "alice@example.test"
    assert result["state"] == "idle" and result["error"] == ""
    assert "refresh" not in json.dumps(result)
    assert editor.redirect(good)[0] == 400  # replay


def test_wrong_verifier_expiry_denial_and_scope(editor, google, monkeypatch):
    editor.call("/api/drive/connect", {})
    url = google.approve()
    next(iter(google.codes.values()))["code_challenge"] = "someone-else"
    assert editor.redirect(url)[0] == 400
    assert editor.status()["state"] == "error"

    status, page = editor.connect(error="access_denied")
    assert status == 400 and "denied" in page
    status, page = editor.connect(scope="openid")
    assert status == 400 and "not given access" in page
    status, page = editor.connect(error="<script>")
    assert "<script>" not in page and "&lt;script&gt;" in page

    monkeypatch.setattr(drive, "SIGN_IN_SECONDS", -1)
    editor.call("/api/drive/connect", {})
    assert editor.redirect(google.approve())[0] == 400
    assert editor.status()["connected"] is False


def test_cancel_and_setup_problems(editor, google):
    editor.call("/api/drive/connect", {})
    url = google.approve()
    editor.call("/api/drive/cancel", {})
    assert editor.redirect(url)[0] == 400
    assert editor.status()["state"] == "idle"
    assert editor.call("/api/drive/connect", {"pick": True})[0] == 400

    client_file(editor.data, "web")
    status, body = editor.call("/api/drive/connect", {})
    assert status == 400 and "Desktop app client" in body["error"]
    result = editor.status()
    assert result["configured"] is False and "web" in result["error"]
    (editor.data / "google-client.json").unlink()
    assert editor.status()["configured"] is False
    assert editor.call("/api/drive/connect", {})[0] == 400


def test_drive_is_off_without_app_data(tmp_path):
    server = create_server(str(tmp_path), port=0)
    try:
        assert server.drive is None and server.app.storage == "local"
    finally:
        server.server_close()


def test_only_the_same_account_may_sign_in_while_in_drive(editor, library,
                                                          google):
    before = library.account.stored()
    status, page = editor.connect("mallory")
    assert status == 400 and "different Google account" in page
    assert library.account.stored() == before
    assert "login_hint=alice" in google.opened[-1]
    status, body = editor.call("/api/drive/disconnect", {})
    assert status == 400

    editor.server.app = create_server(str(editor.local), port=0).app
    assert editor.connect("bob")[0] == 200
    assert editor.status()["email"] == "bob@example.test"
    assert editor.call("/api/drive/disconnect", {})[0] == 200
    assert google.revoked and editor.status()["connected"] is False
    assert not (editor.data / "google-token").exists()


def test_token_file_hides_the_token(editor, library):
    data = (editor.data / "google-token").read_bytes()
    token = library.account.stored()["refresh_token"]
    assert token.startswith("refresh-secret")
    if sys.platform == "win32":
        assert token.encode() not in data and b"alice" not in data
    else:
        assert (editor.data / "google-token").stat().st_mode & 0o777 == 0o600
    (editor.data / "google-token").write_bytes(b"garbage")
    assert editor.status()["connected"] is False
    assert editor.call("/api/tree")[0] == 401


def test_expired_grant_is_401_and_keeps_the_token(editor, library, google):
    google.refresh.clear()
    google.access.clear()
    status, body = editor.call("/api/tree")
    assert status == 401 and "Sign in" in body["error"]
    assert editor.call("/api/library")[0] == 401
    assert (editor.data / "google-token").exists()
    assert editor.call("/api/compile", {"source": CHART})[0] == 200


def test_stale_access_token_is_refreshed_once(library, google):
    library.create("a.txt", CHART)
    google.access.clear()
    assert library.read_chart("a.txt")[1] == CHART


def test_offline_is_503_and_other_failures_502(editor, library, google,
                                               monkeypatch):
    google.fail("GET", "/drive/v3/files", 429, times=2)
    assert editor.call("/api/tree")[0] == 200  # retried
    google.fail("GET", "/drive/v3/files", 400)
    status, body = editor.call("/api/tree")
    assert status == 502 and "boom" in body["error"]
    monkeypatch.setattr(drive, "API_URL", "http://127.0.0.1:1/drive/v3")
    status, body = editor.call("/api/tree")
    assert status == 503 and "cannot be reached" in body["error"]


# -- the library ----------------------------------------------------------
def test_new_library_autosaves_and_uses_no_network(editor, google):
    service = editor.server.drive_library()
    assert google.requests == []
    status, body = editor.call("/api/preferences")
    assert body["preferences"]["autosave"] == "draft"  # still local
    editor.open_drive()
    body = editor.call("/api/preferences")[1]
    assert body["preferences"]["autosave"] == "file"
    tree = editor.call("/api/tree")[1]
    assert tree["storage"] == "drive" and tree["entries"] == []
    assert tree["folder"] == "Google Drive (alice@example.test)"
    assert service.folder == (editor.data / "drive").resolve()
    assert not any(method == "POST" and path.startswith("/drive")
                   for method, path in google.requests)


def test_tree_maps_paths_deterministically(library, google):
    google.page_size = 2
    root = google.add("chordc", mime=FOLDER, props={"chordc": "library"})
    sets = google.add("Sets", mime=FOLDER, parents=[root])
    google.add("b.txt", b"C\n", parents=[sets])
    first = google.add("Song.txt", b"C\n", parents=[root])
    google.add("Song.txt", b"D\n", parents=[root])
    google.add("AC/DC.txt", b"E\n", parents=[root])
    google.add(".hidden.txt", parents=[root])
    google.add("photo.png", parents=[root])
    google.add("Doc.txt", mime="application/vnd.google-apps.document")
    google.add("picked.txt", b"F\n", parents=["someone-elses-folder"])
    loop_a = google.add("loop", mime=FOLDER, ident="loopA", parents=["loopB"])
    google.add("loop", mime=FOLDER, ident="loopB", parents=[loop_a])

    found = paths(library)
    assert set(found) == {
        "AC-DC.txt", "Song.txt", "Song (2).txt", "picked.txt", "Sets",
        "Sets/b.txt", "loop", "loop (2)"}
    assert found == paths(library)
    assert library.read_chart("Song.txt")[1] == "C\n"
    assert library.read_chart("Song (2).txt")[1] == "D\n"

    # Moving keeps the Drive name; only a new last component renames.
    library.rename("Song (2).txt", "Sets/Song (2).txt")
    assert [f["name"] for f in google.files.values()].count("Song.txt") == 2
    library.rename("Song.txt", "New.txt")
    assert google.files[first]["name"] == "New.txt"


def test_save_conflicts_and_remote_deletion(editor, library, google):
    status, body = editor.call("/api/file/new", {"path": "a.txt",
                                                 "source": CHART})
    assert status == 200, body
    ident = google.named("a.txt")[0]["id"]
    assert google.files[ident]["parents"] == [root_of(google)]
    opened = editor.call("/api/file?path=a.txt")[1]
    assert opened["revision"] == revision_of(CHART.encode())
    again = editor.call(
        f"/api/file?path=a.txt&revision={opened['revision']}")[1]
    assert again["unchanged"] is True

    status, saved = editor.call("/api/file", {
        "path": "a.txt", "source": "D\n", "baseRevision": opened["revision"]})
    assert status == 200 and google.files[ident]["content"] == b"D\n"
    with pytest.raises(ConflictError) as error:
        library.write_chart("a.txt", "E\n", opened["revision"])
    assert error.value.revision == saved["revision"]
    assert library.write_chart("a.txt", "D\n", "anything") == "a.txt"
    with pytest.raises(ConflictError):
        library.write_chart("a.txt", "E\n", "")

    google.files[ident]["content"] = b"F\n"  # edited elsewhere
    assert library.read_revision("a.txt")[1] == "F\n"

    google.files[ident]["trashed"] = True
    assert editor.call("/api/file?path=a.txt")[0] == 404
    status, body = editor.call("/api/file", {
        "path": "a.txt", "source": "G\n", "baseRevision": saved["revision"]})
    assert status == 409 and body["revision"] is None
    library.write_chart("a.txt", "G\n")  # "keep mine"
    assert library.read_chart("a.txt")[1] == "G\n"


def test_path_checks(library):
    for bad in ("../a.txt", "/a.txt", ".a.txt", "a.png", "", "x/.y/a.txt"):
        with pytest.raises(ServiceError):
            library.create(bad, "C")
    with pytest.raises(ServiceError, match="parent folder"):
        library.create("nowhere/a.txt", "C")
    library.create("a.txt", "C")
    with pytest.raises(ServiceError, match="exists"):
        library.create("a.txt", "C")


def test_our_changes_show_while_the_listing_lags(library, google, monkeypatch):
    library.create("old.txt", "C")
    library.entries()
    google.stale = google.listing()
    library.create("new.txt", "C")
    library.rename("old.txt", "renamed.txt")
    assert paths(library) == ["new.txt", "renamed.txt"]
    library.delete("new.txt")
    assert paths(library) == ["renamed.txt"]
    monkeypatch.setattr(drive, "OVERLAY_SECONDS", -1)
    assert paths(library) == ["old.txt"]  # the listing is trusted again


def test_move_delete_and_restore(editor, library, google):
    library.create("Sets", folder=True)
    library.create("Sets/a.txt", "C")
    library.create("b.txt", "D")
    library.create("Other", folder=True)
    with pytest.raises(ServiceError, match="itself"):
        library.rename("Sets", "Sets/inner")
    assert library.rename("Sets", "Other/Sets")["path"] == "Other/Sets"
    assert "Other/Sets/a.txt" in paths(library)

    status, gone = editor.call("/api/file", {"path": "Other/Sets"}, "DELETE")
    assert status == 200 and paths(library) == ["b.txt", "Other"]
    status, back = editor.call("/api/file/restore",
                               {"trash_id": gone["trash_id"]})
    assert back["restored"] == [{"original": "Other/Sets",
                                 "path": "Other/Sets", "renamed": False}]
    assert library.read_chart("Other/Sets/a.txt")[1] == "C"
    assert editor.call("/api/file/restore",
                       {"trash_id": gone["trash_id"]})[0] == 404

    gone = library.delete("b.txt")
    library.create("b.txt", "new")
    back = library.restore(gone["trash_id"])
    assert back["renamed"] and back["restored"][0]["path"] == "b (restored).txt"
    assert library.read_chart("b (restored).txt")[1] == "D"
    with pytest.raises(FileNotFoundError):
        library.restore("id-we-did-not-trash")


def test_restore_without_its_folder_goes_to_the_top(library):
    library.create("Sets", folder=True)
    library.create("Sets/a.txt", "C")
    gone = library.delete("Sets/a.txt")
    library.delete("Sets")
    assert library.restore(gone["trash_id"])["restored"][0]["path"] == "a.txt"
    assert paths(library) == ["a.txt"]


@pytest.mark.parametrize("status", [503, 0])  # an error, or no reply at all
def test_retried_create_does_not_duplicate(library, google, status):
    google.fail("POST", "/upload/drive/v3/files", status, apply=True)
    library.create("a.txt", "C")
    assert len(google.named("a.txt")) == 1
    assert paths(library) == ["a.txt"]


def test_pick_reports_paths_and_skipped_files(editor, library, google):
    chart = google.add("shared.txt", b"C\n", parents=["x"], visible=False)
    other = google.add("notes.md", parents=["x"], visible=False)
    assert paths(library) == []
    status, _page = editor.connect(picked=[chart, other])
    assert status == 200
    assert "trigger_onepick=true" in google.opened[-1]
    result = editor.status()
    assert result["picked"] == ["shared.txt"]
    assert result["skipped"] == ["notes.md"]
    assert editor.call("/api/file?path=shared.txt")[1]["source"] == "C\n"


def test_library_downloads_once_and_prunes(editor, library, google):
    library.create("a.txt", CHART)
    library.create("b.txt", "C\n")
    google.add("c.txt", b"D\n", parents=[root_of(google)])
    body = editor.call("/api/library")[1]
    assert body["storage"] == "drive" and body["counts"]["charts"] == 3
    assert {c["title"] for c in body["charts"]} == {"Song", "b", "c"}
    google.requests.clear()
    editor.call("/api/library")
    assert google.requests == [("GET", "/drive/v3/files")]

    cached = library.cache / revision_of(b"C\n")
    cached.write_bytes(b"tampered")
    assert library.read_chart("b.txt")[1] == "C\n"
    library.delete("b.txt")
    editor.call("/api/library")
    assert not cached.exists()


def test_copy_both_ways_never_overwrites(editor, google):
    (editor.local / "Sets").mkdir()
    (editor.local / "Sets" / "a.txt").write_bytes(b"C\r\n")
    assert editor.call("/api/drive/copy", {"paths": []})[0] == 400
    assert editor.connect()[0] == 200
    for _ in range(2):
        body = editor.call("/api/drive/copy",
                           {"paths": ["Sets/a.txt", "missing.txt"]})[1]
        assert len(body["failures"]) == 1
    assert body["copied"] == ["Sets/a (2).txt"]
    service = editor.server.drive_library()
    assert paths(service) == ["Sets", "Sets/a (2).txt", "Sets/a.txt"]
    assert google.named("a.txt")[0]["content"] == b"C\r\n"

    google.add("Why?: a.txt", b"D\n", parents=[root_of(google)])
    editor.server.app = service
    body = editor.call("/api/drive/copy",
                       {"paths": ["Sets/a.txt", "Why?: a.txt"]})[1]
    assert body["copied"] == ["Sets/a (2).txt",
                              "Why-- a.txt"]
    assert (editor.local / "Sets" / "a.txt").read_bytes() == b"C\r\n"
    assert (editor.local / "Why-- a.txt").read_bytes() == b"D\n"


# -- PDFs -----------------------------------------------------------------
def pdfs(google):
    return [f for i, f in google.files.items()
            if f["appProperties"].get("chordcPdf") and not google.trashed(i)]


def test_pdf_follows_the_chart(editor, library, google):
    library.create("a.txt", CHART)
    library.create("Sets", folder=True)

    def save(source):
        assert editor.call("/api/file", {
            "path": "a.txt", "source": source, "pdf": True,
            "options": {"transpose": 2}})[0] == 200
        library.flush(20)

    save(CHART + "G\n")
    [pdf] = pdfs(google)
    assert pdf["name"] == "a.pdf" and pdf["content"].startswith(b"%PDF")
    assert pdf["parents"] == [root_of(google)]
    first = pdf["content"]
    save(CHART + "G A B\n")
    assert len(pdfs(google)) == 1 and pdfs(google)[0]["content"] != first
    assert paths(library) == ["a.txt", "Sets"]

    library.rename("a.txt", "Sets/b.txt")
    sets = google.named("Sets")[0]["id"]
    assert (pdf["name"], pdf["parents"]) == ("b.pdf", [sets])
    gone = library.delete("Sets/b.txt")
    assert pdfs(google) == []
    library.restore(gone["trash_id"])
    assert pdfs(google) == [pdf]


def test_pdf_goes_to_the_root_and_failures_do_not_break_saving(
        editor, library, google, capsys):
    library.create("a.txt", "C")
    shared = google.add("shared", mime=FOLDER, writable=False, parents=["x"])
    google.add("s.txt", b"C\n", parents=[shared])
    library.entries()
    editor.call("/api/file", {"path": "shared/s.txt", "source": "D",
                              "pdf": True})
    library.flush(20)
    assert pdfs(google)[0]["parents"] == [root_of(google)]

    google.fail("POST", "/upload/drive/v3/files", 400)
    status, _body = editor.call("/api/file", {"path": "a.txt", "source": "D",
                                              "pdf": True})
    library.flush(20)
    assert status == 200 and "PDF not written" in capsys.readouterr().err


# -- command line and desktop ---------------------------------------------
def test_serve_passes_the_app_data_folder(tmp_path, monkeypatch):
    from chordc.web import app
    monkeypatch.setenv("CHORDC_CONFIG_DIR", str(tmp_path))
    seen = {}
    monkeypatch.setattr(app, "run", lambda **kwargs: seen.update(kwargs))
    assert cli.main(["serve", "--drive", "--no-browser"]) == 0
    assert seen["use_drive"] is True and seen["app_data"] == tmp_path
    monkeypatch.undo()
    with pytest.raises(ValueError, match="--drive"):
        app.run(str(tmp_path), host="0.0.0.0", use_drive=True,
                app_data=tmp_path)


def test_serve_drive_starts_before_sign_in(tmp_path, google):
    client_file(tmp_path)
    server = create_server(str(tmp_path), port=0, app_data=tmp_path,
                           use_drive=True)
    try:
        assert server.app.storage == "drive"
        assert server.local_folder == tmp_path.resolve()
        assert google.requests == []
    finally:
        server.server_close()


class FakeWindow:
    def __init__(self):
        self.urls = []

    def run_js(self, script):
        return False

    def load_url(self, url):
        self.urls.append(url)


def test_desktop_switches_storage(editor, monkeypatch):
    monkeypatch.setattr(desktop.time, "sleep", lambda _: None)
    messages = []
    monkeypatch.setattr(desktop, "_message",
                        lambda *a, **k: messages.append(a))
    server, data = editor.server, editor.data
    shell = desktop.Desktop(server, data)
    shell.window = FakeWindow()
    desktop.write_state(data, folder=str(editor.local))

    shell.switch(None)
    assert messages and server.app.storage == "local"
    assert not desktop.opens_drive(data)
    assert editor.connect()[0] == 200
    shell.switch(None)
    assert server.app.storage == "drive" and desktop.opens_drive(data)
    assert shell.window.urls[-1] == editor.base + "/#/home"
    loads = len(shell.window.urls)
    shell.switch(None)
    assert len(shell.window.urls) == loads

    shell.switch(editor.local, remember=False)
    assert server.app.storage == "local"
    assert desktop.read_state(data)["storage"] == "local"
    assert not desktop.opens_drive(data)
    assert desktop.read_state(data)["folder"] == str(editor.local)


# -- compilations -------------------------------------------------------
BOOKS = "chordc-compilations.json"


def book_of(service):
    found = service.library()["compilations"]
    assert len(found) == 1
    return found[0]


def stored_books(google):
    (item,) = google.named(BOOKS)
    return json.loads(item["content"])["compilations"]


def second_computer(tmp_path, google, service):
    """Another app-data folder, signed in to the same account."""
    data = tmp_path / "appdata2"
    client_file(data)
    (data / "google-token").write_bytes(service.account.token_path.read_bytes())
    return drive.DriveService(drive.DriveAccount(data),
                              config_path=str(tmp_path / "missing.yaml"))


def with_book(service, *names):
    for name in names:
        service.create(name, CHART)
    return service.create_compilation(
        "Set", [{"path": name} for name in names])["id"]


def test_compilations_live_in_the_drive_root(library, google, tmp_path,
                                             editor):
    status, made = editor.call("/api/compilations", {"name": "Set"})
    assert status == 200, made
    ident = made["id"]
    (item,) = google.named(BOOKS)
    assert item["parents"] == [root_of(google)]
    assert item["appProperties"] == {"chordc": "compilations"}
    assert not list(tmp_path.rglob(BOOKS))
    assert paths(library) == []  # not a chart

    library.create("Sub", folder=True)
    library.create("Sub/a.txt", CHART)
    library.create("b.txt", CHART)
    result = library.update_compilation(ident, "Gig", ["Sub/a.txt", "b.txt"])
    assert result["added"] == ["Sub/a.txt", "b.txt"]
    assert [c["id"] for c in stored_books(google)[0]["charts"]] == [
        library._paths["Sub/a.txt"]["id"], library._paths["b.txt"]["id"]]
    library.update_compilation(ident, remove=["b.txt"])
    assert book_of(library)["charts"] == ["Sub/a.txt"]
    with pytest.raises(FileNotFoundError):
        library.update_compilation(ident, add=["none.txt"])

    other = second_computer(tmp_path, google, library)
    assert book_of(other) == {"id": ident, "name": "Gig",
                              "charts": ["Sub/a.txt"], "copies": []}
    other.update_compilation(ident, add=["b.txt"])  # seen at once here
    assert book_of(library)["charts"] == ["Sub/a.txt", "b.txt"]

    library.delete("Sub")  # leaves the compilations file alone
    assert len(google.named(BOOKS)) == 1
    assert library.delete_compilation(ident)["compilation"]["name"] == "Gig"
    assert library.library()["compilations"] == []
    assert len(google.named(BOOKS)) == 1


def test_compilation_members_follow_their_files(library, google, tmp_path):
    with_book(library, "a.txt", "b.txt")
    other = second_computer(tmp_path, google, library)
    library.create("Sub", folder=True)
    library.rename("a.txt", "Sub/renamed.txt")
    assert book_of(library)["charts"] == ["Sub/renamed.txt", "b.txt"]

    google.named("b.txt")[0].update(  # renamed in Drive itself
        name="A: song.txt", modifiedTime=google.tick())
    assert book_of(library)["charts"] == ["Sub/renamed.txt", "A- song.txt"]
    assert book_of(other)["charts"] == ["Sub/renamed.txt", "A- song.txt"]


def test_a_deleted_member_returns_and_a_new_song_does_not_inherit(library,
                                                                  google):
    ident = with_book(library, "a.txt")
    trash = library.delete("a.txt")["trash_id"]
    assert book_of(library)["charts"] == []
    library.update_compilation(ident, "Renamed")  # saved while it is gone
    library.restore(trash)
    assert book_of(library)["charts"] == ["a.txt"]

    library.delete("a.txt")
    library.create("a.txt", CHART)
    assert book_of(library)["charts"] == []
    library.update_compilation(ident, "Again")
    assert stored_books(google)[0]["charts"] == []


def test_copy_for_compilation_in_drive(library, google):
    ident = with_book(library, "a.txt")
    result = library.copy_for_compilation(ident, "a.txt", "changed\n")
    assert result["path"] == "a (Set).txt"
    assert result["revision"] == revision_of(b"changed\n")
    (copy,) = google.named("a (Set).txt")
    assert copy["parents"] == [root_of(google)]
    assert book_of(library)["copies"] == ["a (Set).txt"]
    assert stored_books(google)[0]["charts"] == [
        {"path": "a (Set).txt", "copy": True, "id": copy["id"]}]

    library.update_compilation(ident, add=["a.txt"])
    assert library.copy_for_compilation(
        ident, "a.txt", "more\n")["path"] == "a (Set) 2.txt"


def test_a_corrupt_compilations_file_is_never_overwritten(library, google):
    with_book(library, "a.txt")
    google.named(BOOKS)[0]["content"] = b"{ nope"
    result = library.library()
    assert "not valid JSON" in result["compilationsError"]
    assert result["compilations"] == []
    with pytest.raises(ServiceError, match="not valid JSON"):
        library.create_compilation("New")
    assert google.named(BOOKS)[0]["content"] == b"{ nope"
    library.rename("a.txt", "b.txt")  # charts are still usable


@pytest.mark.parametrize("existed", [True, False])
def test_a_change_between_load_and_save_is_refused(library, google,
                                                   monkeypatch, existed):
    if existed:
        with_book(library)
    theirs = b'{"version": 1, "compilations": []}'
    load = library._load_compilations

    def load_then_another_saves():
        data = load()
        if existed:
            google.named(BOOKS)[0]["content"] = theirs
        else:
            google.add(BOOKS, theirs, parents=("root",),
                       props={"chordc": "compilations"})
        return data

    monkeypatch.setattr(library, "_load_compilations", load_then_another_saves)
    with pytest.raises(ServiceError, match="Try again"):
        library.create_compilation("Mine")
    assert google.named(BOOKS)[0]["content"] == theirs
    assert len(google.named(BOOKS)) == 1


def test_a_failed_save_trashes_the_copy(library, google):
    ident = with_book(library, "a.txt")
    google.fail("PATCH", r"/upload/drive/v3/files/.+", 400)
    with pytest.raises(drive.DriveError):
        library.copy_for_compilation(ident, "a.txt", "changed\n")
    assert google.named("a (Set).txt") == []
    assert paths(library) == ["a.txt"]
    assert book_of(library)["charts"] == ["a.txt"]


def test_compilations_report_an_expired_sign_in(editor, library, google):
    ident = with_book(library)
    google.access.clear()
    google.refresh.clear()
    for body, method in (({"name": "New"}, "POST"),
                         ({"id": ident, "name": "New"}, "PUT"),
                         ({"id": ident}, "DELETE")):
        assert editor.call("/api/compilations", body, method)[0] == 401
    assert editor.call("/api/library")[0] == 401
