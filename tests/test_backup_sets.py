"""A backup brings back set order, breaks and favourites as they were."""
import base64

from chordc.web.backup import backup_zip, restore_zip
from chordc.web.service import EditorService


def library(folder):
    folder.mkdir()
    return EditorService(folder)


def restore(service, data):
    return restore_zip(service, base64.b64encode(data).decode())


def shape(service):
    listed = service.library()
    return ([(b["name"], b["charts"], b.get("breaks")) for b in listed["compilations"]],
            sorted(c["path"] for c in listed["charts"] if c.get("favourite")))


def test_order_breaks_and_stars_survive_a_round_trip(tmp_path):
    source = library(tmp_path / "source")
    for name in "abc":
        source.create(f"{name}.txt", f"---\ntitle: {name}\n---\nC\n")
    book = source.create_compilation("Gig", [{"path": f"{n}.txt"} for n in "abc"])["id"]
    source.update_compilation(book, order=["c.txt", "a.txt", "b.txt"],
                              breaks=[{"name": "Set 2", "before": "a.txt"}])
    source.update_compilation("favourites", add=["b.txt"])
    data = backup_zip(source)

    target = library(tmp_path / "target")
    target.create("mine.txt", "G\n")
    target.update_compilation("favourites", add=["mine.txt"])
    assert restore(target, data)["compilations"] == 1
    assert shape(target) == (
        [("Gig", ["c.txt", "a.txt", "b.txt"], [{"name": "Set 2", "before": "a.txt"}])],
        ["b.txt", "mine.txt"])
    assert restore(target, data)["compilations"] == 0      # nothing twice

    # a song deleted and restored returns to its place, on its side of the break
    (tmp_path / "source" / "c.txt").unlink()
    restore(source, data)
    assert shape(source) == (
        [("Gig", ["c.txt", "a.txt", "b.txt"], [{"name": "Set 2", "before": "a.txt"}])],
        ["b.txt"])


def test_a_restore_that_only_adds_stars_says_so(tmp_path):
    source = library(tmp_path / "source")
    for name in "ab":
        source.create(f"{name}.txt", "C\n")
    source.update_compilation("favourites", add=["a.txt", "b.txt"])
    data = backup_zip(source)
    source.update_compilation("favourites", remove=["b.txt"])
    done = restore(source, data)
    assert (done["added"], done["compilations"], done["favourites"]) == (0, 0, 1)
    assert restore(source, data)["favourites"] == 0
