"""Contents page of a multi-chart book (``--toc``, SPEC 5.6).

One line per chart: title, artist, key and page.  A ``link`` primitive over
each line makes it clickable in the PDF and HTML renderers.
"""

from __future__ import annotations

import unicodedata

from .config import Settings
from .fonts import sanitize_text
from .layout import Layout, Page, Prim
from .spacing import BOTTOM_MARGIN, metrics

_HEADER_Y = 72.0         # baseline of the column names
_GAP = 14.0              # between columns
_HAIRLINE = "#cccccc"


def contents_pages(lay: Layout, settings: Settings,
                   entries: list[tuple[str, str, str, int]]) -> list[Page]:
    """Pages listing ``entries``: ``(title, artist, key, first_page)``.

    ``first_page`` is the chart's 0-based page in the book *without* the
    contents; the pages returned here are meant to go in front of it.
    """
    width, height = settings.page_size()
    size = settings.size()["text"]
    small = settings.size()["footer"]
    pitch = size * 1.9
    # large print has a taller headline, so everything below it moves down
    drop = metrics(settings.font_size)["content_top"] - 50.0
    header_y = _HEADER_Y + drop
    top = header_y + 8.0                       # top of the first line
    per_page = max(1, int((height - BOTTOM_MARGIN - top) // pitch))
    chunks = [entries[i:i + per_page]
              for i in range(0, len(entries), per_page)]

    left, right = lay.staff_left, lay.content_right

    def widest(column: int, label: str) -> float:
        if not any(e[column] for e in entries):
            return 0.0
        return max(lay._text_width(label, "footer", small),
                   *(lay._text_width(e[column], "body", size)
                     for e in entries))

    key_w = min(widest(2, "Key"), 60.0)
    page_w = max(lay._text_width("Page", "footer", small),
                 lay._text_width("999", "body", size))
    key_x = right - page_w - _GAP - key_w
    free = (key_x - _GAP if key_w else right - page_w - _GAP) - left
    # the artist gets what it needs, up to 40%; titles get the rest
    artist_w = min(widest(1, "Artist"), free * 0.4)
    title_w = free - artist_w - _GAP if artist_w else free
    artist_x = left + title_w + _GAP

    pages = []
    for number, chunk in enumerate(chunks):
        page = Page(width=width, height=height, settings=settings)

        def text(x, y, value, font="body", pt=size, room=0.0, align="left",
                 role="toc"):
            # macOS file names and some editors split accents off (NFD)
            value = unicodedata.normalize("NFC", value)
            value = sanitize_text(value, font, settings)[0]
            if room:
                value, pt = lay._shrink(value, font, pt, room, 0.75)
            if value:
                page.prims.append(Prim(
                    "text", x, y, text=value, font=font, size=pt,
                    color=settings.font_color, align=align,
                    meta={"role": role}))

        def rule(y, color):
            page.prims.append(Prim("line", lay.margin, y, x2=lay.rule_right,
                                   y2=y, line_width=0.5, color=color))

        page.prims.append(Prim("rect", 0, 0, width=width, height=height,
                               color=settings.canvas_color, fill=True,
                               line_width=0))
        head = settings.size()["headline"]
        page.prims.append(Prim(
            "text", left, 19.8 + head, text="Contents", font="headline",
            size=head, color=settings.font_color,
            meta={"role": "title"}, parts=lay._small_caps("Contents")))
        rule(46.9375 + drop, settings.font_color)
        text(left, header_y, "Title", "footer", small)
        if artist_w:
            text(artist_x, header_y, "Artist", "footer", small)
        if key_w:
            text(key_x, header_y, "Key", "footer", small)
        text(right, header_y, "Page", "footer", small, align="right")

        for i, (title, artist, key, first) in enumerate(chunk):
            y = top + i * pitch
            base = y + pitch * 0.66
            target = len(chunks) + first
            text(left, base, title, room=title_w)
            if artist_w:
                text(artist_x, base, artist, room=artist_w)
            if key_w:
                text(key_x, base, key, room=key_w)
            text(right, base, str(target + 1), align="right")
            rule(y + pitch, _HAIRLINE)
            page.prims.append(Prim("link", left, y, width=right - left,
                                   height=pitch, meta={"page": target}))

        if settings.footer and settings.page_numbers != "off":
            # the caller numbers every footer of the finished book
            page.prims.append(Prim(
                "text", lay.centre_x, lay.footer_y, text=str(number + 1),
                font="footer", size=small, color=settings.font_color,
                align="center", meta={"role": "footer_page"}))
        for prim in page.prims:
            prim.meta["src"] = lay._span(0, 0, 0)
        pages.append(page)
    return pages
