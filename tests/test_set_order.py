"""A compilation keeps the order its songs were put in."""

from __future__ import annotations

import pytest

from chordc.web.routes import answer
from chordc.web.service import EditorService, ServiceError


def library_with_set(tmp_path, *names):
    for name in names:
        (tmp_path / name).write_text("C G\n", "utf-8")
    service = EditorService(tmp_path)
    book = service.create_compilation("Gig", [{"path": n} for n in names])
    return service, book["id"]


def songs(service):
    return service.library()["compilations"][0]["charts"]


def test_new_order_is_stored(tmp_path):
    service, book = library_with_set(tmp_path, "a.txt", "b.txt", "c.txt")
    service.update_compilation(book, order=["c.txt", "a.txt", "b.txt"])
    assert songs(EditorService(tmp_path)) == ["c.txt", "a.txt", "b.txt"]
    # Strangers are ignored; songs are neither added nor dropped.
    service.update_compilation(book, order=["no.txt", "b.txt", "c.txt"])
    assert songs(service) == ["b.txt", "a.txt", "c.txt"]
    for bad in ("a.txt", [1], {}):
        with pytest.raises(ServiceError):
            service.update_compilation(book, order=bad)
    assert songs(service) == ["b.txt", "a.txt", "c.txt"]


def test_a_song_the_order_leaves_out_keeps_its_place(tmp_path):
    service, book = library_with_set(tmp_path, "a.txt", "b.txt", "c.txt")
    away = (tmp_path / "b.txt")
    away.rename(tmp_path / "b.bak")  # not listed for a while
    service.update_compilation(book, order=["c.txt", "a.txt"])
    (tmp_path / "b.bak").rename(away)
    assert songs(service) == ["c.txt", "b.txt", "a.txt"]


def test_order_is_applied_after_adding(tmp_path):
    """Undoing a removal puts the song back where it was."""
    service, book = library_with_set(tmp_path, "a.txt", "b.txt", "c.txt")
    service.update_compilation(book, remove=["b.txt"])
    service.update_compilation(book, add=["b.txt"],
                               order=["a.txt", "b.txt", "c.txt"])
    assert songs(service) == ["a.txt", "b.txt", "c.txt"]


def test_the_route_passes_the_order_on(tmp_path):
    service, book = library_with_set(tmp_path, "a.txt", "b.txt")

    class Host:
        app = service

    answer(Host, "PUT", "/api/compilations", {},
           lambda: {"id": book, "order": ["b.txt", "a.txt"]})
    assert songs(service) == ["b.txt", "a.txt"]
