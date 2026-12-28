"""The "chords in this song" strip: one diagram per distinct chord, drawn
under the header of a chart's first page (``chord_legend`` setting)."""

from __future__ import annotations

from dataclasses import replace

from .diagrams import diagram_extent
from .inline_lyrics import LyricLine
from .parser import ChordRow, Item, Warning

#: string spacing and label size at the M preset
_GAP, _LABEL = 7.0, 22.0


def _chords(lay) -> list:
    """``(item, diagram, label, parts)`` for every distinct shape, in order
    of appearance.

    Shapes are found exactly as for inline diagrams (transposition, capo
    shapes, own definitions, voicing marks); a chord without one is left out
    and named in a warning.
    """
    found: dict = {}
    missing: dict = {}
    key_pc = lay.key_pc
    for row in lay.doc.blocks:
        if not isinstance(row, (ChordRow, LyricLine)):
            continue
        if row.key:             # Nashville numbers follow ``[D]`` lines
            lay.key_pc = lay._row_key_pc(row.key)
        for items in ([bar.items for bar in row.bars]
                      if isinstance(row, ChordRow) else
                      [[Item(chord=m.chord, col_start=m.col_start)
                        for m, _words in row.parts if m]]):
            for it in items:
                if (it.chord is None or it.chord.nc or it.chord.blank
                        or it.rest or it.slash or it.simile is not None):
                    continue
                # an optional ``(Am7)`` is listed as Am7
                it = replace(it, chord=replace(it.chord, optional=False))
                d = lay._item_diagram(it, True, row.line)
                if d is None:
                    missing.setdefault(lay.chord_of(it).text(),
                                       (row.line, it.col_start))
                    continue
                # C7' without a definition of its own is just C7
                if "'" not in d.name:
                    it = replace(it, chord=replace(it.chord, marks=0))
                label = lay._item_text(it)
                marks = lay.chord_of(it).marks      # none once simplified
                key = (label, marks, d.frets, d.fingering)
                # ``_item_parts`` ignores the size it is given
                found.setdefault(key, (it, d, label,
                                       lay._item_parts(it, _LABEL)))
    lay.key_pc = key_pc
    if missing:
        line, col = next(iter(missing.values()))
        lay.warnings.append(Warning(
            line=line, col=col,
            message=f"Chords in this song: no diagram for "
                    f"{', '.join(missing)} (define one with ///)"))
    return list(found.values())


def draw_chord_legend(lay) -> None:
    """Draw the strip at the top of the current page and move below it."""
    from .layout import Prim

    gap, size = _GAP * lay.k, _LABEL * lay.k
    chords = _chords(lay)
    if not chords:
        return
    widths = [lay._parts_width(c[3], size) for c in chords]
    extents = [diagram_extent(c[1], gap) for c in chords]
    grid_w = max(w for w, _h in extents)
    # voicing asterisks follow the name
    marks_w = max(lay.chord_of(c[0]).marks for c in chords) * 8.6 * lay.k
    # the room between grids holds a position label ("VIII")
    cell = max(grid_w + 3 * gap, max(widths) + 2 * marks_w + gap) + gap
    per_line = max(1, int(lay.staff_width // cell))
    label_h = size * 1.1
    lay._y += gap                                   # clear the header rule
    for start in range(0, len(chords), per_line):
        line = range(start, min(len(chords), start + per_line))
        height = label_h + max(extents[i][1] for i in line) + gap
        lay._break_before(height)
        base = lay._y + size * 0.8
        for col, i in enumerate(line):
            it, d, label, parts = chords[i]
            mid = lay.staff_left + col * cell + cell / 2.0
            meta = {"role": "diagram_title", "line": 0}
            # with a colour per chord, the strip is the key to the colours
            colored = lay.s.color_chords
            ink = lay._chord_color(it) if colored else lay.s.font_color
            lay._cur.prims.append(Prim(
                "text", mid - widths[i] / 2.0, base,
                text=label, font="chord", size=size,
                color=ink, parts=parts, meta=meta))
            lay._voicing_marks(lay.chord_of(it), mid + widths[i] / 2.0,
                               base - size * 0.6, ink)
            mark = len(lay._cur.prims)
            lay._diagram_prims(d, mid - extents[i][0] / 2.0,
                               lay._y + label_h, gap)
            if colored:
                lay._color_shape(mark, ink)
        lay._y += height
    lay._y += gap
    lay._above = "other"
