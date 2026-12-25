"""``section_frame``: how section titles are framed."""

import pytest

from chordc import check_layout
from chordc.cli import main
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.render_html import render_html_string
from chordc.render_pdf import render_pdf_bytes

FRAMES = ["box", "filled", "underline", "rounded", "plain"]
SOURCE = "= Verse  soft\nC G Am F\n<= bridge\nF G\n"


def build(frame, source=SOURCE, **settings):
    s = Settings(section_frame=frame, footer=False, **settings)
    result = compile_source(source, s)[1]
    check_layout(result, settings=s)
    return result.pages[0].prims


def role(prims, name):
    return [p for p in prims if p.meta.get("role") == name]


def frames(prims):
    """The title and float boxes (rects without a role of their own)."""
    return [p for p in prims if p.kind == "rect"
            and p.meta.get("role") in (None, "float_box")
            and p.width < 300]


@pytest.mark.parametrize("frame", FRAMES)
def test_only_the_frame_changes(frame):
    def placed(frame, source):
        return [(p.text, p.x, p.y, p.size) for p in build(frame, source)
                if p.kind == "text"]

    # a float too long for its row is lifted by how much ink is above it
    crowded = "= A\n<= a very long boxed label here C G Am F >= rit\nC G\n"
    for source in (SOURCE, crowded):
        assert placed(frame, source) == placed("box", source)


def test_each_frame_draws_its_shape():
    box, filled, under, rounded, plain = (frames(build(f)) for f in FRAMES)
    assert len(box) == 2 and not any(p.fill or p.radius for p in box)
    assert all(p.fill for p in filled)
    assert all(p.radius > 0 for p in rounded)
    assert all(u.height < b.height / 5
               and u.y + u.height == pytest.approx(b.y + b.height)
               for u, b in zip(under, box))
    assert not plain


def test_filled_titles_stay_readable():
    def colours(source, **settings):
        prims = build("filled", source, **settings)
        return (frames(prims)[0].color, role(prims, "section")[0].color,
                [p.color for p in role(prims, "section_inline")])

    assert colours("= A  soft\nC\n") == ("#000000", "#ffffff", ["#000000"])
    # the band takes the lasting colour; yellow needs ink, red needs paper
    assert colours("P7\n= A\nC\n")[:2] == ("#fec405", "#000000")
    assert colours("P1\n= A\nC\n")[:2] == ("#bf0d0d", "#ffffff")
    # dark stage sheet: light ink, so the knocked-out text is the dark paper
    assert colours("= A\nC\n", canvas_color="#000000",
                   font_color="#ffffff")[:2] == ("#ffffff", "#000000")
    float_text = role(build("filled"), "float")[0]
    assert float_text.color == "#ffffff"


def test_renderers_round_the_corners():
    s = Settings(section_frame="rounded")
    result = compile_source(SOURCE, s)[1]
    assert ' rx="' in render_html_string(result, s)
    square = compile_source(SOURCE, Settings())[1]
    assert render_pdf_bytes(result, s) != render_pdf_bytes(square, Settings())


def test_cli_flag(tmp_path):
    chart = tmp_path / "a.txt"
    chart.write_text(SOURCE, encoding="utf-8")
    page = tmp_path / "a.html"
    assert main([str(chart), "-o", str(tmp_path / "a.pdf"), "--html",
                 str(page), "--section-frame", "rounded"]) == 0
    assert ' rx="' in page.read_text(encoding="utf-8")
