"""Features that only clashed once merged."""

import pytest

from chordc.compile import compile_source
from chordc.config import Settings
from chordc.testing import check_layout, prim_bbox
from chordc.text_export import chart_text
from chordc.web.service import EditorService

VOLTA = ": A\n( 1. !fill C !accent !stacc !marcato G 2. C G )\n"


def _prims(source, *roles, **settings):
    result = compile_source(source, Settings(**settings))[1]
    check_layout(result, settings=Settings(**settings))
    return [p for page in result.pages for p in page.prims
            if p.meta.get("role") in roles]


def _spots(tmp_path, source):
    return EditorService(tmp_path).compile_payload(source)


def test_cue_boxes_and_span_labels_select_the_line_that_wrote_them(tmp_path):
    source = ('( C G\n!fill Am !"drums out" F ) x2\n!span"solo" C G\n'
              'Am F !endspan\n')
    payload = _spots(tmp_path, source)
    written = {(s["line"], s["text"]) for s in payload["spots"]
               if s["text"].startswith("!")}
    assert written == {(2, "!fill"), (2, '!"drums out"'), (3, '!span"solo"')}
    # the label repeated on the next row still leads to where it is written
    assert len({s["y0"] // 40 for s in payload["spots"]
                if s["text"] == '!span"solo"'}) == 2


def test_a_reprinted_cue_selects_the_recall_line(tmp_path):
    payload = _spots(tmp_path, ": V\n!fill C G\n: B\nF\n@V\n")
    assert {s["line"] for s in payload["spots"]
            if s["text"] in ("!fill", "@V")} == {2, 5}


def test_a_strum_line_is_clickable_and_has_a_row(tmp_path):
    payload = _spots(tmp_path, "C G\nSTRUM D - D U - U D U\nAm F\n")
    assert {s["text"] for s in payload["spots"]
            if s["line"] == 2} == {"STRUM D - D U - U D U"}
    assert 2 in [row["line"] for row in payload["rows"]]


@pytest.mark.parametrize("mark", ["accent", "stop", "choke", "marcato",
                                  "stacc"])
def test_an_articulation_sits_between_its_chord_and_the_alternates(mark):
    prims = _prims(f"C {{Em7_A7}} !{mark}\n", "mark", "alternate", "chord")
    ink = {p.meta["role"]: prim_bbox(p, Settings()) for p in prims}
    assert ink["alternate"][3] <= ink["mark"][1]
    assert ink["mark"][3] <= ink["chord"][1]


@pytest.mark.parametrize("size", ["XS", "M", "XL"])
def test_no_volta_line_cuts_a_cue_or_a_mark(size):
    _prims(VOLTA, "mark", font_size=size)          # check_layout looks


def test_check_layout_catches_a_cut_cue_box():
    result = compile_source(VOLTA, Settings())[1]
    prims = result.pages[0].prims
    line = next(p for p in prims if p.meta.get("role") == "volta")
    box = next(p for p in prims if p.kind == "rect"
               and p.meta.get("role") == "mark")
    box.y = line.y - box.height        # its foot on the line, as it was
    with pytest.raises(AssertionError, match="volta line"):
        check_layout(result)


def test_alternates_take_the_chord_colours():
    prims = _prims("Em7 C {Em7_A7}\n", "chord", "alternate",
                   color_chords=True)
    alternates = [p for p in prims if p.meta["role"] == "alternate"]
    assert [p.text for p in alternates] == ["(", "Em7", "A7", ")"]
    assert alternates[1].color == prims[0].color      # the Em7 of the bar
    assert alternates[2].color not in (alternates[1].color, "#000000")
    assert alternates[0].color == alternates[3].color == "#000000"


def test_plain_text_keeps_every_mark():
    text = chart_text(
        '!span"solo" C !accent !< G Am_F !stop !end !endspan\n'
        '!> C !marcato !stacc !choke G !rhythm"4 4 2"\n', Settings())
    for words in ("[solo]", "[accent]", "[cresc]", "[F stop]",
                  "[end hairpin]", "[end bracket]", "[dim]", "[marcato]",
                  "[stacc]", "[choke]", "[rhythm 4 4 2]"):
        assert words in text, words


def test_outline_and_map_get_the_same_counts(tmp_path):
    source = "---\nmap: auto\n---\n: V\nA B C D\n( E F G ) x2\n"
    payload = _spots(tmp_path, source)
    assert "V 7 (10 played)" in payload["html"]
    assert payload["replays"] == [{"line": 6, "bars": 3}]
    assert sum(r.get("bars", 0) for r in payload["rows"]) == 7
