"""``~`` lines: chords above the words."""

from chordc.compile import compile_source
from chordc.config import Settings
from chordc.fonts import text_width
from chordc.testing import check_layout
from chordc.transpose import transpose_source


def lay_out(source, **options):
    settings = Settings()
    _lay, result = compile_source(source, settings, **options)
    check_layout(result, settings=settings)
    prims = [p for page in result.pages for p in page.prims if p.kind == "text"]
    return result, prims


def chords(prims):
    return [p for p in prims if p.meta.get("role") == "lyric_chord"]


def words(prims):
    return [p for p in prims if p.font == "body" and "line" in p.meta]


def test_each_chord_starts_at_its_syllable():
    result, prims = lay_out("~ Early in the [G]morning light")
    chord, = chords(prims)
    text, = words(prims)
    assert text.text == "Early in the morning light"
    before = text_width("Early in the ", "body", text.size, Settings())
    assert abs(chord.x - (text.x + before)) < 0.01
    assert chord.y < text.y
    assert not result.warnings


def test_chords_follow_transpose_capo_and_nashville():
    source = "---\nkey: C\ncapo: 2\n---\n~ [C]one [G/B]two [Am]three"
    assert [p.text for p in chords(lay_out(source, transpose=2)[1])] \
        == ["D", "A/C#", "Bm"]
    assert [p.text for p in chords(lay_out(source, capo_shapes=True)[1])] \
        == ["Bb", "F/A", "Gm"]
    assert [p.text for p in chords(lay_out(source, nns=True)[1])] \
        == ["1", "5/7", "6m"]


def test_crowded_chords_split_the_word_with_a_hyphen():
    _result, prims = lay_out("~ [C#m7b5]e[Bbmaj7]ven")
    assert [p.text for p in words(prims)] == ["e", "ven", "-"]
    # a hyphen already written is not doubled
    _result, prims = lay_out("~ [C#m7b5]e-[Bbmaj7]ven")
    assert [p.text for p in words(prims)] == ["e-", "ven"]


def test_long_line_wraps_with_chords_kept_over_their_words():
    body = " ".join(f"[G]word{n} and more" for n in range(20))
    _result, prims = lay_out("~ " + body)
    lines = sorted({p.y for p in words(prims)})
    assert len(lines) > 1
    assert " ".join(p.text for p in words(prims)) == body.replace("[G]", "")
    for chord in chords(prims):
        below = min(y for y in lines if y > chord.y)
        assert any(p.y == below and p.x <= chord.x + 0.01 for p in words(prims))
    # a word wider than the page breaks inside, hyphenated
    _result, prims = lay_out("~ [C]" + "la" * 150)
    assert [p.text for p in words(prims)].count("-") >= 1


def test_key_line_rebases_nashville_numbers():
    source = "---\nkey: C\n---\n~ [C]one\n[D]\n~ [D]two"
    assert [p.text for p in chords(lay_out(source, nns=True)[1])] == ["1", "1"]


def test_non_chords_print_as_written_and_warn():
    result, prims = lay_out("~ [*softly]hush [Stop]now [C oops")
    assert [p.text for p in chords(prims)] == ["softly", "Stop"]
    messages = [w.message for w in result.warnings]
    assert any("'Stop' is not a chord" in m for m in messages)
    assert any("unclosed '['" in m for m in messages)
    assert len(messages) == 2


def test_source_transpose_moves_only_the_marks():
    source = '~ [C]Say "A [G/B]day" #1 [*A note]\nC G\n'
    assert transpose_source(source, 2) \
        == '~ [D]Say "A [A/C#]day" #1 [*A note]\nD A\n'


def test_empty_source_line_separates_verses():
    def gap(source):
        ys = sorted({p.y for p in words(lay_out(source)[1])})
        return ys[1] - ys[0]

    assert gap("~ [C]one\n\n~ [C]two") > gap("~ [C]one\n~ [C]two") + 5
