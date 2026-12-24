"""Common spellings that used to print wrong music."""

import pytest

from chordc.chord import parse_chord
from chordc.parser import _scan_word, scan_chord_line
from chordc.transpose import transpose_source


@pytest.mark.parametrize("written, printed", [
    ("C(add9)", "Cadd9"), ("Am(add9)", "Amadd9"), ("C(add11)", "Cadd11"),
    ("C(sus4)", "Csus4"), ("C7(b9,#11)", "C7(b9#11)"),
    ("C7-9", "C7b9"), ("C7+5", "C7#5"), ("Cm7-5", "Cm7b5"),
    ("C-7", "Cm7"), ("C-", "Cm"), ("C+", "C+"), ("C+7", "C+7"),
    ("Bo7", "Bdim7"), ("B\u00b07", "Bdim7"), ("B\u00b0", "Bdim"),
    ("Bo", "Bdim"), ("B\u00f8", "Bm7b5"), ("B\u00f87", "Bm7b5"),
    ("C6/9", "C6/9"), ("C/9", "C/9"), ("C6/9/G", "C6/9/G"),
])
def test_one_chord(written, printed):
    events, used = _scan_word(written)
    assert used == len(written)
    assert [e[1].text() for e in events] == [printed]


def test_dim_o_is_not_taken_from_a_word():
    assert parse_chord("Bo").quality == "dim"
    assert [e[1].text() for e in _scan_word("Bolero")[0]] == ["B"]


def test_parenthesis_after_a_space_still_repeats():
    kinds = [t.kind for t in scan_chord_line("( C(add9) F ) x2")[0]]
    assert kinds == ["group_open", "word", "word", "group_close"]
    assert [e[0] for e in _scan_word("C(Am")[0]] == ["chord", "open", "chord"]


def test_transpose_keeps_attached_parentheses():
    assert transpose_source("C(add9) C7(b9,#11) Bo7 C6/9", 2) == \
        "D(add9) D7(b9,#11) C#o7 D6/9"
