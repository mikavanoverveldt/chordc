"""New notation in the features that read a chart: search, export, counts."""

import json

import pytest

from chordc.api import tokens
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.layout import Layout
from chordc.lyric_search import search_lines
from chordc.midi import export_midi
from chordc.missing_keys import guess_key
from chordc.parser import parse
from chordc.playorder import duration_seconds
from chordc.progression import find, read_query
from chordc.rehearsal import rehearsal_letters
from chordc.songmap import auto_entries
from chordc.testing import check_layout
from chordc.text_export import chart_text
from chordc.transpose import transpose_source
from chordc.web.service import EditorService

WORDS = ": Verse\n~ [Am]Mor[D7]ning [G]comes [*softly]\n"


def _texts(result, role):
    return [p for page in result.pages for p in page.prims
            if p.meta.get("role") == role]


def test_a_multi_bar_rest_counts_as_its_bars(tmp_path):
    chart = "---\ntempo: 120\nmap: auto\n---\n: Intro\nR8\nC\n( G D ) x2\n"
    lay, result = compile_source(chart, Settings(bar_numbers="row"))
    assert auto_entries(lay) == ["Intro 11 (13 played)"]
    assert [p.text for p in _texts(result, "bar_number")] == ["1", "9", "10"]
    assert duration_seconds(lay.doc) == 13 * 2
    rows = EditorService(tmp_path).compile_payload(chart, {})["rows"]
    assert [r["bars"] for r in rows if r.get("bars")] == [8, 1, 2]
    # eight bars of silence, not an eighth-note rest
    rest, played = (export_midi(f"---\ntempo: 120\n---\n{b}C\n", Settings())[0]
                    for b in ("R8\n", ""))
    assert rest != played and b"\xf8\x00\x91" in rest     # 8 x 1920 ticks


def test_words_and_cues_are_searched_without_their_chords():
    doc = parse(WORDS + 'C !"drums out" !rhythm"4 4 2" !fill"to D" G\n')
    assert search_lines(doc) == [
        "Verse", "Morning comes", "softly", "drums out", "to D"]


def test_chords_over_words_are_found_unless_beside_a_grid():
    wanted = read_query("Am D7 G")
    assert find(WORDS, wanted) == ["Verse"]
    assert find(": Verse\nC F\n~ [Am]a [D7]b [G]c\n", wanted) is None
    assert guess_key(parse(WORDS + "~ [C]and [D]so [G]on\n"))["key"] == "G"


def test_chords_over_words_get_colours_shapes_and_letters():
    lay, result = compile_source(WORDS + "@Verse chords\n", Settings(
        color_chords=True, chord_legend=True, rehearsal_letters=True))
    chords = [p for p in _texts(result, "lyric_chord") if p.parts]
    assert len({p.color for p in chords[:3]}) == 3
    assert [p.text for p in _texts(result, "diagram_title")] == [
        "Am", "D7", "G"]
    assert len(lay.chord_spots) == 6                    # each can be tapped
    assert set(rehearsal_letters(lay.doc.blocks).values()) == {"A"}


def test_reprint_beside_a_grid_keeps_its_letter_without_the_words():
    doc = parse(": Verse\nC G\n~ [C]la\n@Verse chords\n")
    assert set(rehearsal_letters(doc.blocks).values()) == {"A"}


def test_text_export_of_the_new_notation():
    assert chart_text(WORDS + "STRUM >D - U\nC {Em7_A7} !build !f G\n",
                      Settings()).splitlines() == [
        "[Verse]",
        "Am D7   G     (softly)",
        "Morning comes",
        "Strum: D> - U",
        "  (Em7 A7) BUILD f",
        "| C | G |"]


def test_words_and_strums_between_the_rows_of_a_repeat():
    chart = ": A\n( C G\n~ [Am]la [D]la\nSTRUM D U D U\nD Em ) x2\n"
    doc = parse(chart)
    assert not doc.warnings
    assert [type(b).__name__ for b in doc.blocks] == [
        "SectionTitle", "ChordRow", "LyricLine", "Strum", "ChordRow"]
    check_layout(Layout(doc, Settings()).run())
    assert "STRUM D U D U" in transpose_source(chart, 2)
    assert not [s for s in tokens(chart)["spans"]
                if s["line"] == 4 and s["type"] == "chord"]


@pytest.mark.parametrize("text", ["Am", "Em7_A7"])
def test_a_click_selects_the_small_chords(tmp_path, text):
    chart = "~ [Am]la\nC {Em7_A7}\n"
    spots = EditorService(tmp_path).compile_payload(chart, {})["spots"]
    assert text in [s["text"] for s in spots]
    json.dumps(spots)
