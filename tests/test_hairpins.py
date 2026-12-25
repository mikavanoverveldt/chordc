"""Crescendo and diminuendo hairpins (``!<``, ``!>``, ``!end``)."""

from chordc import Settings, check_layout
from chordc.layout import Layout
from chordc.parser import parse

K = Settings().size()["chord"] / 34.0


def _wedges(source):
    """``(row, x0, x1, opening left, opening right)`` of every hairpin, the
    openings as fractions of a full one; and the x of every chord."""
    result = Layout(parse(source), Settings()).run()
    check_layout(result, settings=Settings())
    prims = [p for page in result.pages for p in page.prims]
    lines = [p for p in prims
             if p.meta.get("role") == "mark" and p.kind == "line"]
    wedges = [(a.meta["row"], a.x, a.x2,
               round((b.y - a.y) / (10 * K), 2),
               round((b.y2 - a.y2) / (10 * K), 2))
              for a, b in zip(lines[::2], lines[1::2])]
    return wedges, [p.x for p in prims if p.meta.get("role") == "chord"]


def _shapes(source):
    return [(row, left, right) for row, _, _, left, right
            in _wedges(source)[0]]


def test_runs_from_its_chord_to_just_before_end():
    (wedge,), x = _wedges("C !< D E !end F\n")
    _, x0, x1, left, right = wedge
    assert x0 == x[1] and x[2] < x1 < x[3]
    assert (left, right) == (0, 1)


def test_the_next_hairpin_takes_over():
    (up, down), x = _wedges("!< C D !> E F !end\n")
    assert up[3:] == (0, 1) and down[3:] == (1, 0)
    assert up[2] < down[1] == x[2] and down[2] > x[3]


def test_a_dynamic_ends_it_and_one_on_its_own_chord_does_not():
    (wedge,), x = _wedges("!p !< C D !f E F\n")
    assert x[0] < wedge[1] < x[1] and x[1] < wedge[2] < x[2]
    assert _shapes("!< !p C !ff D\n") == [(0, 0, 1)]
    (short,), x = _wedges("!< C !f\nD\n")          # trailing, after its chord
    assert short[1] == x[0] and short[0] == 0


def test_stays_ajar_where_a_row_breaks_it():
    assert _shapes("!< C D\nE F\nG A\n") == [
        (0, 0, 0.67), (1, 0.33, 0.67), (2, 0.33, 1)]
    assert _shapes("!> C D\nE F\n") == [(0, 1, 0.33), (1, 0.67, 0)]


def test_a_stop_at_the_start_of_a_row_closes_the_row_above():
    for stop in ("!end G A", "!end\nG A", "!f G A"):
        assert _shapes("!> C D\n" + stop + "\nB C\n") == [(0, 1, 0)]


def test_ends_with_its_section():
    for title in (": Verse", "= Verse", "+ Verse", "<= Verse"):
        assert _shapes(f"!> C D\nE F\n{title}\nG A\n") == [
            (0, 1, 0.33), (1, 0.67, 0)], title
    assert _shapes("!> C D\n<= Box\nE F\n") == [(0, 1, 0)]


def test_a_trailing_opener_starts_on_the_next_row():
    assert _shapes("C D !<\nE F\n") == [(1, 0, 1)]
    assert _shapes("C D !<\n") == []


def test_reprints_and_stray_end():
    assert not parse("!< C !end D %2\n").warnings
    assert len(_wedges("!< C !end D %2\n")[0]) == 2
    assert _wedges("C !end D\n")[0] == []
