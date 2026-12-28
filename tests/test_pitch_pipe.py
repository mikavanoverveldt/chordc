from chordc import RenderOptions
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.pitch_pipe import start_midi
from chordc.transpose import transpose_source

SONG = "---\nkey: D\ncapo: 2\nstart: F#4\n---\nD G A D\n"


def _meta(source, **options):
    result = compile_source(source, Settings(), RenderOptions(**options))[1]
    return result.metadata, [w.message for w in result.warnings]


def test_note_names():
    assert start_midi("C4") == 60
    assert start_midi("bb") == 70
    assert start_midi("B#3") == 60
    assert start_midi("H3", german=True) == 59
    assert start_midi("B3", german=True) == 58
    assert start_midi("do") is None


def test_pitches_follow_transposition_but_not_capo_shapes():
    meta, warnings = _meta(SONG, transpose=-2)
    assert (meta["tonic"], meta["start_midi"], meta["start_name"]) == (
        "C", "64", "E4")
    assert not warnings
    shapes, _ = _meta(SONG, capo_shapes=True)
    assert shapes["sheet_key"] == "C"
    assert (shapes["tonic"], shapes["start_midi"]) == ("D", "66")
    assert _meta(SONG, key="E")[0]["start_name"] == "G#4"


def test_minor_key_and_no_key():
    assert _meta("---\nkey: F#min\n---\nF#m\n")[0]["tonic"] == "F#m"
    for key, tonic in (("A Minor", "Am"), ("G Mixolydian", "G"), ("Dmaj", "D")):
        assert _meta(f"---\nkey: {key}\n---\nC\n")[0]["tonic"] == tonic
    meta = _meta("C F\n")[0]
    assert "tonic" not in meta and "start_midi" not in meta


def test_bad_start_warns_and_is_ignored():
    meta, warnings = _meta("---\nstart: high\n---\nC\n")
    assert "start_midi" not in meta
    assert any("invalid starting note" in message for message in warnings)


def test_source_transpose_moves_the_start_line():
    assert "start: G#4\n" in transpose_source(SONG, 2)
    assert "start: C5\n" in transpose_source("---\nstart: B4\n---\nC\n", 1)
    assert "start: F#4\n" in transpose_source(SONG, 0)
