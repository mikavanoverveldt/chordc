"""HTTP smoke tests for the local editor (``chordc serve``)."""

from __future__ import annotations

import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from chordc.web.app import create_server
from chordc.web.service import (ConflictError, EditorService, ServiceError,
                                effective_options)
from chordc.config import Settings

CHART = """---
title: Existing
artist: Test
key: C
---

: Verse
C G Am F
C G F G
"""


@pytest.fixture()
def server(tmp_path: Path):
    (tmp_path / "chart.txt").write_text(CHART, "utf-8")
    (tmp_path / "warn.txt").write_text("Cx G\n", "utf-8")
    (tmp_path / ".hidden.txt").write_text("C\n", "utf-8")
    srv = create_server(str(tmp_path), "127.0.0.1", 0,
                        config=str(tmp_path / "missing.yaml"))
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv, f"http://127.0.0.1:{srv.server_port}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


def test_a_burst_of_connections_waits_its_turn(tmp_path):
    srv = create_server(str(tmp_path), "127.0.0.1", 0)
    burst = []
    try:  # nothing is accepted yet, as when the server is busy
        for _ in range(20):
            burst.append(socket.create_connection(
                ("127.0.0.1", srv.server_port), timeout=5))
    finally:
        for connection in burst:
            connection.close()
        srv.server_close()


def _request(url: str, data=None, *, method: str = "GET",
             token: str | None = None):
    body = None if data is None else json.dumps(data).encode("utf-8")
    request = urllib.request.Request(url, data=body, method=method)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("X-Chordc-Token", token)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def _json_request(url: str, data=None, **kwargs):
    if data is not None and "method" not in kwargs:
        kwargs["method"] = "POST"
    status, headers, body = _request(url, data, **kwargs)
    return status, headers, json.loads(body) if body else None


def test_index_injects_token_and_serves_built_assets(server):
    srv, base = server
    status, headers, body = _request(base + "/")
    assert status == 200
    text = body.decode("utf-8")
    assert f'name="chordc-token" content="{srv.token}"' in text
    assert 'id="root"' in text
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert headers["Access-Control-Allow-Origin"] is None

    assets = re.findall(r'(?:src|href)="(/static/[^"]+)"', text)
    assert any(asset.endswith(".js") for asset in assets)
    for asset in assets:
        status, _headers, asset_body = _request(base + asset)
        assert status == 200, asset
        assert asset_body

    status, _headers, _body = _request(base + "/static/%2e%2e/app.py")
    assert status == 404


def test_compile_matches_shared_pipeline(server):
    srv, base = server
    status, _headers, payload = _json_request(
        base + "/api/compile", {"source": CHART, "options": {}},
        token=srv.token)
    assert status == 200
    assert payload["ok"] is True
    assert payload["diagnostics"] == []
    assert payload["pages"] >= 1
    assert payload["rows"]

    status, _headers, payload = _json_request(
        base + "/api/compile", {"source": "Cx G\n", "options": {}},
        token=srv.token)
    assert status == 200
    warning = payload["diagnostics"][0]
    assert warning["line"] == 1
    assert warning["code"] == "dropped_text"

    status, _headers, payload = _json_request(
        base + "/api/compile",
        {"source": "C G", "options": {"transpose": 2}}, token=srv.token)
    assert status == 200
    assert ">D</text>" in payload["html"]


def test_file_crud_and_folder_confinement(server, tmp_path):
    srv, base = server
    status, _headers, tree = _json_request(base + "/api/tree")
    assert status == 200
    paths = {entry["path"] for entry in tree["entries"]}
    assert {"chart.txt", "warn.txt"} <= paths
    assert ".hidden.txt" not in paths

    status, _headers, payload = _json_request(
        base + "/api/file?path=chart.txt")
    assert status == 200
    assert payload["source"].startswith("---\ntitle: Existing")

    status, _headers, payload = _json_request(
        base + "/api/file/new",
        {"path": "sub", "folder": True}, token=srv.token)
    assert status == 200 and payload["kind"] == "folder"

    status, _headers, payload = _json_request(
        base + "/api/file", {"path": "sub/saved.txt", "source": ": New\nC G\n"},
        token=srv.token)
    assert status == 200 and payload["path"] == "sub/saved.txt"
    assert (tmp_path / "sub" / "saved.txt").read_text("utf-8") == ": New\nC G\n"

    status, _headers, payload = _json_request(
        base + "/api/file/rename",
        {"path": "sub/saved.txt", "newPath": "sub/renamed.txt"},
        token=srv.token)
    assert status == 200 and payload["path"] == "sub/renamed.txt"

    for bad in ["../outside.txt", "/etc/passwd", ".hidden.txt", "evil.py", ""]:
        status, _headers, _body = _json_request(
            base + "/api/file", {"path": bad, "source": "C"}, token=srv.token)
        assert status == 400, bad


def test_library_summarises_charts(server):
    _srv, base = server
    status, _headers, payload = _json_request(base + "/api/library")
    assert status == 200
    assert payload["ok"] is True
    assert payload["counts"]["charts"] == 2
    by_path = {chart["path"]: chart for chart in payload["charts"]}
    assert by_path["chart.txt"]["title"] == "Existing"
    assert by_path["chart.txt"]["artist"] == "Test"
    assert by_path["chart.txt"]["key"] == "C"
    assert by_path["chart.txt"]["pages"] >= 1
    assert by_path["chart.txt"]["status"] == "clean"
    assert by_path["warn.txt"]["warnings"] >= 1
    assert payload["recent"][0]["path"] in by_path


def test_export_formats(server):
    srv, base = server

    def export(fmt: str):
        return _request(
            base + "/api/export",
            {"source": CHART, "options": {"transpose": 2},
             "format": fmt, "filename": "my chart.txt"},
            method="POST", token=srv.token)

    status, headers, body = export("pdf")
    assert status == 200
    assert headers["Content-Type"].startswith("application/pdf")
    assert headers["Content-Disposition"] == 'attachment; filename="my chart.pdf"'
    assert body.startswith(b"%PDF")

    status, headers, body = export("html")
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert body.startswith(b"<!DOCTYPE html>")

    status, _headers, body = export("txt")
    assert status == 200
    assert b"D" in body

    status, _headers, _body = export("docx")
    assert status == 400


@pytest.mark.parametrize("failure", ["fsync", "replace"])
def test_failed_save_preserves_chart_and_removes_temporary_file(tmp_path, monkeypatch, failure):
    service = EditorService(tmp_path)
    path = tmp_path / "song.txt"
    path.write_text("Original", "utf-8")

    def fail(*args, **kwargs):
        raise OSError("disk write failed")

    if failure == "fsync":
        monkeypatch.setattr("chordc.web.service.os.fsync", fail)
    else:
        monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="disk write failed"):
        service.write_chart("song.txt", "New content")
    assert path.read_text("utf-8") == "Original"
    assert list(tmp_path.iterdir()) == [path]


def test_save_preserves_utf8_and_line_endings(tmp_path):
    service = EditorService(tmp_path)
    service.write_chart("song.txt", "C G\r\n# café\r\n")
    service.write_chart("song.txt", "D A\r\n# café\r\n")
    assert (tmp_path / "song.txt").read_bytes() == "D A\r\n# café\r\n".encode()
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize("conflict", [False, True])
def test_folder_trash_restores_contents_and_empty_directories(tmp_path, conflict):
    service = EditorService(tmp_path)
    folder = tmp_path / "set"
    (folder / "empty").mkdir(parents=True)
    (folder / "song.txt").write_text("C G", "utf-8")
    (folder / ".notes").write_text("Keep", "utf-8")
    deleted = service.delete("set")
    assert not folder.exists()
    if conflict:
        folder.mkdir()
        (folder / "song.txt").write_text("Different", "utf-8")
    result = service.restore(deleted["trash_id"])
    restored = tmp_path / result["restored"][0]["path"]
    assert result["renamed"] is conflict
    assert (restored / "empty").is_dir()
    assert (restored / "song.txt").read_text("utf-8") == "C G"
    assert (restored / ".notes").read_text("utf-8") == "Keep"
    if conflict:
        assert (folder / "song.txt").read_text("utf-8") == "Different"
    assert not (tmp_path / service.TRASH_DIR / deleted["trash_id"]).exists()


def test_empty_folder_and_legacy_file_trash_can_be_restored(tmp_path):
    service = EditorService(tmp_path)
    (tmp_path / "empty").mkdir()
    deleted = service.delete("empty")
    service.restore(deleted["trash_id"])
    assert (tmp_path / "empty").is_dir()
    legacy = tmp_path / service.TRASH_DIR / "legacy" / "sub" / "song.txt"
    legacy.parent.mkdir(parents=True)
    legacy.write_text("C G", "utf-8")
    result = service.restore("legacy")
    assert result["restored"][0]["path"] == "sub/song.txt"
    assert (tmp_path / "sub/song.txt").read_text("utf-8") == "C G"


def test_folder_trash_rejects_escape(tmp_path):
    service = EditorService(tmp_path)
    entry = tmp_path / service.TRASH_DIR / "bad"
    entry.mkdir(parents=True)
    (entry / ".folder").write_text("../outside", "utf-8")
    with pytest.raises(ServiceError, match="inside the trash"):
        service.restore("bad")


def test_folder_trash_rejects_symlinks(tmp_path):
    service = EditorService(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "song.txt").write_text("Keep", "utf-8")
    folder = tmp_path / "set"
    folder.mkdir()
    link = folder / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("creating symlinks is not permitted")
    with pytest.raises(ServiceError, match="symlink"):
        service.delete("set")
    link.unlink()
    deleted = service.delete("set")
    trashed = tmp_path / service.TRASH_DIR / deleted["trash_id"] / "set"
    (trashed / "linked").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ServiceError, match="symlink"):
        service.restore(deleted["trash_id"])
    assert (outside / "song.txt").read_text("utf-8") == "Keep"


def test_library_cache_keeps_only_current_versions(tmp_path):
    service = EditorService(tmp_path)
    path = tmp_path / "song.txt"
    for title in ["A", "Longer", "Latest title"]:
        path.write_text(f"---\ntitle: {title}\n---\nC G", "utf-8")
        assert service.library()["charts"][0]["title"] == title
        assert len(service._library_cache) == 1
    path.unlink()
    assert service.library()["charts"] == []
    assert service._library_cache == {}


def test_editor_uses_base_settings_and_request_overrides(tmp_path):
    settings = Settings(paper="letter", orientation="landscape")
    service = EditorService(tmp_path, settings)
    result = service.compile_payload("C G")
    assert result["pageSize"] == {"width": 792.0, "height": 612.0}
    html, _, _ = service.export_bytes("C G", {}, "html")
    assert b'viewBox="0 0 792.00 612.00"' in html
    result = service.compile_payload("C G", {"orientation": "portrait"})
    assert result["pageSize"] == {"width": 612.0, "height": 792.0}
    assert settings.orientation == "landscape"
    reported = effective_options("C G", settings=settings)["options"]
    assert reported["orientation"]["value"] == "landscape"
    assert reported["orientation"]["provenance"] == "config"


def test_editor_uses_discovered_config(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "chordc.yaml").write_text("orientation: landscape\n", "utf-8")
    server = create_server(str(tmp_path), port=0)
    try:
        result = server.app.compile_payload("C G")
        assert result["pageSize"]["width"] > result["pageSize"]["height"]
    finally:
        server.server_close()


def test_save_conflicts_over_http(server, tmp_path):
    srv, base = server
    url = base + "/api/file?path=chart.txt"
    path = tmp_path / "chart.txt"
    _, _, opened = _json_request(url)

    def save(source, revision):
        status, _, payload = _json_request(
            base + "/api/file",
            {"path": "chart.txt", "source": source, "baseRevision": revision},
            token=srv.token)
        return status, payload

    status, saved = save("C G\n", opened["revision"])
    assert status == 200
    _, _, same = _json_request(url + "&revision=" + saved["revision"])
    assert same["unchanged"] is True and "source" not in same

    path.write_bytes(b"D A\r\n")  # another computer
    _, _, changed = _json_request(url + "&revision=" + saved["revision"])
    assert changed["source"] == "D A\n"
    status, payload = save("E B\n", saved["revision"])
    assert status == 409 and payload["ok"] is False and payload["error"]
    assert payload["revision"] == changed["revision"]
    assert path.read_bytes() == b"D A\r\n"

    status, payload = save("D A\r\n", saved["revision"])  # identical content
    assert status == 200 and payload["revision"] == changed["revision"]

    path.unlink()
    status, payload = save("E B\n", changed["revision"])
    assert status == 409 and payload["revision"] is None
    assert not path.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_save_into_deleted_folder_is_a_conflict(tmp_path):
    service = EditorService(tmp_path)
    with pytest.raises(ConflictError) as info:
        service.write_chart("gone/song.txt", "C", "old")
    assert info.value.revision is None
    assert not (tmp_path / "gone").exists()


@pytest.mark.parametrize("failures", [2, 99])
def test_save_retries_a_locked_destination(tmp_path, monkeypatch, failures):
    service = EditorService(tmp_path)
    path = tmp_path / "song.txt"
    path.write_text("Original", "utf-8")
    replace = Path.replace
    calls = []

    def locked(self, target):
        calls.append(target)
        if len(calls) <= failures:
            raise PermissionError("in use")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", locked)
    monkeypatch.setattr("chordc.web.service.time.sleep", lambda _delay: None)
    if failures == 2:
        service.write_chart("song.txt", "New")
    else:
        with pytest.raises(PermissionError, match="nothing was saved"):
            service.write_chart("song.txt", "New")
    assert path.read_text("utf-8") == ("New" if failures == 2 else "Original")
    assert len(calls) == (3 if failures == 2 else 6)
    assert list(tmp_path.iterdir()) == [path]


def test_change_during_a_locked_save_is_a_conflict(tmp_path, monkeypatch):
    service = EditorService(tmp_path)
    path = tmp_path / "song.txt"
    path.write_text("Original", "utf-8")
    revision = service.read_revision("song.txt")[2]

    def locked(self, target):
        path.write_text("Theirs", "utf-8")
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "replace", locked)
    with pytest.raises(ConflictError):
        service.write_chart("song.txt", "Mine", revision)
    assert path.read_text("utf-8") == "Theirs"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.skipif(os.name != "nt", reason="open files block replace on Windows")
def test_save_waits_for_a_real_windows_lock(tmp_path):
    service = EditorService(tmp_path)
    path = tmp_path / "song.txt"
    path.write_text("Original", "utf-8")
    held = path.open("rb")
    timer = threading.Timer(0.25, held.close)
    timer.start()
    started = time.monotonic()
    service.write_chart("song.txt", "New")
    timer.join()
    assert time.monotonic() - started >= 0.2
    assert path.read_text("utf-8") == "New"
    assert list(tmp_path.iterdir()) == [path]


def test_library_survives_bad_files_and_retries_locked_ones(tmp_path, monkeypatch):
    service = EditorService(tmp_path)
    (tmp_path / "good.txt").write_text(CHART, "utf-8")
    (tmp_path / "good (conflicted copy).txt").write_text(CHART, "utf-8")
    (tmp_path / "latin.txt").write_bytes(b"caf\xe9\n")
    (tmp_path / "locked.txt").write_text(CHART, "utf-8")
    (tmp_path / "good.txt.abc.tmp").write_text("partial", "utf-8")
    (tmp_path / "~$good.txt").write_text("lock", "utf-8")
    read_text = Path.read_text

    def locked(self, *args, **kwargs):
        if self.name == "locked.txt":
            raise PermissionError("in use")
        return read_text(self, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", locked)
        charts = {c["path"]: c for c in service.library()["charts"]}
    assert set(charts) == {"good.txt", "good (conflicted copy).txt",
                           "latin.txt", "locked.txt"}
    assert charts["latin.txt"]["status"] == "error"
    assert charts["locked.txt"]["status"] == "error"
    charts = {c["path"]: c for c in service.library()["charts"]}
    assert charts["locked.txt"]["status"] == "clean"


def test_text_export_names_the_key_of_its_chords(server):
    """A saved target key plus a shift: the ``key:`` line follows the chords."""
    srv, base = server
    status, _headers, body = _request(
        base + "/api/export",
        {"source": CHART, "options": {"key": "D", "transpose": 2},
         "format": "txt"},
        method="POST", token=srv.token)
    assert status == 200
    text = body.decode()
    assert "key: E\n" in text and "E B C#m A" in text


def _books(service):
    return {book["name"]: book for book in service.library()["compilations"]}


def _library(tmp_path, *paths):
    for path in paths:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("C G\n", "utf-8")
    return EditorService(tmp_path)


def test_compilations_share_songs_and_follow_renames(tmp_path):
    service = _library(tmp_path, "set/a.txt", "b.txt")
    assert service.library()["compilations"] == []
    assert not (tmp_path / service.COMPILATIONS).exists()
    zulu = service.create_compilation(
        " zulu ", [{"path": "set/a.txt"}, {"path": "b.txt"}])
    service.create_compilation("Alpha", [{"path": "set/a.txt"}])
    assert zulu["name"] == "zulu"
    assert list(_books(service)) == ["Alpha", "zulu"]
    for bad in ["", "  ", "x" * 121, "a\nb", "ALPHA", None]:
        with pytest.raises(ServiceError):
            service.create_compilation(bad)

    result = service.update_compilation(
        zulu["id"], name="Zulu", add=["b.txt"], remove=["nope.txt"])
    assert result["added"] == [] and result["removed"] == []
    service.rename("set/a.txt", "set/c.txt")
    service.rename("set", "moved")
    service.rename("b.txt", "moved/b.txt")
    assert _books(service)["Alpha"]["charts"] == ["moved/c.txt"]
    assert _books(service)["Zulu"]["charts"] == ["moved/c.txt", "moved/b.txt"]

    result = service.update_compilation(zulu["id"], remove=["moved/c.txt"])
    assert result["removed"] == ["moved/c.txt"]
    assert _books(service)["Alpha"]["charts"] == ["moved/c.txt"]
    assert (tmp_path / "moved" / "c.txt").exists()
    with pytest.raises(FileNotFoundError):
        service.update_compilation(zulu["id"], add=["gone.txt"])
    with pytest.raises(FileNotFoundError):
        service.update_compilation("unknown", add=["moved/c.txt"])


def test_compilation_membership_survives_delete_but_not_a_new_song(tmp_path):
    service = _library(tmp_path, "set/a.txt", "b.txt")
    book = service.create_compilation(
        "Set", [{"path": "set/a.txt"}, {"path": "b.txt", "copy": True}])
    deleted = service.delete("set")
    assert _books(service)["Set"]["charts"] == ["b.txt"]
    service.restore(deleted["trash_id"])
    assert _books(service)["Set"]["charts"] == ["set/a.txt", "b.txt"]

    service.delete("set/a.txt")
    service.create("set/a.txt", "D")
    assert _books(service)["Set"]["charts"] == ["b.txt"]

    service.delete("b.txt")
    service.rename("set/a.txt", "b.txt")
    assert _books(service)["Set"]["charts"] == []

    # Deleting a compilation returns entries that recreate it, missing or not.
    service.update_compilation(book["id"], add=["b.txt"])
    service.delete("b.txt")
    stored = service.delete_compilation(book["id"])["compilation"]
    assert stored == {"name": "Set", "charts": [{"path": "b.txt"}]}
    service.create_compilation(stored["name"], stored["charts"])
    assert _books(service)["Set"]["charts"] == []


def test_copy_for_compilation(tmp_path):
    service = _library(tmp_path, "set/a.txt")
    name = 'Sun: "1/2"?'
    one = service.create_compilation(name, [{"path": "set/a.txt"}])
    service.create_compilation("Other", [{"path": "set/a.txt"}])
    taken = tmp_path / "a (Sun_ _1_2__).txt"
    taken.write_text("Keep", "utf-8")

    result = service.copy_for_compilation(one["id"], "set/a.txt", "D A\r\n")
    assert result["path"] == "a (Sun_ _1_2__) 2.txt"
    assert (tmp_path / result["path"]).read_bytes() == b"D A\r\n"
    assert result["revision"] == service.read_revision(result["path"])[2]
    assert taken.read_text("utf-8") == "Keep"
    assert (tmp_path / "set/a.txt").read_text("utf-8") == "C G\n"
    books = _books(service)
    assert books[name]["charts"] == books[name]["copies"] == [result["path"]]
    assert books["Other"]["charts"] == ["set/a.txt"]
    assert books["Other"]["copies"] == []
    with pytest.raises(ServiceError, match="not in this compilation"):
        service.copy_for_compilation(one["id"], "set/a.txt", "D")

    # Removing a copy and adding it back (undo) keeps it a copy.
    copy = result["path"]
    service.update_compilation(one["id"], remove=[copy])
    back = service.update_compilation(one["id"], add=[{"path": copy, "copy": True}])
    assert back["added"] == [copy]
    assert _books(service)[name]["copies"] == [copy]
    again = service.update_compilation(one["id"], add=[copy, {"path": copy}])
    assert again["added"] == []
    assert _books(service)[name]["copies"] == [copy]
    for bad in [[1], [{}], [{"path": 1}]]:
        with pytest.raises(ServiceError):
            service.update_compilation(one["id"], add=bad)


def test_failed_compilation_save_undoes_copy_and_rename(tmp_path, monkeypatch):
    service = _library(tmp_path, "a.txt")
    book = service.create_compilation("Set", [{"path": "a.txt"}])
    before = sorted(tmp_path.iterdir())

    def fail(data):
        raise OSError("disk write failed")

    monkeypatch.setattr(service, "_save_compilations", fail)
    with pytest.raises(OSError):
        service.copy_for_compilation(book["id"], "a.txt", "D")
    with pytest.raises(OSError):
        service.rename("a.txt", "b.txt")
    assert sorted(tmp_path.iterdir()) == before


@pytest.mark.parametrize("content", [
    b"{not json", b"caf\xe9", b"[]", b'{"version": 2, "compilations": []}',
    b'{"version": 1, "compilations": [{"name": "x"}]}'])
def test_corrupt_compilations_file_is_never_overwritten(tmp_path, content):
    service = _library(tmp_path, "a.txt")
    stored = tmp_path / service.COMPILATIONS
    stored.write_bytes(content)
    payload = service.library()
    assert payload["compilations"] == []
    assert service.COMPILATIONS in payload["compilationsError"]
    assert [chart["path"] for chart in payload["charts"]] == ["a.txt"]
    for mutate in [lambda: service.create_compilation("Set"),
                   lambda: service.update_compilation("x", add=["a.txt"]),
                   lambda: service.delete_compilation("x"),
                   lambda: service.copy_for_compilation("x", "a.txt", "C")]:
        with pytest.raises(ServiceError, match=service.COMPILATIONS):
            mutate()
    service.create("new.txt", "C")
    service.rename("a.txt", "b.txt")
    assert stored.read_bytes() == content


def test_compilations_ignore_unsafe_stored_paths(tmp_path):
    service = _library(tmp_path, "a.txt")
    paths = ["../a.txt", "/a.txt", "C:a.txt", ".hidden.txt", "a\\b.txt", 3,
             "a.txt"]
    (tmp_path / service.COMPILATIONS).write_text(json.dumps(
        {"version": 1, "compilations": [{
            "id": "1", "name": "Set",
            "charts": [{"path": path} for path in paths] + ["a.txt"]}]}), "utf-8")
    assert _books(service)["Set"]["charts"] == ["a.txt"]
    stored = service.delete_compilation("1")["compilation"]
    assert stored["charts"] == [{"path": "a.txt"}]


def test_compilation_routes(server, tmp_path):
    srv, base = server
    url = base + "/api/compilations"

    def send(method, data, path="", token=srv.token):
        status, _headers, payload = _json_request(
            url + path, data, method=method, token=token)
        return status, payload

    for method, path in [("POST", ""), ("PUT", ""), ("DELETE", ""),
                         ("POST", "/copy")]:
        # No body: refusing one unread resets the connection on Windows.
        status, payload = send(method, None, path, token=None)
        assert status == 400 and "token" in payload["error"]
    assert not (tmp_path / EditorService.COMPILATIONS).exists()

    status, made = send("POST", {"name": "Set"})
    assert status == 200 and made["ok"]
    for bad in ["../outside.txt", "/etc/passwd", ".hidden.txt", "evil.py"]:
        assert send("PUT", {"id": made["id"], "add": [bad]})[0] == 400, bad
        status, _ = send("POST", {"name": "Bad", "charts": [{"path": bad}]})
        assert status == 400, bad
    status, payload = send("PUT", {"id": made["id"], "add": ["chart.txt"]})
    assert status == 200 and payload["added"] == ["chart.txt"]
    status, payload = send(
        "POST", {"id": made["id"], "path": "chart.txt", "source": "C"}, "/copy")
    assert status == 200 and payload["path"] == "chart (Set).txt"
    _, _, library = _json_request(base + "/api/library")
    assert library["compilations"] == [{
        "id": made["id"], "name": "Set",
        "charts": ["chart (Set).txt"], "copies": ["chart (Set).txt"]}]
    status, payload = send("DELETE", {"id": made["id"]})
    assert status == 200 and payload["compilation"]["charts"] == [
        {"path": "chart (Set).txt", "copy": True}]
    assert (tmp_path / "chart (Set).txt").exists()
    assert send("DELETE", {"id": made["id"]})[0] == 404


def test_the_sample_compiles_cleanly():
    from chordc.compile import compile_source
    from chordc.web.sample import SAMPLE_SHEET

    from chordc.config import Settings

    assert not compile_source(SAMPLE_SHEET, Settings())[1].warnings


def test_notepad_bom_is_dropped_and_save_is_not_a_conflict(tmp_path):
    (tmp_path / "song.txt").write_bytes(
        "\ufeff---\ntitle: Song\n---\nC G\n".encode("utf-8"))
    service = EditorService(tmp_path)
    assert service.read_chart("song.txt")[1].startswith("---")
    _, source, revision = service.read_revision("song.txt")
    assert source == "---\ntitle: Song\n---\nC G\n"
    service.write_chart("song.txt", source + "D\n", revision)
    assert (tmp_path / "song.txt").read_bytes() == (source + "D\n").encode()
