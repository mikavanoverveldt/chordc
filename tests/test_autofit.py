"""Chord placement, shrinking and text wrapping."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from chordc import Settings, check_layout, layout, parse
from chordc.compile import compile_source
from chordc.fonts import place_parts, text_width

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from corpus_options import options_for, split_options  # noqa: E402

CHARTS = (sorted((ROOT / "examples").glob("*.txt"))
          + sorted((ROOT / "examples" / "corpus").glob("*.txt")))


def _chord_sizes(result):
    return [p.size for pg in result.pages for p in pg.prims
            if p.kind == "text" and p.meta.get("role") == "chord"
            and p.text != "N.C."]


@pytest.mark.parametrize("path", CHARTS, ids=lambda p: p.stem)
def test_corpus_chords_stay_inside_equal_cells(path: Path):
    text = path.read_text("utf-8")
    extra, _render = split_options(options_for(text))
    for size in ("M", "S", "XS"):
        settings = Settings(font_size=size, **extra)
        _layout, result = compile_source(text, settings)
        base = settings.size()["chord"]
        sizes = _chord_sizes(result)
        assert sizes, path.name
        assert max(sizes) <= base + 1e-6
        assert min(sizes) > 0
        for row in result.rows:
            widths = [b[1] - b[0] for b in row.bars]
            if widths:
                assert max(widths) - min(widths) < 1e-6, path.name
        check_layout(result, settings=settings)


def test_a_long_line_stays_one_row_up_to_16_bars():
    """More bars than bars_per_row just narrow the cells."""
    settings = Settings()
    result = layout(parse("C D E F G A B C\n"), settings)
    assert [len(row.bars) for row in result.rows] == [8]


def test_an_overfull_row_splits_into_full_width_chunks():
    settings = Settings()
    source = " ".join(["Dm7b5/Ab", "Cmaj7/Eb"] * 9) + "\n"
    result = layout(parse(source), settings)
    check_layout(result, settings=settings)
    base = settings.size()["chord"]
    assert len(result.rows) == 2
    assert [len(row.bars) for row in result.rows] == [16, 2]
    assert all(len(row.bars) == len(row.bar_sources) for row in result.rows)
    assert min(_chord_sizes(result)) < base
    assert not result.rows[0].repeat_continues
    row0 = [p.meta.get("kind") for p in result.pages[0].prims
            if p.meta.get("role") == "barline" and p.meta.get("row") == 0]
    row1 = [p.meta.get("kind") for p in result.pages[0].prims
            if p.meta.get("role") == "barline" and p.meta.get("row") == 1]
    assert set(row0) == set(row1) == {"single"}     # no final bar


def _chords(source: str, **settings):
    """``(x from the bar line, size, baseline)`` of every chord."""
    st = Settings(**settings)
    result = layout(parse(source), st)
    check_layout(result, settings=st)
    return [(p.x - p.meta["box"][0], p.size, p.y)
            for pg in result.pages for p in pg.prims
            if p.meta.get("role") == "chord"]


def test_chords_sit_between_weighted_spacers():
    """A single chord has 1 part of the free space before it and 6 after;
    split bars have equal gaps (chordsheet.com, features/14)."""
    xs = [c[0] for c in _chords("A A_B A_B_C_D A_*_C_D\n")]
    assert xs == pytest.approx([
        2 + 113 / 7, 34 + 1 / 3, 88 + 2 / 3, 13.8, 47.6, 76.4, 110.2,
        15.4, 73.2, 108.6])
    assert _chords("A\n", align="center")[0][0] == pytest.approx(58.5)
    assert _chords("A\n", align="right")[0][0] == pytest.approx(2 + 678 / 7)


def test_narrow_cells_centre_their_chords():
    """Seven or more cells in a row centre a left-aligned single chord."""
    assert _chords("F X X X X X X\n")[0][0] == pytest.approx(2 + 58 / 2)
    assert _chords("F X X X X X\n")[0][0] == pytest.approx(2 + 71 / 7)


def test_only_the_crowded_bar_shrinks_and_hangs_from_the_same_top():
    settings = Settings()
    base = settings.size()["chord"]
    first, crowded, last = _chords("C Cmaj7sus4add13/Bb G\n")
    assert first[1] == last[1] == base
    assert crowded[0] == pytest.approx(7.0)
    assert crowded[1] < base
    assert first[2] - crowded[2] == pytest.approx(1.05 * (base - crowded[1]))


def test_absurdly_narrow_bars_keep_chords_inside():
    source = " ".join(["Cmaj7_Dm7_Em7_Fmaj7_G7_Am7_Bm7b5_C/E"] * 16) + "\n"
    assert min(c[1] for c in _chords(source)) > 0


def test_time_signature_and_blank_slash_move_as_theirs():
    plain, signed = _chords("A 3:4 A\n")
    assert signed[0] - plain[0] == pytest.approx(6.0)
    # no upper chord: measured as a space, the "/" drawn 10 pt further right
    result = layout(parse("*/A\n"), Settings())
    part = next(p for p in result.pages[0].prims
                if p.meta.get("role") == "chord")
    placed = place_parts(part.parts, part.font, part.size, Settings())[0]
    assert placed[0][1] == pytest.approx(12.22, abs=0.01)


def test_a_lasting_colour_reaches_the_simile_sign():
    result = layout(parse("P2\nC %\n"), Settings())
    colours = {p.color for p in result.pages[0].prims
               if p.meta.get("role") in ("chord", "simile_slash",
                                         "simile_dot")}
    assert len(colours) == 1
    assert colours != {Settings().font_color}


def test_split_row_keeps_repeat_barlines_on_the_edges():
    settings = Settings()
    chord = "Dm7b5/Ab"
    source = "( " + " ".join([chord] * 18) + " ) x3\n"
    result = layout(parse(source), settings)
    check_layout(result, settings=settings)
    assert len(result.rows) == 2
    assert result.rows[0].repeat_open and result.rows[0].repeat_continues
    assert not result.rows[0].repeat_close
    assert result.rows[1].repeat_close
    assert not result.rows[1].repeat_open


def test_short_text_stays_on_one_line_and_long_text_wraps():
    settings = Settings()
    size = settings.size()["text"]
    staff = settings.page_size()[0] * 0.90714

    short = "a short lyric"
    assert text_width(short, "body", size, settings) < staff
    result = layout(parse("-" + short), settings)
    body = [p for p in result.pages[0].prims
            if p.kind == "text" and p.font == "body" and p.text]
    assert [p.text for p in body] == [short]

    long = "word " * 40
    assert text_width(long.strip(), "body", size, settings) > staff
    result = layout(parse("-" + long.strip()), settings)
    check_layout(result, settings=settings)
    body = [p for p in result.pages[0].prims
            if p.kind == "text" and p.font == "body" and p.text]
    assert len(body) > 1
    assert all(p.x >= 0 for p in body)


def _bar_bottoms(result):
    return [sorted({round(p.y + p.height, 1) for p in page.prims
                    if p.kind == "rect" and p.fill and p.width < 6
                    and p.height == 34.0}) for page in result.pages]


def _laid_out(source):
    lay, result = compile_source(source, Settings())
    check_layout(result)
    return lay, result


def test_plain_rows_use_the_default_pitch():
    lay, result = _laid_out("= A\nC G Am F\nC G Am F\n= B\nC G Am F\n")
    assert _bar_bottoms(result) == [[120.1, 182.7, 277.4]]


def test_long_chart_tightens_only_the_row_pitch():
    lay, result = _laid_out("= A\n" + "C G Am F\n" * 14)
    (bottoms,), pitch = _bar_bottoms(result), lay.m["row"]
    assert bottoms[0] == 120.1 and 39.8 < pitch < 60
    assert bottoms[-1] <= lay.bottom_limit
    # one step wider would not have fitted
    assert bottoms[-1] + 13 * 188 / 66 > lay.bottom_limit


def test_chart_that_cannot_fit_keeps_the_default_pitch():
    lay, result = _laid_out("C G Am F\n" * 30)
    assert len(result.pages) == 3 and lay.m["row"] == 188 / 3


def test_explicit_breaks_share_one_pitch():
    lay, result = _laid_out("C G Am F\n" * 3 + "+\n" + "C G Am F\n" * 15)
    first, second = _bar_bottoms(result)
    assert first[1] - first[0] == pytest.approx(second[1] - second[0], abs=.2)
    assert lay.m["row"] < 188 / 3


def test_marks_keep_clear_of_the_row_above_at_the_tightest_pitch():
    lay, result = _laid_out(
        "C G Am F\n" * 14 + "(C G 1. Am) 2. F\nC fermata G Am F\n")
    bottoms = _bar_bottoms(result)[0]
    assert len(result.pages) == 1
    assert bottoms[-2] - bottoms[-3] >= lay.m["row"] + 25   # the volta
