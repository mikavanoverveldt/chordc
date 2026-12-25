"""The editor's transpose command (`/api/transpose`)."""

import json

import pytest

from chordc.transpose_selection import transpose_lines
from chordc.web import routes
from chordc.web.service import EditorService

CHART = "---\nkey: G\n---\n: Verse\nG  D/F#  Em  C\n: Last chorus\nC  G  D  G\n"


def test_whole_chart_lands_in_a_readable_key_and_comes_back():
    up = transpose_lines(CHART, 1)
    assert "key: Ab\n" in up
    assert "Ab  Eb/G  Fm  Db\n" in up
    assert transpose_lines(up, -1) == CHART


def test_key_line_keeps_minor_quotes_comment_and_line_endings():
    source = '---\r\nkey: "Am"  # capo?\r\n---\r\nAm F E7\r\n'
    assert transpose_lines(source, 1) == (
        '---\r\nkey: "Bbm"  # capo?\r\n---\r\nBbm Gb F7\r\n')


def test_no_key_line_is_added():
    assert transpose_lines("---\ntitle: x\n---\nBb Eb F\n", 2) == \
        "---\ntitle: x\n---\nC F G\n"


def test_lines_already_moved_are_spelled_from_where_they_are():
    once = transpose_lines(CHART, 1, [7]).split("\n")
    assert once[6] == "Db  Ab  Eb  Ab"
    # Again, on the chart with only that line moved: A major, so sharps.
    moved = CHART.replace("C  G  D  G", once[6])
    assert transpose_lines(moved, 1, [7]).split("\n")[6] == "D  A  E  A"


def _post(service, body):
    class Host:
        app = service

    data = routes.answer(Host, "POST", "/api/transpose", {},
                         lambda **_: json.loads(json.dumps(body)))[0]
    return json.loads(data)


def test_route(tmp_path):
    service = EditorService(tmp_path)
    assert _post(service, {"source": "C G\n", "semitones": 2,
                           "lines": None})["source"] == "D A\n"
    german = {"source": "B F\n", "semitones": 1, "lines": None,
              "options": {"note_reading": "german"}}
    assert _post(service, german)["source"] == "H F#\n"
    for bad in ({"source": "C", "semitones": "2"},
                {"source": "C", "semitones": True},
                {"source": "C", "semitones": 1, "lines": 3},
                {"semitones": 1}):
        with pytest.raises(Exception) as caught:
            _post(service, bad)
        assert routes.failure(caught.value)[2] == 400
