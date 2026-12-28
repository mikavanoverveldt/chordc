"""``@Name`` prints an earlier section again (SPEC 1.6)."""

from chordc.api import tokens
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.parser import ChordRow, SectionTitle, TextLine, parse
from chordc.transpose import transpose_source

SONG = """---
key: F
---
= Chorus
$ F Bb "hold" C F fine
- we sing it in [F]

: Verse
Dm Gm
"""


def chords(row):
    return " ".join(i.chord.text() for b in row.bars for i in b.items)


def rows(doc):
    return [b for b in doc.blocks if isinstance(b, ChordRow)]


def test_reprints_title_rows_and_text_without_road_signs():
    doc = parse(SONG + "@chorus\n")
    title, row, text = doc.blocks[-3:]
    assert (title.text, title.delimiter) == ("Chorus", True)
    assert chords(row) == "F Bb C F" and text.text == "we sing it in [F]"
    assert [b.marker for b in row.bars] == [None] * 4
    assert not row.bars[-1].fine and not row.bars[-1].double_close
    assert rows(doc)[0].bars[0].marker == "$"      # the original keeps its sign
    assert doc.warnings == []


def test_modulates_from_the_written_section_not_an_earlier_reprint():
    doc = parse(SONG + "@Chorus +2\n@Chorus +2 chords\n")
    assert [chords(r) for r in rows(doc)[-2:]] == ["G C D G"] * 2
    assert chords(rows(doc)[0]) == "F Bb C F"
    # "+2" typed against the name works too
    assert chords(rows(parse(SONG + "@Chorus+2\n"))[-1]) == "G C D G"
    assert [b.text for b in doc.blocks if isinstance(b, TextLine)
            and not b.blank] == ["we sing it in [F]", "we sing it in [G]"]


def test_float_sections_key_lines_and_repeats_of_a_reprint():
    doc = parse("<= A\n[C]\nC G\n<= B\nF G\n@A +1\n%\n")
    copy_a, after = rows(doc)[-2:]
    assert copy_a.float_left == "A" and chords(copy_a) == "Db Ab"
    assert copy_a.key == "Db"
    # up a step from G is Ab major, not G#
    doc = parse("---\nkey: G\n---\n: V\nG C\n@V +1\n")
    assert chords(rows(doc)[-1]) == "Ab Db"
    assert after.bars[0].items[0].simile == 1 and len(doc.warnings) == 0


def test_every_primitive_of_the_copy_maps_to_the_recall_line():
    source = SONG + "@Chorus\n"
    recall_line = len(source.splitlines())
    _layout, result = compile_source(source, Settings())
    copied = result.rows[-1]
    assert copied.src["line"] == recall_line
    assert {s["line"] for s in copied.bar_sources} == {recall_line}
    assert any(p.text == "Chorus" and p.meta["src"]["line"] == recall_line
               for p in result.pages[0].prims if p.kind == "text")


def test_unknown_name_warns_with_a_suggestion_and_keeps_the_cue():
    doc = parse(SONG + "@Chrous +2\n")
    (warning,) = doc.warnings
    assert warning.code == "unknown_section"
    assert "did you mean '@Chorus'" in warning.message
    assert warning.fix["replacement"] == "Chorus"
    assert (warning.fix["range"]["col"], warning.fix["range"]["end_col"]) == (2, 8)
    assert isinstance(doc.blocks[-1], SectionTitle)
    assert doc.blocks[-1].text == "Chrous"
    # a name that is only defined further down is unknown too
    assert parse("@Verse\n: Verse\nC\n").warnings[0].code == "unknown_section"


def test_source_transposition_and_highlighting_leave_the_name_alone():
    text = ": Part B\nC G\n@Part B +2 chords  # last time\n"
    assert transpose_source(text, 2).splitlines()[1:] == [
        "D A", "@Part B +2 chords  # last time"]
    spans = [(s["type"], s["text"]) for s in tokens(text)["spans"]
             if s["line"] == 3]
    assert spans == [("section_title", "@Part B +2 chords"),
                     ("comment", "# last time")]
