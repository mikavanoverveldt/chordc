import pytest

from chordc import api
from chordc.bass_diagrams import TUNINGS, arpeggio
from chordc.chord import note_to_pc, parse_chord
from chordc import check_layout
from chordc.compile import compile_source
from chordc.config import Settings


def _notes(dictionary, name):
    d = arpeggio(dictionary, parse_chord(name))
    return [((TUNINGS[dictionary][s] + f) % 12, label) for s, f, label in d.dots]


@pytest.mark.parametrize("dictionary", ["bass", "bass5"])
def test_chord_tones_in_every_key(dictionary):
    tones = {"R": 0, "3": 3, "5": 6, "7": 10}           # m7b5
    for root in ("C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"):
        got = _notes(dictionary, root + "m7b5")
        assert got == [((note_to_pc(root) + step) % 12, label)
                       for label, step in tones.items()]


@pytest.mark.parametrize("name,labels", [
    ("C6", "R356"), ("Gsus4", "R45"), ("Dsus2", "R25"), ("Cadd9", "R35"),
    ("E5", "R5"), ("Cdim7", "R357"), ("F9", "R357"),
])
def test_labels(name, labels):
    assert "".join(label for _pc, label in _notes("bass", name)) == labels


def test_slash_note_is_lowest():
    assert _notes("bass", "D/F#")[0] == (6, "3")
    assert _notes("bass", "C/D")[0] == (2, "/")


def _diagrams(source, **settings):
    result = compile_source(source, Settings(**settings))[1]
    assert check_layout(result)
    return [p for page in result.pages for p in page.prims
            if p.meta and p.meta.get("role") == "diagram"]


def test_definitions_of_bass_length_are_marked_and_guitar_ones_ignored():
    def labels(shape):
        prims = _diagrams(f"// A {shape}\n", diagram_dict="bass")
        return [p.text for p in prims if p.kind == "text"]

    assert labels("x022") == ["x", "R", "5", "R"]
    assert labels("x0222 x0123") != labels("x022")      # 5 strings + fingering
    assert labels("x02220") == labels("")               # guitar shape


def test_api_offers_bass():
    assert api.diagram("Am7", "bass5")["strings"] == 5
    assert [p["label"] for p in api.diagram("A", "bass")["positions"]] \
        == ["R", "3", "5"]
