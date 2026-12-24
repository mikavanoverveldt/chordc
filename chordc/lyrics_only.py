"""``--lyrics-only``: the header, section titles and words in large type.

No chord rows, diagrams or signs.  The words are the chart's text lines
(``-``, ``;``, ``<<<`` and pasted lyrics) plus any markdown lyrics page,
turned into lyrics-page blocks so ``lyrics.py`` does the drawing.
"""

from __future__ import annotations

from dataclasses import replace

from .fonts import text_width
from .layout import Layout, LayoutResult
from .lyrics import (Block, _measure, _segments, _STYLE_FONT, draw_blocks,
                     parse_markdown)
from .parser import SectionTitle, TextLine, Warning

#: body size in points: the largest, the smallest, the one for long songs
LARGE, SMALL, FLOWING = 22.0, 14.0, 16.0
#: smallest size when one page was asked for
ONE_PAGE_SMALL = 10.0
_HEADING = 3
#: clears the header rule on the first page
TOP_AIR = 8.0


def _word_blocks(lay: Layout, blocks: list) -> list[Block]:
    """Section titles, words and the stanza gaps between them."""
    out: list[Block] = []

    def gap() -> None:
        if out and out[-1].kind == "para":
            out.append(Block("blank"))

    for b in blocks:
        if isinstance(b, SectionTitle):
            text = "  ".join(lay._transpose_text(c) for c in b.columns if c)
            if not text:
                gap()
                continue
            if out and out[-1].kind == "blank":
                out.pop()               # the heading brings its own space
            out.append(Block("heading", level=_HEADING,
                             spans=[(text, "bold")], line=b.line))
        elif isinstance(b, TextLine):
            text = lay._transpose_text(
                "  ".join(c for c in b.columns if c)).rstrip()
            if not text:
                gap()
                continue
            bold, italic = "b" in b.style, "i" in b.style
            style = ("bolditalic" if bold and italic else "bold" if bold
                     else "italic" if italic else "regular")
            out.append(Block("para", spans=[(text, style)], line=b.line))
    if out and out[-1].kind == "blank":
        out.pop()
    return out


def _keep_sections(blocks: list[Block], size: float, width: float,
                   available: float, settings) -> list[Block]:
    """Add page breaks so a verse that fits on a page is never split."""
    groups: list[list[Block]] = [[]]
    for block in blocks:
        if block.kind in ("heading", "blank", "break") and groups[-1]:
            # a heading stays with its lines
            groups.append([])
        groups[-1].append(block)
    out: list[Block] = []
    used = 0.0
    for group in groups:
        if any(b.kind == "break" for b in group):
            used = 0.0
        height = _measure(group, size, width, settings)
        if used and used + height > available and height <= available:
            out.append(Block("break"))
            used = 0.0
        out.extend(group)
        used = (used + height) % available
    return out


def _size_for(blocks: list[Block], settings, width: float, available: float,
              one_page: bool) -> float:
    """Large type on one page if the song allows, else readable on several."""
    fixed = settings.lyrics_font_size
    if fixed > 0:
        return min(float(fixed), available / 3.0)
    # keep the writer's line breaks: the longest line should not wrap
    widest = max((sum(text_width(t, _STYLE_FONT[s], 1.0, settings)
                      for t, s in b.spans)
                  for b in blocks if b.kind == "para"), default=0.0)
    low = ONE_PAGE_SMALL if one_page else SMALL
    size = min(LARGE, max(low, int(2 * width / widest) / 2 if widest else LARGE))
    while size >= low:
        if all(_measure(part, size, width, settings) <= available
               for part in _segments(blocks)):
            return size
        size -= 0.5
    return FLOWING          # needs pages anyway: do not stay small


def layout_words(lay: Layout, markdown: str,
                 one_page: bool = False) -> LayoutResult:
    """Lay out only the words of ``lay``'s chart, under its usual header."""
    words = _word_blocks(lay, lay.doc.blocks)
    extra = [replace(b, line=0) for b in parse_markdown(markdown)]
    has_words = any(b.kind == "para" for b in words)
    if extra:                   # the chart's titles alone would be noise
        words = words + [Block("break")] + extra if has_words else extra
    lay.words = words

    lay.doc = replace(lay.doc, blocks=[])
    lay.capo = None                     # no use to a singer
    result = lay.run()                  # one page: header and footer
    if not has_words and not extra:
        result.warnings.append(Warning(
            line=1, col=1, message="words only: this chart has no words "
                                   "(start a lyric line with -)"))
    width = lay.staff_width
    top = lay.m["content_top"] + TOP_AIR
    available = lay.bottom_limit - top
    size = _size_for(words, lay.s, width, available, one_page)
    lay._cur, lay._y = lay.pages[0], top
    draw_blocks(lay, _keep_sections(words, size, width, available, lay.s),
                size, lay.s)
    lay._fill_source_spans()            # click a word, find its line
    return result


def plain_words(lay: Layout) -> str:
    """The same words as plain text, for the clipboard."""
    lines = [t for t in (lay.title, lay.artist) if t]
    for block in lay.words:
        if block.kind in ("heading", "blank", "break"):
            if lines and lines[-1]:
                lines.append("")
        if block.kind in ("heading", "para", "quote"):
            lines.append("".join(text for text, _style in block.spans))
    return "\n".join(lines).rstrip() + "\n"
