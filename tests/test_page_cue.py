"""Turn cues: ``turn: ...`` at the page foot, ``(cont.)`` on run-over titles."""

from chordc import Settings, check_layout
from chordc.cli import main
from chordc.compile import compile_source

ON = Settings(turn_cues=True)
ROWS = "C  F  G  C\n"


def _texts(page, role):
    return [p.text for p in page.prims if p.meta.get("role") == role]


def _run(source, settings=ON, **options):
    _, result = compile_source(source, settings, **options)
    check_layout(result, settings=settings)
    return result.pages


def test_cue_names_the_section_after_a_break():
    pages = _run(": Verse\n" + ROWS + "+\n: Bridge\n" + ROWS)
    assert _texts(pages[0], "turn_cue") == ["turn: Bridge"]
    assert _texts(pages[1], "turn_cue") == []
    assert _texts(pages[1], "section_cont") == []


def test_section_running_over_repeats_its_title():
    pages = _run("key: C\ndate: 2026-01-02\n: Chorus\n" + ROWS * 40,
                 transpose=2)
    assert len(pages) > 1
    for page in pages[1:]:
        assert _texts(page, "section_cont") == ["Chorus (cont.)"]
    for page in pages[:-1]:
        assert _texts(page, "turn_cue") == ["turn: Chorus (cont.)"]


def test_manual_break_inside_a_section():
    pages = _run("<= Solo\n" + ROWS + "+\n" + ROWS)
    assert _texts(pages[1], "section_cont") == ["Solo (cont.)"]
    assert _texts(pages[0], "turn_cue") == ["turn: Solo (cont.)"]


def test_long_delimiter_row_split_over_pages_is_continued():
    pages = _run("<= Vamp\n" + "C " * 1600 + "\n")
    assert len(pages) > 1
    assert _texts(pages[1], "section_cont") == ["Vamp (cont.)"]


def test_untitled_page_and_long_title():
    pages = _run(ROWS + "+\n" + ROWS)
    assert _texts(pages[0], "turn_cue") == ["turn"]
    pages = _run("url: " + "example.org/" * 12 + "\ndate: 2026-01-02\n"
                 + ROWS + "+\n: " + "Very long title " * 8 + "\n" + ROWS)
    assert _texts(pages[0], "turn_cue")[0].startswith("turn: Very long")


def test_off_by_default_and_on_from_the_cli(tmp_path):
    pages = _run(": Chorus\n" + ROWS * 40, Settings())
    assert not any(_texts(p, "turn_cue") + _texts(p, "section_cont")
                   for p in pages)
    chart = tmp_path / "a.txt"
    chart.write_text(": A\n" + ROWS + "+\n: B\n" + ROWS, encoding="utf-8")
    html = tmp_path / "a.html"
    assert main([str(chart), "-o", str(tmp_path / "a.pdf"), "--turn-cues",
                 "--html", str(html), "--quiet"]) == 0
    assert "turn: B" in html.read_text(encoding="utf-8")


def test_long_cue_leaves_the_url_and_capo_readable():
    pages = _run("---\nurl: " + "example.org/" * 12 + "\ncapo: 3\n---\n" + ROWS
                 + "+\n: " + "Very long title " * 8 + "\n" + ROWS,
                 Settings(turn_cues=True, page_numbers="off"))
    url, = _texts(pages[0], "footer_url")
    assert url.startswith("example.org/") and url.endswith("Capo 3")


def test_title_after_a_break_never_spills_a_full_page():
    for rows in range(8, 30):
        source = ": A\n" + ROWS + "+\n" + ROWS * rows
        plain = _run(source, Settings())
        assert len(_run(source)) == len(plain), rows
