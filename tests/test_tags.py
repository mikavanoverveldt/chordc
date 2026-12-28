"""Front-matter ``tags:``: library labels that never reach the sheet."""
from chordc.parser import parse
from chordc.web.service import EditorService, split_tags

CHART = "---\ntitle: Porch Light\nTags: wedding,  Slow  swing, Wedding\n---\n\n: Verse\nC  G  Am  F\n"


def test_split_tags():
    assert split_tags("wedding, swing") == ["wedding", "swing"]
    assert split_tags("['a b', \"c\"]") == ["a b", "c"]
    assert split_tags("#gig, #jam # for Friday") == ["gig", "jam"]
    assert split_tags("# none yet") == []
    assert split_tags("C#, F# blues") == ["C#", "F# blues"]
    assert split_tags("") == []


def test_tags_are_known_and_never_printed():
    doc = parse(CHART)
    assert not doc.warnings
    plain = parse(CHART.replace("Tags: wedding,  Slow  swing, Wedding\n", ""))
    assert [type(b) for b in doc.blocks] == [type(b) for b in plain.blocks]
    assert "swing" not in doc.source


def test_library_lists_tags(tmp_path):
    (tmp_path / "a.txt").write_text(CHART, encoding="utf-8")
    (tmp_path / "b.txt").write_text("C G\n", encoding="utf-8")
    charts = {c["path"]: c for c in EditorService(tmp_path).library()["charts"]}
    assert charts["a.txt"]["tags"] == ["wedding", "Slow swing"]
    assert charts["a.txt"]["warnings"] == 0
    assert charts["b.txt"]["tags"] == []
