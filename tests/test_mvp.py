"""MVP tests: parse chords/bars/sections/annotations, transpose, render, CLI."""

from __future__ import annotations

import pytest

from chordc import api, check_layout, layout
from chordc.chord import parse_chord
from chordc.cli import main
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.fonts import place_parts, supports_char, text_width
from chordc.layout import Layout
from chordc.parser import ChordRow, SectionTitle, parse
from chordc.render_pdf import render_pdf
from chordc.testing import prim_bbox


def _rows(doc):
    return [b for b in doc.blocks if isinstance(b, ChordRow)]


def test_parse_bars_and_chords():
    doc = parse("C G Am F")
    rows = _rows(doc)
    assert len(rows) == 1
    assert [bar.items[0].chord.text() for bar in rows[0].bars] == \
        ["C", "G", "Am", "F"]


def test_parse_section_title_and_annotation():
    doc = parse(": Verse\nDm7 \"II\" G7")
    sections = [b for b in doc.blocks if isinstance(b, SectionTitle)]
    assert [s.text for s in sections] == ["Verse"]
    row = _rows(doc)[0]
    assert row.bars[0].items[0].annotation == "II"
    assert row.bars[0].items[0].chord.text() == "Dm7"


def test_transpose():
    assert parse_chord("C").transposed(2).text() == "D"
    assert parse_chord("Am").transposed(3).text() == "Cm"
    assert parse_chord("F#").transposed(1).text() == "G"


def test_layout_transpose_renders_shifted_chords():
    doc = parse("C G Am F")
    result = Layout(doc, Settings(), transpose=2).run()
    texts = [p.text for page in result.pages for p in page.prims
             if p.kind == "text" and p.font == "chord"]
    assert texts == ["D", "A", "Bm", "G"]


def test_annotation_is_drawn_above_its_chord():
    doc = parse('Dm7 "II" G7')
    result = Layout(doc, Settings()).run()
    chords = [p for page in result.pages for p in page.prims
              if p.kind == "text" and p.font == "chord"]
    ann = next(p for p in chords if p.text == "II")
    chord = next(p for p in chords if p.text == "Dm7")
    assert ann.y < chord.y  # top-left origin: smaller y is higher on the page


def test_render_pdf_and_cli(tmp_path):
    src = tmp_path / "chart.txt"
    src.write_text("---\ntitle: Test\n---\n: Verse\nC G Am F\n", "utf-8")
    out = tmp_path / "chart.pdf"
    assert main([str(src), "-o", str(out), "--transpose", "2"]) == 0
    assert out.exists()
    data = out.read_bytes()
    assert data.startswith(b"%PDF")
    assert len(data) > 1000

    doc = parse(src.read_text("utf-8"))
    result = Layout(doc, Settings()).run()
    pdf2 = tmp_path / "direct.pdf"
    render_pdf(result, str(pdf2), Settings())
    assert pdf2.read_bytes().startswith(b"%PDF")


@pytest.mark.parametrize("source", ["r2_B", "r4 _ B _ A", "B_r8"])
def test_rests_join_split_bars(source):
    doc = parse(source)
    assert not doc.warnings
    assert len(_rows(doc)[0].bars) == 1
    result = layout(doc, Settings())
    check_layout(result)
    assert any(p.meta.get("role") == "rest" for p in result.pages[0].prims)


def test_rests_are_centred_on_the_chord_row():
    result = layout(parse("C r1 r2 r4\nC r8"), Settings())
    check_layout(result)
    prims = result.pages[0].prims
    for row in (0, 1):
        chord = next(p for p in prims if p.meta.get("role") == "chord"
                     and p.meta.get("row") == row)
        box = prim_bbox(chord)
        centre = (box[1] + box[3]) / 2
        rests = [p for p in prims if p.meta.get("role") == "rest"
                 and p.meta.get("row") == row]
        for kind in {p.meta["rest"] for p in rests}:
            boxes = [prim_bbox(p) for p in rests if p.meta["rest"] == kind]
            rest_centre = (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2
            assert abs(rest_centre - centre) < Settings().size()["chord"] * 0.25


def _bar_kinds(prims, row):
    return [p.meta["kind"] for p in prims
            if p.meta.get("role") in ("barline", "repeat_open", "repeat_close")
            and p.meta.get("row") == row]


def test_section_double_bars_and_repeat_count():
    src = "C\n= Verse\nC G\nAm F\n: Outro\n(C G) 4x\n= End\nD fine E\n"
    result = layout(parse(src), Settings())
    check_layout(result)
    prims = result.pages[0].prims
    # no start bar; ``=`` closes the row before it and opens the next row
    assert _bar_kinds(prims, 0) == ["single"] + ["double_close"] * 2
    assert _bar_kinds(prims, 1)[:2] == ["double_open"] * 2
    # a ``:`` title draws no bar
    assert _bar_kinds(prims, 2)[-1] == "single"
    assert _bar_kinds(prims, 3)[-1] == "repeat_close"
    # ``fine`` is thin + ordinary; the chart itself ends with a single bar
    assert _bar_kinds(prims, 4).count("fine") == 2
    assert _bar_kinds(prims, 4)[-1] == "single"
    # double strokes are thin
    single = next(p for p in prims if p.meta.get("kind") == "single")
    doubles = [p for p in prims if p.meta.get("kind") == "double_close"]
    assert all(p.width == pytest.approx(1.25) and p.width < single.width
               for p in doubles)
    label = next(p for p in prims if p.meta.get("role") == "repeat_times")
    assert label.text == "4x"
    closing = [p for p in prims if p.meta.get("kind") == "repeat_close"]
    bar_top = next(p.y for p in closing if p.kind == "rect")
    assert label.y == pytest.approx(bar_top) and label.align == "center"
    assert label.x == pytest.approx(result.rows[3].edges[-1])
    fine = next(p for p in prims if p.text == "fine")
    assert fine.font == "chord" and fine.size == 10.0



def _strokes(result, row, edge):
    """Left edges and widths of a row's bar strokes around cell edge ``edge``."""
    x = result.rows[row].edges[edge]
    return [(round(p.x - x, 2), round(p.width, 2)) for p in result.pages[0].prims
            if p.kind == "rect" and p.meta.get("row") == row
            and p.meta.get("x") is not None and abs(p.meta["x"] - x) < 5]


def test_double_bar_geometry():
    result = layout(parse("= A\nC D\n= B\n|| E || F ||\n: C\nG A\n"),
                    Settings())
    check_layout(result)
    assert _strokes(result, 0, 0) == [(-2.5, 1.25), (0.0, 1.25)]   # section
    assert _strokes(result, 0, 2) == [(1.0, 1.25), (3.5, 1.25)]
    result = layout(parse("C D\n|| E || F ||\n"), Settings())
    assert _strokes(result, 1, 0) == [(0.0, 1.25), (3.6, 1.25)]    # ``||``
    assert _strokes(result, 1, 1) == [(-6.0, 1.25), (-2.4, 1.25)]
    assert _strokes(result, 1, 2) == [(-6.0, 1.25), (-2.4, 1.25)]


def test_boxed_arrow_float_delimits_a_section():
    result = layout(parse("C D\n<= A\nE F\n<: B\nG A\n<= C\nB C\n: Out\nD E\n"),
                    Settings())
    check_layout(result)
    kinds = [_bar_kinds(result.pages[0].prims, r) for r in range(5)]
    assert [k.count("double_open") for k in kinds] == [0, 2, 0, 2, 0]
    assert [k.count("double_close") for k in kinds] == [2, 0, 2, 2, 0]


def test_lone_x_takes_one_row_pitch():
    plain = layout(parse("C\nD\n"), Settings()).rows
    spaced = layout(parse("C\nX\nD\n"), Settings()).rows
    pitch = plain[1].top - plain[0].top
    assert spaced[1].top - spaced[0].top == pytest.approx(2 * pitch)


def test_volta_bracket_and_repeat_label_geometry():
    result = layout(parse("(A B 1. C) 2. D\n"), Settings())
    check_layout(result)
    prims = result.pages[0].prims
    bar_top = next(p.y for p in prims if p.meta.get("role") == "barline"
                   and p.kind == "rect")
    lines = [p for p in prims if p.meta.get("role") == "volta"]
    edges = result.rows[0].edges
    assert [p.y for p in lines] == pytest.approx([bar_top - 25] * 2)
    assert [p.x for p in lines] == pytest.approx([edges[2], edges[3]])
    assert [p.x2 for p in lines] == pytest.approx([edges[3] - 3, edges[4] - 3])


def test_repeat_count_label_has_its_own_row_space():
    result = layout(parse("C G\n(A B) x3\n"), Settings())
    check_layout(result)
    label = next(p for p in result.pages[0].prims
                 if p.meta.get("role") == "repeat_times")
    assert prim_bbox(label)[1] >= result.rows[1].top


def test_last_ending_closes_without_repeat_and_nav_signs():
    doc = parse("( A B 1. C D 2. E F )\n$ A o B D.C. al coda D.S. al fine\n"
                "|: A B")
    bars = doc.blocks[0].bars
    assert [b.repeat_close for b in bars] == [False] * 3 + [True, False, False]
    assert any("'|:'" in w.message for w in doc.warnings)
    row = doc.blocks[1]
    assert row.bars[0].marker == "$" and row.bars[0].end_marker == "o"
    result = layout(doc, Settings())
    check_layout(result)
    prims = result.pages[0].prims
    assert not any(p.text == "o" for p in prims)
    info = result.rows[1]
    coda = next(p for p in prims if p.meta.get("role") == "coda")
    assert coda.meta["cx"] == pytest.approx(info.edges[1] - 6, abs=1.5)  # left of it
    segno = next(p for p in prims if p.meta.get("role") == "segno")
    assert segno.meta["cx"] < info.left                        # left margin
    labels = sorted((prim_bbox(p) for p in prims
                     if p.meta.get("role") == "nav_label"), key=lambda b: b[0])
    assert labels[0][0] >= info.left
    assert all(a[2] <= b[0] for a, b in zip(labels, labels[1:]))


def test_two_text_columns_and_section_inline_text_are_centred():
    result = layout(parse(": Verse  inline words\n- left  centre\nC G"), Settings())
    check_layout(result)
    for text in ("centre", "inline words"):
        prim = next(p for p in result.pages[0].prims if p.text == text)
        # placed by the bold width, centred on the page's text centre
        bold = text_width(text, "section_bold", prim.size, Settings())
        assert prim.x + bold / 2 == pytest.approx(295.48, abs=0.1)
    assert [(s["type"], s["text"]) for s in api.tokens(": Verse  words\n")["spans"]] == [
        ("section_title", ": Verse"), ("column_gap", "  "), ("text_line", "words")]


def test_percent_simile_dots_are_on_the_opposite_diagonal_from_the_slash():
    result = layout(parse("%"), Settings())
    prims = result.pages[0].prims
    top, bottom = sorted((p for p in prims if p.meta.get("role") == "simile_dot"),
                         key=lambda p: p.y)
    slash = prim_bbox(next(p for p in prims
                           if p.meta.get("role") == "simile_slash"))
    centre = (slash[0] + slash[2]) / 2
    assert top.x < centre < bottom.x
    assert top.y < (slash[1] + slash[3]) / 2 < bottom.y


def _prims(src: str, **opts):
    result = layout(parse(src), Settings(), **opts)
    check_layout(result)
    return [p for page in result.pages for p in page.prims]


def test_style_prefixes_text_blocks_and_floats():
    from chordc.parser import TabRow, TextLine
    doc = parse("bu- Bold\r\r\nb= Box\n<<<\n  a   b\n\nX\n<b=First A\n")
    text, sect = doc.blocks[0], doc.blocks[1]
    assert isinstance(text, TextLine) and text.style == "bu"
    assert isinstance(sect, SectionTitle) and sect.style == "b"
    block = [b for b in doc.blocks if getattr(b, "block", False)]
    # an unclosed <<< runs to the end: everything after it stays verbatim
    assert block[0].columns == ["  a   b"] and block[1].blank
    assert block[2].columns == ["X"] and block[3].columns == ["<b=First A"]
    doc = parse("X\n<b=First A\n>:Half\nG C\n")
    assert isinstance(doc.blocks[0], TabRow)
    row = doc.blocks[1]
    assert isinstance(row, ChordRow)
    assert (row.float_left, row.float_left_boxed, row.float_left_style) == (
        "First A", True, "b")
    assert (row.float_right, row.float_right_boxed) == ("Half", True)


def test_style_prefix_renders_bold_underline_and_thick_box():
    prims = _prims("bu- Bold\nb= Box\n")
    bar = next(p for p in prims if p.meta.get("role") == "underline")
    assert bar.kind == "rect" and bar.fill and bar.height == 0.75
    assert any(p.kind == "text" and p.text == "Bold"
               and p.font == "section_bold" for p in prims)
    assert any(p.kind == "rect" and p.line_width == 1.5 for p in prims)


def _width(text: str, size: float = 15.0) -> float:
    return text_width(text, "section_bold", size, Settings())


def test_title_boxes_are_sized_by_the_bold_width():
    prims = _prims(": Verse\n=  Chorus\n")
    left, mid = [p for p in prims if p.kind == "rect" and not p.fill]
    assert (left.x, left.width, left.height) == pytest.approx(
        (26.0, _width("Verse") + 8, 19.8), abs=0.01)
    assert mid.width == pytest.approx(_width("Chorus") + 4)
    assert mid.x + mid.width / 2 == pytest.approx(294.64, abs=0.05)


def test_text_columns_anchor_left_centre_right_without_shrinking():
    long = "a rather long text in the left column of this line"
    prims = _prims(f"- L  C  R\n- {long}  mid  R\n")
    texts = {(p.text, round(p.y)): p for p in prims if p.kind == "text"}
    first, second = sorted({y for _t, y in texts})[:2]
    assert texts["R", first].x + _width("R") == pytest.approx(562.12, abs=0.05)
    centre = texts["mid", second]
    gap_mid = (28.84 + _width(long) + 562.12 - _width("R")) / 2
    assert centre.x + _width("mid") / 2 == pytest.approx(gap_mid, abs=0.05)
    assert {texts[k].size for k in texts if k[1] in (first, second)} == {15.0}


def test_floats_sit_at_the_page_edge_and_margin():
    prims = _prims("<- 1\n>- end\nX C\n<= A\nX C\n")
    one, end, a = (next(p for p in prims if p.text == t)
                   for t in ("1", "end", "A"))
    box = next(p for p in prims if p.meta.get("role") == "float_box")
    assert one.x == pytest.approx(6.84)
    assert end.x + _width("end") == pytest.approx(572.11, abs=0.05)
    assert (box.x, box.width) == pytest.approx((4.0, _width("A") + 3))
    assert box.x < a.x < box.x + box.width
    offset = layout(parse("<- 1\nC\n"), Settings(offset_left=84))
    assert next(p for p in offset.pages[0].prims if p.text == "1").x == \
        pytest.approx(28.84, abs=0.05)


def test_rulers_span_the_page_and_tab_lines_are_thin_and_black():
    prims = _prims("TAB2\nDASHED5\nDOTTED9\n")
    dashed, dotted = [p for p in prims if p.meta.get("role") == "ruler"]
    assert (dashed.x, dashed.x2) == pytest.approx((0, 595.28), abs=0.01)
    assert (dashed.dash, dotted.dash) == ([10.0, 10], [0, 9])
    assert dotted.y - dashed.y == pytest.approx(17)
    tab = [p for p in prims if p.meta.get("role") == "tab_line"]
    assert {(p.line_width, p.color) for p in tab} == {(0.2, "#000000")}


def test_bracket_notes_lose_brackets_and_transpose():
    texts = [p.text for p in _prims("- in [G] with [#] and [b]\n",
                                    transpose=2) if p.kind == "text"]
    assert "in A with ♯ and ♭" in texts


def test_leading_spaces_select_column_and_section_columns():
    doc = parse("-     right\n= annotations  example  tip\n")
    assert doc.blocks[0].columns == ["", "", "right"]
    sect = doc.blocks[1]
    assert sect.columns == ["annotations", "example", "tip"] and sect.box == 0


def test_line_endings_and_unknown_token_warning_text():
    doc = parse("G C\r\r\nzz G\r\n")
    assert len(doc.line_spans) == 2
    assert any("'zz'" in w.message for w in doc.warnings)


def _labels(src: str):
    return [[b.label() for b in row.bars] for row in _rows(parse(src))]


@pytest.mark.parametrize("source, expected", [
    ("A,,, B,C, D,,E ,,,,", ["A / / /", "B / C /", "D / / E", "/ / / /"]),
    (", ,_,_, C,_F, A_B,,", ["/", "/ / /", "C / F /", "A B / /"]),
    ("r4_r4_r4_r4 r2._D r2_r4_r8._r16", ["r4 r4 r4 r4", "r2. D",
                                        "r2 r4 r8. r16"]),
])
def test_strokes_and_rests_take_beat_slots(source, expected):
    doc = parse(source)
    assert not doc.warnings
    assert _labels(source) == [expected]
    check_layout(layout(doc, Settings()))


def test_indent_tie_double_bar_and_dropped_glue():
    rows = _rows(parse('XBCD A B C D X\nAm ^ * ||\nC"x"_ P0 4:4 || G'))
    assert [b.indent for b in rows[0].bars] == [1, 0, 0, 0, 0, 0, 0]
    assert rows[0].spacers == 1
    assert rows[1].bars[0].tie_over and rows[1].bars[-1].double_close
    assert [b.label() for b in rows[2].bars] == ["C", "G"]
    assert rows[2].bars[0].double_close and rows[2].bars[1].timesig == "4:4"


def test_lasting_colour_crosses_lines_and_colours_titles():
    src = "P2\n= Verse\nD p1 A E\nG\n: Still\nP0\n= Plain\nC"
    doc = parse(src)
    assert not doc.warnings
    colours = [it.color for r in _rows(doc) for b in r.bars for it in b.items]
    assert colours == ["p2", "p1", "p2", "p2", None]
    titles = [b.color for b in doc.blocks if isinstance(b, SectionTitle)]
    assert titles == ["p2", "p2", None]
    result = layout(doc, Settings())
    prims = result.pages[0].prims
    verse = next(p for p in prims if p.text == "Verse")
    box = next(p for p in prims if p.kind == "rect" and not p.fill)
    assert verse.color != Settings().font_color == box.color
    # a colour-only line takes no room
    plain = layout(parse("C\nD"), Settings())
    coloured = layout(parse("C\nP2\nD"), Settings())
    assert [r.top for r in coloured.rows] == [r.top for r in plain.rows]
    # only the word right after a marker can name a colour
    assert parse("P2\nfine C").warnings == []


@pytest.mark.parametrize("src, outside", [
    ("3:4 C D", False), ("3:4 (C D)", True), ("3:4 || C", True),
    ("(3:4 C D)", False), ("( 3:4 C D)", False)])
def test_row_start_time_signature_side(src, outside):
    doc = parse(src)
    assert not doc.warnings and _rows(doc)[0].bars[0].timesig == "3:4"
    result = layout(doc, Settings())
    check_layout(result)
    prims = result.pages[0].prims
    digit = next(p for p in prims if p.meta.get("role") == "timesig")
    assert (digit.x < result.rows[0].left) is outside


def test_front_matter_after_comment_lines():
    src = "# note\n\n---\ntitle: T\nkey: C\n---\nC"
    doc = parse(src)
    assert doc.title == "T" and not doc.warnings
    keys = [s for s in api.tokens(src)["spans"] if s["type"] == "front_matter_key"]
    assert [(s["text"], s["line"]) for s in keys] == [("title", 4), ("key", 5)]


def test_indent_cells_line_up_with_the_grid():
    result = layout(parse("A B C D\nX B C D\nA B C D X"), Settings())
    xs = {}
    for p in result.pages[0].prims:
        if p.meta.get("role") == "chord":
            xs.setdefault(p.meta["row"], []).append(round(p.x, 1))
    assert xs[1] == xs[0][1:]
    assert xs[2][1] - xs[2][0] < xs[0][1] - xs[0][0]


def test_symbols_brackets_and_double_simile():
    prims = layout(parse("[A B] <C D fermata E <> A %%"),
                   Settings()).pages[0].prims
    roles = [p.meta.get("role") for p in prims]
    assert [p.text for p in prims if p.meta.get("role") == "bracket"] == ["(", ")"]
    assert "push" in roles and "fermata" in roles
    diamond = next(p for p in prims if p.meta.get("role") == "diamond")
    assert len(diamond.points) == 2                 # outline and hole
    assert len([r for r in roles if r == "simile_slash"]) == 2


def test_push_note_stays_inside_its_row():
    result = layout(parse("C G\n<G <<G G G\n"), Settings())
    check_layout(result)
    top = min(prim_bbox(p)[1] for p in result.pages[0].prims
              if p.meta.get("role") == "push")
    assert top >= result.rows[1].top


# -- chord typography ------------------------------------------------------

def test_capital_maj_spellings_parse_as_one_chord():
    for token, suffix in (("AMaj7", "maj7"), ("AmMaj7", "mmaj7"),
                          ("AmMaj9", "mmaj9")):
        assert parse_chord(token).suffix == suffix
    assert len(parse("AmMaj7 AmMaj9 C D").blocks[0].bars) == 4


def _texts(token, **style):
    from chordc.chord import ChordStyle
    return [t for t, _c in parse_chord(token).parts(ChordStyle(**style))]


def test_display_parts_of_chord_symbols():
    from chordc.chord import ChordStyle
    tri = {"maj7_style": "triangle"}
    assert _texts("Cmaj7", **tri) == ["C", "\u25b3"]
    assert _texts("Cmaj9", **tri) == ["C", "\u25b3", "9"]
    assert _texts("Abj7b5", **tri) == ["A", "\u266d", "\u25b3", "\u266d5"]
    assert _texts("AmM7", **tri) == ["A", "m", "\u25b3"]
    assert _texts("Bb/C#") == ["B", "\u266d", "/", "C", "\u266f"]
    assert parse_chord("A5").parts() == [("A", "root"), ("5", "root")]
    assert parse_chord("C2").parts() == [("C", "root"), ("2", "root")]
    assert parse_chord("Cadd9").parts()[1] == ("add9", "raised")
    assert parse_chord("A7alt").parts()[2] == ("alt", "raised")
    assert parse_chord("Ab7+").text() == "Ab+7"
    assert parse_chord("Am7b5").text(
        ChordStyle(hdim_style="circle")) == "A\u00f87"
    assert parse_chord("Ebdim7").text(
        ChordStyle(dim_style="circle")) == "Eb\u00b07"
    assert parse_chord("Dm7").parts(ChordStyle(minor_style="dash"))[1] == \
        ("-", "word")
    assert parse_chord("D?").parts()[0] == ("(", "paren")


@pytest.mark.parametrize("family", ["chordsheet-font", "PatrickHand",
                                    "Inter", "BonaNova"])
def test_chord_parts_never_need_a_missing_glyph(family):
    settings = Settings(chord_font=family, text_font="Inter")
    settings.maj7_style, settings.minor_style = "triangle", "dash"
    settings.dim_style = settings.hdim_style = "circle"
    source = ("---\nkey: C\n---\nC#maj9 Bbm7b5 Edim7 F+ Gsus2 Asus4 A7alt\n"
              "Cadd#11 D13(b9) (E7/G#)? */Bb Am N.C.")
    for nns in (False, True):
        _lay, result = compile_source(source, settings, nns=nns)
        check_layout(result, settings=settings)
        for page in result.pages:
            for prim in page.prims:
                for part in prim.parts:
                    assert all(supports_char(ch, "chord", settings)
                               for ch in part[0]), (prim.text, part)


def test_slash_chord_steps_down_in_three_smaller_groups():
    _lay, result = compile_source("D/F#", Settings())
    prim = next(p for page in result.pages for p in page.prims if p.parts)
    placed, width = place_parts(prim.parts, "chord", 34.0)
    assert [t for t, *_ in placed] == ["D", "/", "F", "\u266f"]
    assert [round(dy, 1) for _t, _x, dy, _s in placed] == [-8.4, -0.3, 6.7, 6.7]
    assert {s for *_, s in placed} == {26.0}
    upper = text_width("D", "chord", 26.0)
    assert placed[1][1] == pytest.approx(upper - 4.0)
    assert placed[2][1] - placed[1][1] == pytest.approx(8.0, abs=0.1)
    assert width == pytest.approx(
        upper + 4.0 + text_width("F\u266f", "chord", 26.0), abs=0.1)
    assert prim.text == "D/F#"


# -- engraved symbols ------------------------------------------------------

def test_dotted_rest_keeps_its_dot():
    rest = parse("C_r2.").blocks[0].bars[0].items[1]
    assert rest.rest == "r2." and not rest.show_diagram


def test_eight_rests_keep_their_size_and_stay_in_the_bar():
    prims = _prims("C r8_r8_r8_r8_r8_r8_r8_r8 C C")
    rests = [prim_bbox(p) for p in prims if p.meta.get("role") == "rest"]
    assert len(rests) == 8
    assert all(b[2] - b[0] == pytest.approx(8.4) for b in rests)
    lines = [p.meta["x"] for p in prims if p.meta.get("role") == "barline"]
    assert lines[1] < rests[0][0] and rests[-1][2] < lines[2]


def test_annotations_keep_full_size_and_do_not_collide():
    prims = _prims('C "a rather long note about this chord" D E F\n'
                   'C "a rather long note about this chord" D "and one more" E F')
    notes = [p for p in prims if p.meta.get("role") == "annotation"]
    assert {p.size for p in notes} == {14.0}
    assert len([p for p in notes if p.meta["row"] == 0]) == 1   # runs over D
    assert len([p for p in notes if p.meta["row"] == 1]) > 2    # wraps


def test_both_renderers_fill_symbol_paths():
    from chordc.render_html import render_html_string
    from chordc.render_pdf import render_pdf_bytes
    result = layout(parse("4:4 $ C fermata <D r4 %"), Settings())
    check_layout(result)
    paths = [p for p in result.pages[0].prims if p.kind == "path"]
    assert {p.meta["role"] for p in paths} >= {
        "timesig", "segno", "fermata", "push", "rest", "simile_slash"}
    assert render_html_string(result).count("<path ") == len(paths)
    assert render_pdf_bytes(result) == render_pdf_bytes(result)


def test_voicing_marks_draw_without_a_diagram():
    check_layout(layout(parse("C7' D'' E7'''\n"), Settings()))


def test_tie_after_the_last_chord_crosses_the_bar_line():
    bars = parse("C^ D^_E F ^ G\n").blocks[0].bars
    assert [b.tie_over for b in bars] == [True, False, True, False]
    assert [b.items[0].tie for b in bars] == [False, True, False, False]
    assert [len(b.items) for b in bars] == [1, 2, 1, 1]
    bar = parse("D_E^").blocks[0].bars[0]
    assert bar.tie_over and not any(it.tie for it in bar.items)


@pytest.mark.parametrize("mark", ["<C D", "C diamond D", "C fermata D"])
def test_marks_on_the_first_bar_clear_the_title_box(mark):
    prims = layout(parse(f": Outro\n{mark}\n"), Settings()).pages[0].prims
    box = next(p for p in prims if p.kind == "rect" and not p.fill)
    tops = [prim_bbox(p)[1] for p in prims
            if p.meta.get("role") in ("push", "diamond", "fermata")]
    assert tops and min(tops) > box.y + box.height


@pytest.mark.parametrize("text", [
    "[C G]", "[ C G ]", "[C G ]", "[ C G]", "[ C | G ]", "C_[ G ] D",
    "[ C r4 ]", "[C\nG] D", "[\nC G\n]",
])
def test_brackets_close_at_any_spacing(text):
    rows = [b for b in parse(text).blocks if hasattr(b, "bars")]
    items = [it for row in rows for bar in row.bars for it in bar.items]
    chords = [it for it in items if it.chord is not None]
    inner = chords[1:2] if text.startswith("C_") else chords[:2]
    assert [it for it in items if it.bracket_open] == inner[:1]
    assert [it for it in items if it.bracket_close] == inner[-1:]


@pytest.mark.parametrize("token, suffix", [
    ("C\u25b3", "maj7"), ("C\u0394", "maj7"), ("C\u2206", "maj7"),
    ("Am\u25b3", "mmaj7"), ("C\u25b3/G", "maj7"), ("C\u25b37", "maj7"),
    ("C\u25b39", "maj9"), ("C\u25b3add9", "maj7add9"),
    ("Cmaj", "maj"), ("CM", "maj"),
])
def test_lone_triangle_means_maj7(token, suffix):
    from chordc.chord import ChordStyle
    chord = parse_chord(token)
    assert chord.suffix == suffix
    if suffix != "maj":     # a bare "maj" is left as written
        triangle = chord.text(ChordStyle(maj7_style="triangle"))
        assert parse_chord(triangle).suffix == suffix


@pytest.mark.parametrize("boundary", [
    ": Two", "= Two", "[Chorus]", "<= Two", "+", "@One",
])
def test_unclosed_bracket_ends_with_its_section(boundary):
    doc = parse(f": One\n[ C G\n{boundary}\nD ] E\n")
    items = [it for b in doc.blocks if isinstance(b, ChordRow)
             for bar in b.bars for it in bar.items]
    assert not any(it.bracket_close for it in items)
    assert [w.message for w in doc.warnings].count("unclosed '[' bracket") == 1


def test_tie_after_a_spaced_bracket():
    bars = parse("[ C G ]^ D").blocks[0].bars
    assert bars[1].tie_over and bars[1].items[0].bracket_close


@pytest.mark.parametrize("source, moved", [
    ("[C G]", "[D A]"), ("[ C G ]", "[ D A ]"), ("[C ] D", "[D ] E"),
    ("[ C ]", "[ D ]"), ("[C] D", "[D] E"),
])
def test_transposing_source_reaches_inside_brackets(source, moved):
    from chordc.transpose import transpose_source
    assert transpose_source(source, 2) == moved
