from chordc.lyric_search import search_lines
from chordc.parser import parse
from chordc.web.service import EditorService

SONG = """---
title: Harbour
kicker: Set two
lyrics: *the tide* will turn
---
# tuning note, never printed
= Chorus  everyone sings
< capo off
C "let it ring"  G
- Lan[G]terns on the [C]water, [G]oh
- Solo starts in [D]
Carry me home before the morning
<<<
We   were  young
>>>
- Lan[G]terns on the [C]water, [G]oh
---
"""


def test_search_lines_are_the_printed_words():
    lines = search_lines(parse(SONG))
    assert lines == [
        "Set two", "Chorus everyone sings", "capo off", "let it ring",
        "Lanterns on the water, oh",      # markers inside words vanish, once
        "Solo starts in D",               # a marker on its own is a word
        "Carry me home before the morning", "We were young",
        "the tide will turn",
    ]


def test_library_carries_the_words(tmp_path):
    (tmp_path / "a.txt").write_text("- paper boats\nC G\n", encoding="utf-8")
    service = EditorService(tmp_path)
    assert service.library()["charts"][0]["words"] == ["paper boats"]
    (tmp_path / "a.txt").write_text("- glass rivers run\nC G\n",
                                    encoding="utf-8")
    assert service.library()["charts"][0]["words"] == ["glass rivers run"]
