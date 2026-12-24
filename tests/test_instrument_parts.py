import pytest

from chordc import api
from chordc.cli import main
from chordc.compile import RenderOptions, compile_source
from chordc.config import Settings
from chordc.web.service import EditorService


def sheet(body, song_key=None, settings=None, **options):
    head = f"---\nkey: {song_key}\ncapo: 2\n---\n" if song_key else ""
    _lay, result = compile_source(head + body, settings or Settings(),
                                  RenderOptions(**options))
    prims = [p for page in result.pages for p in page.prims]
    chords = [p.text for p in prims if p.meta.get("role") == "chord"]
    kicker = [p.text for p in prims if p.meta.get("role") == "kicker"]
    return chords, kicker, result.metadata


@pytest.mark.parametrize("instrument, key, chords", [
    ("bb", "F#", ["F#", "B", "C#7", "D#m/A#"]),
    ("eb", "Db", ["Db", "Gb", "Ab7", "Bbm/F"]),     # Db, not C# major
    ("f", "B", ["B", "E", "F#7", "G#m/D#"]),
])
def test_part_is_written_and_spelled_for_the_instrument(instrument, key,
                                                        chords):
    got, kicker, meta = sheet("E A B7 C#m/G#\n", "E", instrument=instrument)
    assert got == chords
    assert kicker == [f"{instrument.capitalize()} part, key of {key}"]
    assert meta["sheet_key"] == meta["key"] == key
    assert meta["capo"] == ""


def test_interval_spelling_keeps_the_function_of_a_chord():
    # bVII stays a flat seventh; no B# or double sharps
    assert sheet("Bb F# B#\n", "C", instrument="bb")[0] == ["C", "G#", "D"]
    assert sheet("A#\n", "E", instrument="bb")[0] == ["C"]


def test_no_key_still_avoids_c_sharp_major():
    assert sheet("E A B\n", instrument="eb")[0] == ["Db", "Gb", "Ab"]


def test_applies_after_key_and_capo_shapes_are_ignored():
    got, _, meta = sheet("E A\n", "E", instrument="bb", key="G",
                         capo_shapes=True)
    assert got == ["A", "D"]
    assert meta["sheet_key"] == "A"


def test_nashville_numbers_do_not_move():
    assert (sheet("E A B7\n", "E", instrument="eb", nns=True)[0]
            == sheet("E A B7\n", "E", nns=True)[0])


def test_german_notes():
    german = Settings(note_reading="german", note_writing="german")
    # concert B (H) on a Bb part is C#/Db major: Db has fewer signs
    got, kicker, _ = sheet("H B\n", "H", german, instrument="bb")
    assert got == ["Db", "C"]
    assert kicker == ["Bb part, key of Db"]


def test_h_and_lowercase_bracket_notes():
    assert sheet("H7 G/H\n", instrument="eb")[0] == ["Ab7", "E/G#"]
    lay, _ = compile_source("E\n", Settings(), RenderOptions(instrument="bb"))
    assert lay._transpose_text("Verse [e] [bm] [H]") == "Verse F# C#m C#"


def test_concert_is_unchanged_and_bad_names_are_rejected():
    assert sheet("E\n", "E", instrument="concert") == sheet("E\n", "E")
    with pytest.raises(ValueError):
        sheet("E\n", instrument="tuba")


def test_cli_parts_writes_one_pdf_each(tmp_path, capsys):
    song = tmp_path / "song.txt"
    song.write_text("---\nkey: E\n---\nE A B\n", encoding="utf-8")
    assert main([str(song), "--parts", "concert,Bb,eb"]) == 0
    names = sorted(p.name for p in tmp_path.glob("*.pdf"))
    assert names == ["song-bb.pdf", "song-concert.pdf", "song-eb.pdf"]
    with pytest.raises(SystemExit):
        main([str(song), "--parts", "concert,tuba"])


def test_api_takes_the_option():
    result = api.compile("---\nkey: C\n---\nC\n", {"instrument": "f"})
    assert result["metadata"]["sheet_key"] == "G"


def test_editor_export_of_a_part_does_not_take_the_concert_name(tmp_path):
    service = EditorService(tmp_path)
    for filename in ("song", "song.pdf"):
        _data, _type, name = service.export_bytes(
            "E\n", {"instrument": "eb"}, "pdf", filename)
        assert name == "song - Eb.pdf"
    name = service.export_bytes("E\n", {"instrument": "f"}, "pdf", "x" * 120)[2]
    assert name.endswith(" - F.pdf")
