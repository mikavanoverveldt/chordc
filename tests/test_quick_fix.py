import pytest

from chordc.parser import parse


@pytest.mark.parametrize("source, fixed", [
    ("C <RULEER", "C <RULER"),
    ("(RULEER) G", "(RULER) G"),
    ("RULEER^ G", "RULER^ G"),
    ("C segnoo G", "C segno G"),
    ("{C segnoo} D", "{C segno} D"),
    ("[C segnoo] D", "[C segno] D"),
])
def test_fix_replaces_only_the_misspelt_word(source, fixed):
    fix = next(w.fix for w in parse(source).warnings if w.fix)
    start, end = fix["range"]["col"] - 1, fix["range"]["end_col"] - 1
    assert source[:start] + fix["replacement"] + source[end:] == fixed


def test_no_fix_that_would_change_nothing():
    assert not any(w.fix for w in parse("C segno. D").warnings)
