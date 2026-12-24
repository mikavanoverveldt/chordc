"""``&part`` lines print only for the chosen player (SPEC 1.4a)."""

import pytest

from chordc import api
from chordc.cli import main
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.parser import parse
from chordc.transpose import transpose_source

CHART = """G C
- shared words

&drums half-time feel
&Keys,bass pad on [G]
( C D
&drums crash
Em G ) x2
"""


def _texts(source, **options):
    _lay, result = compile_source(source, Settings(), **options)
    assert not result.warnings
    return [p.text for page in result.pages for p in page.prims
            if p.kind == "text" and p.meta.get("role") != "footer_page"]


def _prims(source):
    _lay, result = compile_source(source, Settings())
    return [(p.kind, p.text, p.x, p.y) for page in result.pages
            for p in page.prims]


def test_without_a_part_the_lines_leave_no_trace():
    plain = "".join(line + "\n" for line in CHART.splitlines()
                    if not line.startswith("&"))
    assert _prims(CHART) == _prims(plain)


@pytest.mark.parametrize("part, shown, hidden", [
    ("drums", ["Drums", "half-time feel", "crash"], ["pad on G"]),
    ("BASS", ["pad on G"], ["half-time feel", "crash"]),
    ("keys,drums", ["Keys, Drums", "pad on G", "crash"], []),
    ("all", ["All parts", "Drums: half-time feel", "Keys, Bass: pad on G"], []),
])
def test_chosen_part(part, shown, hidden):
    texts = _texts(CHART, part=part)
    assert set(shown) <= set(texts)
    assert not set(hidden) & set(texts)


def test_header_keeps_the_kicker_and_cue_stays_a_text_line():
    texts = _texts("---\nkicker: Sunday\n---\n&drums out\nC\n", part="drums")
    assert "Drums \u00b7 Sunday" in texts and "out" in texts
    # a one-word cue is never read as a chord line
    assert len([b for b in parse("&drums Bb\nC\n", part="drums").blocks
                if hasattr(b, "bars")]) == 1


def test_colon_and_all_lines():
    assert "brushes" not in _texts("&drums: brushes\nC\n")
    texts = _texts("&drums: brushes\n&all tacet\nC\n", part="drums")
    assert "brushes" in texts and "tacet" in texts


def test_transposing_moves_only_marked_notes():
    out = transpose_source("&bass add a D, walk to [C]\nC\n", 2)
    assert out == "&bass add a D, walk to [D]\nD\n"
    assert "pad on A" in _texts(CHART, part="keys", transpose=2)


def test_cli_api_and_highlighting(tmp_path, capsys):
    chart = tmp_path / "a.txt"
    chart.write_text(CHART, encoding="utf-8")
    assert main([str(chart), "--part", "drums", "-o",
                 str(tmp_path / "a.pdf")]) == 0
    assert main([str(chart), "--part", "lead vox", "-o",
                 str(tmp_path / "b.pdf")]) != 0
    assert "part must be" in capsys.readouterr().err
    assert "half-time feel" in str(api.compile(CHART, {"part": "drums"}))
    spans = api.tokens("&drums half-time feel\n")["spans"]
    assert [(s["type"], s["text"]) for s in spans] == [
        ("marker", "&drums"), ("text_line", "half-time feel")]
