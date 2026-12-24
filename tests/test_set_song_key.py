"""A key per song per set: stored with the compilation, never in the chart."""

import json

import pytest

from chordc.web import service as service_module
from chordc.web.set_key import kept_key
from chordc.config import Settings

CHART = "---\ntitle: Harbour Lights\nkey: D\n---\n[Verse]\nD G A D\n"


@pytest.fixture
def service(tmp_path):
    (tmp_path / "song.txt").write_bytes(CHART.encode())
    return service_module.EditorService(tmp_path)


def book(service, name):
    return next(b for b in service.library()["compilations"] if b["name"] == name)


def make(service, name):
    return service.create_compilation(name, [{"path": "song.txt"}])["id"]


def test_kept_key_is_one_sets_alone_and_leaves_the_chart(service, tmp_path):
    friday, sunday = make(service, "Friday"), make(service, "Sunday")
    answer = service.keep_key(friday, "song.txt", CHART, {"transpose": 3})

    assert answer["kept"] == {"key": "F"}
    assert book(service, "Friday")["keys"] == {"song.txt": {"key": "F"}}
    assert "keys" not in book(service, "Sunday")
    assert (tmp_path / "song.txt").read_bytes() == CHART.encode()
    stored = json.loads((tmp_path / service.COMPILATIONS).read_text("utf-8"))
    assert [b["charts"][0].get("key") for b in stored["compilations"]] == ["F", None]

    assert service.keep_key(friday, "song.txt")["kept"] is None
    assert "keys" not in book(service, "Friday")
    with pytest.raises(service_module.ServiceError):
        service.keep_key(sunday, "other.txt", CHART, {})


@pytest.mark.parametrize("options, expected", [
    ({"transpose": 2, "capo_shapes": True}, {"key": "E"}),  # sounding, not shapes
    ({"key": "Bb", "transpose": 1}, {"key": "B"}),          # both, as shown
    ({"transpose": -2, "note_writing": "german"}, {"key": "C"}),
])
def test_kept_key_is_the_sounding_key(options, expected):
    chart = CHART.replace("key: D", "key: D\ncapo: 2")
    assert kept_key(chart, options, Settings()) == expected


def test_chart_without_a_key_keeps_the_semitones():
    assert kept_key("[Verse]\nD G A D\n", {"transpose": -3}, Settings()) == {"transpose": -3}


def test_kept_key_survives_undo_rename_and_copy(service):
    friday = make(service, "Friday")
    service.keep_key(friday, "song.txt", CHART, {"transpose": 3})
    service.rename("song.txt", "renamed.txt")
    assert book(service, "Friday")["keys"] == {"renamed.txt": {"key": "F"}}

    # Undoing "delete compilation" sends the stored entries back.
    deleted = service.delete_compilation(friday)["compilation"]
    friday = service.create_compilation(deleted["name"], deleted["charts"])["id"]
    # Undoing "remove from compilation" adds the chart with its key.
    service.update_compilation(friday, remove=["renamed.txt"])
    service.update_compilation(friday, add=[{"path": "renamed.txt", "key": "F"}])
    assert book(service, "Friday")["keys"] == {"renamed.txt": {"key": "F"}}

    copy = service.copy_for_compilation(friday, "renamed.txt", CHART)["path"]
    assert book(service, "Friday")["keys"] == {copy: {"key": "F"}}


def test_hand_edited_nonsense_is_ignored(service, tmp_path):
    make(service, "Friday")
    path = tmp_path / service.COMPILATIONS
    data = json.loads(path.read_text("utf-8"))
    data["compilations"][0]["charts"][0].update(key=["F"], transpose="3")
    path.write_text(json.dumps(data), "utf-8")
    assert "keys" not in book(service, "Friday")
