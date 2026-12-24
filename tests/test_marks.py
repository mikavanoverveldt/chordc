"""Marks above a chord row keep clear of each other (SPEC 5.3)."""

from pathlib import Path

import pytest

from chordc import Settings, check_layout
from chordc.compile import compile_source
from chordc.layout import Layout

CROWDED = [
    ">= Last time only\nC G Am F D.C.\n> soft\n( C G Am F ) x3 D.C.\n",
    "C G Am F\n( 1. <<Dm7 \"go\" G Am F )\n$ <C G Am F\nO <C G Am F\n",
    "- a line of text\n$ C G Am F\n= Verse\nD.S. C G Am F\n",
    "( C C 1. F#m7b5 \"long build up\" ) 2. C\n( C G A_B C_D_E_F ) 4x \"hits\"\n",
    "C \"quite a long annotation here\" F fermata G C\nBm7b5 \"x\"\n",
    "<= First A\nC G Am F\n<- half time feel\n3:4 ( C G Am F )\n",
    ".. C_G7_Am_F Dm_G C C\n= A\n<C D E F\n",
]
EXAMPLES = sorted(Path(__file__).parents[1].glob("examples/**/*.txt"))


def _compile(source, **settings):
    s = Settings(**settings)
    result = compile_source(source, s)[1]
    check_layout(result, settings=s)
    return result


@pytest.mark.parametrize("size", ["M", "S", "XS"])
@pytest.mark.parametrize("source", CROWDED)
def test_crowded_rows_do_not_overlap(source, size):
    _compile(source, font_size=size)


def test_estimated_row_height_is_the_drawn_height(monkeypatch):
    draw, estimate = Layout._draw_row, Layout._row_est_height
    heights = []

    def checked(self, row):
        monkeypatch.setattr(Layout, "_draw_row", draw)
        expected, y = estimate(self, row), self._y
        draw(self, row)
        heights.append((expected, self._y - y))
        monkeypatch.setattr(Layout, "_draw_row", checked)

    monkeypatch.setattr(Layout, "_draw_row", checked)
    for source in CROWDED + [p.read_text("utf-8") for p in EXAMPLES]:
        compile_source(source, Settings())
    assert heights
    assert all(a == pytest.approx(b) for a, b in heights)


def _prims(result, role):
    return [p for page in result.pages for p in page.prims
            if p.meta.get("role") == role]


def test_repeat_after_an_ended_volta_closes_and_counts():
    result = _compile("1. C G 2. Am F\n( C G Am F ) x3\n")
    assert [p.text for p in _prims(result, "repeat_times")] == ["x3"]
    assert len(result.rows[1].repeat_close) == 1


def test_narrow_annotation_is_lifted_not_broken_into_letters():
    result = _compile('C G Am F "last bar" D.C. al coda\n',
                      orientation="landscape", bars_per_row=8)
    assert [p.text for p in _prims(result, "annotation")] == ["last bar"]


def test_left_float_without_room_is_kept_whole_above_the_row():
    result = _compile("<- half time feel\nC G Am F\n")
    label, = _prims(result, "float")
    assert label.text == "half time feel"
    assert label.y < _prims(result, "barline")[0].y


def test_minor_key_change_and_minor_major_seventh():
    result = _compile("[F#m]\nC Am(maj7) G F\n")
    assert "[F#m]" in [p.text for p in result.pages[0].prims]
    assert not result.warnings and not _prims(result, "repeat_open")


def test_unsupported_title_characters_still_warn():
    result = compile_source("---\ntitle: \u6f22\n---\nC\n", Settings())[1]
    assert "unsupported" in result.warnings[0].message
