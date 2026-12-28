"""Tap a chord for its shape: the chord boxes and shapes in a compile payload."""

import pytest

from chordc.chord import parse_chord
from chordc.chordshapes import chord_notes
from chordc.config import load_config
from chordc.web.service import EditorService


@pytest.fixture
def chords(tmp_path):
    service = EditorService(tmp_path, load_config(None))

    def run(source, **options):
        payload = service.compile_payload(source, options)
        data = payload["chords"]
        data["by_name"] = {c["name"]: c for c in data["chords"]}
        data["names"] = [data["chords"][s["chord"]]["name"] for s in data["spots"]]
        data["page"] = payload["pageSize"]
        return data

    return run


def test_one_box_per_chord_as_the_sheet_names_it(chords):
    data = chords("C N.C. * | /G Am? C\n", transpose=2)
    assert data["names"] == ["D", "Bm", "D"]
    assert len(data["chords"]) == 2
    first, second, third = data["spots"]
    assert first["x"] < second["x"] < third["x"]
    for spot in data["spots"]:
        assert spot["page"] == 0 and spot["w"] > 0 and spot["h"] > 0
        assert 0 < spot["x"] < data["page"]["width"]
        assert 0 < spot["y"] < data["page"]["height"]


def test_boxes_follow_their_page(chords):
    data = chords("C\n+++\nG\n")
    assert [spot["page"] for spot in data["spots"]] == [0, 1]


@pytest.mark.parametrize("name, notes", [
    ("Dm", "D F A"),
    ("Bbmaj7", "B♭ D F A"),
    ("C#+", "C♯ E♯ A"),
    ("Cdim7", "C E♭ G♭ A"),
    ("Bm7b5", "B D F A"),
    ("Gsus2", "G A D"),
    ("A7sus4", "A D E G"),
    ("E5", "E B"),
    ("C6/9", "C E G A D"),
    ("Cadd9", "C E G D"),
    ("F#m11", "F♯ A C♯ E G♯ B"),
    ("G13", "G B D F A E"),
    ("E7#9", "E G♯ B D G"),
    ("Cmmaj7", "C E♭ G B"),
    ("H7", "B D♯ F♯ A"),            # German B natural, typed without the option
])
def test_notes_are_spelled_from_the_root(name, notes):
    assert " ".join(chord_notes(parse_chord(name))) == notes


def test_each_instrument_has_a_shape_and_the_charts_own_wins_for_its_own(chords):
    data = chords("// G 3x0033\nG\n")
    shapes = data["by_name"]["G"]["shapes"]
    assert data["instrument"] == "guitar"
    assert list(shapes) == ["guitar", "ukulele", "mandolin"]
    assert shapes["guitar"]["frets"] == "3x0033"
    assert shapes["ukulele"]["frets"] == "0232"
    assert shapes["mandolin"]["frets"] == "0023"
    assert shapes["guitar"]["svg"].startswith("<svg")
    assert "#333333" not in shapes["guitar"]["svg"]      # follows the theme


def test_a_definition_changed_further_down_shows_where_it_applies(chords):
    data = chords("G\n//// G 3x0033\nG\n")
    frets = [data["chords"][s["chord"]]["shapes"]["guitar"]["frets"]
             for s in data["spots"]]
    assert frets == ["320003", "3x0033"]


def test_without_a_shape_the_nearest_one_says_what_it_is(chords):
    data = chords("D/F# Bb13 C\n")
    slash = data["by_name"]["D/F♯"]
    assert slash["bass"] == "F♯"
    assert slash["shapes"]["guitar"]["of"] == "D"
    assert data["by_name"]["B♭13"]["shapes"]["ukulele"]["of"] == "B♭7"
    assert data["by_name"]["C"]["shapes"]["guitar"]["of"] == ""


def test_the_sheets_instrument_is_the_default_and_dadgad_joins(chords):
    assert chords("C\n", diagram_dict="ukulele")["instrument"] == "ukulele"
    assert chords("C\n", diagram_dict="none")["instrument"] == "guitar"
    data = chords("D\n", diagram_dict="dadgad")
    assert data["instrument"] == "dadgad"
    assert list(data["chords"][0]["shapes"])[0] == "dadgad"


def test_capo_shapes_also_say_what_sounds(chords):
    source = "---\ncapo: 2\n---\nA\n"
    chord = chords(source, capo_shapes=True)["chords"][0]
    assert chord["name"] == "G"
    assert chord["sounds"] == {"capo": 2, "name": "A", "notes": ["A", "C♯", "E"]}
    assert "sounds" not in chords(source)["chords"][0]


@pytest.mark.parametrize("name, notes", [
    ("Cadd69", "C E G A D"),        # an unknown "add" number broke the sheet
    ("C11sus", "C F G B♭ D"),
])
def test_odd_spellings(name, notes):
    assert " ".join(chord_notes(parse_chord(name))) == notes
