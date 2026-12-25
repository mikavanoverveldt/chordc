"""Every box in the preview map leads back to exactly what was typed."""
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.parser import parse
from chordc.web.service import EditorService

CHART = '''---
title: Lantern Road
---
: Verse  softly
<= Vamp
|: C  Am7 "hold back" :| 4x
- walk me home    under the [D] lamps
(D G<>
  %2 Em) x3
[A]
F  G  D.C. al fine
'''


def sheet(tmp_path, source=CHART, **options):
    return EditorService(tmp_path).compile_payload(source, options)


def picked(payload):
    """``(line, text)`` of every spot, checked against its columns."""
    lines = CHART.splitlines()
    for spot in payload["spots"]:
        start = spot["col"] - 1
        assert lines[spot["line"] - 1][start:start + spot["length"]] == spot["text"]
        assert spot["x1"] > spot["x0"] and spot["y1"] > spot["y0"]
    return {(spot["line"], spot["text"]) for spot in payload["spots"]}


def test_chords_text_and_labels_select_their_source(tmp_path):
    assert picked(sheet(tmp_path)) == {
        (2, "Lantern Road"), (4, "Verse"), (4, "softly"), (5, "Vamp"),
        (6, "C"), (6, "Am7"), (6, "hold back"), (6, "4x"),
        (7, "walk me home"), (7, "under the [D] lamps"),
        (8, "D"), (8, "G"), (8, "<>"),
        (9, "%2"), (9, "Em"), (9, "x3"),
        (10, "A"), (11, "F"), (11, "G"), (11, "D.C. al fine")}


def test_the_map_follows_the_source_through_a_transpose(tmp_path):
    """The sheet prints other chords; the selection is still what was typed."""
    assert picked(sheet(tmp_path, transpose=2)) == picked(sheet(tmp_path))


def test_every_drawn_line_can_be_marked(tmp_path):
    rows = sheet(tmp_path)["rows"]
    marked = [line for row in rows for line in [row["line"], *row.get("lines", [])]]
    # float and key lines share the chord row they sit beside
    assert sorted(marked) == [2, 4, 5, 6, 7, 8, 9, 10, 11]
    beside = {line: row["line"] for row in rows for line in row.get("lines", [])}
    assert beside == {5: 6, 10: 11}


def test_positions_count_like_the_browser(tmp_path):
    spot = sheet(tmp_path, "- \U0001F3B8 solo  here\n")["spots"][-1]
    assert (spot["text"], spot["col"]) == ("here", 12)


def test_bar_repeat_signs_and_continuation_lines_keep_positions():
    """``|:`` is two characters, and a joined line keeps its own number."""
    source = "|: C :| G\n(D\n  Em)\n"
    items = [(bar.line, bar.main.col_start)
             for block in parse(source).blocks for bar in block.bars]
    assert items == [(1, 4), (1, 9), (2, 2), (3, 3)]
    _layout, result = compile_source(source, Settings())
    assert [row.src["line"] for row in result.rows] == [1, 2, 3]


def test_title_and_artist_share_one_row(tmp_path):
    """Two full-width rows on top of each other would tint the header twice."""
    rows = sheet(tmp_path, "---\ntitle: A\nartist: B\n---\nC\n")["rows"]
    assert [(row["line"], row.get("lines")) for row in rows[:1]] == [(2, [3])]
