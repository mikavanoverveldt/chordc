from chordc.chord_colors import COLORS
from chordc.compile import compile_source
from chordc.config import Settings

SRC = "// G C\nG | C | G | p1 C | P2 G | P0 G | Bb | A# ||\n"


def _colors(src, role, **settings):
    _, result = compile_source(src, Settings(color_chords=True, **settings))
    return [(p.text, p.color) for page in result.pages for p in page.prims
            if p.meta.get("role") == role and p.kind == "text"]


def test_each_chord_keeps_its_colour_and_marks_win():
    g, c, bb = COLORS[0], COLORS[1], COLORS[2]
    assert [color for _, color in _colors(SRC, "chord")] == [
        g, c, g, "#bf0d0d", "#4f8d08", g, bb, bb]
    assert _colors(SRC, "diagram_title") == [("G", g), ("C", c)]


def test_inline_diagram_dots_take_the_chord_colour():
    for mark, want in (("", COLORS[1]), ("p1 ", "#bf0d0d")):
        _, result = compile_source(f"G | {mark}C. ||\n",
                                   Settings(color_chords=True), transpose=2)
        dots = {p.color for page in result.pages for p in page.prims
                if p.kind == "circle" and p.meta.get("role") == "diagram"}
        assert dots == {want}


def test_off_by_default_and_readable_on_dark_paper():
    _, result = compile_source(SRC.replace("p1", "").replace("P2", "")
                               .replace("P0", ""), Settings())
    assert {p.color for page in result.pages for p in page.prims
            if p.meta.get("role") == "chord"} == {"#000000"}
    for canvas in ("#111111", "black", "#000"):
        dark = _colors("G\n", "chord", canvas_color=canvas)[0][1]
        assert dark != COLORS[0] and int(dark[5:], 16) > 0xc3


def test_palette_is_readable_on_white():
    def luminance(color):
        r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                   for v in (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    assert all(1.05 / (luminance(c) + 0.05) >= 4.5 for c in COLORS)
