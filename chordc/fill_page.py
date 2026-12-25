"""``--fill-page``: share a one-page chart's spare height between the gaps
above its sections and chord rows (SPEC 5.1)."""

from __future__ import annotations

from .parser import ChordRow, DiagramLine, PageBreak, SectionTitle, TextLine
from .spacing import BOTTOM_MARGIN, TEXT_BOTTOM_MARGIN

#: the most a gap may grow, as a share of the chord-row pitch: a short chart
#: stays a chart, not a few lines strewn down the page
SECTION_MAX = 0.8
ROW_MAX = 0.35


def _gaps(layout) -> tuple[dict, int]:
    """``{block index: "section" | "row"}`` of the gaps that may grow, and the
    number of extra row gaps inside split lines."""
    gaps: dict = {}
    splits = 0
    after_row = drawn = False
    above = None        # first text line since the last block
    for idx, b in enumerate(layout.doc.blocks):
        # these draw nothing here (a one-page chart only has leading breaks)
        if isinstance(b, PageBreak) or (isinstance(b, DiagramLine)
                                        and not layout.show_diagrams):
            continue
        if isinstance(b, TextLine):
            drawn = drawn or not b.blank
            above = idx if above is None else above
            continue
        row = isinstance(b, ChordRow) and bool(
            b.bars or b.float_left or b.float_right)
        if isinstance(b, SectionTitle) or (row and b.delimiter):
            kind = "section"
        else:
            kind = "row" if row and after_row else None
        if kind and drawn:                  # the top of the page stays put
            # text is drawn close above the next row: they move together
            gaps[above if kind == "row" and above is not None else idx] = kind
        if row:
            splits += len(layout._row_chunks(b)) - 1
        after_row, drawn, above = row, True, None
    return gaps, splits


def fill_page(layout, warnings: list, key_pc: int) -> None:
    """Flow ``layout`` again with taller gaps if it is a single page.

    ``warnings`` and ``key_pc`` are the layout's state before its first flow.
    """
    if len(layout.pages) != 1:
        return
    gaps, splits = _gaps(layout)
    sections = sum(kind == "section" for kind in gaps.values())
    rows = len(gaps) - sections + splits
    # end where a text line may still sit, so nothing is pushed over
    end = layout._y - (layout._row_tail() if layout._above == "row" else 0.0)
    # (``bottom_limit`` also leaves room for the credits line)
    spare = layout.bottom_limit + BOTTOM_MARGIN - TEXT_BOTTOM_MARGIN - end
    if spare <= 0 or not (sections or rows):
        return
    pitch = layout.m["row"]
    # a section gap takes three shares to a row's one, each up to its limit
    row = min(ROW_MAX * pitch, spare / (3 * sections + rows))
    section = min(SECTION_MAX * pitch,
                  (spare - rows * row) / sections) if sections else 0.0
    saved = (layout.pages, layout.rows, layout.warnings,
             layout._footer_prims)
    parsed = len(layout.doc.warnings)
    layout.pages, layout.rows, layout._footer_prims = [], [], []
    layout.warnings, layout.key_pc = list(warnings), key_pc
    layout.row_gap = row
    layout.gaps = {idx: section if kind == "section" else row
                   for idx, kind in gaps.items()}
    layout._flow()
    del layout.doc.warnings[parsed:]        # already noted the first time
    if len(layout.pages) != 1:              # never cost a page
        (layout.pages, layout.rows, layout.warnings,
         layout._footer_prims) = saved
