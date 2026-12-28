"""The stage set list follows the set order and shows its breaks."""
import io

import pypdfium2 as pdfium

from chordc.web.service import EditorService


def test_breaks_print_between_the_songs_they_separate(tmp_path):
    for name in ("one", "two", "gone", "three"):
        (tmp_path / f"{name}.txt").write_text(f"---\ntitle: {name}\n---\nC\n",
                                              "utf-8")
    service = EditorService(tmp_path)
    book = service.create_compilation(
        "Gig", [{"path": f"{n}.txt"} for n in ("one", "gone", "two", "three")],
        [{"name": "Set 2", "before": "three.txt"},
         {"name": "Encore", "before": None}])["id"]
    service.update_compilation(book, order=["two.txt", "gone.txt", "one.txt"])
    (tmp_path / "gone.txt").unlink()
    page = pdfium.PdfDocument(io.BytesIO(service.setlist_pdf(book)))[0]
    words = page.get_textpage().get_text_range().split()
    listed = [w for w in words if w in ("one", "two", "three", "Set", "Encore")]
    assert listed == ["two", "one", "Set", "three", "Encore"]
