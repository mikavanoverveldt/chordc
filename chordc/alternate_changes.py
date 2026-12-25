"""Alternate changes: ``Cmaj7 {Em7_A7}`` prints a reharmonisation above a bar.

The parser side reads the braced group into chords; the layout side draws
them small, in parentheses, with the same chord glyphs as the chart itself.
"""

from __future__ import annotations

from dataclasses import replace

#: size of the alternate chords, in chart chord sizes
SIZE = 0.52


def read(parser, tok, lineno: int) -> list:
    """The chords of one braced token; anything else warns and is left out."""
    from .parser import _scan_word, scan_chord_line

    col = tok.pos + 1
    if tok.extra == "stray":
        parser.warn("unmatched '}'", lineno, col)
        return []
    if tok.extra == "unclosed":
        parser.warn("missing closing '}': the rest of the line is read as "
                    "alternate changes", lineno, col)
    chords = []
    for word in scan_chord_line(tok.value)[0]:
        events, used = ([], 0) if word.kind != "word" else _scan_word(
            word.value, parser.german)
        # ``*`` is the invisible chord: nothing to print
        chords += [e[1] for e in events
                   if e[0] == "chord" and not e[1].blank]
        if (word.kind != "word" or used < len(word.value)
                or any(e[0] != "chord" for e in events)):
            parser.warn("only chords go inside { }; dropped the rest",
                        lineno, col + 1 + word.pos)
    if not chords:
        parser.warn("no chords inside { }", lineno, col)
    return chords


def draw(lay, bar, x0: float, width: float, x: float, y: float) -> None:
    """``(Em7 A7)`` above ``bar``, starting over its first chord at ``x`` and
    kept inside the bar; ``y`` is the full-size chord baseline."""
    from .fonts import place_parts
    from .layout import Prim
    from .parser import Item
    from .testing import prim_bbox

    ink = lay.s.font_color
    base = lay.size["chord"]
    parts = [("(", 1.0, 0.0, 0.0, None)]
    texts = []
    pieces = [(0, 1, "(", ink)]        # (parts from, to, text, colour)
    for k, chord in enumerate(bar.alternate):
        if k:
            parts.append(("", 1.0, 0.0, 0.0, 0.3))
        item = Item(chord=chord)
        first = len(parts)
        parts += lay._item_parts(item, base * SIZE)
        texts.append(lay._item_text(item))
        pieces.append((first, len(parts), texts[-1], lay._chord_color(item)))
    pieces.append((len(parts), len(parts) + 1, ")", ink))
    parts.append((")", 1.0, 0.0, 0.0, None))
    size = full = base * SIZE
    wide = place_parts(parts, "chord", size, lay.s)[1]
    room = width - 4.0
    if wide > room:
        size, wide = size * room / wide, room
    start = len(lay._cur.prims)
    prim = Prim("text", max(x0 + 2.0, min(x, x0 + width - 2.0 - wide)), y,
                text="(" + " ".join(texts) + ")", font="chord", size=size,
                color=ink, parts=parts,
                meta={"row": len(lay.rows) - 1, "role": "alternate",
                      "line": lay._cur_line,
                      "src": lay._span(*bar.alternate_src)})
    # at full size the lowest ink (a slash bass dips) just clears the chords;
    # a shrunk group hangs from that same top, so marks above treat it alike
    _, top, _, bottom = prim_bbox(prim, lay.s)
    k = size / full
    prim.y = (y - 0.82 * base - (bottom - prim.y) / k
               + (top - prim.y) * (1.0 / k - 1.0))
    if lay.s.color_chords:
        prim.meta["pieces"] = pieces    # for :func:`colour`
    lay._cur.prims.append(prim)
    # nearest the chords: every other mark around the row moves above it
    lay._mark(0.5, start)


def colour(pages: list, settings) -> None:
    """One primitive holds one colour: split each group, once it is placed
    (so that colour never moves anything)."""
    from .fonts import place_parts

    for page in pages:
        out = []
        for p in page.prims:
            pieces = p.meta.pop("pieces", None)
            if not pieces:
                out.append(p)
                continue
            out += [replace(
                p, x=p.x + place_parts(p.parts[:a], p.font, p.size,
                                       settings)[1],
                parts=p.parts[a:b], text=text, color=ink, meta=dict(p.meta))
                for a, b, text, ink in pieces]
        page.prims[:] = out
