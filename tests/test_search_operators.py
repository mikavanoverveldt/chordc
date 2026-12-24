"""The library listing carries what the search operators filter on."""
from chordc.web.service import EditorService


def test_library_lists_tempo(tmp_path):
    (tmp_path / "a.txt").write_text("---\ntempo: 96\n---\nC G\n", "utf-8")
    (tmp_path / "b.txt").write_text("C G\n", "utf-8")
    charts = EditorService(tmp_path).library()["charts"]
    assert {c["name"]: c["tempo"] for c in charts} == {"a.txt": "96", "b.txt": ""}
