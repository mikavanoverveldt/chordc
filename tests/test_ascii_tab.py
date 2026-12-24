"""Pasted ASCII tab is drawn as a staff, not read as chords."""

from chordc import check_layout
from chordc.api import tokens
from chordc.layout import layout
from chordc.parser import ChordRow, parse
from chordc.tab import TabStaff
from chordc.transpose import transpose_source

GUITAR = """e|-----0-----|-----------|  x2
B|---1---1---|-----------|
G|-----------|--10h12----|
D|-2---------|-----------|
A|-----------|-----------|
E|-0---------|---------3-|
"""
BASS = "G|-----|\nD|-----|\nA|--3--|\nE|-----|\n"


def _staves(text):
    return [b for b in parse(text).blocks if isinstance(b, TabStaff)]


def test_six_and_four_lines_become_staves_without_warnings():
    doc = parse("C G\n" + GUITAR + "\n" + BASS + "Am F\n")
    assert not doc.warnings
    assert [type(b) for b in doc.blocks if not getattr(b, "blank", False)] \
        == [ChordRow, TabStaff, TabStaff, ChordRow]
    six, four = _staves(GUITAR + "\n" + BASS)
    assert (len(six.strings), six.note, len(four.strings)) == (6, "x2", 4)


def test_systems_without_a_blank_line_split_on_repeating_names():
    assert [len(s.strings) for s in _staves(BASS * 3)] == [4, 4, 4]
    assert [len(s.strings) for s in _staves(GUITAR * 2)] == [6, 6]


def test_other_line_counts_and_chord_rows_are_left_alone():
    assert not _staves("e|--0--|\nB|--1--|\n")
    assert not _staves("| C | G |\n" * 4)
    assert not _staves("|--  Am  --|\n" * 4)
    assert [s.note for s in _staves("e|--0-- x2\n" * 4)] == ["x2"]


def test_drawn_numbers_bar_lines_and_layout():
    result = layout(parse(": Riff\n" + GUITAR))
    check_layout(result)
    prims = result.pages[0].prims
    frets = [p.text for p in prims if p.meta.get("role") == "tab_fret"]
    assert sorted(frets) == sorted(["0", "1", "1", "10", "h", "12", "2", "0",
                                    "3"])
    assert sum(p.meta.get("role") == "tab_bar" for p in prims) == 3
    assert not any(p.meta.get("role") == "chord" for p in prims)


def test_long_tab_continues_on_a_second_staff_at_a_bar_line():
    line = "|" + "-5-------12----|" * 12
    staves = _staves("\n".join([line] * 4))
    assert len(staves) == 2
    assert staves[0].strings[0].endswith("|")
    assert staves[0].strings[0] + staves[1].strings[0][1:] == line
    check_layout(layout(parse("\n".join([line] * 4))))


def test_never_transposed_and_highlighted_as_tab():
    source = "C G\n" + GUITAR
    assert transpose_source(source, 2) == "D A\n" + GUITAR
    kinds = {s["line"]: s["type"] for s in tokens(source)["spans"]}
    assert [kinds[n] for n in range(2, 8)] == ["tab"] * 6


def test_tab_inside_a_repeat_group_keeps_the_group_whole():
    doc = parse("(C G\n" + BASS + "Am F)\n")
    assert not doc.warnings and len(_staves("(C G\n" + BASS + "Am F)\n")) == 1
