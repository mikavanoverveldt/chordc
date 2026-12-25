"""The library as one zip, and merging that zip back without losing anything."""

from __future__ import annotations

import base64
import io
import json
import os
import threading
import urllib.request
import zipfile

import pytest

from chordc.web.app import create_server
from chordc.web.backup import backup_zip, restore_zip
from chordc.web.service import EditorService, ServiceError
from test_drive import editor, google, library  # noqa: F401  (fixtures)

CHART = "---\ntitle: Kettle\n---\r\n\r\nC G Am F\r\n"


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def make_zip(files: dict) -> str:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return b64(buffer.getvalue())


def service(path) -> EditorService:
    path.mkdir(exist_ok=True)
    return EditorService(path)


def files(service: EditorService) -> dict:
    return {e["path"]: (service.folder / e["path"]).read_bytes()
            if e["kind"] == "file" else None for e in service.entries()}


def books(service) -> dict:
    return {b["name"]: b["charts"] for b in service.library()["compilations"]}


@pytest.fixture()
def band(tmp_path):
    band = service(tmp_path / "band")
    band.create("Gigs", folder=True)
    band.create("Empty", folder=True)
    band.create("Gigs/Kettle.txt", CHART)
    band.create("Zoë's waltz.chart", "D A\n")
    band.create_compilation("Friday", [{"path": "Gigs/Kettle.txt"},
                                       {"path": "Zoë's waltz.chart",
                                        "copy": True}])
    return band


def test_restore_into_an_empty_library_brings_everything_back(band, tmp_path):
    new = service(tmp_path / "new")
    done = restore_zip(new, b64(backup_zip(band)))
    assert (done["added"], done["compilations"], done["failures"]) == (2, 1, [])
    assert files(new) == files(band)  # bytes, line endings and empty folders
    assert new.library()["compilations"][0]["copies"] == ["Zoë's waltz.chart"]
    assert books(new) == books(band)


def test_restoring_over_the_same_library_changes_nothing(band):
    before = files(band), books(band)
    done = restore_zip(band, b64(backup_zip(band)))
    assert (done["added"], done["skipped"], done["compilations"]) == (0, 2, 0)
    assert (files(band), books(band)) == before


def test_conflicts_are_numbered_once_and_never_overwrite(band):
    saved = b64(backup_zip(band))
    band.write_chart("Gigs/Kettle.txt", "E B\n")
    done = restore_zip(band, saved)
    assert done["copies"] == ["Gigs/Kettle (2).txt"]
    assert files(band)["Gigs/Kettle.txt"] == b"E B\n"
    assert files(band)["Gigs/Kettle (2).txt"] == CHART.encode()
    assert books(band)["Friday"][0] == "Gigs/Kettle.txt"
    assert books(band)["Friday (2)"][0] == "Gigs/Kettle (2).txt"
    again = restore_zip(band, saved)
    assert (again["added"], again["compilations"]) == (0, 0)
    assert sorted(books(band)) == ["Friday", "Friday (2)"]


def test_a_deleted_chart_returns_to_its_compilation(band):
    saved = b64(backup_zip(band))
    band.create_compilation("Later", [{"path": "Gigs/Kettle.txt"}])
    band.delete("Gigs/Kettle.txt")
    done = restore_zip(band, saved)
    assert (done["added"], done["compilations"]) == (1, 0)
    assert books(band) == {"Friday": ["Gigs/Kettle.txt", "Zoë's waltz.chart"],
                           "Later": ["Gigs/Kettle.txt"]}


def test_unsafe_and_foreign_entries_stay_out(tmp_path):
    new = service(tmp_path / "new")
    done = restore_zip(new, make_zip({
        "../out.txt": "C", "a/../../out.txt": "C", ".secret.txt": "C",
        "__MACOSX/x.txt": "C", "notes.pdf": "C", "con?.txt": "C",
        "latin.txt": "é".encode("latin-1")}))
    assert list(files(new)) == ["con-.txt" if os.name == "nt" else "con?.txt"]
    assert not (tmp_path / "out.txt").exists()
    assert done["failures"] == ["latin.txt: not UTF-8 text"]
    for bad in ("", "not base64!", b64(b"plain text"), make_zip({}), None):
        with pytest.raises(ServiceError):
            restore_zip(new, bad)


def test_over_http_a_restore_may_be_larger_than_a_chart(tmp_path):
    (tmp_path / "a.txt").write_text("C G\n", "utf-8")
    server = create_server(str(tmp_path), port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/api/backup"
    try:
        with urllib.request.urlopen(url, timeout=20) as response:
            assert response.headers["Content-Type"] == "application/zip"
            assert "chordc-backup-" in response.headers["Content-Disposition"]
            saved = response.read()
        assert zipfile.ZipFile(io.BytesIO(saved)).namelist() == ["a.txt"]
        # Past the 4 MB that any other request may be.
        big = make_zip({f"{n}.txt": "C\n" * 500_000 for n in range(4)})
        request = urllib.request.Request(
            url, json.dumps({"zip": big}).encode(), method="POST", headers={
                "Content-Type": "application/json",
                "X-Chordc-Token": server.token})
        with urllib.request.urlopen(request, timeout=60) as response:
            assert json.load(response)["added"] == 4
    finally:
        server.shutdown()
        server.server_close()


def test_names_differing_only_in_case_are_not_copied_again(library):
    library.create("Song.txt", "C\n")
    library.create("song.txt", "D\n")
    done = restore_zip(library, b64(backup_zip(library)))
    assert (done["added"], done["skipped"]) == (0, 2)


def test_drive_to_folder_and_back(library, tmp_path):
    library.create("Gigs", folder=True)
    library.create("Gigs/Kettle.txt", "C G\n")
    library.create_compilation("Friday", [{"path": "Gigs/Kettle.txt"}])
    saved = backup_zip(library)
    archive = zipfile.ZipFile(io.BytesIO(saved))
    stored = json.loads(archive.read(library.COMPILATIONS))
    assert stored["compilations"][0]["charts"] == [  # no Drive file id
        {"path": "Gigs/Kettle.txt"}]

    local = service(tmp_path / "from-drive")
    assert restore_zip(local, b64(saved))["added"] == 1
    assert books(local) == {"Friday": ["Gigs/Kettle.txt"]}

    library.delete("Gigs/Kettle.txt")
    done = restore_zip(library, b64(saved))
    assert (done["added"], done["compilations"], done["failures"]) == (1, 0, [])
    assert books(library) == {"Friday": ["Gigs/Kettle.txt"]}
