"""``{Em7_A7}`` alternate changes above a bar."""

import pytest

from chordc.api import tokens
from chordc.config import Settings
from chordc.layout import layout
from chordc.parser import ChordRow, parse
from chordc.testing import check_layout, prim_bbox
from chordc.transpose import transpose_source


def bars(doc):
    return [b for row in doc.blocks if isinstance(row, ChordRow)
            for b in row.bars]


def alternates(text, settings=None, **options):
    result = layout(parse(text), settings, **options)
    check_layout(result, settings=settings)
    return [p for page in result.pages for p in page.prims
            if p.meta.get("role") == "alternate"]


def test_attaches_to_the_bar_before_or_after_a_leading_brace():
    doc = parse("{G} Cmaj7 {Em7 A7} Dm7_G7{Db7_C/E}\n{F}\n")
    assert not doc.warnings
    assert [[c.text() for c in b.alternate] for b in bars(doc)] == [
        ["G", "Em7", "A7"], ["Db7", "C/E", "F"]]
    assert [len(b.items) for b in bars(doc)] == [1, 2]


@pytest.mark.parametrize("line, message", [
    ("C {Em7 A7", "missing closing '}'"),
    ("C Em7}", "unmatched '}'"),
    ("C {Em7 fine}", "only chords"),
    ("C {}", "no chords"),
    ("{Em7}", "no bar"),
])
def test_mistakes_warn(line, message):
    doc = parse(line + "\n")
    assert any(message in w.message for w in doc.warnings), doc.warnings


def test_printed_chords_follow_transpose_and_notation():
    text = "Cmaj7 {Em7_A7/C#}\n"
    assert [p.text for p in alternates(text)] == ["(Em7 A7/C#)"]
    assert alternates(text, transpose=1)[0].text == "(Fm7 A#7/D)"
    assert alternates(text, Settings(minor_style="dash"))[0].text == \
        "(E-7 A7/C#)"
    assert alternates(text, nns=True, key="C")[0].text.startswith("(3")


def test_sits_inside_its_bar_above_the_chord_and_under_the_volta():
    text = "( C 1. F {Dm7b5_G7b9_Cmaj7_A7/C#_D7_G13} 2. G ) Am\n"
    result = layout(parse(text))
    check_layout(result)
    prims = result.pages[0].prims
    (alt,) = [p for p in prims if p.meta.get("role") == "alternate"]
    x0, y0, x1, y1 = prim_bbox(alt)
    bar_x0, bar_x1 = result.rows[0].bars[1]
    assert bar_x0 <= x0 and x1 <= bar_x1
    chord = next(p for p in prims if p.text == "F")
    assert y1 <= prim_bbox(chord)[1]
    one = next(p for p in prims if p.text == "1.")
    assert one.y < y0


def test_unused_feature_leaves_the_layout_alone():
    plain = layout(parse("C G Am F\n")).pages[0].prims
    with_alt = layout(parse("C G {Db7} Am F\n")).pages[0].prims
    assert [p.text for p in with_alt if p.meta.get("role") == "chord"] == \
        [p.text for p in plain if p.meta.get("role") == "chord"]


def test_source_transpose_and_highlighting():
    assert transpose_source("C {Em7_A7}{Bb7(b9)} # {A}\n", 2) == \
        "D {F#m7_B7}{C7(b9)} # {A}\n"
    spans = tokens("C {Em7_A7}\n")["spans"]
    assert [s["text"] for s in spans if s["type"] == "chord"] == [
        "C", "Em7", "A7"]
    assert not [s for s in spans if s["type"] == "unknown"]


@pytest.mark.parametrize("text, line", [
    ("C\n\n{E}\n", 3),      # braces on their own line
    ("C {E}\n%1\n", 1),     # a reprinted bar points at the braces it copies
])
def test_source_span_names_the_line_of_the_braces(text, line):
    assert alternates(text)[-1].meta["src"]["line"] == line
