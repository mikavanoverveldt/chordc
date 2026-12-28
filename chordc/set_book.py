"""A set as one PDF: optional cover page, contents page, every song from a new page."""

from __future__ import annotations

import re
import unicodedata
from typing import Sequence

from .compile import RenderOptions, _renumber_footers, compile_source
from .config import Settings
from .fonts import sanitize_text
from .layout import TEXT_FLOOR, Layout, LayoutResult, Page, Prim
from .parser import ChordRow, Document

#: contents row pitch, and the tightest one used to stay on a single page
ROW = 24.0
ROW_TIGHT = 19.0
#: widest the key column gets; ``key:`` is free text
KEY_WIDTH = 90.0


def compile_set(songs: list[tuple[str, str, Settings, RenderOptions]],
                settings: Settings, title: str, contents: bool = True,
                breaks: Sequence[tuple[int, str]] = (),
                cover: bool = False, odd: bool = False) -> LayoutResult:
    """``songs`` are ``(name, source, settings, options)`` in playing order.

    ``settings`` styles the cover and contents pages and numbers the pages,
    which run on through the whole book. ``breaks`` are ``(at, name)``, in
    order: a contents heading before song number ``at`` (counted from 0), or
    after the last one. ``cover`` puts a clean title page in front, and
    ``odd`` starts every song on an odd page (inserting a blank page when
    needed).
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
    front_cover = _cover(settings, title, len(book)) if cover else None
    contents_pages = _contents(book, settings, title, breaks) if contents else []
    front_count = (1 if front_cover else 0) + len(contents_pages)
    starts: list[int] = []
    cursor = front_count
    for _heading, _key, song_pages in book:
        if odd and cursor % 2:
            cursor += 1        # a blank page keeps the next song on an odd page
        starts.append(cursor)
        cursor += len(song_pages)
    total = cursor
    if contents:
        contents_pages = _contents(book, settings, title, breaks,
                                   starts=starts, total=total)
    pages: list[Page] = ([front_cover] if front_cover else []) + contents_pages
    width, height = settings.page_size()
    for (_heading, _key, song_pages), start in zip(book, starts):
        while len(pages) < start:
            pages.append(Page(width=width, height=height, settings=settings))
        pages.extend(song_pages)
    _renumber_footers(pages, settings)
    return LayoutResult(pages=pages, metadata={"title": title})


def _cover(settings: Settings, title: str, count: int) -> Page:
    """A simple, clean title page: the set name, a short rule and a song count."""
    width, height = settings.page_size()
    lay = Layout(Document(), settings, title=title)
    page = Page(width=width, height=height, settings=settings)
    page.prims.append(Prim("rect", 0, 0, width=width, height=height,
                           color=settings.canvas_color, fill=True,
                           line_width=0, meta={"role": "cover"}))
    raw = unicodedata.normalize("NFC", title.strip() or "Set")
    raw = sanitize_text(raw, "headline", settings)[0]
    size = max(28.0, settings.size()["headline"] * 1.6)
    avail = lay.content_right - lay.staff_left
    width = lay._text_width(raw, "headline", size)
    if width > avail:
        size = max(size * avail / width, size * 0.55)
        width = lay._text_width(raw, "headline", size)
        while raw and width > avail:
            raw = raw[:-1]
            width = lay._text_width(raw + "\u2026", "headline", size)
        if raw:
            raw += "\u2026"
    x = lay.centre_x
    y = height * 0.38
    page.prims.append(Prim(
        "text", x, y, text=raw, font="headline", size=size,
        color=settings.font_color, align="center",
        meta={"role": "cover_title"}))
    rule_y = y + max(18.0, size * 0.5)
    page.prims.append(Prim(
        "line", x - 36.0, rule_y, x2=x + 36.0, y2=rule_y,
        line_width=0.75, color=settings.font_color,
        meta={"role": "cover_rule"}))
    caption = f"{count} song{'s' if count != 1 else ''}"
    caption = sanitize_text(caption, "footer", settings)[0]
    page.prims.append(Prim(
        "text", x, rule_y + 24.0, text=caption, font="footer",
        size=settings.size()["footer"] * 1.2, color=settings.font_color,
        align="center", meta={"role": "cover_subtitle"}))
    return page


def _contents(book: list, settings: Settings, title: str,
              breaks: Sequence[tuple[int, str]],
              starts: Sequence[int] | None = None,
              total: int | None = None) -> list[Page]:
    """Number, title, key and page of every song; each row links to its song."""
    lay = Layout(Document(), settings, title=title, artist="Contents")
    size, small = lay.size["text"], lay.size["footer"]
    top = lay.m["content_top"] + 30.0
    room = lay.bottom_limit - top
    lines: list = list(range(len(book)))    # a song's number, or a break's name
    for added, (at, name) in enumerate(breaks):
        lines.insert(at + added, name)
    pitch = max(ROW_TIGHT, min(ROW, room / len(lines)))
    if pitch * len(lines) > room + 0.01:
        pitch = ROW     # more than one page anyway: no need to squeeze
    per_page = int((room + 0.01) // pitch)
    chunks: list[list] = []
    for n, line in enumerate(lines):
        need = 1        # a heading stays on one page with the song under it
        while n + need < len(lines) and isinstance(lines[n + need - 1], str):
            need += 1
        if not chunks or len(chunks[-1]) + need > per_page:
            chunks.append([])
        chunks[-1].append(line)
    if starts is None:
        cursor = len(chunks)
        starts = []
        for _heading, _key, song_pages in book:
            starts.append(cursor)
            cursor += len(song_pages)
    else:
        cursor = max([start + len(book[i][2])
                      for i, start in enumerate(starts)], default=len(chunks))
    if total is None:
        total = cursor

    def width(text: str, font_size: float = size) -> float:
        return lay._text_width(text, "body", font_size)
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

    for row, line in ((row, line) for chunk in chunks
                      for row, line in enumerate(chunk)):
        if not row:
            lay._new_page()
            add("text", key_x, top - 8.0, "Key", size=small)
            add("text", lay.content_right, top - 8.0, "Page", size=small,
                align="right")
        base = top + row * pitch + pitch * 0.7
        if isinstance(line, str):
            shown, shown_size = lay._shrink(
                unicodedata.normalize("NFC", line), "section_bold", size,
                key_x - lay.staff_left - 12.0, TEXT_FLOOR)
            add("text", lay.staff_left, base, shown, size=shown_size,
                font="section_bold")
            continue
        index = line
        heading, key, song_pages = book[index]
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
        target = starts[index]
        add("text", lay.content_right, base, str(target + 1), align="right")
        add("link", lay.staff_left, base - pitch * 0.7,
            width=lay.content_right - lay.staff_left, height=pitch,
            meta={"page": target})
    lay._sanitize_pages()
    return lay.pages
