import base64

from chordc.api import compile as api_compile
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.singer_keys import parse_singers
from chordc.transpose import transpose_source

SONG = "---\ntitle: T\nkey: Am\nkeys: Mary Jane Cm, Sam: G, nobody\n---\nAm F C G\n"


def test_entries_names_and_minor_mode():
    assert parse_singers("Mary Jane Cm, Sam: G, , Bo bb, Al F#", "Am") == (
        [("Mary Jane", "Cm"), ("Sam", "Gm"), ("Al", "F#m")], ["Bo bb"])
    assert parse_singers("Ed Gb major, Di Eb min", "C") == (
        [("Ed", "Gbmajor"), ("Di", "Ebmin")], [])
    assert parse_singers("Anna Bb", "G") == ([("Anna", "Bb")], [])
    assert parse_singers("Anna Bb", "Cmaj") == ([("Anna", "Bb")], [])


def test_metadata_warnings_and_compile_in_a_singer_key():
    result = api_compile(SONG, {})
    assert result["metadata"]["singers"] == [
        {"name": "Mary Jane", "key": "Cm"}, {"name": "Sam", "key": "Gm"}]
    messages = [d["message"] for d in result["diagnostics"]]
    assert any("invalid singer key 'nobody'" in m for m in messages)
    _, shown = compile_source(SONG, Settings(), key="Gm")
    assert shown.metadata["sheet_key"] == "Gm"


def test_needs_the_song_key():
    _, result = compile_source("---\nkeys: Sam G\n---\nC\n", Settings())
    assert "singers" not in result.metadata
    assert any("need the song's 'key:'" in w.message for w in result.warnings)


def test_without_keys_nothing_changes():
    _, result = compile_source("---\nkey: C\n---\nC F\n", Settings())
    assert "singers" not in result.metadata and not result.warnings


def test_transposing_the_file_keeps_the_singers_keys():
    moved = transpose_source(SONG, 2)
    assert "keys: Mary Jane Cm, Sam: G, nobody\n" in moved
    assert "key: Bm\n" in moved


def test_shift_from_a_singer_key_spells_for_the_key_reached():
    song = "---\nkey: D\nkeys: Anna Bb\n---\nD G A Bm\n"
    _, shown = compile_source(song, Settings(), key="Bb", transpose=1)
    chords = [p.text for p in shown.pages[0].prims if getattr(p, "text", None)]
    assert {"B", "E", "F#", "G#m"} <= set(chords) and "Gb" not in chords
    assert shown.metadata["sheet_key"] == "B"
