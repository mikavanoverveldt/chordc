import json

import pytest

from chordc.swap import substitutes
from chordc.web.browser import handle, start


def swaps(source, column=0, **options):
    reply = substitutes(source, 1, column, **options)
    return {item["chord"]: item["reason"] for item in reply["items"]}


def test_the_dominant_in_c():
    found = swaps("C Am F G7", 7, key="C")
    assert found["Db7"] == "tritone substitute for G7"
    assert found["Dm7_G7"].startswith("ii")
    assert found["Bb7"].startswith("backdoor")
    assert "G7sus4" in found and "G7" not in found


def test_spelling_and_reasons_follow_the_key():
    found = swaps("D G A7 D", 2, key="D")
    assert found["Em"] == "relative minor"
    assert found["Gm"] == "borrowed from D minor"
    assert "Bb" in found and "A#" not in found      # bVI in a sharp key
    assert found["E7"] == "secondary dominant into A, the next chord"
    assert "Gsus4" not in found                     # C# is not in a G chord's sus4


def test_key_is_guessed_and_minor_keys_have_their_dominant():
    reply = substitutes("Am Dm E7 Am", 1, 6)
    assert (reply["key"], reply["guessed"]) == ("A minor", True)
    chords = [item["chord"] for item in reply["items"]]
    assert {"G#dim7", "Bm7b5_E7", "Bb7", "E7b9"} <= set(chords)


def test_colours_stay_in_the_key_unless_the_chord_leaves_it():
    assert {"C9", "C13", "C7sus4"} <= set(swaps("C7 F", key="C"))   # V of IV
    assert "G#m7b5" not in swaps("G#dim7 Am", key="Am")             # no F#


def test_a_guessed_key_takes_the_chart_s_flats_or_sharps():
    assert substitutes("Gb Cb Db7 Gb", 1, 0)["key"] == "Gb"
    assert substitutes("F# B C#7 F#", 1, 0)["key"] == "F#"


def test_no_second_ii_in_front_of_a_dominant_that_has_one():
    assert not any("_" in chord for chord in swaps("Dm7_G7 C", 4, key="C"))


def test_the_chart_keeps_its_own_writing():
    assert "E-7" in swaps("Cmaj7 A-7 D-7 G7", 6)
    assert "Cadd9/E" in swaps("C/E F G C")          # the bass still fits
    assert "Am/E" not in swaps("C/E F G C")
    german = swaps("H7 E", german=True)
    assert german["F7"] == "tritone substitute for H7" and "F#m7_H7" in german


def test_only_a_chord_of_a_chord_line_has_substitutes():
    for source, column in (("- Am I late", 2), ("C  G", 2), ("NC", 0)):
        assert substitutes(source, 1, column)["chord"] is None
    reply = substitutes("  C_G7", 1, 4)
    assert (reply["chord"], reply["start"], reply["end"]) == ("G7", 4, 6)


@pytest.mark.parametrize("body, status", [
    ('{"source": "---\\nkey: F\\n---\\nC7 F", "line": 4, "column": 0}', 200),
    ('{"source": "C", "line": "x"}', 400),
])
def test_route(tmp_path, body, status):
    start(json.dumps({"folder": str(tmp_path), "role": "compute"}))
    code, _headers, data = handle("POST", "/api/swap", body)
    assert code == status
    if status == 200:
        assert '"key": "F"' in data.decode()
