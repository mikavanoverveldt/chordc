"""Turn cues (``turn_cues``): what follows each page, and "(cont.)" titles.

A musician reads "turn: Bridge" at the foot of a page, and finds the name of
a section that runs over repeated at the top of the next.
"""

from __future__ import annotations

from dataclasses import replace

from .fonts import sanitize_text
from .inline_lyrics import LyricLine
from .parser import (ChordRow, DiagramLine, PageBreak, SectionTitle, TabRow,
                     TextLine)

CONT = " (cont.)"


def row_section(row: ChordRow):
    """The section a ``<=`` / ``>=`` row opens, as a title, or ``None``."""
    if not row.delimiter:
        return None
    name = ((row.float_left_boxed and row.float_left)
            or (row.float_right_boxed and row.float_right))
    if not name:
        return None
    return SectionTitle(text=name, columns=[name], line=row.line)


def continued(section: SectionTitle, rest) -> SectionTitle | None:
    """The title to repeat on a new page that starts with ``rest``.

    ``None`` when nothing of ``section`` is left: another one starts first.
    """
    for block in rest:
        opened = isinstance(block, ChordRow) and row_section(block)
        # (a long ``<=`` row split over the break is still its own section)
        if opened and opened.line != section.line:
            return None
        if isinstance(block, (SectionTitle, PageBreak)):
            return None
        if isinstance(block, (ChordRow, LyricLine, TabRow, DiagramLine)) or (
                isinstance(block, TextLine) and not block.blank):
            text = section.text + CONT
            return replace(section, text=text,
                           columns=[""] * section.box + [text],
                           delimiter=False)
    return None


def add_cues(lay, pages) -> None:
    """Print ``turn: <what comes next>`` bottom right on all but the last page.

    The cue sits on the footer line: the date moves left of it (or goes, when
    there is no room) and a long footer URL is cut short.
    """
    from .layout import Prim

    font = "section_bold"
    size = min(lay.size["text"], 16.0)   # large print: stay under the chart
    for page, following in zip(pages, pages[1:]):
        footer = {p.meta.get("role"): p for p in page.prims
                  if str(p.meta.get("role")).startswith("footer_")}
        left = lay.centre_x     # the left half stays the URL's
        number = footer.get("footer_page")
        if number:
            left = number.x + lay._text_width(
                number.text, number.font, number.size) / 2.0
        text = f"turn: {following.head}" if following.head else "turn"
        text = sanitize_text(text, font, lay.s)[0]
        room = lay.content_right - left - 10
        if lay._text_width(text, font, size) > room:
            text = lay._truncate(text, font, size, room)
        cue_left = lay.content_right - lay._text_width(text, font, size)

        # a long credits line above the footer ends before the cue too
        for prim in page.prims:
            if prim.meta.get("role") == "credits":
                room = cue_left - 10 - prim.x
                head, found, number = prim.text.rpartition(" · CCLI")
                tail = found + number if found else ""
                head = head if found else number
                line, pt = lay._shrink(
                    head, prim.font, prim.size,
                    room - lay._text_width(tail, prim.font, prim.size), 0.8)
                prim.text, prim.size = line + tail, pt

        url = footer.get("footer_url")
        if url:
            room = cue_left - 10 - url.x
            if lay._text_width(url.text, url.font, url.size) > room:
                # cut the URL, never the capo behind it
                tail = f" · Capo {lay.capo}" if lay.capo else ""
                tail = tail if url.text.endswith(tail) else ""
                url.text = lay._truncate(
                    url.text[:len(url.text) - len(tail)], url.font, url.size,
                    room - lay._text_width(tail, url.font, url.size)) + tail
            left = max(left, url.x + lay._text_width(url.text, url.font,
                                                     url.size))
        date = footer.get("footer_date")
        if date:
            end = cue_left - 14
            if end - lay._text_width(date.text, date.font, date.size) \
                    >= left + 8:
                date.x = end
            else:
                page.prims.remove(date)

        page.prims.append(Prim(
            "text", lay.content_right, lay.footer_y, text=text, font=font,
            size=size, color=lay.s.font_color, align="right",
            meta={"role": "turn_cue", "src": lay._span(0, 0, 0)}))
