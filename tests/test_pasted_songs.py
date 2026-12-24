"""Songs pasted from the web: headings and unmarked lyric lines (SPEC 1.0)."""

import pytest

from chordc import api
from chordc.parser import ChordRow, SectionTitle, TextLine, line_kind, parse
from chordc.transpose import transpose_source

SONG = """\
[Verse 1]
C          G           Am        F
Morning on the river, the boats are waking slow
C          G           F         C
A day in a cafe and nowhere else to go

[Chorus]
Am        F
Down by the Harbor at dawn
C         G
Am I dreaming, or are you gone

Bridge:
F    G    Am
Baby come back
"""

LYRICS = [
    "Morning on the river, the boats are waking slow",
    "A day in a cafe and nowhere else to go",
    "Down by the Harbor at dawn",
    "Am I dreaming, or are you gone",
    "Baby come back",
]


def test_pasted_song():
    doc = parse(SONG)
    assert [b.text for b in doc.blocks if isinstance(b, SectionTitle)] == [
        "Verse 1", "Chorus", "Bridge"]
    assert [b.text for b in doc.blocks
            if isinstance(b, TextLine) and not b.blank] == LYRICS
    chords = [[bar.main.raw for bar in b.bars]
              for b in doc.blocks if isinstance(b, ChordRow)]
    assert chords == [["C", "G", "Am", "F"], ["C", "G", "F", "C"],
                      ["Am", "F"], ["C", "G"], ["F", "G", "Am"]]
    assert [(w.line, w.code) for w in doc.warnings] == [
        (n, "lyric_line") for n in (3, 5, 9, 11, 15)]


def test_transposing_a_pasted_song_leaves_words_alone():
    moved = transpose_source(SONG, 2)
    for before, after in zip(SONG.splitlines(), moved.splitlines()):
        if before in LYRICS or before.endswith((":", "]")):
            assert after == before
    assert "D          A           Bm        G" in moved
    assert "G    A    Bm" in moved


def test_pasted_song_highlighting():
    spans = api.tokens(SONG)["spans"]
    kinds = {n: {s["type"] for s in spans if s["line"] == n}
             for n in (1, 3, 15)}
    assert kinds == {1: {"section_title"}, 3: {"text_line"},
                     15: {"text_line"}}


@pytest.mark.parametrize("line", [
    "A", "Am", "C G Am F", "D.S. al Coda", "To Coda", "N.C.", "fine",
    "C Gmaj8 Amm F", "Gmaj8 Amm", "1 4 5 1", "a d e a", "( Am G ) x2",
    "C G play very softly now", "C G # play it twice softly now",
    "| go now | C |", "[D]", "[#]",
])
def test_chart_lines_stay_chart_lines(line):
    assert line_kind(line) == ("chords", "")


@pytest.mark.parametrize("line", [
    "A day in a cafe", "Am I dreaming", "Baby come back",
    "I'm comin' home tonight", "Über den Wölken", "Je t'aime à la folie",
    "Hold me now (hold me now)",
])
def test_prose_is_lyrics(line):
    assert line_kind(line) == ("lyrics", "")


def test_lines_inside_an_open_repeat_are_chords():
    source = "( C G\nbaby come back )\n"
    assert not [b for b in parse(source).blocks if isinstance(b, TextLine)]
    assert transpose_source(source, 2) != source
