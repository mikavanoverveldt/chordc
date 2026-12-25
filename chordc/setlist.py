"""The stage set list: every song of a set on one page, in very large type."""

from __future__ import annotations

import unicodedata
from pathlib import PurePosixPath
from typing import Sequence

from .config import Settings
from .fonts import sanitize_text, text_width
from .layout import Layout, LayoutResult, Page, Prim
from .parser import parse
from .render_pdf import render_pdf_bytes

MARGIN = 36.0
MAX_SIZE = 56.0         # a three-song set should not fill the page with one word
LEADING = 1.45          # row height per point of type
TITLE_CAP = 10.0        # widest title, per point, that may make all type smaller
_BOLD, _PLAIN = "lyrics_bold", "lyrics"


def _song(number: int, name: str, source: str, settings: Settings) -> list[str]:
    """``[number, title, key, capo, tempo]`` as printed."""
    doc = parse(source, german=settings.german_read())
    key = Layout(doc, settings).sheet_key(doc.key) if doc.key else ""
    return [str(number), doc.title.strip() or PurePosixPath(name).stem, key,
            str(doc.capo or ""), str(doc.tempo or "")]


def _halves(title: str) -> list[str]:
    """``title`` as the two most even lines it breaks into."""
    words = title.split()
    pairs = [[" ".join(words[:i]), " ".join(words[i:])]
             for i in range(1, len(words))]
    return min(pairs, key=lambda pair: max(map(len, pair)), default=[title])


def setlist_layout(songs: list[tuple[str, str]], heading: str,
                   settings: Settings,
                   breaks: Sequence[tuple[int, str]] = ()) -> LayoutResult:
    """One page for ``(file name, source)`` pairs, in playing order.

    ``breaks`` are ``(at, name)``, in order: a line of its own before song
    number ``at`` (counted from 0), or after the last one.
    """
    if not songs:
        raise ValueError("a set list needs at least one song")
    rows = [_song(n, name, source, settings)
            for n, (name, source) in enumerate(songs, 1)]
    width, height = settings.page_size()
    page = Page(width, height)
    inner = width - 2 * MARGIN

    def measure(text: str, font: str, size: float) -> float:
        return text_width(text, font, size, settings)

    def put(text: str, x: float, y: float, font: str, size: float,
            room: float, align: str = "left") -> None:
        """Draw ``text``, shrunk and then cut to stay within ``room``."""
        text = unicodedata.normalize("NFC", text)  # macOS file names
        text = sanitize_text(text, font, settings)[0]
        wide = measure(text, font, size)
        if wide > room:
            shrunk = max(size * room / wide, size * 0.7)
            if measure(text, font, shrunk) > room:
                while text and measure(text + "...", font, shrunk) > room:
                    text = text[:-1]
                text = text.rstrip() + "..."
            size = shrunk
        if text:
            page.prims.append(Prim("text", x, y, text=text, font=font,
                                   size=size, align=align))

    heading_size = 30.0
    put(heading, MARGIN, MARGIN + heading_size, _BOLD, heading_size, inner)
    labels_y = MARGIN + heading_size + 26.0
    top = labels_y + 6.0
    # one line per song, and one per break
    lines_in_order: list = list(rows)
    for added, (at, name) in enumerate(breaks):
        lines_in_order.insert(at + added, name)
    step = min((height - MARGIN - top) / len(lines_in_order),
               MAX_SIZE * LEADING)
    size = step / LEADING

    # column widths per point of type; a column no song fills is left out
    fonts = (_PLAIN, _BOLD, _BOLD, _BOLD, _PLAIN)
    used = [i for i in range(5) if any(row[i] for row in rows)]
    unit = {i: max(measure(row[i], fonts[i], 100.0) for row in rows) / 100.0
            for i in used}
    for i in (2, 4):    # "D dorian, up to E at the end" may not rule
        if i in used:
            unit[i] = min(unit[i], 5.0)
    unit[1] = min(unit[1], TITLE_CAP)
    gap = 0.6
    needed = sum(unit.values()) + gap * (len(used) - 1)
    # long titles make all the type a little smaller; outliers shrink or wrap
    size = max(min(size, inner / needed), size * 0.75)
    # and the titles keep at least a third of the line
    size = min(size, 0.65 * inner / (needed - unit[1]))
    labels = {1: "Song", 2: "Key", 3: "Capo", 4: "Tempo"}
    label_size = 14.0
    widths = {i: unit[i] * size for i in used}
    for i in used:              # a column is never narrower than its label
        if i > 1:
            widths[i] = max(widths[i],
                            measure(labels[i], _PLAIN, label_size))
    widths[1] = inner - gap * size * (len(used) - 1) - sum(
        w for i, w in widths.items() if i != 1)

    xs, x = {}, MARGIN
    for i in used:
        xs[i] = x
        x += widths[i] + gap * size
    for i in used:
        if i:
            put(labels[i], xs[i], labels_y, _PLAIN, label_size,
                widths[i] + 0.01)
    for n, row in enumerate(lines_in_order):
        line_y = top + n * step
        page.prims.append(Prim("line", MARGIN, line_y, x2=width - MARGIN,
                               y2=line_y, line_width=1.0 if n == 0 else 0.4,
                               color="#000000" if n == 0 else "#999999"))
        baseline = line_y + step / 2 + size * 0.34
        if isinstance(row, str):
            put(row, width / 2, baseline, _PLAIN, size * 0.8, inner, "center")
            continue
        for i in used:
            lines = _halves(row[1]) if i == 1 else []
            if (len(lines) > 1
                    and measure(row[1], _BOLD, size * 0.7) > widths[1]):
                widest = max(measure(l, _BOLD, size * 0.62) for l in lines)
                small = max(size * 0.62 * min(1.0, widths[1] / widest),
                            size * 0.45)
                for text, shift in zip(lines, (-0.08, 0.54)):
                    put(text, xs[1], line_y + step / 2 + size * shift, _BOLD,
                        small, widths[1])
                continue
            right = i == 0          # numbers line up on their last digit
            put(row[i], xs[i] + (widths[i] if right else 0), baseline,
                fonts[i], size, widths[i] + 0.01, "right" if right else "left")
    return LayoutResult(pages=[page])


def setlist_pdf(songs: list[tuple[str, str]], heading: str,
                settings: Settings,
                breaks: Sequence[tuple[int, str]] = ()) -> bytes:
    return render_pdf_bytes(setlist_layout(songs, heading, settings, breaks),
                            settings, title=heading)
