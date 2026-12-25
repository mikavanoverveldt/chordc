"""``chordc text`` and the editor's "Copy as text" (F171)."""

from chordc.cli import main
from chordc.compile import RenderOptions
from chordc.config import Settings
from chordc.text_export import chart_text
from chordc.web.service import EditorService

SONG = """---
title: Paper Kites
artist: The Gutters
key: G
---
: Verse
(G D/F# Em7_C "hold back" D) x3
= Chorus
C G 1. Am D7 2. C
"""

EXPECTED = """Paper Kites - The Gutters
Key: A

[Verse]
                  hold back
|: A  |  E/G#  |  F#m7 D  |  E  :| x3

[Chorus]
|  D  |  A     |  1. Bm   |  E7 :|  2. D  |
"""


def test_aligned_and_transposed():
    text = chart_text(SONG, Settings(), RenderOptions(key="A"))
    assert text == EXPECTED


def test_pipes_line_up_with_an_indent_and_nns():
    text = chart_text("---\nkey: C\n---\nC F G C\nX X Am G7\n", Settings(),
                      RenderOptions(nns=True))
    first, second = text.splitlines()[-2:]
    assert first.startswith("| 1")
    assert second.index("6m") == first.index("5")


def test_cli_prints_and_writes(tmp_path, capsys):
    chart = tmp_path / "song.txt"
    chart.write_text(SONG, "utf-8")
    assert main(["text", str(chart), "--key", "A"]) == 0
    assert capsys.readouterr().out == EXPECTED
    out = tmp_path / "chat.txt"
    assert main(["text", str(chart), "-o", str(out)]) == 0
    assert "|: G " in out.read_text("utf-8")
    assert main(["text", str(tmp_path / "missing.txt")]) == 1
    assert main(["text", str(chart), "--key", "Q"]) == 1


def test_editor_export_uses_the_shown_transposition(tmp_path):
    data, kind, name = EditorService(tmp_path, Settings()).export_bytes(
        SONG, {"transpose": 2}, "chat", "song")
    assert data.decode("utf-8") == EXPECTED
    assert kind.startswith("text/plain") and name == "song.txt"


def test_push_tie_and_diamond_read_as_they_are_written():
    text = chart_text("<C <<D E^ F<> G\n", Settings())
    assert text.split() == ["|", "<C", "|", "<<D", "|", "E^", "|", "<F>", "|",
                            "G", "|"]
