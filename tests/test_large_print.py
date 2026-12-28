"""Large print: the ``L`` and ``XL`` font-size presets."""

from __future__ import annotations

from pathlib import Path

import pytest

from chordc import Settings, check_layout
from chordc.cli import _build_parser
from chordc.compile import compile_source
from chordc.testing import prim_bbox

ROOT = Path(__file__).resolve().parents[1]
CHARTS = sorted((ROOT / "examples").rglob("*.txt"))
SONG = "---\ntitle: Song\nartist: Band\n---\n: Verse\n- words\nC F G C\n"


def _sizes(size: str) -> dict:
    """Printed size per role, and the pitch between two chord rows."""
    _lay, result = compile_source(SONG + "C F G C\n",
                                  Settings(font_size=size))
    prims = result.pages[0].prims
    out = {p.meta.get("role"): p.size for p in prims if p.kind == "text"}
    out["text"] = next(p.size for p in prims if p.text == "words")
    out["pitch"] = result.rows[1].top - result.rows[0].top
    return out


def test_everything_grows_from_m_to_l_to_xl():
    m, large, xl = (_sizes(s) for s in ("M", "L", "XL"))
    for what in ("chord", "text", "title", "artist", "section", "pitch"):
        assert m[what] < large[what] < xl[what], what


@pytest.mark.parametrize("size", ("L", "XL"))
@pytest.mark.parametrize("path", CHARTS, ids=lambda p: p.stem)
def test_example_charts_stay_clean_in_large_print(path: Path, size: str):
    for orientation in ("portrait", "landscape"):
        settings = Settings(font_size=size, orientation=orientation)
        _lay, result = compile_source(path.read_text("utf-8"), settings)
        check_layout(result, settings=settings)


@pytest.mark.parametrize("rows, expected", [
    (12, "XL"), (14, "L"), (18, "M"), (40, "XS")])
def test_one_page_steps_down_from_xl(rows, expected):
    lay, _result = compile_source("C F G C\n" * rows,
                                  Settings(font_size="XL"), one_page=True)
    assert lay.s.font_size == expected


@pytest.mark.parametrize("source", [
    ".. C G Am F\n",                                    # inline diagrams
    "1. C. G7. 2. F#m7b5. Bm7b5.\n",                    # under an ending
])
def test_large_print_diagrams_stay_above_their_chords(source):
    settings = Settings(font_size="XL")
    _lay, result = compile_source(source, settings)
    prims = result.pages[0].prims
    grids = [prim_bbox(p, settings) for p in prims
             if p.meta.get("role") == "diagram"]
    chord_top = min(p.y - 0.72 * p.size for p in prims
                    if p.meta.get("role") == "chord")
    assert grids and max(box[3] for box in grids) < chord_top


@pytest.mark.parametrize("size", ("L", "XL"))
def test_large_print_end_texts_clear_the_text_line_above(size):
    settings = Settings(font_size=size)
    _lay, result = compile_source(
        "- A sign after a bar belongs to that bar.\nD A To Coda G A D.C.\n",
        settings)
    check_layout(result, settings=settings)


def test_cli_accepts_the_large_sizes():
    for size in ("L", "XL"):
        args = _build_parser().parse_args(["song.txt", "--font-size", size])
        assert args.font_size == size


def test_large_print_keeps_key_and_title_whole():
    source = ("---\ntitle: A Rather Long Song Title About The Harbour At "
              "Night\nartist: The Paper Moorings\n---\n[Ebm]\n<Ebm Abm Bb7 Ebm\n")
    settings = Settings(font_size="XL")
    _lay, result = compile_source(source, settings)
    prims = result.pages[0].prims
    texts = [p.text for p in prims if p.kind == "text"]
    assert "[Ebm]" in texts                  # not cut to "[Eb…"
    assert any(t.endswith("At Night") for t in texts)
    key = prim_bbox(next(p for p in prims if p.text == "[Ebm]"), settings)
    push = prim_bbox(next(p for p in prims if p.meta.get("role") == "push"),
                     settings)
    assert key[3] <= push[1] or push[3] <= key[1]
