"""The "chords in this song" strip (``chord_legend``)."""

from chordc.compile import compile_source
from chordc.config import Settings
from chordc.testing import check_layout

SONG = """---
key: G
capo: 2
---
/// G/B x20033
[Verse]
G G/B C (Em)
G. C N.C. % Em
"""

ON = Settings(chord_legend=True)


def strip(result):
    """The name labels of the strip on the first page."""
    return [p for p in result.pages[0].prims
            if p.meta.get("role") == "diagram_title"]


def names(source=SONG, settings=ON, **options):
    _lay, result = compile_source(source, settings, **options)
    check_layout(result, settings=settings)
    return [p.text for p in strip(result)]


def test_each_chord_once_in_order_with_own_definition():
    assert names() == ["G", "G/B", "C", "Em"]
    # without the definition there is no shape, so the slash chord is left out
    assert names(SONG.replace("/// G/B x20033\n", "")) == ["G", "C", "Em"]


def test_follows_transposition_and_capo_shapes():
    assert names(transpose=2) == ["A", "D", "F#m"]
    assert names(capo_shapes=True) == ["F", "A#", "Dm"]


def test_off_by_default_or_without_diagrams():
    assert names(settings=Settings()) == []
    assert names(show_diagrams=False) == []


def test_strip_sits_between_header_and_chart():
    source = "[Verse]\nG C D"
    _lay, plain = compile_source(source, Settings())
    _lay, result = compile_source(source, ON)
    bottom = max(p.y for p in result.pages[0].prims
                 if p.meta.get("role") == "diagram")
    assert 46.9 < min(p.y for p in strip(result))
    assert bottom < result.rows[0].top
    assert result.rows[0].top > plain.rows[0].top


def test_many_chords_wrap_and_stay_on_the_page():
    roots = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    chords = [r + q for q in ("", "m", "m7b5") for r in roots]
    source = "\n".join(" ".join(chords[i:i + 4])
                       for i in range(0, len(chords), 4))
    for size in ("M", "XS"):
        settings = Settings(chord_legend=True, font_size=size)
        _lay, result = compile_source(source, settings)
        check_layout(result, settings=settings)
        titles = strip(result)
        assert len(titles) == len(chords)
        assert len({p.y for p in titles}) > 1


def test_nashville_numbers_follow_key_lines_like_the_bars():
    # G and D are each the "1" of their own section
    assert names("[G]\nG C\n[D]\nD G", nns=True) == ["1", "4", "1", "4"]


def test_chords_without_a_shape_are_named_once():
    _lay, result = compile_source("C G/B C13\nG/B C", ON)
    (warning,) = [w.message for w in result.warnings]
    assert "no diagram for G/B, C13 " in warning
