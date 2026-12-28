"""``!span"label"`` … ``!endspan`` brackets (SPEC 1.1)."""

from chordc import Settings, check_layout
from chordc.compile import compile_source
from chordc.parser import parse


def _plain(source):
    """``(chord, [span marks])`` of each chord, and the warnings."""
    doc = parse(source)
    chords = [(it.raw, [f"{m.name} {m.arg}".strip() for m in it.marks])
              for row in doc.blocks for bar in row.bars for it in bar.items]
    return ([c for c in chords if c[1]],
            [(w.line, w.message) for w in doc.warnings])


def _rows(source, **options):
    """Per visual row: its labels, and the hooks as ``"["`` / ``"]"``."""
    result = compile_source(source, Settings(), **options)[1]
    check_layout(result, settings=Settings())
    rows = [[[], ""] for _ in result.rows]
    marks = [p for page in result.pages for p in page.prims
             if p.meta.get("role") == "mark"]
    for p in sorted(marks, key=lambda p: (p.meta["row"], p.x)):
        row = rows[p.meta["row"]]
        if p.kind == "text":
            row[0].append(p.text)
        elif p.x == p.x2:           # a hook: where does its line go?
            flat = [q for q in marks if q.kind == "line" and q.y == q.y2 == p.y
                    and q.meta["row"] == p.meta["row"]]
            row[1] += "[" if any(q.x == p.x for q in flat) else "]"
    return [tuple(r) for r in rows]


def test_endspan_closes_after_the_chord_written_before_it():
    closed = [("C", ["span a"]), ("D", ["endspan"])]
    assert _plain('!span"a" C D !endspan E\n') == (closed, [])
    assert _plain('!span"a" C D\n!endspan\nE\n') == (closed, [])
    # a span written after the last chord of a line starts on the next one
    assert _plain('C !span"a"\nD !endspan\n') == (
        [("D", ["span a", "endspan"])], [])


def test_next_span_ends_the_open_one_and_mistakes_warn():
    assert _plain('!span"a" C D !span"b" E !endspan\n') == (
        [("C", ["span a"]), ("D", ["endspan"]),
         ("E", ["span b", "endspan"])], [])
    assert _plain('!span"a" C D\nE F\nG !endspan !endspan\n')[1] == [
        (3, "!endspan without !span")]
    assert _plain('!span"a" C D\nE F\n') == (
        [("C", ["span a"]), ("D", ["endspan"])],
        [(1, "!span without !endspan")])


def test_bracket_is_open_where_it_breaks_across_rows():
    assert _rows('C !span"solo" D\nE F\nG !endspan A\n') == [
        (["solo"], "["), (["(solo)"], ""), (["(solo)"], "]")]
    assert _rows('!span"a" C D !span"b" E !endspan\n') == [(["a", "b"], "[][]")]
    assert _rows("!span C D !endspan\n") == [([], "[]")]


def test_reprinted_opener_does_not_restart_the_bracket():
    assert _rows('!span"vamp" C D\n%2\nE !endspan\n') == [
        (["vamp"], "["), (["(vamp)"], ""), (["(vamp)"], "]")]


def test_bracket_stacks_clear_and_label_transposes():
    # check_layout in _rows fails on overlapping text or a label off its bar
    source = ('!span"solo on [C]" ( 1. C "softly now" G D.C. ) 2. F fermata\n'
              '!span"a very long label that cannot fit one bar" D !endspan\n')
    assert _rows(source, transpose=2)[0][0] == ["solo on D"]
