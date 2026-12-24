"""Two-column pages (``columns: 2`` / ``--columns 2``).

The ordinary engine flows the chart into narrow, bare pages, one per column;
they are then set side by side on real pages under a full-width header and
footer.  A section moves to the next column rather than being split, when a
column can hold it.
"""

from __future__ import annotations

from dataclasses import replace

from .layout import Layout, Page, Prim
from .parser import (ChordRow, DiagramLine, PageBreak, Ruler, SectionTitle,
                     TextLine)
from .spacing import BOTTOM_MARGIN, TEXT_BOTTOM_MARGIN

#: space between the columns: wide enough that nobody reads a row across
GUTTER = 36.0
#: page width beside the staff (see ``Layout.staff_width``)
MARGINS = 55.3


class TwoColumnLayout(Layout):
    """``pages`` holds columns while flowing and real pages afterwards."""

    DIAGRAMS_PER_ROW = 3
    #: narrow cells: 5 pt a spacer would halve an ``Em7`` for the air alone
    MIN_GAP = 2.0
    _composing = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # half a page: eight narrow cells print chords over each other
        self.s = self.s.merged(
            {"bars_per_row": min(self.s.bars_per_row, 4)})

    @property
    def page_w(self) -> float:
        width = super().page_w
        if self._composing:
            return width
        return (round(width - MARGINS) - GUTTER) // 2 + MARGINS

    def _draw_chrome(self, p: Page) -> None:
        if self._composing:
            super()._draw_chrome(p)

    def _row_chunks(self, row: ChordRow) -> list[ChordRow]:
        # eight bars in half a page are unreadable: two rows of four instead
        n = self.s.bars_per_row
        if len(row.bars) < 2 * n:
            return super()._row_chunks(row)
        return [self._row_slice(row, a, min(a + n, len(row.bars)))
                for a in range(0, len(row.bars), n)]

    def _block_height(self, b) -> float:
        if isinstance(b, ChordRow) and b.bars:
            return sum(map(self._row_est_height, self._row_chunks(b)))
        return super()._block_height(b)

    def _draw_section(self, b: SectionTitle) -> None:
        inline = [c for c in b.columns[b.box + 1:] if c]
        size = self.size["section"]
        font = self._style_font(b.style, "body")
        need = sum(self._bold_width(self._transpose_text(c), font, size) + 10.0
                   for c in [b.text, *inline])
        if not inline or need <= self.staff_width:
            super()._draw_section(b)
            return
        # no room beside the box: under it, rather than cut off
        super()._draw_section(replace(b, columns=b.columns[:b.box + 1]))
        self._draw_text(TextLine(columns=["  ".join(inline)], line=b.line,
                                 style=b.style))

    def _floats_by_row(self) -> bool:
        # in the right column the far left would be the other column's edge
        return len(self.pages) % 2 == 0 or super()._floats_by_row()

    def _break_before(self, need: float) -> bool:
        overflow = self._overflow
        broke = super()._break_before(need)
        if broke and len(self.pages) % 2 == 0:  # right column: same page
            self._overflow = overflow
        return broke

    def _before_block(self, blocks, idx: int) -> None:
        if _opens_section(blocks, idx):
            # no-op when it is taller than a column: it then flows as usual
            self._break_before(self._section_need(blocks, idx))

    def _section_need(self, blocks, idx: int) -> float:
        """Room the section starting at ``idx`` needs: draw it, then undo."""
        state = dict(self.__dict__)
        lists = (self._cur.prims, self.rows, self.warnings, self.doc.warnings)
        sizes = [len(items) for items in lists]
        need, start = 0.0, self._y
        for j in range(idx, len(blocks)):
            b = blocks[j]
            if j > idx and (isinstance(b, PageBreak)
                            or _opens_section(blocks, j)):
                break
            spare = 0.0         # how much of the advance may hang off
            if isinstance(b, SectionTitle):
                self._draw_section(b)
            elif isinstance(b, ChordRow):
                for chunk in self._row_chunks(b):
                    self._draw_row(chunk)
                spare = self._row_tail()
            elif isinstance(b, TextLine) and b.blank:
                if not b.gap or (j + 1 < len(blocks)
                                 and isinstance(blocks[j + 1], TextLine)):
                    self._y += self._row_h(b)
                continue
            elif isinstance(b, TextLine):
                self._draw_text(b)
                # text stops higher above the page bottom than chord rows do
                spare = BOTTOM_MARGIN - TEXT_BOTTOM_MARGIN
            elif isinstance(b, DiagramLine):
                if self.show_diagrams:      # 85 pt a row, deep shapes aside
                    self._y += 85.0 * -(-len(b.entries)
                                        // self.DIAGRAMS_PER_ROW)
            else:
                self._y += self._block_height(b)
            need = max(need, self._y - start - spare)
        for items, size in zip(lists, sizes):
            del items[size:]
        self.__dict__.update(state)
        return need

    def _draw_ruler(self, b: Ruler) -> None:
        super()._draw_ruler(b)
        rule = self._cur.prims[-1]          # its column, not edge to edge
        rule.x, rule.x2 = self.staff_left, self.staff_right

    def _fit_pages(self) -> None:
        super()._fit_pages()
        pitch = self.staff_width + GUTTER
        columns, self.pages, self._footer_prims = self.pages, [], []
        self._composing = True
        for k, column in enumerate(columns):
            if k % 2 == 0:
                page = Page(width=self.page_w, height=self.page_h)
                self.pages.append(page)
                self._draw_chrome(page)
            else:
                for prim in column.prims:
                    _shift(prim, pitch)
            page.prims += column.prims
        for row in self.rows:
            row.page, row.column = divmod(row.page, 2)
            dx = row.column * pitch
            row.left += dx
            row.right += dx
            row.edges = [x + dx for x in row.edges]
            row.bars = [(x0 + dx, x1 + dx) for x0, x1 in row.bars]
            row.volta_spans = [(x0 + dx, x1 + dx, a, b)
                               for x0, x1, a, b in row.volta_spans]
            row.repeat_open = [x + dx for x in row.repeat_open]
            row.repeat_close = [x + dx for x in row.repeat_close]


def _opens_section(blocks, idx: int) -> bool:
    """A title, or a ``<=`` row that no title has just introduced."""
    b = blocks[idx]
    if isinstance(b, SectionTitle):
        return True
    return (isinstance(b, ChordRow) and b.delimiter
            and not (idx and isinstance(blocks[idx - 1], SectionTitle)))


def _shift(p: Prim, dx: float) -> None:
    """Move ``p`` right.  ``meta`` may be shared, so it is replaced."""
    p.x += dx
    if p.kind == "line":
        p.x2 += dx
    if p.points:
        p.points = [[(x + dx, y) for x, y in c] for c in p.points]
    if "box" in p.meta:
        p.meta = {**p.meta, "box": tuple(x + dx for x in p.meta["box"])}
    if "x" in p.meta:
        p.meta = {**p.meta, "x": p.meta["x"] + dx}
