"""A compilation as one PDF: contents page, links and continuous page numbers."""

import json

import pytest

from chordc.compile import RenderOptions
from chordc.config import Settings
from chordc.set_book import compile_set
from chordc.testing import check_layout
from chordc.web.routes import answer, parse_json
from chordc.web.service import EditorService, ServiceError


def chart(title, key="G", pages=1):
    body = "\n+\n".join(["G C D G"] * pages)
    return f"---\ntitle: {title}\nkey: {key}\n---\n\n: Verse\n{body}\n"


def book(*sources, contents=True):
    songs = [(f"song {i}", source, Settings(), RenderOptions())
             for i, source in enumerate(sources)]
    return compile_set(songs, Settings(), "Friday", contents)


def texts(page, role=None):
    return [p.text for p in page.prims if p.kind == "text"
            and (role is None or p.meta.get("role") == role)]


def row(page, title):
    """The contents line of ``title``: number, title, key, page."""
    base = next(p.y for p in page.prims if p.text == title and p.y > 40)
    return [p.text for p in page.prims if p.kind == "text" and p.y == base]


def test_contents_rows_give_key_and_first_page_and_footers_run_on():
    result = book(chart("Porch Light", pages=2), chart("Slow Tide", "Bb"),
                  "C F G C\n")
    contents = result.pages[0]
    assert row(contents, "Porch Light") == ["1", "Porch Light", "G", "2"]
    assert row(contents, "Slow Tide") == ["2", "Slow Tide", "B♭", "4"]
    # no title, no key: the file's name, and the key column left empty
    assert row(contents, "song 2") == ["3", "song 2", "5"]
    assert [texts(page, "footer_page") for page in result.pages] == [
        [f"page {n} of 5"] for n in range(1, 6)]
    assert "Slow Tide" in texts(result.pages[3], "title")
    check_layout(result)


def test_key_is_the_one_on_the_sheet():
    songs = [("a", chart("Up", "G"), Settings(), RenderOptions(transpose=2))]
    assert row(compile_set(songs, Settings(), "Set").pages[0], "Up")[2] == "A"


def test_a_wordy_key_does_not_squeeze_the_titles():
    wordy = "Bb (capo 1, shapes in A, or whatever the singer wants tonight)"
    result = book(chart("Porch Light"), chart("Slow Tide", wordy))
    title = next(p for p in result.pages[0].prims if p.text == "Porch Light")
    assert title.size == Settings().size()["text"]
    check_layout(result)


def test_a_key_line_over_the_first_row_counts_as_the_key():
    songs = [("a", "---\ntitle: Up\n---\n[D]\nD G A D\n", Settings(),
              RenderOptions(transpose=2))]
    assert row(compile_set(songs, Settings(), "Set").pages[0], "Up")[2] == "E"


def test_contents_can_be_switched_off():
    result = book(chart("One"), chart("Two"), contents=False)
    assert len(result.pages) == 2
    assert "Contents" not in texts(result.pages[0])
    assert texts(result.pages[1], "footer_page") == ["page 2 of 2"]


def test_a_long_set_takes_more_contents_pages_and_still_counts_right():
    long = "A title so long that it could never fit beside its key " * 3
    result = book(*[chart(f"{long}{n}") for n in range(80)])
    front = len(result.pages) - 80
    assert front > 1
    numbers = [p.text for page in result.pages[:front] for p in page.prims
               if p.kind == "text" and p.align == "right" and p.x > 400
               and p.meta.get("role") is None and p.text.isdigit()]
    assert numbers == [str(front + 1 + n) for n in range(80)]
    check_layout(result)


def test_exported_pdf_links_each_row_to_its_song(tmp_path):
    pdfium = pytest.importorskip("pypdfium2")
    raw = pytest.importorskip("pypdfium2.raw")
    body = {"charts": [{"name": "one", "source": chart("One", pages=2)},
                       {"name": "two", "source": chart("Two")}],
            "title": "Friday / late", "contents": True}

    class Host:
        app = EditorService(tmp_path)

    data, kind, _status, headers = answer(
        Host, "POST", "/api/export", {},
        lambda **_: parse_json(json.dumps(body).encode()))
    assert kind == "application/pdf" and ".pdf" in headers[
        "Content-Disposition"]
    pdf = pdfium.PdfDocument(data)
    page = pdf[0]
    targets = []
    for index in range(raw.FPDFPage_GetAnnotCount(page)):
        annot = raw.FPDFPage_GetAnnot(page, index)
        dest = raw.FPDFLink_GetDest(pdf, raw.FPDFAnnot_GetLink(annot))
        targets.append(raw.FPDFDest_GetDestPageIndex(pdf, dest))
    assert targets == [1, 3]
    # bookmarks: songs, with their sections one level down
    outline = [(item.level, item.get_title()
                if hasattr(item, "get_title") else item.title)
               for item in pdf.get_toc()]
    assert outline == [(0, "One"), (1, "Verse"), (0, "Two"), (1, "Verse")]


@pytest.mark.parametrize("charts", [[], None, ["a.txt"], [{"name": "x"}]])
def test_bad_requests_are_refused(tmp_path, charts):
    with pytest.raises(ServiceError):
        EditorService(tmp_path).export_set(charts, {}, True, "Set")
