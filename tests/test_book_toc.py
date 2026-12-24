"""``--toc``: the contents page of a multi-chart book."""

import re

from chordc import api
from chordc.cli import main
from chordc.compile import compile_sources
from chordc.config import Settings
from chordc.render_html import render_html_string
from chordc.testing import check_layout

ONE = "---\ntitle: Harbour Lights\nartist: The Tides\nkey: G\n---\nG C D G\n"
TWO = "---\ntitle: Paper Kite\nkey: Am\n---\nAm F G Am\n+\nAm F G Am\n"


def _texts(page):
    return [p.text for p in page.prims if p.kind == "text"]


def _pdf(data):
    """``(page object numbers in order, link destinations)`` of a PDF."""
    kids = re.search(rb"/Kids \[(.*?)\]", data).group(1)
    return (re.findall(rb"(\d+) 0 R", kids),
            re.findall(rb"/Dest \[ (\d+) 0 R /Fit \]", data))


def test_lists_title_artist_key_and_page():
    _, result = compile_sources([ONE, TWO, "C F G C\n"], Settings(),
                                labels=["a.txt", "b.txt", "set/encore.txt"],
                                toc=True, transpose=2)
    check_layout(result)
    texts = _texts(result.pages[0])
    at = texts.index("Harbour Lights")
    assert texts[at:at + 4] == ["Harbour Lights", "The Tides", "A", "2"]
    at = texts.index("Paper Kite")
    assert texts[at:at + 3] == ["Paper Kite", "Bm", "3"]
    assert texts[texts.index("encore") + 1] == "5"
    assert "page 1 of 5" in texts
    assert "page 5 of 5" in _texts(result.pages[4])
    assert [row.page for row in result.rows] == [1, 2, 3, 4]


def test_split_accents_are_drawn_whole():
    nfd = "---\ntitle: Cafe\u0301\n---\nC\n"
    _, result = compile_sources([nfd, TWO], Settings(), toc=True)
    assert "Caf\u00e9" in _texts(result.pages[0])


def test_long_book_continues_and_every_line_links_to_its_chart():
    sources = [f"---\ntitle: Song {i}\n---\nC F G C\n" for i in range(60)]
    _, result = compile_sources(sources, Settings(), toc=True)
    check_layout(result)
    contents = len(result.pages) - 60
    assert contents > 1
    links = [p.meta["page"] for page in result.pages for p in page.prims
             if p.kind == "link"]
    assert links == list(range(contents, contents + 60))
    assert f'href="#page-{contents + 60}"' in render_html_string(result)


def test_cli_links_point_at_the_first_page_of_each_chart(tmp_path, capsys):
    paths = []
    for name, source in (("a.txt", ONE), ("b.txt", TWO), ("c.txt", ONE)):
        (tmp_path / name).write_text(source, encoding="utf-8")
        paths.append(str(tmp_path / name))
    out = tmp_path / "book.pdf"
    assert main([*paths, "--toc", "-o", str(out)]) == 0
    pages, targets = _pdf(out.read_bytes())
    assert targets == [pages[1], pages[2], pages[4]]


def test_single_chart_gets_no_contents_page(tmp_path, capsys):
    path = tmp_path / "a.txt"
    path.write_text(ONE, encoding="utf-8")
    assert main([str(path), "--toc"]) == 0
    assert "--toc needs two or more charts" in capsys.readouterr().err
    assert len(_pdf((tmp_path / "a.pdf").read_bytes())[0]) == 1


def test_api_book_accepts_toc():
    data = api.compile_book([ONE, TWO], {"toc": True})
    assert len(_pdf(data["pdf_bytes"])[0]) == 4
