"""A set as one PDF: a clickable contents page, then every song from a new page."""

from __future__ import annotations

import math
import re

from .compile import RenderOptions, _renumber_footers, compile_source
from .config import Settings
from .layout import TEXT_FLOOR, Layout, LayoutResult, Page, Prim
from .parser import ChordRow, Document

#: contents row pitch, and the tightest one used to stay on a single page
ROW = 24.0
ROW_TIGHT = 19.0
#: widest the key column gets; ``key:`` is free text
KEY_WIDTH = 90.0


def compile_set(songs: list[tuple[str, str, Settings, RenderOptions]],
                settings: Settings, title: str,
                contents: bool = True) -> LayoutResult:
    """``songs`` are ``(name, source, settings, options)`` in playing order.

    ``settings`` styles the contents page and numbers the pages, which run on
    through the whole book.
    """
    book: list[tuple[str, str, list[Page]]] = []
    for index, (name, source, chart_settings, options) in enumerate(songs):
        try:
            lay, result = compile_source(source, chart_settings, options)
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from None
        heading = lay.title or name
        key = result.metadata.get("sheet_key") or result.metadata.get("key")
        if not key:     # no ``key:``, but a ``[D]`` over the first row
            row = next((b for b in lay.doc.blocks
                        if isinstance(b, ChordRow) and b.bars), None)
            key = row and row.key and lay.sheet_key(row.key)
        result.pages[0].prims.insert(0, Prim(
            "anchor", text=f"song-{index}", meta={"label": heading}))
        book.append((heading, key or "", result.pages))
    pages = _contents(book, settings, title) if contents else []
    for _heading, _key, song_pages in book:
        pages.extend(song_pages)
    _renumber_footers(pages, settings)
    return LayoutResult(pages=pages, metadata={"title": title})


def _contents(book: list, settings: Settings, title: str) -> list[Page]:
    """Number, title, key and page of every song; each row links to its song."""
    lay = Layout(Document(), settings, title=title, artist="Contents")
    size, small = lay.size["text"], lay.size["footer"]
    top = lay.m["content_top"] + 30.0
    room = lay.bottom_limit - top
    pitch = max(ROW_TIGHT, min(ROW, room / len(book)))
    if pitch * len(book) > room + 0.01:
        pitch = ROW     # more than one page anyway: no need to squeeze
    per_page = int((room + 0.01) // pitch)
    page_number = math.ceil(len(book) / per_page) + 1

    def width(text: str, font_size: float = size) -> float:
        return lay._text_width(text, "body", font_size)

    total = page_number + sum(len(pages) for _h, _k, pages in book)
    number_right = lay.staff_left + width(str(len(book)))
    title_x = number_right + 10.0
    key_width = min(KEY_WIDTH, max([width("Key", small)]
                                   + [width(key) for _h, key, _p in book]))
    key_x = (lay.content_right - max(width(str(total)), width("Page", small))
             - 18.0 - key_width)

    def add(kind: str, x: float, y: float, text: str = "", **more) -> None:
        more.setdefault("color", settings.font_color)
        more.setdefault("size", size)
        lay.pages[-1].prims.append(Prim(kind, x, y, text=text, **more))

    for index, (heading, key, song_pages) in enumerate(book):
        row = index % per_page
        if not row:
            lay._new_page()
            add("text", key_x, top - 8.0, "Key", size=small)
            add("text", lay.content_right, top - 8.0, "Page", size=small,
                align="right")
        base = top + row * pitch + pitch * 0.7
        add("text", number_right, base, str(index + 1), align="right")
        shown, shown_size = lay._shrink(heading, "body", size,
                                        key_x - title_x - 12.0, TEXT_FLOOR)
        add("text", title_x, base, shown, size=shown_size)
        start = title_x + width(shown, shown_size) + 6.0
        if key_x - 6.0 - start > 8.0:      # dotted leader to the key
            add("line", start, base - 1.0, x2=key_x - 6.0, y2=base - 1.0,
                line_width=0.9, dash=[0, 4.0])
        if key:     # B♭ and F♯m, as the chords and the library show them
            key = re.sub(r"^([A-H])([b#])",
                         lambda m: m[1] + "♭♯"[m[2] == "#"], key)
            shown, shown_size = lay._shrink(key, "body", size, key_width,
                                            TEXT_FLOOR)
            add("text", key_x, base, shown, size=shown_size)
        add("text", lay.content_right, base, str(page_number), align="right")
        add("link", lay.staff_left, base - pitch * 0.7,
            width=lay.content_right - lay.staff_left, height=pitch,
            meta={"page": page_number - 1})
        page_number += len(song_pages)
    lay._sanitize_pages()
    return lay.pages
