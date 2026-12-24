"""Left-handed diagrams: the whole fretboard drawing is mirrored."""
import pytest

from chordc import api
from chordc.cli import _settings_from_args, _build_parser
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.spacing import PAGE_INSET

#: a barre with a position label and fingering, muted strings, and a // row
SRC = "// Bb x68886x12341 C\n.. Bb C G F#m\n"


def _prims(source, **settings):
    _lay, result = compile_source(source, Settings().merged(settings))
    return [p for page in result.pages for p in page.prims]


def test_every_diagram_primitive_is_mirrored_and_nothing_else_moves():
    right = _prims(SRC)
    left = _prims(SRC, left_handed=True)
    assert len(right) == len(left)
    mirrored = []
    for a, b in zip(right, left):
        if a.meta.get("role") != "diagram":
            assert a == b
            continue
        assert (a.kind, a.text, a.y) == (b.kind, b.text, b.y)
        w = a.width if a.kind == "rect" else 0
        axis = a.x + b.x + w
        mirrored.append(axis)
        if a.kind == "line":
            assert a.x2 + b.x2 == pytest.approx(axis)
    # one axis per grid: //-row and inline diagrams, two and four of them
    assert len({round(v, 3) for v in mirrored}) >= 5
    assert {"rect", "circle", "line", "text"} <= {
        p.kind for p in left if p.meta.get("role") == "diagram"}


def test_fingering_and_position_label_follow_the_strings():
    def texts(**settings):
        return [p for p in _prims("// Bb x68886x12341\n", **settings)
                if p.meta.get("role") == "diagram" and p.kind == "text"]

    for left_handed in (False, True):
        items = texts(left_handed=left_handed)
        label = next(p for p in items if p.text == "VI")
        muted = next(p for p in items if p.text == "x")
        fingers = [p.text for p in sorted(items, key=lambda p: p.x)
                   if p.text in "1234"]
        if left_handed:
            assert fingers == list("14321")
            assert label.align == "left" and label.x > muted.x
        else:
            assert fingers == list("12341")
            assert label.align == "right" and label.x < muted.x


def test_option_reaches_the_cli_and_the_editor():
    args = _build_parser().parse_args(["song.txt", "--left-handed"])
    assert _settings_from_args(args).left_handed is True
    plain = api.compile(SRC, {})
    assert api.compile(SRC, {"left_handed": True})["pdf_base64"] \
        != plain["pdf_base64"]
    reported = api.effective_options(SRC, {"left_handed": True})["options"]
    assert reported["left_handed"] == {"value": True, "source": "override"}


def test_label_of_a_diagram_at_the_right_edge_stays_on_the_page():
    # eight grids in the last bar push the last one against the page edge
    lay, result = compile_source(
        "// C x8aa98x\n.. G G G C_C_C_C_C_C_C_C\n",
        Settings().merged({"left_handed": True}))
    label = max((p for p in result.pages[0].prims if p.text == "VIII"),
                key=lambda p: p.x)
    assert label.x > 560                    # it really is at the edge
    width = lay._text_width(label.text, label.font, label.size)
    assert label.x + width <= lay.page_w - PAGE_INSET
