"""``--simplify``: beginner chords in the output, never in the source."""

import pytest

from chordc import api
from chordc.chord import parse_chord
from chordc.cli import _options_from_args, _build_parser
from chordc.compile import RenderOptions, compile_source
from chordc.config import Settings
from chordc.simplify import simplify_chord
from chordc.testing import check_layout

CASES = [
    # written, triads, sevenths
    ("C", "C", "C"),
    ("Cmaj9", "C", "Cmaj7"),
    ("C13", "C", "C7"),
    ("Cadd9", "C", "C"),
    ("C6/9", "C", "C"),
    ("C7b9#11", "C", "C7"),
    ("C(9)", "C", "C"),
    ("C7add6", "C", "C7"),
    ("Cmaj", "C", "Cmaj"),
    ("Caug", "C+", "C+"),
    ("Cdim(maj7)", "Cdim", "Cdim"),
    ("Calt", "C", "C7"),
    ("G/B", "G", "G/B"),
    ("Am11/G", "Am", "Am7/G"),
    ("Am6", "Am", "Am"),
    ("Am(maj7)", "Am", "Ammaj7"),
    ("Bm7b5", "Bdim", "Bm7b5"),
    ("Bm7(b5)", "Bdim", "Bm7b5"),
    ("Bdim7", "Bdim", "Bdim7"),
    ("E7#5", "E+", "E+7"),
    ("D7sus4", "Dsus4", "D7sus4"),
    ("Dsus2", "Dsus2", "Dsus2"),
    ("A5", "A5", "A5"),
    ("F#m7?", "(F#m)", "(F#m7)"),
    ("N.C.", "N.C.", "N.C."),
]


@pytest.mark.parametrize("written,triad,seventh", CASES)
def test_levels(written, triad, seventh):
    chord = parse_chord(written)
    assert simplify_chord(chord, "") is chord
    assert simplify_chord(chord, "triads").text() == triad
    assert simplify_chord(chord, "sevenths").text() == seventh


SOURCE = """---
key: C
---
// Cmaj9 C7 G/B
. | Cmaj9' C7 | G7/B /F | Am9
"""


def _texts(result, role):
    return [p.text for page in result.pages for p in page.prims
            if p.meta.get("role") == role]


def test_chart_and_diagrams_print_simplified():
    lay, result = compile_source(SOURCE, Settings(),
                                 RenderOptions(simplify="triads"))
    assert _texts(result, "chord") == ["C", "C", "G", "Am"]
    # the ``//`` row draws each resulting shape once
    assert _texts(result, "diagram_title") == ["C", "G"]
    assert result.metadata["sheet_key"] == "C"
    check_layout(result)


def test_simplify_follows_transposition_and_is_off_by_default():
    _lay, result = compile_source(SOURCE, Settings(),
                                  RenderOptions(transpose=2,
                                                simplify="sevenths"))
    assert _texts(result, "chord") == ["Dmaj7", "D7", "A7/C#", "/G", "Bm7"]
    _lay, plain = compile_source(SOURCE, Settings())
    assert _texts(plain, "chord") == ["Cmaj9", "C7", "G7/B", "/F", "Am9"]


def test_cli_and_api_options():
    parser = _build_parser()
    args = parser.parse_args(["--simplify", "triads", "song.txt"])
    assert _options_from_args(args).simplify == "triads"
    assert _options_from_args(parser.parse_args(["song.txt"])).simplify == ""
    reported = api.effective_options(SOURCE, {})["options"]["simplify"]
    assert reported == {"value": "", "source": "default"}
    with pytest.raises(ValueError):
        RenderOptions(simplify="easy").validate()
