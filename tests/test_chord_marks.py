"""Generic ``!marks`` (SPEC 1.1), proved with a test-only mark."""

import pytest

from chordc import Settings, check_layout
from chordc.api import tokens
from chordc.layout import Layout
from chordc.marks import DRAW
from chordc.parser import line_kind, parse
from chordc.transpose import transpose_source


def _probe(row):
    """A word above and below each ``!tm``, and a line while one is open."""
    for spot in row.spots:
        if spot.mark.name == "tm":
            x = spot.end if spot.mark.after else spot.x
            row.add("text", x, row.top - 3, text="up", size=12 * row.k,
                    font="body")
            row.add("text", x, row.bottom + 12, lane="below", text="down",
                    size=12 * row.k, font="body")
    if any(m.name == "tm" for m in row.before):
        row.add("line", row.left, row.bottom + 4, lane="below",
                x2=row.right, y2=row.bottom + 4)


@pytest.fixture
def probe(monkeypatch):
    monkeypatch.setitem(DRAW, "tm", _probe)


def _layout(source):
    result = Layout(parse(source), Settings()).run()
    check_layout(result, settings=Settings())
    return result


def _items(source):
    return [[(it.raw, [(m.name, m.arg, m.after) for m in it.marks])
             for it in bar.items]
            for row in parse(source).blocks for bar in row.bars]


def test_marks_sit_on_slots_and_are_not_bars():
    assert _items('!tm C Dm7 _ !tm"a b" G7 !"hi" F !< !>\n') == [
        [("C", [("tm", "", False)])],
        [("Dm7", []), ("G7", [("tm", "a b", False)])],
        [("F", [("text", "hi", False), ("<", "", True), (">", "", True)])],
    ]


def test_mark_splits_from_glue_and_keeps_it():
    assert _items("Dm7_!tm G7\n") == [
        [("Dm7", []), ("G7", [("tm", "", False)])]]


def test_reprint_copies_and_a_lone_mark_waits():
    assert _items("C !tm D %2\n!x\nE\n!y\n") == [
        [("C", [])], [("D", [("tm", "", False)])],
        [("C", [])], [("D", [("tm", "", False)])],
        [("E", [("x", "", False), ("y", "", True)])],
    ]


def test_source_position_survives_repeat_shorthand_and_line_joins():
    doc = parse('|: C !tm D\n  !tm"to coda" E :|\n')
    found = [(m.arg, m.line, m.col) for row in doc.blocks for bar in row.bars
             for it in bar.items for m in it.marks]
    assert found == [("", 1, 6), ("to coda", 2, 3)]


def test_unknown_mark_warns_and_prints_nothing(probe):
    doc = parse("!tmm C D\n")
    assert [(w.code, w.message) for w in doc.warnings] == [
        ("unknown_mark", "unknown mark !tmm; did you mean !tm?")]
    plain = _layout("C D\n").pages[0].prims
    marked = _layout("!nothing C D\n").pages[0].prims
    assert [(p.kind, p.text, p.x, p.y) for p in marked] == [
        (p.kind, p.text, p.x, p.y) for p in plain]


def test_lanes_grow_the_row_only_when_used(probe):
    heights = [r.bottom - r.top for r in _layout("C D\nC D\n").rows]
    used = _layout("C !tm D\nC D\n")
    assert used.rows[0].bottom - used.rows[0].top > heights[0]
    # the second row draws the span still open, and grows for that too
    assert used.rows[1].bottom - used.rows[1].top > heights[1]
    texts = [p.text for p in used.pages[0].prims if p.meta.get("role") == "mark"]
    assert texts[:2] == ["up", "down"]


def test_above_lane_stacks_with_voltas_and_annotations(probe):
    # check_layout in _layout fails on any overlapping text
    _layout('= Verse\n( 1. !tm C "softly now" D.C. ) 2. !tm <D fermata\n'
            '!tm Em "x" !tm F\n' * 3)


def test_marks_are_left_alone_by_transpose_detection_and_highlighting():
    source = '!a C !<D !"C G" !box"D" E\n'
    assert transpose_source(source, 2) == '!a D !<E !"C G" !box"D" F#\n'
    assert line_kind("!breath then we sing along") == ("chords", "")
    assert line_kind("Stop! now we sing along") == ("lyrics", "")
    assert [s["text"] for s in tokens(source)["spans"]
            if s["type"] == "mark"] == ["!a", "!<", '!"C G"', '!box"D"']


def test_above_lane_clears_nav_markers_at_the_row_start(probe):
    _layout("!tm D.C. r4\ncoda !tm C\nfine !tm C\n2. !tm C\n")


def test_later_and_before_span_rows_and_empty_text_is_skipped(monkeypatch):
    seen = []

    def draw(row):
        seen.append(([m.name for m in row.before],
                     [s.mark.name for s in row.spots],
                     [m.name for m in row.later]))
        row.add("text", row.left, row.top - 3)

    for name in ("a", "b"):
        monkeypatch.setitem(DRAW, name, draw)
    _layout("!a C D\nE\n!b F\n")     # rows are drawn more than once
    rows = [r for i, r in enumerate(seen) if r not in seen[:i]]
    assert rows == [([], ["a"], ["b"]), (["a"], [], ["b"]),
                    (["a"], ["b"], [])]

