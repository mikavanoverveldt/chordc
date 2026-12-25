"""The sheet features used together."""

from chordc.compile import compile_source, compile_sources
from chordc.config import Settings
from chordc.testing import check_layout

LONG = ("---\ntitle: T\ncopyright: 2026 " + "Somebody Publishing Ltd and Friends, " * 5
        + "\nccli: 12345\n---\n" + ": Verse\nC F G C\n" * 24)


def _prims(result, role, page=0):
    return [p for p in result.pages[page].prims if p.meta.get("role") == role]


def test_long_credits_end_before_the_turn_cue_and_keep_the_number():
    for size in ("M", "XL"):
        lay, result = compile_source(
            LONG, Settings(turn_cues=True, font_size=size))
        check_layout(result, settings=lay.s)
        assert _prims(result, "credits")[0].text.endswith("CCLI Song # 12345")


def test_info_line_sits_under_the_lower_rule_of_large_print():
    lay, result = compile_source("---\nkey: C\n---\nC F G C\n",
                                 Settings(info_line=True, font_size="XL"))
    check_layout(result, settings=lay.s)
    assert _prims(result, "info_line")[0].y > _prims(result, "header_rule")[0].y


def test_continued_title_keeps_its_rehearsal_letter():
    source = ": Verse\n" + "C F G C\n" * 30
    _lay, result = compile_source(
        source, Settings(turn_cues=True, rehearsal_letters=True))
    letters = [p.text for p in _prims(result, "rehearsal_letter", 1)
               if p.kind == "text"]
    assert letters == ["A"]


def test_legend_takes_the_chart_colours():
    _lay, result = compile_source(
        "C G C G\n", Settings(chord_legend=True, color_chords=True))
    chart = {p.text: p.color for p in _prims(result, "chord")}
    legend = {p.text: p.color for p in _prims(result, "diagram_title")}
    assert legend == chart and len(set(chart.values())) == 2


def test_filling_the_page_leaves_room_for_the_credits():
    source = "---\nccli: 1\n---\n" + ": A\nC F G C\nC F G C\n" * 4
    lay, result = compile_source(source, Settings(), fill_page=True)
    assert len(result.pages) == 1
    assert max(r.bottom for r in result.rows) <= lay.page_h - 32.0 + 8.0
    check_layout(result, settings=lay.s)


def test_a_charts_saved_layout_does_not_shape_the_contents_page():
    plain = "---\ntitle: One\n---\nC F G C\n"
    wide = "---\ntitle: Wide\norientation: landscape\n---\nC F G C\n"
    _lay, result = compile_sources([wide, plain], Settings(), toc=True)
    contents = result.pages[0]
    assert contents.width < contents.height
    assert all(max(p.x, p.x2) <= contents.width for p in contents.prims)


def test_contents_header_moves_down_with_the_large_headline():
    _lay, result = compile_sources(
        ["C\n", "G\n"], Settings(font_size="XL"), toc=True)
    title = next(p for p in result.pages[0].prims if p.text == "Contents")
    rule = next(p for p in result.pages[0].prims if p.kind == "line")
    assert rule.y > title.y
