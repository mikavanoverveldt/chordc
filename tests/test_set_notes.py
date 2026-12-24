import json

import pytest

from chordc.web.service import EditorService, ServiceError


def _book(service):
    return service.library()["compilations"][0]


def test_a_note_belongs_to_the_song_in_that_compilation(tmp_path):
    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text("C G\n", "utf-8")
    service = EditorService(tmp_path)
    one = service.create_compilation("One", [{"path": "a.txt"}])["id"]
    service.create_compilation("Two", [{"path": "a.txt"}])
    assert "notes" not in _book(service)

    service.update_compilation(one, notes={"a.txt": "  acoustic intro,\n Sara sings "})
    one_book, two_book = service.library()["compilations"]
    assert one_book["notes"] == {"a.txt": "acoustic intro, Sara sings"}
    assert "notes" not in two_book

    # It follows a rename and a copy for this compilation.
    service.rename("a.txt", "c.txt")
    assert _book(service)["notes"] == {"c.txt": "acoustic intro, Sara sings"}
    copy = service.copy_for_compilation(one, "c.txt", "D\n")["path"]
    assert _book(service)["notes"] == {copy: "acoustic intro, Sara sings"}

    # Deleting the compilation and undoing keeps it.
    removed = service.delete_compilation(one)["compilation"]
    one = service.create_compilation(removed["name"], removed["charts"])["id"]
    assert _book(service)["notes"] == {copy: "acoustic intro, Sara sings"}

    service.update_compilation(one, notes={copy: " "})
    assert "notes" not in _book(service)
    stored = json.loads((tmp_path / service.COMPILATIONS).read_text("utf-8"))
    assert not any("note" in c for book in stored["compilations"] for c in book["charts"])


def test_a_bad_note_changes_nothing(tmp_path):
    (tmp_path / "a.txt").write_text("C\n", "utf-8")
    service = EditorService(tmp_path)
    book = service.create_compilation("One", [{"path": "a.txt"}])["id"]
    before = (tmp_path / service.COMPILATIONS).read_bytes()
    for notes in ([], {"a.txt": 3}, {"a.txt": "x" * 201}, {"other.txt": "hi"}):
        with pytest.raises(ServiceError):
            service.update_compilation(book, name="New", notes=notes)
    assert (tmp_path / service.COMPILATIONS).read_bytes() == before
