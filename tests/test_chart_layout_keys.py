"""Layout saved in the chart's front matter."""

from chordc import api, cli
from chordc.compile import RenderOptions, compile_source, compile_sources
from chordc.config import Settings
from chordc.render_html import render_html_fragment
from chordc.render_pdf import render_pdf_bytes

CHART = """---
title: Test
paper: Letter
orientation: landscape
font_size: xs
bars_per_row: 6
align: center
chord_font: Inter
text_font: bonanova
section_style: bold
---
: Verse
C G Am F
"""


def test_the_chart_beats_config_and_defaults():
    lay, result = compile_source(CHART, Settings(paper="a4", bars_per_row=2))
    assert not result.warnings
    assert (result.pages[0].width, result.pages[0].height) == (792.0, 612.0)
    s = lay.s
    assert (s.font_size, s.bars_per_row, s.align, s.chord_font, s.text_font,
            s.section_style) == ("XS", 6, "center", "Inter", "BonaNova", "bold")


def test_explicit_settings_still_win():
    lay, _ = compile_source(CHART, Settings(font_size="M"),
                            RenderOptions(pinned=("font_size",)))
    assert (lay.s.font_size, lay.s.bars_per_row) == ("M", 6)
    out = api.compile(CHART, {"paper": "a4", "orientation": "portrait"})
    assert round(out["layout"]["page_size"]["height"]) == 842
    effective = out["effective_options"]["options"]
    assert effective["paper"] == {"value": "a4", "source": "override"}
    assert effective["bars_per_row"] == {"value": 6, "source": "front_matter"}


def test_cli_flags_win(tmp_path):
    chart = tmp_path / "c.txt"
    chart.write_text(CHART, encoding="utf-8")
    cli.main([str(chart), "--paper", "a4", "--html"])
    html = (tmp_path / "c.html").read_text("utf-8")
    assert "width:841.89px" in html          # a4 flag, chart's landscape


def test_each_chart_draws_with_its_own_fonts():
    """The renderers get one Settings; the pages must remember their own."""
    plain = "---\ntitle: Test\n---\n: Verse\nC G Am F\n"
    inter = plain.replace("title: Test", "title: Test\ntext_font: Inter")
    _, book = compile_sources([plain, inter], Settings())
    first, second = render_html_fragment(book, Settings()).split(
        '<div class="page"')[1:]
    assert "font-family:'Inter'" not in first
    assert "font-family:'Inter'" in second
    _, alone = compile_source(inter, Settings())
    _, expected = compile_source(plain, Settings(text_font="Inter"))
    assert (render_pdf_bytes(alone, Settings())
            == render_pdf_bytes(expected, Settings(text_font="Inter")))


def test_bad_values_warn_and_are_ignored():
    lay, result = compile_source(
        "---\nfont_size: huge\nbars_per_row: 0\npaper:\n---\nC G\n",
        Settings())
    assert (lay.s.font_size, lay.s.bars_per_row, lay.s.paper) == ("M", 4, "a4")
    assert sorted((w.line, w.code) for w in result.warnings) == [
        (2, "invalid_layout"), (3, "invalid_layout")]
