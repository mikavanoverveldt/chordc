"""Notation features meeting each other."""

from chordc.config import Settings
from chordc.layout import Layout
from chordc.parser import parse
from chordc.testing import check_layout


def _marks(doc):
    return [[m.name for it in bar.items for m in it.marks]
            for block in doc.blocks for bar in getattr(block, "bars", [])]


def _fits(source):
    for size in ("M", "S", "XS"):
        settings = Settings(font_size=size)
        result = Layout(parse(source), settings).run()
        check_layout(result, settings=settings)
    return result


def test_reprint_moves_lyric_chords_alternates_and_cue_text():
    doc = parse(': Chorus\nC {Em7} !"to [C]"\n~ [G]sing\n!f\n@Chorus +2\n')
    bars = [bar for b in doc.blocks for bar in getattr(b, "bars", [])]
    assert [c.root for c in bars[-1].alternate] == ["F#"]
    assert bars[-1].items[0].marks[0].name == "f"   # waited for the reprint
    assert [m.arg for it in bars[-1].items for m in it.marks
            if m.name == "text"] == ["to [D]"]
    lyric = [b for b in doc.blocks if hasattr(b, "parts")][-1]
    assert lyric.parts[0][0].chord.root == "A"


def test_chords_only_reprint_of_a_lyric_section_keeps_its_chords():
    doc = parse(": Tag\n~ [Am]only [G]words\n@Tag chords\n")
    lines = [b for b in doc.blocks if hasattr(b, "parts")]
    assert [m.chord.root for m, _ in lines[-1].parts] == ["A", "G"]
    assert not any(words.strip() for _m, words in lines[-1].parts)


def test_openers_stay_together_and_wait_for_the_next_chord():
    assert _marks(parse("C D !p !<\nG\n")) == [[], [], ["p", "<"]]
    assert _marks(parse('( C D !span"x" !mf !fill ) G !endspan\n')) == [
        [], ["fill"], ["mf", "span", "endspan"]]


def test_rows_under_a_strum_pattern_keep_clear_of_it():
    _fits('STRUM D - D U - U D U\n!span"gtr" G {Em7_A7} !fill C !endspan\n')


def test_dynamics_go_under_the_rhythm():
    prims = _fits('!f G !rhythm"4 8 8 2" C\n').pages[0].prims
    notes = [p.y for p in prims if "rhythm" in p.meta]
    dynamic = next(p for p in prims if p.text == "f")
    assert dynamic.y - 0.72 * dynamic.size > max(notes)
