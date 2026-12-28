"""Band cues: ``!fill !build !break !hits`` and ``!"text"`` (SPEC 1.1)."""

import pytest

from chordc import Settings, check_layout, parse
from chordc.compile import compile_source


def _cues(source, **settings):
    s = Settings(**settings)
    result = compile_source(source, s)[1]
    check_layout(result, settings=s)
    assert not result.warnings
    prims = [p for page in result.pages for p in page.prims]
    marks = [p for p in prims if p.meta.get("role") == "mark"]
    return (prims, [p for p in marks if p.kind == "text"],
            [p for p in marks if p.kind == "rect"])


def _barlines(prims):
    return [p for p in prims if p.meta.get("role") == "barline"]


def test_each_cue_is_boxed_above_its_bar():
    prims, texts, boxes = _cues(
        '!fill C !build G !break"2 bars" Am !hits F\n!"drums out" C G\n')
    assert [t.text for t in texts] == [
        "FILL", "BUILD", "BREAK 2 bars", "HITS", "drums out"]
    assert len(boxes) == len(texts)
    assert all(t.font == "section_bold" for t in texts)
    top = min(p.y for p in _barlines(prims) if p.meta.get("row") == 0)
    assert all(b.y + b.height < top for b in boxes[:4])
    assert [b.x for b in boxes] == sorted(b.x for b in boxes[:4]) + [boxes[4].x]


@pytest.mark.parametrize("size", ["M", "XS"])
def test_crowded_cues_stay_apart_and_inside_the_row(size):
    _prims, _texts, boxes = _cues(
        '!fill !build !"everybody stop and count to four, then in" C_!hits G '
        'Am F !break !"a very long cue that has to fit at the line end"\n',
        font_size=size)
    assert len(boxes) == 6
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert (a.x + a.width <= b.x or b.x + b.width <= a.x
                    or a.y + a.height <= b.y or b.y + b.height <= a.y)


def test_cue_text_follows_transposition_and_empty_text_draws_nothing():
    s = Settings()
    result = compile_source('!"vamp on [C]" C !"" G\n', s, transpose=2)[1]
    marks = [p for page in result.pages for p in page.prims
             if p.meta.get("role") == "mark"]
    assert [p.text for p in marks if p.kind == "text"] == ["vamp on D"]
    assert len(marks) == 2


@pytest.mark.parametrize("source", [
    "( C D !fill ) G",
    "1. C D !fill 2. G",
])
def test_cue_before_a_repeat_close_stays_inside_it(source):
    bars = [bar for block in parse(source).blocks
            for bar in getattr(block, "bars", [])]
    assert [bool(bar.items[0].marks) for bar in bars] == [False, True, False]
