"""``STRUM`` lines: arrows and counts."""

from chordc.api import tokens
from chordc.layout import layout
from chordc.parser import parse
from chordc.testing import check_layout
from chordc.transpose import transpose_source


def draw(src, **options):
    result = layout(parse(src), **options)
    check_layout(result)
    return result


def prims(result, role):
    return [p for page in result.pages for p in page.prims
            if p.meta.get("role") == role]


def counts(result):
    return " ".join(p.text for p in prims(result, "strum_count"))


def test_arrows_mutes_accents_and_counts():
    result = draw("STRUM >D - x U> - u d U  # feel\nG C\n")
    assert not result.warnings and not parse("STRUM D U\n").warnings
    assert len(prims(result, "strum_down")) == 2
    assert len(prims(result, "strum_up")) == 3
    assert len(prims(result, "strum_mute")) == 2          # one X
    assert len(prims(result, "strum_miss")) == 2
    assert len(prims(result, "strum_accent")) == 4        # two ">"
    assert counts(result) == "1 & 2 & 3 & 4 &"
    assert [p.text for p in prims(result, "chord")] == ["G", "C"]


def test_count_follows_the_meter_and_long_patterns_wrap():
    six = draw("---\ntime: 6:8\n---\nSTRUM D - U D - U\n")
    assert counts(six) == "1 2 3 4 5 6"
    changed = draw("3:4 G C\nSTRUM D U D U D U D U\n")
    assert counts(changed) == "1 & 2 & 3 & 1 &"
    ahead = draw("STRUM " + "D " * 8 + "\n3:4 G C\n")    # set on the row below
    assert counts(ahead) == "1 & 2 & 3 & 1 &"
    long = draw("STRUM " + "D U " * 24 + "\n")            # six bars of 4/4
    assert len({p.y for p in prims(long, "strum_count")}) == 2
    draw("STRUM " + "D " * 2000 + "\n")                   # spans pages


def test_bad_token_warns_and_words_stay_chords():
    doc = parse("STRUM D Q U\n")
    assert [(w.line, w.col, w.code) for w in doc.warnings] == [
        (1, 9, "unknown_token")]
    assert len(doc.blocks[0].strokes) == 2
    assert not prims(draw("STRUM Am G\n"), "strum_count")
    assert not prims(draw("STRUM along - softly now\n"), "strum_count")


def test_transposing_leaves_the_down_strokes_alone():
    assert transpose_source("STRUM D - D U\nD A\n", 2) == \
        "STRUM D - D U\nE B\n"


def test_editor_highlights_the_line_as_one_block():
    spans = tokens("STRUM D U # go\n")["spans"]
    assert [(s["type"], s["text"]) for s in spans] == [
        ("tab", "STRUM"), ("tab", "D"), ("tab", "U"), ("comment", "# go")]
