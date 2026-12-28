"""Bar numbers at the left of each chord row (SPEC 5.2)."""

from __future__ import annotations

from .parser import ChordRow, SectionTitle
from .spacing import PAGE_INSET

__all__ = ["bar_numbers", "draw_bar_number"]


def bar_numbers(blocks: list, mode: str) -> dict:
    """``{id(bar): number}`` counting every written bar once; ``section``
    restarts at each section title.  Empty when ``mode`` is off."""
    numbers: dict = {}
    if mode not in ("row", "section"):
        return numbers
    number = 0
    for block in blocks:
        # ``<=`` / ``<:`` style boxed floats are section titles too
        if mode == "section" and (
                isinstance(block, SectionTitle)
                or isinstance(block, ChordRow)
                and (block.float_left_boxed or block.float_right_boxed)):
            number = 0
        if isinstance(block, ChordRow):
            for bar in block.bars:
                numbers[id(bar)] = number + 1
                number += bar.length            # ``R8`` is eight bars
    return numbers


def draw_bar_number(layout, bar, x: float, y: float) -> None:
    """The number of ``bar``, the first of its row, whose bar line is at
    ``x``.  Drawn after the row has settled, into free space only, so that
    nothing moves for it: in the margin level with the bar top, else lower or
    higher there, else just inside the bar; left out if all of that is taken."""
    from .layout import Prim
    from .testing import prim_bbox
    text = str(layout.bar_numbers[id(bar)])
    k = layout.k
    size = 10.0 * k
    width = layout._text_width(text, "section_italic", size)
    left, right = layout._open_reach(bar)
    top = layout._barline_geom(y)[0]
    # measuring text is slow: skip what is too far away to be in the way
    taken = [b for p in layout._cur.prims
             if (p.kind == "path" or p.kind == "text"
                 and top - 40.0 * k < p.y < top + 100.0 * k)
             and (b := prim_bbox(p, layout.s))]
    for edge in (max(x - left - 1.5, PAGE_INSET + width),
                 x + right + 1.5 + width):
        for dy in (3.0, 9.0, 15.0, 21.0, 27.0, -3.0):
            prim = Prim(
                "text", edge, top + dy * k, text=text, font="section_italic",
                size=size, color=layout.s.font_color, align="right",
                meta={"row": len(layout.rows) - 1, "role": "bar_number",
                      "line": bar.line,
                      "src": layout._bar_span(bar, bar.line)})
            a = prim_bbox(prim, layout.s)
            if not any(a[0] < b[2] and b[0] < a[2]
                       and a[1] < b[3] and b[1] < a[3] for b in taken):
                layout._cur.prims.append(prim)
                return
