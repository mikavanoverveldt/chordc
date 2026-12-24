"""Multi-bar rest ``R8``."""

from chordc import Settings, api, check_layout, layout, parse
from chordc.transpose import transpose_source


def _bars(source):
    doc = parse(source)
    return [b for row in doc.blocks for b in row.bars], doc.warnings


def _rests(source):
    return [[it.rest or it.chord.text() for it in b.items]
            for b in _bars(source)[0]]


def test_capital_r_is_a_bar_of_its_own_and_lowercase_stays_a_rest():
    assert _rests("C _ R8 _ G") == [["C"], ["R8"], ["G"]]
    assert _rests("r8 R1 R4_r4") == [["r8"], ["r1"], ["r4", "r4"]]
    bars, warnings = _bars("R8 3:4 C")
    assert [b.length for b in bars] == [8, 1] and not warnings
    assert bars[0].timesig is None and bars[1].timesig == "3:4"


def test_colour_marker_colours_the_rest_instead_of_reading_it_as_a_name():
    bars, warnings = _bars("p1 R16 C P2 R8")
    assert [b.items[0].color for b in bars] == ["p1", None, "p2"]
    assert not warnings


def test_reprint_counts_every_bar_of_the_rest():
    assert _rests("C R8 %3")[2:] == [["R3"]]
    assert _rests("C R2 %3")[2:] == [["C"], ["R2"]]
    assert _rests("R4 C %2")[2:] == [["r1"], ["C"]]
    assert "only 9 exist" in _bars("C R8 %12")[1][0].message


def test_bars_stay_inside_their_cell():
    source = ('|| R2 (R999 R4) x2 ( 6:8 R12 "solo" ) R8 fine\n'
              + "R128 C " * 8 + "\n1. R4 2. R8")
    for size in ("M", "S", "XS"):
        settings = Settings(font_size=size)
        result = layout(parse(source), settings)
        check_layout(result, settings=settings)
        prims = [p for page in result.pages for p in page.prims]
        beams = [p for p in prims
                 if p.meta.get("role") == "multirest" and p.kind == "rect"]
        lines = [p for p in prims if p.meta.get("role") == "barline"]
        assert len(beams) == 3 * 15
        for beam in beams:
            assert beam.width > 0
            assert not any(
                beam.x < line.x + line.width and line.x < beam.x + beam.width
                and abs(line.y - beam.y) < 30 for line in lines)


def test_transpose_and_highlighting_leave_it_alone():
    assert transpose_source("C R8 G\n", 2) == "D R8 A\n"
    spans = [(s["type"], s["text"]) for s in api.tokens("C R16 G")["spans"]]
    assert ("rest", "R16") in spans
