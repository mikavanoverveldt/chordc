"""A transposing instrument's part: written key, spelling by that key."""

import pytest

from chordc.api import compile as compile_api
from chordc.compile import compile_source
from chordc.config import Settings


def sheet(body, key="F", head="", **options):
    front = f"---\ntitle: T\n{f'key: {key}' if key else ''}\n{head}---\n"
    _lay, result = compile_source(front + body, Settings(), **options)
    texts = [p.text for page in result.pages for p in page.prims if p.text]
    return " ".join(texts), result.metadata


def chords(body, **options):
    _lay, result = compile_source(body, Settings(), **options)
    return ["".join(p.text for p in page.prims
                    if p.meta.get("role") == "chord") for page in result.pages]


@pytest.mark.parametrize("instrument, written", [
    ("Bb", "G"), ("Eb", "D"), ("F", "C")])
def test_keys_and_footer(instrument, written):
    text, meta = sheet("F Bb C\n", instrument=instrument)
    assert (meta["concert_key"], meta["sheet_key"]) == ("F", written)
    assert f"{instrument.replace('b', '♭')} part" in text


@pytest.mark.parametrize("key, instrument, concert, written", [
    # a flat concert key, a sharp written one: E and B stay sharp-side
    ("F", "Bb", "E A7/C#", "F# B7/D#"),
    # written in Eb rather than D#: no B# or E# chords
    ("F#", "Eb", "F# C# B", "Eb Bb Ab"),
    ("Bb", "F", "Bb Eb F Gm", "F Bb C Dm"),
    ("Am", "Bb", "Am E Dm", "Bm F# Em"),
    ("C#m", "Eb", "C#m G# A", "Bbm F Gb"),
])
def test_spelled_by_the_written_key(key, instrument, concert, written):
    head = f"---\nkey: {key}\n---\n"
    assert chords(head + concert, instrument=instrument) == chords(
        f"---\nkey: C\n---\n{written}")


def test_key_shift_comes_first():
    _text, meta = sheet("F Bb C\n", transpose=2, instrument="Bb")
    assert (meta["concert_key"], meta["sheet_key"]) == ("G", "A")


def test_bracket_notes_move_too():
    text, _ = sheet("F\n: hit [E] now\n", instrument="Bb")
    assert "hit F# now" in text


def test_capo_shapes_and_diagrams_are_dropped():
    text, meta = sheet("F C\n", head="capo: 3\n", instrument="Bb",
                       capo_shapes=True)
    assert meta["sheet_key"] == "G"
    assert "Capo" not in text


def test_numbers_do_not_change():
    body = "---\nkey: F\n---\nF Bb C7\n"
    assert chords(body, nns=True, instrument="Eb") == chords(body, nns=True)
    for moved in ({"transpose": 2}, {"key": "A"}):
        assert chords(body, nns=True, instrument="Bb", **moved) == chords(
            body, nns=True, **moved)


@pytest.mark.parametrize("key", ["?", "Unknown"])
def test_an_unreadable_key_still_compiles(key):
    assert chords(f"---\nkey: '{key}'\n---\nC F G", instrument="Bb")


def test_mixolydian_is_not_minor():
    head = "---\nkey: Eb mixolydian\n---\n"
    assert chords(head + "Ab", instrument="Bb") == chords("Bb")


def test_no_key_still_transposes():
    assert chords("C F G", instrument="Bb") == chords("D G A")


def test_without_the_option_nothing_changes():
    text, meta = sheet("F Bb C\n")
    assert "part" not in text and "concert_key" not in meta


def test_api_rejects_an_unknown_instrument():
    assert not compile_api("C", {"instrument": "G"})["pdf_bytes"]
