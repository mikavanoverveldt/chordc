"""``keep_sections``: start a section on the next page instead of splitting it.

A section runs from its title (or boxed / delimiting float) to the next one or
a ``+`` break.  Rather than estimating its height, it is drawn on a throwaway
copy of the layout to see whether it crosses a page.
"""

from __future__ import annotations

import copy
from dataclasses import replace

from .inline_lyrics import LyricLine
from .parser import ChordRow, PageBreak, Ruler, SectionTitle, TabRow, TextLine


def _starts(blocks, i: int) -> bool:
    b = blocks[i]
    if isinstance(b, SectionTitle):
        return True
    if not isinstance(b, ChordRow) or not (
            b.delimiter or b.float_left_boxed or b.float_right_boxed):
        return False
    # a boxed float before the first music of a title belongs to that title
    above = next((p for p in reversed(blocks[:i])
                  if isinstance(p, (SectionTitle, ChordRow, LyricLine, TabRow,
                                    PageBreak))),
                 None)
    return not isinstance(above, SectionTitle)


def _splits(layout, part, fresh: bool = False) -> bool:
    """Would drawing ``part`` from here (or a new page) need another page?"""
    trial = copy.copy(layout)
    trial.s = replace(layout.s, keep_sections=False)
    trial.rows = list(layout.rows)
    trial.warnings = list(layout.warnings)
    trial._footer_prims = list(layout._footer_prims)
    trial._cur = replace(layout._cur, prims=list(layout._cur.prims))
    trial.pages = layout.pages[:-1] + [trial._cur]
    noted = len(layout.doc.warnings)
    if fresh:
        trial._new_page()
    pages = len(trial.pages)
    trial._flow(part)
    del layout.doc.warnings[noted:]
    return len(trial.pages) > pages


def keep_section(layout, blocks, idx: int) -> None:
    """Break the page before the section starting at ``idx`` if it would
    split but fits on one, or if only its title would stay behind."""
    if not layout._page_has_content or not _starts(blocks, idx):
        return
    end = next((j for j in range(idx + 1, len(blocks))
                if isinstance(blocks[j], PageBreak) or _starts(blocks, j)),
               len(blocks))
    while end > idx + 1 and (isinstance(blocks[end - 1], Ruler) or (
            isinstance(blocks[end - 1], TextLine) and blocks[end - 1].blank)):
        end -= 1
    part = blocks[idx:end]
    if not _splits(layout, part):
        return
    # the title and its first music (a whole repeat, if one opens there)
    head = next((j for j, b in enumerate(part)
                 if isinstance(b, (ChordRow, LyricLine, TabRow))),
                len(part) - 1)
    head = layout._repeat_groups(part).get(head, head)
    if not _splits(layout, part, fresh=True) \
            or _splits(layout, part[:head + 1]):
        layout._new_page()
        layout._overflow = True      # a tighter row pitch may still avoid it
