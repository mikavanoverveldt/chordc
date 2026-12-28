"""PDF renderer: draws the layout primitives with reportlab.

The layout engine works with a **top-left** origin (like CSS); here we flip
the y axis to the PDF's bottom-left origin.
"""

from __future__ import annotations

import os
import re
from typing import Optional

from .chord import note_to_pc, pc_to_name
from .config import Settings
from .fonts import place_runs, synthetic_bold, synthetic_italic
from .layout import LayoutResult, Page, Prim


_LETTER_FIFTHS = {"F": -1, "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5}


def _forscore_key(value: str) -> str:
    """forScore key metadata (circle-of-fifths accidentals and mode)."""
    match = re.match(r"\s*([A-Ga-hH])([#b\u266f\u266d\u266e]{0,2})(.*)",
                     value or "")
    if not match:
        return ""
    letter, signs, mode = match.groups()
    letter = "B" if letter.upper() == "H" else letter.upper()
    minor = bool(re.match(r"\s*(?:m|min|minor)(?![a-z])", mode))
    fifths = (_LETTER_FIFTHS[letter]
              + 7 * (signs.count("#") + signs.count("\u266f")
                     - signs.count("b") - signs.count("\u266d"))
              - (3 if minor else 0))
    fifths = max(-7, min(7, fifths))
    return f"keysf:{fifths}, keymi:{1 if minor else 0}"


def _pdf_key(meta: dict) -> str:
    """The sounding key, keeping the sheet's spelling when possible."""
    tonic = meta.get("tonic") or ""
    shown = meta.get("sheet_key") or ""
    if not (tonic and shown):
        return tonic or shown or meta.get("key") or ""
    try:
        same = note_to_pc(shown) == note_to_pc(tonic)
    except ValueError:
        return tonic
    if same:
        return shown
    # capo shapes print the fingered key in ``sheet_key``; ``tonic`` is the
    # sounding pitch, so spell it with the flats/sharps the chart used.
    used = f"{meta.get('key', '')} {shown}"
    flats = "b" in used or "\u266d" in used
    match = re.match(r"([A-Ha-h][#b\u266f\u266d\u266e]{0,2})(.*)", tonic)
    try:
        return pc_to_name(note_to_pc(match.group(1)), flats) + match.group(2)
    except (AttributeError, ValueError):
        return tonic


class PdfRenderer:
    def __init__(self, settings: Optional[Settings] = None):
        self.s = settings or Settings()

    # -- public ---------------------------------------------------------
    def render(self, result: LayoutResult, path: str,
               title: str = "", artist: str = "") -> str:
        path = os.path.abspath(path)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._draw(result, path, title=title, artist=artist)
        return path

    def render_bytes(self, result: LayoutResult,
                     title: str = "", artist: str = "") -> bytes:
        """Render to memory; used by the editor's PDF export/preview."""
        import io

        buf = io.BytesIO()
        self._draw(result, buf, title=title, artist=artist)
        return buf.getvalue()

    def _draw(self, result: LayoutResult, target,
              title: str = "", artist: str = "") -> None:
        from reportlab.pdfbase.pdfdoc import PDFInfo
        from reportlab.pdfgen import canvas as rl_canvas

        class _Info(PDFInfo):
            def __init__(self):
                super().__init__()
                self.subject = self.keywords = ""

            def format(self, document):
                out = super().format(document)
                return (out.replace(b"/Keywords () ", b"")
                           .replace(b"/Subject () ", b""))

        first = result.pages[0] if result.pages else None
        pw = first.width if first else 595.276
        ph = first.height if first else 841.89
        meta = getattr(result, "metadata", {}) or {}
        # ``invariant`` fixes the document id and timestamps so identical
        # input + options reproduce byte-identical PDFs (Tier 1.1).
        c = rl_canvas.Canvas(target, pagesize=(pw, ph), invariant=1)
        c._doc.info = _Info()
        c.setTitle(title or meta.get("title") or "Chord Sheet")
        artist = artist or meta.get("artist") or ""
        if artist:
            c.setAuthor(artist)
        c.setCreator("chordc")
        keywords = _forscore_key(_pdf_key(meta))
        if keywords:
            c.setKeywords(keywords)
        self._outline_n = 0
        #: sections nest under the songs of a set book (see set_book.py)
        self._section_level = 0
        linked = {p.meta["page"] for page in result.pages for p in page.prims
                  if p.kind == "link"}
        for number, page in enumerate(result.pages):
            c.setPageSize((page.width, page.height))
            if number in linked:
                c.bookmarkPage(f"chordc-page-{number}")
            self._page(c, page)
            c.showPage()
        c.save()

    # -- internals ------------------------------------------------------
    def _page(self, c, page: Page) -> None:
        for p in page.prims:
            if p.kind == "anchor":
                c.bookmarkPage(p.text)
                c.addOutlineEntry(p.meta["label"], p.text, level=0, closed=1)
                self._section_level = 1
            if (p.kind == "text" and p.text
                    and p.meta.get("role") == "section"):
                key = f"chordc-section-{self._outline_n}"
                self._outline_n += 1
                c.bookmarkPage(key)
                c.addOutlineEntry(p.text.strip(), key,
                                  level=self._section_level, closed=0)
            try:
                self._prim(c, page, p)
            except Exception as exc:  # pragma: no cover - never fail a page
                print(f"warning: could not draw {p.kind}: {exc}")

    def _prim(self, c, page: Page, p: Prim) -> None:
        kind = p.kind
        y = page.height - p.y
        if kind == "text":
            self._text(c, page, p, y)
        elif kind == "link":
            c.linkAbsolute("", f"chordc-page-{p.meta['page']}",
                           Rect=(p.x, y - p.height, p.x + p.width, y))
        elif kind == "line":
            c.saveState()
            c.setStrokeColor(_rgb(p.color))
            c.setLineWidth(max(0.01, p.line_width))
            # a zero-length dash is a round dot
            c.setLineCap(1 if p.dash and not p.dash[0] else 0)
            if p.dash:
                c.setDash(p.dash)
            c.line(p.x, y, p.x2, page.height - p.y2)
            c.restoreState()
        elif kind == "rect":
            c.saveState()
            if p.fill:
                c.setFillColor(_rgb(p.color))
                c.setStrokeColor(_rgb(p.color))
                c.rect(p.x, y - p.height, p.width, p.height,
                       stroke=1 if p.line_width else 0, fill=1)
            else:
                c.setStrokeColor(_rgb(p.color))
                c.setLineWidth(max(0.01, p.line_width))
                c.rect(p.x, y - p.height, p.width, p.height, stroke=1,
                       fill=0)
            c.restoreState()
        elif kind == "poly":
            pts = p.points or [(p.x, p.y)]
            c.saveState()
            if p.fill:
                c.setFillColor(_rgb(p.color))
            c.setStrokeColor(_rgb(p.color))
            c.setLineWidth(max(0.01, p.line_width))
            path = c.beginPath()
            path.moveTo(pts[0][0], page.height - pts[0][1])
            for px, py in pts[1:]:
                path.lineTo(px, page.height - py)
            path.close()
            c.drawPath(path, stroke=1, fill=1 if p.fill else 0)
            c.restoreState()
        elif kind == "path":
            c.saveState()
            c.setFillColor(_rgb(p.color))
            path = c.beginPath()
            for contour in p.points:
                path.moveTo(contour[0][0], page.height - contour[0][1])
                for px, py in contour[1:]:
                    path.lineTo(px, page.height - py)
                path.close()
            c.drawPath(path, stroke=0, fill=1, fillMode=1)      # non-zero
            c.restoreState()
        elif kind == "polyline":
            pts = p.points or [(p.x, p.y)]
            c.saveState()
            c.setStrokeColor(_rgb(p.color))
            c.setLineWidth(max(0.01, p.line_width))
            c.setLineCap(1)
            c.setLineJoin(1)
            path = c.beginPath()
            path.moveTo(pts[0][0], page.height - pts[0][1])
            for px, py in pts[1:]:
                path.lineTo(px, page.height - py)
            c.drawPath(path, stroke=1, fill=0)
            c.restoreState()
        elif kind == "circle":
            c.saveState()
            c.setFillColor(_rgb(p.color))
            c.setStrokeColor(_rgb(p.color))
            c.setLineWidth(max(0.01, p.line_width))
            c.circle(p.x, y, p.width,
                     stroke=1 if (not p.fill or p.line_width) else 0,
                     fill=1 if p.fill else 0)
            c.restoreState()
        elif kind == "arc":
            c.saveState()
            c.setStrokeColor(_rgb(p.color))
            c.setLineWidth(max(0.01, p.line_width))
            rx = p.width / 2.0
            ry = p.height / 2.0
            path = c.beginPath()
            # upper half ellipse (dome) through ``p.x/p.y`` as the centre
            steps = 24
            for i in range(steps + 1):
                a = 3.14159265 * i / steps
                import math
                px = p.x - rx * math.cos(a)
                py = y + ry * math.sin(a)
                if i == 0:
                    path.moveTo(px, py)
                else:
                    path.lineTo(px, py)
            c.drawPath(path, stroke=1, fill=0)
            c.restoreState()

    def _text(self, c, page: Page, p: Prim, y: float) -> None:
        size = p.size if p.size is not None else 10.0
        txt = p.text
        if not txt or size <= 0:
            # a zero-size chord (pathologically many bars in one row) is not
            # drawn at all rather than resurrected at 10pt and overflowing.
            return
        x = p.x
        s = page.settings or self.s
        runs, w = place_runs(txt, p.parts, p.font, size, s)
        if p.align in ("center", "right"):
            x -= w / 2.0 if p.align == "center" else w
        c.saveState()
        c.setFillColor(_rgb(p.color))
        for run, face, px, dy, run_size in runs:
            # the bundled Bona Nova bold/italic faces need no synthesis
            italic = (synthetic_italic(p.font, s)
                      and face != "BonaNova-Italic")
            bold = (synthetic_bold(p.font, s)
                    and face != "BonaNova-Bold")
            c.saveState()
            # dy is in the top-left coordinate system: negative = raised
            c.translate(x + px, y - dy)
            if italic:
                # synthetic oblique: shear around the text origin
                c.transform(1, 0, 0.2, 1, 0, 0)
            if bold:
                # fill and stroke: the face bundles no bold weight
                c.setStrokeColor(_rgb(p.color))
                c.setLineWidth(run_size * 0.03)
            c.setFont(face, run_size)
            c.drawString(0, 0, run, mode=2 if bold else None)
            c.restoreState()
        c.restoreState()


def _rgb(color: str):
    """``"#rrggbb"`` -> reportlab colour."""
    from reportlab.lib.colors import Color, HexColor
    if not color:
        return Color(0, 0, 0)
    if color.startswith("#"):
        try:
            return HexColor(color)
        except Exception:
            return Color(0, 0, 0)
    try:
        from reportlab.lib.colors import toColor
        return toColor(color)
    except Exception:
        return Color(0, 0, 0)


def render_pdf(result: LayoutResult, path: str,
               settings: Optional[Settings] = None,
               title: str = "", artist: str = "") -> str:
    return PdfRenderer(settings).render(result, path, title=title,
                                        artist=artist)


def render_pdf_bytes(result: LayoutResult,
                     settings: Optional[Settings] = None,
                     title: str = "", artist: str = "") -> bytes:
    """Render to PDF bytes without touching the filesystem."""
    return PdfRenderer(settings).render_bytes(result, title=title,
                                             artist=artist)
