"""``--lyrics-only``: titles and words, nothing else."""

from chordc.cli import _build_parser, _options_from_args
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.lyrics_only import plain_words
from chordc.web.service import EditorService

SONG = """---
title: Night Bus
artist: Nobody
key: C
capo: 2
---
//// C x32010
< intro
C G Am F  D.C.
: Verse  in [C]
C G Am F
-The night bus hums along the lane
Am F C G

i- nobody rings the bell
= Chorus
TAB
RULER
+
-Take me home
"""


def words(source=SONG, **options):
    return compile_source(source, Settings(), lyrics_only=True, **options)


def texts(result, role=None):
    return [p.text for page in result.pages for p in page.prims
            if p.kind == "text" and (role is None or p.meta.get("role") == role)]


def test_only_header_titles_and_words_are_drawn():
    _lay, result = words()
    assert texts(result, "lyrics") == [
        "Verse  in C", "The night bus hums along the lane",
        "nobody rings the bell", "Chorus", "Take me home"]
    roles = {p.meta.get("role") for page in result.pages for p in page.prims}
    assert not roles & {"chord", "barline", "float", "tab_line", "ruler",
                        "nav_label"}
    assert not any("Capo" in t for t in texts(result))
    assert len(result.pages) == 1 and not result.warnings
    body = [p for p in result.pages[0].prims
            if p.text == "Take me home"][0]
    assert body.size >= 14 and body.meta["src"]["line"] == 20


def test_plain_words_follow_the_transposition():
    lay, _ = words(transpose=2)
    assert plain_words(lay) == (
        "Night Bus\nNobody\n\nVerse  in D\nThe night bus hums along the lane\n"
        "nobody rings the bell\n\nChorus\nTake me home\n")


def test_long_song_pages_without_splitting_a_verse():
    source = "".join(f": Verse {n}\n" + "-la la la\n" * 8 for n in range(1, 9))
    _lay, result = words(source)
    assert len(result.pages) > 1
    for page in result.pages:
        lines = [p.text for p in page.prims if p.meta.get("role") == "lyrics"]
        assert lines[0].startswith("Verse") and len(lines) % 9 == 0
    assert texts(result, "footer_page")[0] == f"page 1 of {len(result.pages)}"


def test_one_page_that_cannot_fit_stays_readable():
    _lay, result = words("-la la\n" * 80, one_page=True)
    body = [p for p in result.pages[0].prims
            if p.meta.get("role") == "lyrics"]
    assert len(result.pages) > 1 and body[0].size == 16
    assert result.warnings[-1].message.endswith("pages")


def test_markdown_lyrics_and_a_chart_without_words():
    _lay, result = words("C G\n", lyrics="Hello **there**")
    assert texts(result, "lyrics") == ["Hello ", "there"]
    assert len(result.pages) == 1
    _lay, result = words("C G\n")
    assert "no words" in result.warnings[0].message


def test_cli_flag_and_export(tmp_path):
    args = _build_parser().parse_args(["song.txt", "--lyrics-only"])
    assert _options_from_args(args).lyrics_only is True
    data, _type, name = EditorService(tmp_path).export_bytes(
        SONG, {}, "words", "night-bus.txt")
    assert name == "night-bus words.txt"
    assert b"Take me home" in data and b"Am F" not in data
