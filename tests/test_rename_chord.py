"""The editor renames chords by the ``chord`` tokens, so they must be exact."""

from chordc.web.service import tokens

CHART = """---
title: G
---
: Verse in [G]
G  G7 G/B G?  "G" <G^ G.
(G_C) x2  # G
- G stays
<<<
G
>>>
"""


def test_chord_tokens_cover_chord_line_chords_only():
    lines = CHART.split("\n")
    found = [(line["line"], lines[line["line"] - 1][t["start"]:t["end"]])
             for line in tokens(CHART)["lines"] for t in line["tokens"]
             if t["type"] == "chord"]
    assert found == [(5, "G"), (5, "G7"), (5, "G/B"), (5, "G?"), (5, "G"),
                     (5, "G"), (6, "G"), (6, "C")]


def test_indented_chord_lines_count_columns_from_the_line_start():
    for line in ("  G  C", "\tG\t| C", "(G\n   G C) x2"):
        rows = line.split("\n")
        found = [rows[row["line"] - 1][t["start"]:t["end"]]
                 for row in tokens(line)["lines"] for t in row["tokens"]
                 if t["type"] == "chord"]
        assert found == (["G", "G", "C"] if "(" in line else ["G", "C"])
