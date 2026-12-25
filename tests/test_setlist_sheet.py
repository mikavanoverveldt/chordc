import pypdfium2 as pdfium
import pytest

from chordc.cli import main
from chordc.config import Settings
from chordc.fonts import text_width
from chordc.setlist import MARGIN, setlist_layout
from chordc.web import routes
from chordc.web.service import EditorService


def chart(title, extra=""):
    return f"---\ntitle: {title}\n{extra}---\n: Verse\nC G\n"


def texts(layout):
    return [p for p in layout.pages[0].prims if p.kind == "text"]


@pytest.mark.parametrize("count", [1, 14, 90])
def test_everything_stays_on_one_page(count):
    settings = Settings()
    songs = [(f"{n}.txt", chart(f"Song {n} " + "very long name " * (n % 3 * 3),
                                "key: Bbm\ncapo: 3\ntempo: 96\n"))
             for n in range(count)]
    layout = setlist_layout(songs, "Gig", settings)
    assert len(layout.pages) == 1
    page = layout.pages[0]
    for p in texts(layout):
        wide = text_width(p.text, p.font, p.size, settings)
        left = p.x - wide if p.align == "right" else p.x
        assert MARGIN - 0.1 <= left and left + wide <= page.width - MARGIN + 0.1
        assert 0 < p.y <= page.height - MARGIN


def test_columns_order_and_unused_columns():
    songs = [("a.txt", chart("Zebra", "key: E\ncapo: 2\ntempo: 120\n")),
             ("sets/no-title.txt", "C G\n")]
    shown = [p.text for p in texts(setlist_layout(songs, "Gig", Settings()))]
    assert shown == ["Gig", "Song", "Key", "Capo", "Tempo",
                     "1", "Zebra", "E", "2", "120", "2", "no-title"]
    bare = setlist_layout(songs[1:], "Gig", Settings())
    assert [p.text for p in texts(bare)] == ["Gig", "Song", "1", "no-title"]


def test_large_type_for_a_normal_set():
    songs = [(f"{n}.txt", chart(f"Song {n}")) for n in range(15)]
    title = next(p for p in texts(setlist_layout(songs, "Gig", Settings()))
                 if p.text == "Song 0")
    assert title.size >= 28


def test_one_long_title_wraps_instead_of_shrinking_the_set():
    long = "The Lantern Keeper's Long Walk Home Through the Valley"
    songs = [(f"{n}.txt", chart(f"Song {n}", "key: E\n")) for n in range(10)]
    songs.append(("x.txt", chart(long)))
    shown = texts(setlist_layout(songs, "Gig", Settings()))
    assert next(p for p in shown if p.text == "Song 0").size >= 40
    assert long in " ".join(p.text for p in shown)      # nothing cut off


def test_one_wordy_key_does_not_crowd_out_the_titles():
    songs = [("a.txt", chart("Alpha Song",
                             "key: D dorian, up to E for the last chorus\n"
                             "tempo: slow, then double time at the bridge\n")),
             ("b.txt", chart("Beta", "key: C\ncapo: 2\n"))]
    layout = setlist_layout(songs, "Gig", Settings())
    shown = texts(layout)
    assert {"Alpha Song", "Beta", "C", "Key", "Capo"} <= {p.text for p in shown}
    assert all(p.x >= MARGIN for p in shown)


def test_a_long_set_keeps_its_column_labels():
    songs = [(f"{n}.txt", chart(f"Song {n}", "key: A\ncapo: 1\ntempo: 100\n"))
             for n in range(45)]
    shown = {p.text for p in texts(setlist_layout(songs, "Gig", Settings()))}
    assert {"Song", "Key", "Capo", "Tempo"} <= shown


def read_pdf(data):
    pdf = pdfium.PdfDocument(data)
    assert len(pdf) == 1
    return pdf[0].get_textpage().get_text_range()


def test_compilation_route_keeps_order_and_skips_deleted(tmp_path):
    for name in ("alpha", "bravo", "gone"):
        (tmp_path / f"{name}.txt").write_text(chart(name.title()), "utf-8")
    app = EditorService(tmp_path, Settings())
    book = app.create_compilation(
        "Friday", [{"path": f"{n}.txt"} for n in ("bravo", "gone", "alpha")])
    (tmp_path / "gone.txt").unlink()

    class Host:
        pass

    host = Host()
    host.app = app
    data, kind, status, _ = routes.answer(
        host, "GET", "/api/compilations/setlist", {"id": [book["id"]]}, None)
    assert (kind, status) == ("application/pdf", 200)
    text = read_pdf(data)
    assert "Friday" in text and "Gone" not in text
    assert text.index("Bravo") < text.index("Alpha")


def test_cli(tmp_path):
    for name in ("b", "a"):
        (tmp_path / f"{name}.txt").write_text(chart(f"Tune {name}"), "utf-8")
    out = tmp_path / "list.pdf"
    assert main(["setlist", str(tmp_path / "b.txt"), str(tmp_path / "a.txt"),
                 "-o", str(out), "--title", "Sunday"]) == 0
    text = read_pdf(out.read_bytes())
    assert text.index("Sunday") < text.index("Tune b") < text.index("Tune a")
    assert main(["setlist", str(tmp_path / "missing.txt"), "-o", str(out)]) == 1
