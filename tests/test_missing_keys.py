import pytest

from chordc.missing_keys import guess_key
from chordc.parser import parse
from chordc.web.service import EditorService


@pytest.mark.parametrize("source, key", [
    ("C G Am F\nC G F C", "C"),
    ("Am Dm E7 Am", "Am"),               # harmonic minor, not C
    ("Bb Eb F7 Bb", "Bb"),               # flat spelling follows the chart
    ("E7 A7 B7 E7", "E"),                # blues
    (": Verse\nG D Em C\nG D C G", "G"),
])
def test_clear_keys(source, key):
    assert guess_key(parse(source)) == {"key": key, "confidence": "sure"}


def test_ambiguous_chart_is_unsure_and_names_the_runner_up():
    guess = guess_key(parse("C F"))
    assert guess["confidence"] == "unsure"
    assert {guess["key"], guess["other"]} == {"C", "F"}


def test_a_later_key_change_does_not_move_the_opening_key():
    doc = parse("C F G C\n[E]\nE A B7 E\nE A B7 E")
    assert guess_key(doc)["key"] == "C"


def test_power_chords_alone_are_never_more_than_a_guess():
    assert guess_key(parse("A5 D5 E5"))["confidence"] == "unsure"


def test_key_line_in_the_chart_wins():
    assert guess_key(parse("[F#m]\nD E")) == {"key": "F#m", "confidence": "sure"}


def test_german_spelling():
    doc = parse("H E F# H", german=True)
    assert guess_key(doc, german=True)["key"] == "H"


def test_no_chords_no_guess():
    assert guess_key(parse("; just some words")) is None


def test_library_guesses_only_for_charts_without_a_key(tmp_path):
    (tmp_path / "a.txt").write_text("G C D G\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("---\nkey: D\n---\nG C D G\n", encoding="utf-8")
    charts = {c["path"]: c for c in EditorService(tmp_path).library()["charts"]}
    assert charts["a.txt"]["guess"]["key"] == "G"
    assert "guess" not in charts["b.txt"]
