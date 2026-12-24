"""Paper size and orientation invariants."""

from __future__ import annotations

import re

import pytest

from chordc import Settings, check_layout
from chordc.compile import compile_source
from chordc.config import PAPER
from chordc.render_pdf import render_pdf_bytes

SOURCE = """---
title: Paper Test
artist: DeepCharter
key: G
date: 2026-10-20
---
: Verse
G C D G
Em C D G
: Chorus
C D Em C
G D G G
: Bridge
Am Em C D
Am Em D D
"""

PAPERS = ("a4", "letter", "legal")
ORIENTATIONS = ("portrait", "landscape")
CASES = tuple((paper, orient) for paper in PAPERS for orient in ORIENTATIONS)


def _expected_size(paper: str, orientation: str) -> tuple[float, float]:
    w, h = PAPER[paper]
    return (h, w) if orientation == "landscape" else (w, h)


def _compile(paper: str, orientation: str, size: str = "M"):
    settings = Settings(paper=paper, orientation=orientation, font_size=size)
    return settings, compile_source(SOURCE, settings)


@pytest.mark.parametrize("paper,orientation", CASES)
def test_page_dimensions_and_layout_match_the_paper(paper, orientation):
    settings, (layout, result) = _compile(paper, orientation)
    check_layout(result, settings=settings)
    assert len(result.pages) == 1
    assert (result.pages[0].width, result.pages[0].height) == pytest.approx(
        _expected_size(paper, orientation))


@pytest.mark.parametrize("paper,orientation", CASES)
def test_pdf_media_box_matches_the_paper(paper, orientation):
    settings, (layout, result) = _compile(paper, orientation)
    raw = render_pdf_bytes(result, settings, title=layout.title,
                           artist=layout.artist)
    match = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]",
                      raw)
    assert match, "PDF has no MediaBox"
    assert (float(match.group(1)), float(match.group(2))) == pytest.approx(
        _expected_size(paper, orientation))


@pytest.mark.parametrize("size", ("M", "S", "XS"))
def test_every_paper_is_clean_at_every_font_size(size):
    for paper, orientation in CASES:
        settings, (_layout, result) = _compile(paper, orientation, size)
        check_layout(result, settings=settings)
