"""Section positions for the viewer's jump chips."""

from chordc.web.service import EditorService

SONG = """---
title: Night Ferry
key: G
---
: Intro
G D Em C

= Verse  soft
<1 G C D G
<= Turn
Am D G G

+ Chorus
C D G Em
"""


def _sections(tmp_path, **options):
    return EditorService(tmp_path).compile_payload(SONG, options)["sections"]


def test_titles_and_boxed_floats_in_order_across_pages(tmp_path):
    found = _sections(tmp_path)
    assert [(s["title"], s["page"]) for s in found] == [
        ("Intro", 0), ("Verse", 0), ("Turn", 0), ("Chorus", 1)]
    assert 0 < found[0]["top"] < found[0]["bottom"] < found[1]["top"]
    assert found[1]["bottom"] < found[2]["bottom"]


def test_titles_read_as_printed(tmp_path):
    song = ": To [A]\nG\n: End\nG\n"
    found = EditorService(tmp_path).compile_payload(
        song, {"transpose": 2})["sections"]
    assert [s["title"] for s in found] == ["To B", "End"]
