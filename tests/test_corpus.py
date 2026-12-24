"""Realistic example corpus (Tier 2.6).

Sixteen complete charts under ``examples/corpus/``, each part of the M/S/XS
layout sweep.  The charts document compile options in a ``# chordc: {...}``
comment (German note reading, `--nns`, landscape); this test compiles each
chart with its declared options, so the same files drive the CLI examples and
the layout tests.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from chordc import Settings, check_layout
from chordc.compile import RenderOptions, compile_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from corpus_options import options_for, split_options  # noqa: E402

CORPUS = ROOT / "examples" / "corpus"
CHARTS = sorted(CORPUS.glob("*.txt"))
SIZES = ("M", "S", "XS")


def _compile(path: Path, size: str = "M"):
    text = path.read_text("utf-8")
    extra_settings, extra_render = split_options(options_for(text))
    settings = Settings(font_size=size, **extra_settings)
    options = RenderOptions(**extra_render) if extra_render else None
    lay, result = compile_source(text, settings, options)
    return lay, result, settings


def test_corpus_has_at_least_fifteen_charts():
    assert len(CHARTS) >= 15, [p.name for p in CHARTS]


@pytest.mark.parametrize("path", CHARTS, ids=lambda p: p.stem)
@pytest.mark.parametrize("size", SIZES)
def test_every_corpus_chart_is_clean_and_lays_out(path: Path, size: str):
    _lay, result, settings = _compile(path, size)
    assert [w.message for w in result.warnings] == []
    check_layout(result, settings=settings)
    assert result.pages


@pytest.mark.parametrize("path", CHARTS, ids=lambda p: p.stem)
def test_every_corpus_chart_declares_title_and_date(path: Path):
    text = path.read_text("utf-8")
    assert text.startswith("---\n"), f"{path.name} needs front matter"
    head = text.split("---", 2)[1]
    assert "title:" in head and "date:" in head


def test_corpus_covers_the_required_features():
    bodies = {path.name: path.read_text("utf-8") for path in CHARTS}
    joined = "\n".join(bodies.values())
    features = {
        "split bars": "_" in joined,
        "annotations": '"' in joined,
        "lyrics/text lines": any(line.startswith("-") for line in
                                 joined.splitlines()),
        "columns": any(line.startswith("-") and "  " in line
                       for line in joined.splitlines()),
        "literal spacing": any(line.startswith(";") for line in
                               joined.splitlines()),
        "repeat groups": "(" in joined and ")" in joined,
        "volta": "\n1. " in joined,
        "simile": "%" in joined,
        "navigation": any(tok in joined for tok in
                          ("D.S.", "D.C.", "fine", "To Coda")),
        "no-chord": "NC" in joined or "N.C." in joined,
        "optional chord": "Em?" in joined,
        "rests": any(tok in joined for tok in (" r1", " r2", " r4")),
        "time signature": "3:4" in joined,
        "tabs": "TAB" in joined,
        "rulers": any(tok in joined for tok in
                      ("RULER", "SOLID", "DASHED", "DOTTED")),
        "colours": "P1 " in joined or "p1 " in joined,
        "double bar": "||" in joined,
        "push/tie/stroke": any(tok in joined for tok in ("<<", "^", ",,")),
        "diamond/fermata": "diamond" in joined or "fermata" in joined,
        "capo": "capo:" in joined,
        "page break": any(line.strip() == "+" or line.startswith("+ ")
                          for line in joined.splitlines()),
        "landscape": '"orientation"' in joined and '"landscape"' in joined,
        "german notes": "german" in joined,
        "lowercase minor": ('"minor_style": "lower"' in joined
                            and " am " in joined),
        "nns": '"nns": true' in joined,
    }
    missing = [name for name, present in features.items() if not present]
    assert not missing, f"corpus does not cover: {missing}"


def test_pop_chart_has_at_least_forty_bars():
    from chordc.parser import ChordRow, parse

    path = CORPUS / "03-pop-anthem.txt"
    text = path.read_text("utf-8")
    extra_settings, _render = split_options(options_for(text))
    doc = parse(text, german=Settings(**extra_settings).german_read())
    bars = sum(len(block.bars) for block in doc.blocks
               if isinstance(block, ChordRow))
    assert bars >= 40, bars
