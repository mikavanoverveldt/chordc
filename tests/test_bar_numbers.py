"""Bar numbers at the left of each row (``--bar-numbers``)."""

from chordc import api
from chordc.cli import _settings_from_args, _build_parser
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.testing import check_layout


def _render(source, mode="row", **settings):
    settings = Settings(bar_numbers=mode, **settings)
    _, result = compile_source(source, settings)
    check_layout(result, settings=settings)
    return result


def _numbers(source, mode="row", **settings):
    return [int(p.text) for page in _render(source, mode, **settings).pages
            for p in page.prims if p.meta.get("role") == "bar_number"]


def test_off_by_default():
    assert Settings().bar_numbers == "off"
    assert _numbers("C G\nF C", "off") == []


def test_every_written_bar_counts_once():
    source = ("( C G Am F\n"
              "1. C G ) 2. F G\n"       # endings are numbered straight on
              "C %% Dm7_G7\n"           # '%%' is two bars, a split bar one
              "%4\n"                    # expands to four bars
              "X X G C\n"               # 'X' cells are not bars
              "C % C C\n"
              "C")
    assert _numbers(source) == [1, 5, 9, 13, 17, 19, 23]


def test_section_mode_restarts_at_titles_and_boxed_floats():
    source = (": Intro\nC G\nF C\n"
              "= Verse\nC G Am F\nC G\n"
              "<= Bridge\nF G\n"
              "< 12\nF G\n"             # a plain float is not a section
              ">: Tag\nC")
    assert _numbers(source, "section") == [1, 3, 1, 5, 1, 3, 1]
    assert _numbers(source) == [1, 3, 5, 9, 11, 13, 15]


def test_long_source_line_numbers_each_visual_row():
    assert _numbers("C " * 40) == [1, 17, 33]


def test_numbers_do_not_move_rows_or_leave_the_margin():
    source = (": A\n$ C G Am F\n[A]\nC G\n4:4 (G C G D7)\n"
              ": Coda\no C Am\n$ 3:4 (G C)\n|| C <2 G\n" + "C " * 120)
    for size in ("M", "S", "XS"):
        with_numbers = _render(source, font_size=size)
        without = _render(source, "off", font_size=size)
        assert [(r.page, r.top, r.bottom) for r in with_numbers.rows] \
            == [(r.page, r.top, r.bottom) for r in without.rows]


def test_cli_flag_and_api_option():
    args = _build_parser().parse_args(["--bar-numbers", "section", "song.txt"])
    assert _settings_from_args(args).bar_numbers == "section"
    report = api.effective_options("C", {"bar_numbers": "row"})
    assert report["options"]["bar_numbers"] == {"value": "row",
                                                "source": "override"}


def test_crowded_rows_neither_move_nor_collide():
    source = ("1. < slowly C Am_G_F_E %2 % ^C 2. F G\n"
              "$ ( (C) ^C X X C r1 ) x3\n\n$ ( (C) %% )\n")
    numbered = _render(source, bars_per_row=6)          # runs check_layout
    plain = _render(source, "off", bars_per_row=6)
    assert [(r.top, r.bottom) for r in numbered.rows] \
        == [(r.top, r.bottom) for r in plain.rows]
    assert len([p for page in numbered.pages for p in page.prims
                if p.meta.get("role") == "bar_number"]) == len(plain.rows)
