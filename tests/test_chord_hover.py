"""The editor's chord card: notes, degree and diagram under the pointer."""

import pytest

from chordc.chord import parse_chord
from chordc.chord_hover import chord_card, _spell
from chordc.chordshapes import intervals

SONG = """---
key: C
capo: 2
---
: Verse
C  Am7?  G7/B
[D]
A7  F#dim
"""


@pytest.mark.parametrize("name, notes", [
    ("C7", "C E G Bb"), ("Bbm7", "Bb Db F Ab"), ("Emaj9", "E G# B D# F#"),
    ("F#m7b5", "F# A C E"), ("Bdim7", "B D F Ab"), ("Dsus4", "D G A"),
    ("C6/9", "C E G A D"), ("E7#9", "E G# B D G"), ("Am(maj7)", "A C E G#"),
    ("C13", "C E G Bb D A"), ("G+", "G B D#"), ("E5", "E B"),
    ("C69", "C E G A D"), ("Cm69", "C Eb G A D"), ("C7b9#9", "C E G Bb Db D#"),
    ("Cm2", "C Eb G D"), ("C(8)", "C E G"),
])
def test_notes_are_spelled_as_a_player_would(name, notes):
    chord = parse_chord(name)
    spelled = [_spell(chord.root, d, s) for d, s in intervals(chord.suffix)]
    # E7#9's ninth is F double-sharp, which is shown as G
    assert " ".join(spelled) == notes


def test_card_for_the_chord_under_the_pointer():
    card = chord_card(SONG, 6, 5)
    assert (card["name"], card["start"], card["end"]) == ("(Am7)", 3, 7)
    assert [n["note"] for n in card["notes"]] == ["A", "C", "E", "G"]
    assert card["degree"] == {"roman": "vi7", "key": "C"}
    assert card["diagram"]["frets"] == "x02010"
    assert "<circle" in card["diagram"]["svg"]
    assert "#333333" not in card["diagram"]["svg"]      # follows the theme


def test_key_line_slash_bass_and_capo_shapes():
    slash = chord_card(SONG, 6, 10)
    assert slash["bass"] == "B" and slash["degree"]["roman"] == "V7"
    changed = chord_card(SONG, 8, 1, {"capo_shapes": True})
    assert changed["degree"] == {"roman": "V7", "key": "D"}
    assert changed["notes"][1]["note"] == "C\u266f"     # as written
    assert changed["diagram"]["label"] == "Guitar \u00b7 capo 2: G7 shape"


def test_instrument_and_own_definitions():
    uke = chord_card(SONG, 6, 1, {"diagram_dict": "ukulele"})["diagram"]
    assert (uke["label"], uke["frets"]) == ("Ukulele", "0003")
    assert chord_card(SONG, 6, 1, {"diagram_dict": "none"})["diagram"] is None
    own = chord_card("/// C x35553\nC", 2, 1)
    assert own["diagram"]["frets"] == "x35553"
    assert own["degree"] is None                        # no key given


@pytest.mark.parametrize("line, col", [(2, 6), (5, 3), (6, 2), (99, 1)])
def test_nothing_where_there_is_no_chord(line, col):
    assert chord_card(SONG, line, col) == {"ok": False}
