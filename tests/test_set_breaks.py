import json

import pytest
from test_drive import editor, google, library  # noqa: F401 (fixtures)

from chordc.web.service import EditorService, ServiceError

STORE = "chordc-compilations.json"


@pytest.fixture
def service(tmp_path):
    for name in "abcd":
        (tmp_path / f"{name}.txt").write_text(": V\nC G\n", "utf-8")
    return EditorService(tmp_path)


def make(service, breaks):
    return service.create_compilation(
        "Gig", [{"path": f"{n}.txt"} for n in "abcd"], breaks)["id"]


def breaks_of(service):
    return [(b["name"], b["before"])
            for b in service.library()["compilations"][0].get("breaks", [])]


def test_breaks_stay_put_as_songs_leave_and_move(service):
    make(service, [{"name": "Encore", "before": None},
                   {"name": " Set 2 ", "before": "c.txt"}])
    assert breaks_of(service) == [("Set 2", "c.txt"), ("Encore", None)]
    service.rename("c.txt", "see.txt")
    assert breaks_of(service)[0] == ("Set 2", "see.txt")
    service.delete("b.txt")  # a song above the break
    assert breaks_of(service)[0] == ("Set 2", "see.txt")
    service.delete("see.txt")  # the song under it: the next one takes over
    assert breaks_of(service)[0] == ("Set 2", "d.txt")


def test_removing_adding_and_reordering(service):
    ident = make(service, [{"name": "Break", "before": "c.txt"},
                           {"name": "Encore", "before": None}])
    service.update_compilation(ident, remove=["a.txt"])
    assert breaks_of(service) == [("Break", "c.txt"), ("Encore", None)]
    # A later song is an encore.
    service.update_compilation(ident, add=["a.txt"])
    assert breaks_of(service) == [("Break", "c.txt"), ("Encore", "a.txt")]
    # Reordering songs leaves the breaks where they are in the running order.
    service.update_compilation(ident, order=["c.txt", "b.txt", "d.txt", "a.txt"])
    assert breaks_of(service) == [("Break", "b.txt"), ("Encore", "a.txt")]
    service.update_compilation(ident, breaks=[])
    assert "breaks" not in service.library()["compilations"][0]


def test_delete_can_be_undone_and_bad_input_is_refused(service):
    ident = make(service, [{"name": "Set 2", "before": "b.txt"}])
    for bad in ["x", [{"name": ""}], [{"name": "x" * 61}], [{"before": "a.txt"}]]:
        with pytest.raises(ServiceError):
            service.update_compilation(ident, breaks=bad)
    assert breaks_of(service) == [("Set 2", "b.txt")]
    gone = service.delete_compilation(ident)["compilation"]
    service.create_compilation(gone["name"], gone["charts"], gone["breaks"])
    assert breaks_of(service) == [("Set 2", "b.txt")]


def test_hand_edited_file(service):
    (service.folder / STORE).write_text(json.dumps({"version": 1, "compilations": [{
        "id": "1", "name": "Gig",
        "charts": [{"path": "../x.txt"}, {"path": "a.txt"}, {"path": "b.txt"}],
        "breaks": [{"at": 2, "name": "Set 2"}, {"at": True, "name": "no"}, 7]}]}), "utf-8")
    assert breaks_of(service) == [("Set 2", "b.txt")]


def test_drive_break_follows_a_song_whose_file_was_replaced(library, google):
    for name in ("a.txt", "b.txt"):
        library.create(name, ": V\nC G\n")
    library.create_compilation("Gig", [{"path": "a.txt"}, {"path": "b.txt"}],
                               [{"name": "Set 2", "before": "b.txt"}])
    library.delete("a.txt")
    library.create("a.txt", ": V\nC G\n")  # a new song does not take its place
    assert breaks_of(library) == [("Set 2", "b.txt")]
    assert library.library()["compilations"][0]["charts"] == ["b.txt"]
