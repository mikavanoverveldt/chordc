"""The "Edit diagram" dialog's lookup: which chord, which shapes, which line."""

import pytest

from chordc.compile import compile_source
from chordc.config import Settings
from chordc.define_diagram import voicing
from chordc.diagrams import get_diagram, parse_frets
from chordc.chord import note_to_pc, parse_chord
from chordc.parser import parse

CHART = "---\ntitle: T\nkey: C\ncapo: 2\n---\n\n: Verse\nC G/B Am7\n"


def written(source, edit, shape):
    """``source`` with the edit's line written, as the dialog does it."""
    lines = source.split("\n")
    new = (edit["before"] + shape + edit["after"]).split("\n")
    at = edit["line"] - 1
    lines[at:at + (0 if edit["insert"] else 1)] = new
    return "\n".join(lines)


def drawn(source, name):
    return get_diagram(parse(source), Settings(), parse_chord(name), 99).frets


def test_new_definition_goes_after_front_matter_and_takes_effect():
    info = voicing(CHART, 8, 1)
    assert info["name"] == "C"
    assert info["current"]["frets"] == "x32010"
    source = written(CHART, info["edit"], "x35553")
    assert "---\n\n/// C x35553\n\n: Verse" in source
    assert drawn(source, "C") == "x35553"
    assert not compile_source(source, Settings())[1].warnings


def test_existing_definition_is_changed_where_it_is():
    chart = "// G 320003 C x32010032010\nC G\n"
    info = voicing(chart, 2, 0)
    assert info["voicings"][0]["label"] == "In this chart"
    assert written(chart, info["edit"], "x35553") == "// G 320003 C x35553\nC G\n"


def test_from_here_definition_only_changes_its_own_part():
    chart = "C\n//// C x35553\nC\n"
    assert voicing(chart, 3, 0)["edit"]["line"] == 2
    before = voicing(chart, 1, 0)
    assert before["current"]["frets"] == "x32010"
    assert before["edit"]["insert"]


def test_a_name_on_a_diagram_line():
    chart = "// C Am7 x02010\n"
    bare = voicing(chart, 1, 3)
    assert bare["name"] == "C"
    assert written(chart, bare["edit"], "x35553") == "// C x35553 Am7 x02010\n"
    shape = voicing(chart, 1, 12)
    assert shape["name"] == "Am7"
    assert written(chart, shape["edit"], "575555") == "// C Am7 575555\n"


def test_dot_is_offered_only_where_no_diagram_shows():
    info = voicing("C G,,\n", 1, 2)
    assert written("C G,,\n", info["dot"], ".") == "C G.,,\n"
    assert voicing("C. G\n", 1, 0)["dot"] is None
    assert voicing(".. C G\n", 1, 3)["dot"] is None
    assert written("[C] G\n", voicing("[C] G\n", 1, 1)["dot"], ".") == "[C]. G\n"
    assert voicing("[C]. G\n", 1, 1)["dot"] is None
    assert voicing("C,,G\n", 1, 0)["dot"] is None      # ``C.,,G`` is not read


def test_capo_shapes_define_the_chord_that_is_printed():
    info = voicing(CHART, 8, 0, {"capo_shapes": True})
    assert (info["written"], info["name"]) == ("C", "Bb")
    assert info["current"]["frets"] == "x13331"


def test_voicing_mark_keeps_its_own_definition():
    info = voicing("/// C x32010\nC'\n", 2, 0)
    assert info["name"] == "C'"
    assert info["edit"]["insert"]


@pytest.mark.parametrize("name, dictionary", [
    ("C", "guitar"), ("G/B", "guitar"), ("E7#9", "guitar"),
    ("F13", "guitar"), ("Am7", "ukulele"), ("D/F#", "mandolin"),
])
def test_ready_made_shapes_are_that_chord(name, dictionary):
    info = voicing(name + "\n", 1, 0, {"diagram_dict": dictionary})
    chord = parse_chord(name)
    suffix = next(q for q in info["qualities"] if q[0] == chord.suffix)
    tones = {(note_to_pc(chord.root) + step) % 12 for step in suffix[1]}
    generated = [v for v in info["voicings"]
                 if v["label"] not in ("Built-in", "In this chart")]
    assert generated
    for shape in generated:
        notes = [open_ + fret for open_, fret
                 in zip(info["tuning"], parse_frets(shape["frets"]))
                 if fret is not None]
        assert {n % 12 for n in notes} <= tones
        if chord.bass:
            assert min(notes) % 12 == note_to_pc(chord.bass)


def test_the_usual_ninth_shape_is_offered():
    shapes = [v["frets"] for v in voicing("C9\n", 1, 0)["voicings"]]
    assert "x32333" in shapes


@pytest.mark.parametrize("line, column", [(1, 0), (2, 2), (9, 0)])
def test_no_chord_there(line, column):
    with pytest.raises(ValueError):
        voicing(": Verse\nC   G\n", line, column)


def test_indented_chord_line_writes_at_the_real_column():
    info = voicing("     C        G", 1, 14)
    assert info["name"] == "G"
    assert info["dot"]["before"] == "     C        G"


def test_a_definition_with_the_wrong_string_count_is_not_offered():
    info = voicing("/// C x3201\nC", 2, 0)
    assert all(len(v["frets"]) == 6 for v in info["voicings"])
