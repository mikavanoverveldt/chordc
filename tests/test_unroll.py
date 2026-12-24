"""The written-out version (``chordc.unroll``)."""

from __future__ import annotations

import random

import pytest

from chordc.cli import main
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.parser import ChordRow, SectionTitle, parse
from chordc.playorder import play_order
from chordc.testing import check_layout
from chordc.unroll import unroll


def _sheet(source: str) -> list[str]:
    """One string per block: ``:title``, ``-text`` or the bars of a row."""
    out = []
    for block in unroll(parse(source)).blocks:
        if isinstance(block, SectionTitle):
            out.append(f":{block.text}")
        elif isinstance(block, ChordRow):
            out.append(" ".join("_".join(
                "%" * it.simile if it.simile else it.raw
                for it in bar.items) for bar in block.bars))
        elif not block.blank:
            out.append(f"-{block.text}")
    return out


def _sound(doc) -> list:
    return [([(it.chord.text() if it.chord else it.rest) for it in b.items],
             b.metre) for b in play_order(doc)[0]]


@pytest.mark.parametrize("source, expected", [
    # endings: the second time runs on in the same line
    ("( C D E F 1. G ) 2. A", ["C D E F G", "C D E F A"]),
    ("( C D E 1. F )\nXXX 2. G", ["C D E F", "C D E G"]),
    # a repeat keeps the line, a cut line is filled up to its written length
    ("( C D E F ) x3", ["C D E F"] * 3),
    ("( C F ) x3 G G", ["C F C F", "C F G G"]),
    # titles come back with their section, text stays under its line
    (": A\nC D\n- la\n: B\nE F\nD.C.",
     [":A", "C D", "-la", ":B", "E F", ":A", "C D", "-la", ":B", "E F"]),
    (": A\n( C D )\n: B\n( E F )",
     [":A", "C D", "C D", ":B", "E F", "E F"]),
    # D.S. al coda
    (": V\nC $ D o E\nF D.S. al coda\n: Coda\nG",
     [":V", "C D E", "F", ":V", "D", ":Coda", "G"]),
    # % stays while it means the same bar, else the chord is written
    ("( C % )", ["C %", "C %"]),
    ("$ G\n( % D )\n", ["G", "% D", "G D"]),
    ("( C D %% E )", ["C D  %% E", "C D  %% E"]),
])
def test_written_out(source, expected):
    assert _sheet(source) == expected


def test_it_plays_like_the_original_and_has_no_signs_left():
    words = ["C", "D", "Am", "F", "%", "%%", "(", ")", "1.", "2.", "x3", "$",
             "o", "fine", "3:4", "4:4", "X"]
    ends = ["", "", " D.C.", " D.S. al fine", " D.C. al coda con rep."]
    checked = 0
    for seed in range(900):
        r = random.Random(seed)
        source = "\n".join(
            r.choice([": A", "- note", "+"]) if r.random() < .15 else
            "C " + " ".join(r.choice(words) for _ in range(r.randint(1, 6)))
            + r.choice(ends) for _ in range(r.randint(1, 6)))
        doc = parse(source)
        if play_order(doc)[1]:
            continue                    # signs that cannot be followed
        out = unroll(parse(source))
        assert _sound(out) == _sound(doc), source
        if out.blocks != doc.blocks:       # something was written out
            bars = [b for row in out.blocks if isinstance(row, ChordRow)
                    for b in row.bars]
            assert not any(b.repeat_open or b.repeat_close or b.volta
                           or b.marker for b in bars), source
        if seed % 6 == 0:
            check_layout(compile_source(source, Settings(), unroll=True)[1])
        checked += 1
    assert checked > 200


def test_metre_and_key_are_restated_after_a_jump():
    doc = unroll(parse("---\nkey: C\n---\n$ C\n[D]\n3:4 D\nD.S."))
    rows = [b for b in doc.blocks if isinstance(b, ChordRow)]
    assert [(r.key, r.bars[0].timesig) for r in rows] == [
        (None, None), ("D", "3:4"), ("C", "4:4"), ("D", "3:4")]


@pytest.mark.parametrize("source, missing, sign", [
    ("( C ) D D.S. al fine", "segno", "D.S. al fine"),
    ("( C ) D D.C. al fine", "'fine'", None),
    ("( C ) D D.C. al coda", "coda", None),
])
def test_missing_targets_warn(source, missing, sign):
    doc = unroll(parse(source))
    assert [w.line for w in doc.warnings] == [1]
    assert missing in doc.warnings[0].message
    # a jump that was not taken must not vanish from the sheet
    left = [b.marker for row in doc.blocks for b in row.bars if b.marker]
    assert left == ([sign] if sign else [])


def test_chordless_section_is_not_repeated_between_passes():
    assert _sheet("( C D )\n: Break\n- drums\n: B\nE") == [
        "C D", "C D", ":Break", "-drums", ":B", "E"]


def test_no_key_is_invented_but_numbers_still_reset():
    source = "C\n[D]\nD\nD.C."
    assert [b.key for b in unroll(parse(source)).blocks] == [None, "D", None, "D"]
    assert [b.key for b in unroll(parse(source), nns=True).blocks] == [
        None, "D", "C", "D"]


def test_bars_pulled_up_keep_their_source_line():
    result = compile_source("( C D E 1. F )\nXXX 2. G", Settings(),
                            unroll=True)[1]
    lines = {p.text: p.meta["src"]["line"] for page in result.pages
             for p in page.prims if getattr(p, "text", "") in ("F", "G")}
    assert lines == {"F": 1, "G": 2}


def test_straight_chart_is_untouched():
    doc = parse(": A\nC D % fine\n+\nE")
    assert unroll(doc).blocks == doc.blocks


def test_option(tmp_path):
    chart = tmp_path / "a.txt"
    chart.write_text("( C D ) x40", encoding="utf-8")
    plain = compile_source("( C D ) x40", Settings())[1]
    long = compile_source("( C D ) x40", Settings(), unroll=True)[1]
    assert len(plain.rows) == 1 and len(long.rows) == 40
    out = tmp_path / "a.pdf"
    assert main([str(chart), "--unroll", "-o", str(out), "--quiet"]) == 0
    assert out.stat().st_size > 0
    with pytest.raises(ValueError):
        compile_source("C", Settings(), unroll="yes")
