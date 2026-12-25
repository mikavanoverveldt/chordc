"""``!span"label"`` … ``!endspan``: a labelled bracket over bars (SPEC 1.1)."""

from __future__ import annotations

from dataclasses import replace

_NAMES = ("span", "endspan")


def settle(blocks, warn) -> None:
    """Leave the chart with plain pairs: ``!span`` on the first chord it
    covers, ``!endspan`` on the last."""
    items = [(it, n) for n, block in enumerate(blocks)
             for bar in getattr(block, "bars", []) for it in bar.items]
    events = []                 # (time, mark): before chord i is 2i, after 2i+1
    for i, (it, _) in enumerate(items):
        opened = False
        for m in it.marks:
            if m.name == "span":
                events.append((2 * (i + m.after), m))
                opened = not m.after
            elif m.name == "endspan":
                # written before a chord, it closes after the one before
                last = i if m.after or opened else i - 1
                events.append((2 * last + 1, m))
        it.marks = [m for m in it.marks if m.name not in _NAMES]

    def pair(first, last, start, end):
        if first <= last:
            items[first][0].marks.append(replace(start, after=False))
            items[last][0].marks.append(replace(end, after=True))

    def unclosed(first, start):
        warn("!span without !endspan", start.line, start.col, code="span")
        if first < len(items):          # bracket the rest of its line
            last = max(i for i, (_, n) in enumerate(items)
                       if n == items[first][1])
            pair(first, last, start, replace(start, name="endspan", arg=""))

    opening = None              # (first chord, mark)
    closed = set()              # ``%n`` copies marks, position and all
    for time, m in sorted(events, key=lambda e: e[0]):
        where = (m.line, m.col)
        if m.name == "span":
            if opening:
                first, start = opening
                if where == (start.line, start.col):
                    continue    # reprinted inside its own bracket
                pair(first, time // 2 - 1, start,
                     replace(start, name="endspan", arg=""))
            opening = (time // 2, m)
        elif opening:
            pair(opening[0], time // 2, opening[1], m)
            closed.add(where)
            opening = None
        elif where not in closed:
            warn("!endspan without !span", m.line, m.col, code="span")
    if opening:
        unclosed(*opening)


def draw(row) -> None:
    """The brackets of one visual row: a hook where one starts or ends on it,
    an open end where it runs on to (or in from) another row."""
    pieces = []     # [x0, x1, label, hooked left, hooked right, !span mark]
    for m in reversed(row.before):
        if m.name in _NAMES:
            if m.name == "span":    # repeat the name on the new row
                pieces.append([row.left, row.right,
                               f"({m.arg})" if m.arg else "", False, False, m])
            break
    for spot in row.spots:
        if spot.mark.name == "span":
            x = spot.x0
            if pieces and pieces[-1][1] > x:    # both change inside one bar
                pieces[-1][1] = x = spot.x
            pieces.append([x, row.right, spot.mark.arg, True, False,
                           spot.mark])
        elif spot.mark.name == "endspan" and pieces:
            pieces[-1][1], pieces[-1][4] = spot.x1, True

    k = row.k
    y, width = row.top - 7.0 * k, 0.8 * k

    def line(x0, y0, x1, y1):
        row.add("line", x0, y0, x2=x1, y2=y1, line_width=width, meta=meta)

    for x0, x1, label, left, right, mark in pieces:
        meta = {"at": (mark.line, mark.col)}    # a click selects the !span
        x0, x1 = x0 + 2.0 * k, x1 - 2.0 * k
        x = x0
        if left:
            line(x0, y, x0, y + 6.0 * k)
        if label:
            label = row.layout._transpose_text(label)
            if left:
                line(x0, y, x0 + 5.0 * k, y)
                x += 8.0 * k
            size = 13.0 * k
            wide = row.layout._text_width(label, "section_italic", size)
            room = max(1.0, x1 - x - 3.0 * k)
            if wide > room:     # never past its own bars
                size, wide = size * room / wide, room
            row.add("text", x, y + 0.3 * size, text=label,
                    font="section_italic", size=size, meta=meta)
            x += wide + 3.0 * k
        if x < x1:
            line(x, y, x1, y)
        if right:
            line(x1, y, x1, y + 6.0 * k)
