from chordc.capo import rank
from chordc.cli import main
from chordc.compile import RenderOptions
from chordc.config import Settings
from chordc.web.service import EditorService

FLAT = "---\nkey: Eb\ncapo: 5\n---\nEb Ab Bb Cm\n"


def shapes(entry):
    return [s["name"] for s in entry["shapes"]]


def test_flat_key_gets_an_open_capo():
    best = rank(FLAT, Settings())[0]
    assert (best["capo"], shapes(best)) == (1, ["D", "G", "A", "Bm"])
    # the chart's own capo does not shift the ranking
    assert rank(FLAT.replace("capo: 5\n", ""), Settings())[0] == best


def test_open_chart_needs_no_capo():
    assert rank("G C D Em\n", Settings())[0]["capo"] == 0


def test_shapes_are_what_the_sheet_will_print():
    from chordc.compile import compile_source
    source = "---\ncapo: 3\n---\nEb Gm7/Bb Ab(add9) (Fm)\n"
    options = RenderOptions(capo_shapes=True)
    _lay, result = compile_source(source, Settings(), options)
    printed = "".join(p.text for page in result.pages for p in page.prims
                      if getattr(p, "text", ""))
    entry = next(e for e in rank(source, Settings()) if e["capo"] == 3)
    assert shapes(entry) == ["C", "Em7/G", "Fadd9", "Dm"], printed


def test_transposition_moves_the_ranking():
    best = rank("G C D Em\n", Settings(), RenderOptions(transpose=1))[0]
    assert (best["capo"], shapes(best)) == (1, ["G", "C", "D", "Em"])


def test_no_chords():
    assert rank("just words here\n", Settings()) == []


def test_cli(tmp_path, capsys):
    song = tmp_path / "song.txt"
    song.write_text(FLAT, encoding="utf-8")
    assert main(["capo", str(song)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 8
    assert lines[0] == "capo 1   D G A Bm   (barre: Bm)"


def test_editor_route(tmp_path):
    frets = EditorService(tmp_path).capo_payload(FLAT, {})["frets"]
    assert frets[0]["capo"] == 1 and len(frets) == 8
