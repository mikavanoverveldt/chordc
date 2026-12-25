"""Dynamics ``!pp`` .. ``!sfz`` (SPEC 1.1)."""

from chordc import Settings, check_layout
from chordc.fonts import synthetic_italic
from chordc.layout import Layout
from chordc.parser import parse


def _layout(source, **options):
    result = Layout(parse(source), Settings(**options)).run()
    check_layout(result, settings=Settings(**options))
    return result


def _find(result, role_mark=True):
    return [p for page in result.pages for p in page.prims
            if (p.meta.get("role") == "mark") == role_mark]


def test_every_dynamic_prints_under_its_chord():
    source = "!pp C !p D !mp E !mf F\n!f G !ff A !sfz B_!p C\n"
    assert parse(source).warnings == []
    result = _layout(source)
    marks = _find(result)
    assert [p.text for p in marks] == [
        "pp", "p", "mp", "mf", "f", "ff", "sfz", "p"]
    chords = {p.text: p for p in reversed(_find(result, False))
              if p.kind == "text"}          # first of each name
    for mark, name in zip(marks, "CDEF"):
        assert mark.x == chords[name].x and mark.y > chords[name].y
    assert marks[-1].x > marks[-2].x        # mid-bar: under its own chord
    assert result.rows[0].bottom <= min(
        p.y for p in _find(result, False) if p.text in ("G", "A", "B"))


def test_dynamic_at_a_line_end_goes_to_the_next_bar():
    rows = parse("C D !f\n= Chorus\nG A !p\n").blocks
    found = [(it.raw, m.name, m.after) for block in rows
             for bar in getattr(block, "bars", [])
             for it in bar.items for m in it.marks]
    assert found == [("G", "f", False), ("A", "p", True)]


def test_crowded_and_trailing_dynamics_do_not_overlap():
    for font in ("PatrickHand", "BonaNova"):
        result = _layout("!f !sfz C_!ff D_!mp E_!pp F G !ff !p\n",
                         text_font=font)
        marks = _find(result)
        widths = [Layout(parse(""), Settings(text_font=font))._text_width(
            p.text, p.font, p.size) for p in marks]
        for a, w, b in zip(marks, widths, marks[1:]):
            assert a.x + w < b.x
        assert synthetic_italic(marks[0].font, Settings(text_font=font))
