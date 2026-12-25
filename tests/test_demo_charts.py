"""The demo charts in ``examples/demo/`` compile cleanly with their options."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from chordc import Settings, check_layout
from chordc.compile import RenderOptions, compile_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from corpus_options import options_for, split_options  # noqa: E402

CHARTS = sorted((ROOT / "examples" / "demo").glob("*.txt"))


def test_there_are_at_most_five_demos():
    assert 0 < len(CHARTS) <= 5, [p.name for p in CHARTS]


@pytest.mark.parametrize("path", CHARTS, ids=lambda p: p.stem)
@pytest.mark.parametrize("size", ("M", "S", "XS"))
def test_demo_chart_is_clean_and_lays_out(path: Path, size: str):
    text = path.read_text("utf-8")
    extra_settings, extra_render = split_options(options_for(text))
    settings = Settings(font_size=size, **extra_settings)
    _lay, result = compile_source(text, settings, RenderOptions(**extra_render))
    assert [w.message for w in result.warnings] == []
    check_layout(result, settings=settings)
