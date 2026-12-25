"""``!rhythm"…"``: slash notation under a bar (SPEC 1.1)."""

import pytest

from chordc import Settings, check_layout
from chordc.layout import Layout
from chordc.parser import parse
from chordc.testing import prim_bbox
from chordc.transpose import transpose_source


def _warnings(source):
    return [(w.line, w.message) for w in parse(source).warnings]


def _layout(source, **settings):
    s = Settings(**settings)
    result = Layout(parse(source), s).run()
    check_layout(result, settings=s)
    return result


def _drawn(result, what):
    return [p for page in result.pages for p in page.prims
            if p.meta.get("rhythm") == what]


def _bars(source):
    return [[m.arg for it in bar.items for m in it.marks]
            for row in parse(source).blocks for bar in row.bars]


def test_it_belongs_to_the_chord_before_it_or_the_next_at_line_start():
    assert _bars('C !rhythm"1" D !rhythm"2 2"\n') == [["1"], ["2 2"]]
    assert _bars('!rhythm"1" C D\n') == [["1"], []]
    assert _bars('C\n!rhythm"1"\nD\n') == [[], ["1"]]


def test_full_bars_do_not_warn():
    assert not _warnings(
        'C !rhythm"8 8 4 r4 4" D !rhythm"4. 8~ 2" E !rhythm"r1"\n'
        'Am !rhythm"4 4" _ G !rhythm"2"\n'
        '6:8 A !rhythm"8 8 8 4." B !rhythm"2."\n'
        'C !rhythm"r1" 4:4 D !rhythm"16 16 8 4 2"\n')
    assert not _warnings('---\ntime: 3/4\n---\nC !rhythm"4 4 4"\n')


def test_a_wrong_count_warns_with_the_meter_in_force():
    assert _warnings('C !rhythm"8 8 4 r4 4." D !rhythm"4 4"\n') == [
        (1, "!rhythm fills 4.5 of 4 beats in 4/4"),
        (1, "!rhythm fills 2 of 4 beats in 4/4")]
    # a time signature holds until the next one, across lines
    assert _warnings('3:4 C D\nE !rhythm"1"\n') == [
        (2, "!rhythm fills 4 of 3 beats in 3/4")]


def test_typos_are_named_once_even_when_reprinted():
    assert _warnings('C !rhythm"4 4 5 4 4" %1 %1\n') == [
        (1, "!rhythm unknown value '5'")]
    assert _warnings('C !rhythm"4~ r4 2"\n') == [
        (1, "!rhythm a rest cannot be tied")]


def test_heads_sit_under_the_chords_in_time_order():
    result = _layout('C !rhythm"8 8 4 r4 4" D\n')
    heads = _drawn(result, "head")
    assert len(heads) == 4 and len(_drawn(result, "rest")) == 1
    xs = [prim_bbox(p)[0] for p in heads]
    assert xs == sorted(xs)
    chord = next(p for p in result.pages[0].prims if p.text == "C")
    assert all(prim_bbox(p)[1] > chord.y for p in heads)
    x0, x1 = result.rows[0].bars[0]
    assert x0 < xs[0] and prim_bbox(heads[-1])[2] < x1


def test_a_short_note_gets_room_without_shrinking_the_bar():
    tight = _layout('C !rhythm"r4 r8 r16 16 2" D E F\n')
    easy = _layout('C !rhythm"r4 r4 r2" D E F\n')
    flags = _drawn(tight, "flag")
    diamond = _drawn(tight, "head")[1]
    assert max(prim_bbox(f)[2] for f in flags) < prim_bbox(diamond)[0]

    def width(result):                  # of the first quarter rest
        x0, _y0, x1, _y1 = prim_bbox(_drawn(result, "rest")[0])
        return x1 - x0

    assert width(tight) == pytest.approx(width(easy))


@pytest.mark.parametrize("source, beams, flags", [
    ('C !rhythm"8 8 8 8 8 8 8 8"\n', 4, 0),           # by the beat
    ('C !rhythm"8 4 8 r8 8 4"\n', 0, 3),              # off-beat: flags
    ('C !rhythm"16 16 16 16 8. 16 2"\n', 2 + 2, 0),   # second beam and stub
    ('6:8 C !rhythm"8 8 8 8 8 8"\n', 2, 0),           # dotted beats
])
def test_beams_and_flags(source, beams, flags):
    result = _layout(source)
    assert len(_drawn(result, "beam")) == beams
    assert len(_drawn(result, "flag")) == flags


def test_a_tie_over_the_bar_line_reaches_the_next_note():
    result = _layout('C !rhythm"2 4 4~" D !rhythm"~4 4 2"\n')
    tie, = _drawn(result, "tie")
    x0, _y0, x1, _y1 = prim_bbox(tie)
    bar = result.rows[0].bars[1][0]
    assert x0 < bar < x1
    # to a bar on the next row: one half on each
    assert len(_drawn(_layout('C !rhythm"1~"\nD !rhythm"~1"\n'), "tie")) == 2
    # one ``~`` is enough there too
    assert len(_drawn(_layout('C !rhythm"1~"\nD !rhythm"1"\n'), "tie")) == 2
    assert _warnings('C !rhythm"1~"\nD !rhythm"r1"\n') == [
        (2, "!rhythm a rest cannot be tied")]


def test_an_absurd_bar_still_compiles():
    _layout('C !rhythm"%s"\n' % ("16 " * 400))


@pytest.mark.parametrize("size", ["M", "S", "XS"])
def test_a_long_chart_makes_room_and_pages(size):
    line = ('( C !rhythm"16 16 8 4 r4 4" D !rhythm"1" ) x2 '
            'Em "stop" !rhythm"4. 8 2~" G D.C.\n')
    result = _layout(line * 16, font_size=size)
    assert len(result.pages) > 1
    for p in _drawn(result, "head"):
        row = result.rows[p.meta["row"]]
        assert row.top <= prim_bbox(p)[3] <= row.bottom
    _layout('C !rhythm"%s" D E F G A B C\n' % ("16 " * 16),
            font_size=size, orientation="landscape")


def test_transposing_leaves_the_values_alone():
    assert transpose_source('C !rhythm"8 8 4~ 4 r4"\n', 2) == \
        'D !rhythm"8 8 4~ 4 r4"\n'
