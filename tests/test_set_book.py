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


def book(*sources, contents=True, cover=False, odd=False):
    songs = [(f"song {i}", source, Settings(), RenderOptions())
             for i, source in enumerate(sources)]
    return compile_set(songs, Settings(), "Friday", contents, cover=cover,
                       odd=odd)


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


def test_cover_is_a_clean_title_page_before_the_contents():
    result = book(chart("One"), chart("Two"), cover=True)
    cover = result.pages[0]
    assert texts(cover, "cover_title") == ["Friday"]
    assert texts(cover, "cover_subtitle") == ["2 songs"]
    assert texts(cover, "footer_page") == []
    # the cover counts in the page numbers shown by the contents and footers
    assert row(result.pages[1], "One") == ["1", "One", "G", "3"]
    assert texts(result.pages[2], "footer_page") == ["page 3 of 4"]
    check_layout(result)


def test_cover_title_shrinks_to_fit():
    songs = [("one", chart("One"), Settings(), RenderOptions())]
    long_title = "A very long compilation title " * 4
    result = compile_set(songs, Settings(), long_title, cover=True)
    title = next(p for p in result.pages[0].prims
                 if p.meta.get("role") == "cover_title")
    assert title.size < Settings().size()["headline"] * 1.6
    check_layout(result)


def test_odd_page_starts_insert_blank_pages_between_songs():
    result = book(chart("One"), chart("Two"), chart("Three", pages=2),
                  chart("Four"), contents=False, odd=True)
    # each song starts on an odd page (1, 3, 5, 5-6, 7); blank pages have no ink
    assert [texts(page, "title") for page in result.pages] == [
        ["One"], [], ["Two"], [], ["Three"], ["Three"], ["Four"]]
    assert all(not page.prims for page in (result.pages[1], result.pages[3]))
    assert [texts(page, "footer_page") for page in result.pages] == [
        ["page 1 of 7"], [], ["page 3 of 7"], [], ["page 5 of 7"],
        ["page 6 of 7"], ["page 7 of 7"]]
    check_layout(result)


def test_odd_pages_with_cover_and_contents_only_pad_when_needed():
    result = book(chart("One"), chart("Two"), cover=True, odd=True)
    # cover 1, contents 2, songs start on pages 3 and 5 (no blank after song 1)
    assert texts(result.pages[0], "cover_title") == ["Friday"]
    assert "Contents" in texts(result.pages[1])
    assert row(result.pages[1], "One") == ["1", "One", "G", "3"]
    assert row(result.pages[1], "Two") == ["2", "Two", "G", "5"]
    links = [p.meta["page"] for p in result.pages[1].prims
             if p.kind == "link"]
    assert links == [2, 4]
    assert texts(result.pages[2], "title") == ["One"]
    assert not result.pages[3].prims
    assert texts(result.pages[4], "title") == ["Two"]
    # a one-page contents without a cover needs one blank page before song 1
    only_contents = book(chart("One"), odd=True)
    assert len(only_contents.pages) == 3
    assert not only_contents.pages[1].prims
    assert texts(only_contents.pages[2], "title") == ["One"]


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


def test_contents_shows_set_breaks_as_headings_in_their_place():
    songs = [(f"song {i}", chart(f"Tune {i}"), Settings(), RenderOptions())
             for i in range(3)]
    result = compile_set(songs, Settings(), "Friday", True,
                         [(0, "Set 1"), (2, "Set 2"), (3, "Encore")])
    lines = [p.text for p in sorted(result.pages[0].prims, key=lambda p: p.y)
             if p.text.startswith(("Set ", "Tune", "Encore"))]
    assert lines == ["Set 1", "Tune 0", "Tune 1", "Set 2", "Tune 2", "Encore"]
    assert row(result.pages[0], "Tune 2") == ["3", "Tune 2", "G", "4"]
    check_layout(result)


def test_a_break_is_not_left_at_the_foot_of_a_contents_page():
    songs = [(f"song {i}", chart(f"Tune {i}"), Settings(), RenderOptions())
             for i in range(60)]
    plain = compile_set(songs, Settings(), "Friday")
    per_page = sum(p.kind == "link" for p in plain.pages[0].prims)
    result = compile_set(songs, Settings(), "Friday", True,
                         [(per_page - 1, "Set 2")])
    assert "Set 2" not in texts(result.pages[0])
    assert "Set 2" in texts(result.pages[1])
    check_layout(result)


def test_export_route_takes_breaks_and_refuses_bad_ones(tmp_path):
    service = EditorService(tmp_path)
    charts = [{"name": "a", "source": chart("Porch Light"), "options": {}}]
    pdf = service.export_set(charts, {}, True, "Gig",
                             [{"at": 0, "name": "Set 2"}])[0]
    import pypdfium2
    assert "Set 2" in pypdfium2.PdfDocument(pdf)[0].get_textpage().get_text_range()
    for bad in ("x", [{"at": 2, "name": "A"}], [{"at": 0, "name": " "}]):
        with pytest.raises(ServiceError):
            service.export_set(charts, {}, True, "Gig", bad)


def test_export_route_takes_cover_and_odd_pages(tmp_path):
    service = EditorService(tmp_path)
    charts = [
        {"name": "a", "source": chart("One"), "options": {}},
        {"name": "b", "source": chart("Two"), "options": {}},
    ]
    pdf = service.export_set(charts, {}, False, "Gig", cover=True, odd=True)[0]
    pdfium = pytest.importorskip("pypdfium2")
    document = pdfium.PdfDocument(pdf)
    # cover 1, blank 2 (so song 1 starts on 3), song 1 is 3, blank 4, song 2 is 5
    assert len(document) == 5
    assert "Gig" in document[0].get_textpage().get_text_range()
    assert document[1].get_textpage().get_text_range().strip() == ""
    assert "one" in document[2].get_textpage().get_text_range().lower()
    assert document[3].get_textpage().get_text_range().strip() == ""
    assert "two" in document[4].get_textpage().get_text_range().lower()
