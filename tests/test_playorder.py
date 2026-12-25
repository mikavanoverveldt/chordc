"""The order a band plays the bars in (``chordc.playorder``)."""

from __future__ import annotations

from pathlib import Path

import pytest

from chordc.parser import parse
from chordc.playorder import MAX_BARS, duration_seconds, play_order

ROOT = Path(__file__).resolve().parents[1]


def _play(source: str, german: bool = False):
    played, messages = play_order(parse(source, german=german))
    text = " ".join("_".join(it.raw for it in b.items if it.raw)
                    for b in played)
    return text, messages


@pytest.mark.parametrize("source, expected", [
    # -- repeats
    ("C D", "C D"),
    ("( C D )", "C D C D"),
    ("( C D ) x3", "C D C D C D"),
    ("( C D ) 3x E", "C D C D C D E"),
    ("( C D ) x1 E", "C D E"),
    ("|: C D :| E", "C D C D E"),
    ("( C\n\nD ) E", "C D C D E"),
    ("( C D ) ( E F )", "C D C D E F E F"),
    ("( D A ( Bm G ) E )", "D A Bm G Bm G E D A Bm G Bm G E"),
    # a ``:|`` without ``(`` goes back to the section or the previous repeat
    ("C D :| E", "C D C D E"),
    (": One\nC D\n: Two\nE F :|", "C D E F E F"),
    ("( C ) D :|", "C C D D"),
    ("( C D", "C D"),
    # -- endings
    ("( C 1. D ) 2. E F", "C D C E F"),
    ("( C 1. D 2. E ) F", "C D C E F"),
    ("( C 1. D 2. E 3. F ) G", "C D C E C F G"),
    ("( C 1.-3. D 4. E ) F", "C D C D C D C E F"),
    ("( C 1. +3. D 2. +4. E ) F", "C D C E C D C E F"),
    ("( C 1. +3. D 2. E 4. F ) G", "C D C E C D C F G"),
    ("( C 1. D ) x3 2. E", "C D C D C E"),
    ("( C 1. D E ) 2. F G", "C D E C F G"),
    ("( C 1. D )\n2. E", "C D C E"),
    ("C 1. D 2. E F", "C D C E F"),
    (": V\nC 1. D 2. E", "C D C E"),
    # one ending only: skipped the next time
    ("( C 1. D ) E", "C D C E"),
    ("1. C D", "C D"),
    ("( C 1. D ) x1 E", "C D E"),
    ("( C 1.-3. D ) x3 E", "C D C D C D E"),
    # two sets of endings in a row
    ("1. C 2. D\n1. E 2. F", "C D E F"),
    ("( C 1. D 2. E )\n( F 1. G 2. A )", "C D C E F G F A"),
    # a second repeat with endings right after a last ending
    ("( A 1. B ) 2. C ( D 1. E ) 2. F", "A B A C D E D F"),
    ("( A 1. B ) 2. C ( D E )", "A B A C D E D E"),
    ("( A B 1. C %1 ) 2. D", "A B C C A B D"),
    # an outer repeat around endings
    ("( A ( C 1. D ) 2. E )", "A C D C E A C D C E"),
    # -- simile and reprint
    ("C % %", "C C C"),
    ("C D %%", "C D C D"),
    ("C D %% %%", "C D C D C D"),
    ("C D E %2", "C D E D E"),
    ("( C 1. D ) 2. %", "C D C D"),
    ("%", "%"),
])
def test_repeats_endings_and_similes(source, expected):
    assert _play(source) == (expected, [])


@pytest.mark.parametrize("source, expected", [
    # fine only counts after the jump
    ("C fine D\nD.C. al fine", "C D C"),
    ("C fine D D.C.", "C D C"),
    ("C D D.C.", "C D C D"),
    # no repeats after the jump, unless "con rep."
    ("( C D ) E D.C.", "C D C D E C D E"),
    ("( C D ) E D.C. al fine con rep.\nF fine", "C D C D E C D C D E F"),
    ("( C ) fine D D.C. al fine", "C C D C"),
    ("( C ) D D.C. al fine con rep.\nE fine", "C C D C C D E"),
    ("( C 1. D 2. E ) F D.C.", "C D C E F C E F"),
    ("( C D ) D.C.", "C D C D C D"),
    # D.S. goes to the segno, at either end of a bar
    ("C $ D E D.S.", "C D E D E"),
    ("C\n$ D E\nD.S.", "C D E D E"),
    ("C D\n$\nE\nD.S.", "C D E E"),
    ("C segno D D.S.", "C D D"),
    # al coda
    ("C To Coda D D.C. al coda\no E", "C D C E"),
    ("C o D D.C. al coda\no E", "C D C E"),
    ("o C D O D.C. al coda\nE", "C D E"),
    ("C $ D To Coda E D.S. al coda\no F", "C D E D F"),
    ("( C D ) To Coda E D.C. al coda\no F", "C D C D E C D F"),
    ("( C D ) To Coda E D.C. al coda con rep.\no F", "C D C D E C D C D F"),
    # the coda is new music, so its repeats are taken
    ("C To Coda D D.C. al coda\no ( E F )", "C D C E F E F"),
    # a ``: Coda`` title marks the landing when no sign does
    ("C To Coda D D.C. al coda\n: Coda\nE F", "C D C E F"),
])
def test_jumps(source, expected):
    assert _play(source) == (expected, [])


@pytest.mark.parametrize("source, expected, needle", [
    ("C D D.S. E", "C D E", "no segno"),
    ("C D D.S. al coda\nE", "C D E", "no segno"),
    ("C D.S.\n$ D", "C D", "no segno"),
    ("C D D.C. al fine\nE", "C D C D E", "no 'fine'"),
    ("C D D.C. al coda\nE", "C D C D E", "To Coda"),
    ("C To Coda D D.C. al coda\nE", "C D C D E", "To Coda"),
    ("C D D.C. al coda\no E", "C D C D E", "To Coda"),
    ("$ C $ D D.S.", "C D C D", "several segnos"),
    ("C D.C. D D.C.", "C C D", "not followed"),
])
def test_missing_targets_play_on_and_say_so(source, expected, needle):
    text, messages = _play(source)
    assert text == expected
    assert any(needle in m and m.startswith("line ") for m in messages), \
        messages


def test_entry_fields():
    doc = parse("---\ntime: 3/4\n---\n: Verse\n( C 6:8 D ) E\n"
                "<= Outro\n2:2 F")
    played, _ = play_order(doc)
    assert [b.section for b in played] == ["Verse"] * 5 + ["Outro"]
    assert [b.pass_no for b in played] == [1, 1, 2, 2, 1, 1]
    # sticky in written order: the second C is 3/4 again
    assert [b.metre for b in played] == [
        (3, 4), (6, 8), (3, 4), (6, 8), (6, 8), (2, 2)]
    assert [b.beats for b in played] == [3, 3, 3, 3, 3, 4]
    assert [b.line for b in played] == [5, 5, 5, 5, 5, 7]
    assert played[0].bar is played[2].bar
    assert played[0].row is doc.blocks[1]


def test_simile_keeps_the_written_bar():
    played, _ = play_order(parse("C_G %"))
    assert played[1].bar.items[0].simile == 1
    assert [it.raw for it in played[1].items] == ["C", "G"]


def test_duration():
    doc = parse("---\ntempo: 90\ntime: 3/4\n---\n( C D )")
    assert duration_seconds(doc) == 8.0
    assert duration_seconds(doc, default_tempo=200) == 8.0
    swing = parse("---\ntempo: Medium swing\n---\nC")
    assert duration_seconds(swing) is None
    assert duration_seconds(swing, default_tempo=120) == 2.0
    assert duration_seconds(parse("---\ntempo: 0\n---\nC")) is None


def test_empty_chart():
    assert play_order(parse("")) == ([], [])
    assert duration_seconds(parse(""), 100) == 0


@pytest.mark.parametrize("source", [
    "( ( ( ( C ) x99 D ) x99 E ) x99 F ) x99",
    "( C ) x999999",
    ("( C " * 60) + (") x99 " * 60),
    "1.-999999999. C 2. D ) x99",
    "D.S. $ o D.C. al coda O D.S. al fine",
    "1. 2. ( 1. ) :| |: % %% %9",
    "0:0 C 9:0 D :| )",
])
def test_always_terminates(source):
    played, _ = play_order(parse(source))
    assert len(played) <= 2 * MAX_BARS + 100


# (chart, bars played, quarter-note beats), counted by hand from the source
CHARTS = [
    ("corpus/01-blues-12bar", 28, 112),
    ("corpus/02-jazz-standard", 52, 208),
    ("corpus/03-pop-anthem", 116, 464),
    ("corpus/04-gospel-splits", 28, 112),
    ("corpus/05-ballad-lyrics", 40, 120),
    ("corpus/06-capo-folk", 72, 288),
    ("corpus/07-german-notes", 32, 128),
    ("corpus/08-nns-friendly", 48, 192),
    ("corpus/09-landscape-wide", 80, 320),
    ("corpus/10-latin-clave", 43, 136),     # 7 bars of 4/4, then 3/4
    ("corpus/11-worship-repeats", 76, 304),
    ("corpus/12-country-train", 57, 228),
    ("corpus/13-rock-tabs", 44, 176),
    ("corpus/14-folk-duo-columns", 32, 128),
    ("corpus/15-medley-book", 53, 212),
    ("corpus/16-repeat-label-stack", 11, 44),
    ("06-stress", 126, 504),
    ("07-navigation", 21, 84),
    ("09-repeats-voltas", 54, 270),         # 7:4 sticks until the last 4:4
]


@pytest.mark.parametrize("name, bars, beats", CHARTS,
                         ids=[c[0] for c in CHARTS])
def test_example_charts(name, bars, beats):
    source = (ROOT / "examples" / f"{name}.txt").read_text("utf-8")
    played, messages = play_order(parse(source, german="german" in name))
    assert (len(played), sum(b.beats for b in played)) == (bars, beats)
    if "pop-anthem" not in name:
        assert messages == []


def test_pop_anthem_route():
    """Two segnos and no coda sign: D.S. to the first, play on into the coda."""
    source = (ROOT / "examples/corpus/03-pop-anthem.txt").read_text("utf-8")
    played, messages = play_order(parse(source))
    sections = [b.section for b in played[88:]]
    assert sections == (["Tag"] * 8 + ["Bridge"] * 8 + ["Tag"] * 4
                        + ["Coda"] * 8)
    assert len(messages) == 2


def test_navigation_route():
    source = (ROOT / "examples/07-navigation.txt").read_text("utf-8")
    text, _ = _play(source)
    assert text == ("C G Am F C Am F G C F G C "
                    "C G Am F "
                    "C Am F G C")


def test_worship_nested_repeat_route():
    text, _ = _play("( D A ( Bm G ) D )\n( D A ( G G ) D )")
    assert text == ("D A Bm G Bm G D D A Bm G Bm G D "
                    "D A G G G G D D A G G G G D")
