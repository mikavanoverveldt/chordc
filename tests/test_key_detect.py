import pytest

from chordc.keydetect import suggest_keys
from chordc.parser import parse
from chordc.web.service import EditorService


@pytest.mark.parametrize("chart, key", [
    ("G C D G\nEm C G D", "G"),
    ("Em C G D\nEm C G D", "Em"),          # same notes as G: home decides
    ("Am F C G\nAm F E Am", "Am"),         # major V in a minor key
    ("D C G D\nD C G D", "D"),             # flat seven, still in D
    ("E7 A7 E7 B7 A7 E7", "E"),            # blues
    ("Bb F Gm Eb", "Bb"),                  # spelled as the chart spells it
    ("A E F#m D\nA E D A\nD A E F#m", "A"),  # a last vi is not home
])
def test_likeliest_key(chart, key):
    assert suggest_keys(parse(chart))[0] == key


@pytest.mark.parametrize("chart", [
    "---\nkey: C\n---\nG C D G",
    "[G]\nG C D G",                        # a key line declares it too
    "G G G G",                             # one chord says nothing
    "N.C.",
    "C F# B Eb A",                         # no key fits
    "- just some words",
])
def test_stays_quiet(chart):
    assert suggest_keys(parse(chart)) == []


def test_german_spelling():
    assert suggest_keys(parse("H E F# H", german=True), german=True)[0] == "H"


def test_editor_compile_suggests_written_key_even_when_transposed(tmp_path):
    payload = EditorService(tmp_path).compile_payload("G C D G", {"transpose": 2})
    assert payload["keySuggestions"][0] == "G"
