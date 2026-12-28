"""The library lists what the viewer's Up next line needs."""
from chordc.web.service import EditorService


def test_library_carries_tempo(tmp_path):
    (tmp_path / "a.txt").write_text(
        "---\ntitle: A\nkey: Eb\ncapo: 1\ntempo: 120\n---\nEb Bb\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("C G\n", encoding="utf-8")
    charts = {c["path"]: c for c in EditorService(tmp_path).library()["charts"]}
    assert (charts["a.txt"]["tempo"], charts["a.txt"]["capo"]) == ("120", 1)
    assert charts["b.txt"]["tempo"] == ""
