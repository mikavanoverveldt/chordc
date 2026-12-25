"""Library search ``chords:``: a progression in any key, and where it is."""

import pytest

from chordc.progression import find, read_query
from chordc.web.service import EditorService
from test_drive import editor, google, library  # noqa: F401  (fixtures)

SONG = """---
title: Lantern Road
key: C
---
: Intro
C G C G

: Verse
(Am7 F C/E Gsus4 G)

: Chorus
F G Em7 Am
"""


def sections(query, source=SONG):
    return find(source, read_query(query))


@pytest.mark.parametrize("query", [
    "F G Em Am",            # as written, sevenths left out
    "Bb C Am Dm",           # any key
    "4 5 3m 6m",            # numbers
    "4 5 3- 6-",
    "4-5-3m-6m",
    "f g em am",            # typed without Shift
])
def test_names_and_numbers_in_any_key(query):
    assert sections(query) == ["Chorus"]


def test_quality_bass_and_sus():
    assert sections("F G E Am") is None                 # E is not Em
    assert sections("Am F C G") == ["Verse"]            # Gsus4 G is one G
    assert sections("F C/E G") == ["Verse"]
    assert sections("F C/G G") is None
    assert sections("E A", ": Riff\nE5 A5\n") == ["Riff"]


def test_an_untyped_bass_does_not_split_a_chord():
    walk = ": A\nF C C/E G/B\n"
    assert sections("F C G/B", walk) == ["A"]
    assert sections("F C C/E G", walk) == ["A"]
    assert sections("F C/E G", walk) is None          # C comes between
    assert sections("F C G/D", walk) is None


def test_a_minor_dash_survives_commas_and_bars():
    for query in ("4,5,3-,6-", "4|5|3-|6-"):
        assert sections(query) == ["Chorus"]


def test_stays_inside_a_section():
    assert sections("C G Am") == ["Verse"]      # not Intro's G into Verse's Am
    assert sections("Am F C G Am F G Em") is None       # nor Verse into Chorus
    assert sections("F G", "F G\n: Out\nC\n") == []     # before any title


def test_repeats_endings_and_similes_are_played_out():
    assert sections("G Am") == ["Verse"]                # round the repeat
    endings = ": A\n(C F 1. G) 2. Am\n"                 # C F G C F Am
    assert sections("G C F Am", endings) == ["A"]
    assert sections("G Am", endings) is None
    assert sections("C G C G", ": A\nC_G %\n") == ["A"]
    assert sections("F G", "<= Bridge\nF G\n") == ["Bridge"]


@pytest.mark.parametrize("query", ["", "C", "C C7", "C huh", "1 G", "4 9"])
def test_queries_that_say_nothing(query):
    with pytest.raises(ValueError):
        read_query(query)


def test_library_search(tmp_path):
    (tmp_path / "set").mkdir()
    (tmp_path / "set" / "lantern.txt").write_text(SONG, "utf-8")
    (tmp_path / "other.txt").write_text("C F C F\n", "utf-8")
    service = EditorService(tmp_path)
    service.library()
    assert service.search_chords("4 5 3m 6m")["matches"] == {
        "set/lantern.txt": ["Chorus"]}
    # an edit is found once the library has been listed again
    (tmp_path / "other.txt").write_text("D E C#m F#m\n", "utf-8")
    service.library()
    assert set(service.search_chords("4 5 3m 6m")["matches"]) == {
        "set/lantern.txt", "other.txt"}


def test_search_over_http_in_drive(editor, library):  # noqa: F811
    library.create("lantern.txt", SONG)
    status, body = editor.call("/api/library")
    assert status == 200
    status, body = editor.call("/api/search?chords=4+5+3m+6m")
    assert status == 200 and body["matches"] == {"lantern.txt": ["Chorus"]}
    status, body = editor.call("/api/search?chords=C")
    assert status == 400 and "two different chords" in body["error"]
