"""Layout invariant checks, shared by the test suite.

``check_layout(result)`` asserts the invariants that every rendering phase
must keep green:

* no two text items overlap on a page;
* every item lies inside the page margins;
* no chord crosses a bar line;
* no volta line cuts a mark or an alternate change;
* every volta bracket and repeat mark covers exactly its bars (its
  x-extent sits on the recorded bar-line positions).
"""

from __future__ import annotations

from typing import Optional

from .layout import LayoutResult, Prim
from .spacing import PAGE_INSET


#: chord part characters with ink below the baseline (\ue18f: composed \u00f8)
_DESCENDERS = frozenset("/()jpqgy\ue18f")


def prim_bbox(p: Prim, settings=None) -> Optional[tuple[float, float, float, float]]:
    """Bounding box ``(x0, y0, x1, y1)`` of a primitive (top-left origin)."""
    if p.kind == "text":
        if not p.text:
            return None
        from .fonts import place_parts, text_width
        size = p.size if p.size is not None else 10.0
        if size <= 0:
            return None
        if p.parts:
            placed, w = place_parts(p.parts, p.font, size, settings)
            x0 = p.x
            if p.align == "center":
                x0 = p.x - w / 2.0
            elif p.align == "right":
                x0 = p.x - w
            # chord letters and digits sit on the baseline: only these descend
            # the composed \u00f8 (\ue18f) is lower than a letter
            return (x0, min(p.y + dy - s * (0.65 if t == "\ue18f" else 0.75)
                            for t, _x, dy, s in placed),
                    x0 + w, max(p.y + dy + s * (0.22 if set(t) & _DESCENDERS
                                                else 0.02)
                                for t, _x, dy, s in placed))
        w = text_width(p.text, p.font, size, settings)
        x0 = p.x
        if p.align == "center":
            x0 = p.x - w / 2.0
        elif p.align == "right":
            x0 = p.x - w
        if p.meta.get("role") == "tempo_note":
            # this SMuFL note's ink sits wholly above its baseline
            return (x0, p.y - size * 1.1, x0 + w, p.y - size * 0.2)
        return (x0, p.y - size * 0.75, x0 + w, p.y + size * 0.22)
    if p.kind == "line":
        hw = max(0.01, p.line_width) / 2.0
        return (min(p.x, p.x2) - hw, min(p.y, p.y2) - hw,
                max(p.x, p.x2) + hw, max(p.y, p.y2) + hw)
    if p.kind == "rect":
        return (p.x, p.y, p.x + p.width, p.y + p.height)
    if p.kind == "circle":
        return (p.x - p.width, p.y - p.width, p.x + p.width, p.y + p.width)
    if p.kind == "poly":
        if not p.points:
            return None
        xs = [q[0] for q in p.points]
        ys = [q[1] for q in p.points]
        return (min(xs), min(ys), max(xs), max(ys))
    if p.kind == "polyline":
        if not p.points:
            return None
        hw = max(0.01, p.line_width) / 2.0
        xs = [q[0] for q in p.points]
        ys = [q[1] for q in p.points]
        return (min(xs) - hw, min(ys) - hw, max(xs) + hw, max(ys) + hw)
    if p.kind == "path":
        if not p.points:
            return None
        from .symbols import bounds
        return bounds(p.points)
    if p.kind == "arc":
        rx, ry = p.width / 2.0, p.height / 2.0
        return (p.x - rx, p.y - ry, p.x + rx, p.y)
    return None


def _overlap(a, b, tol: float) -> bool:
    return (a[0] < b[2] - tol and b[0] < a[2] - tol
            and a[1] < b[3] - tol and b[1] < a[3] - tol)


def check_layout(result: LayoutResult, tol: float = 1.0,
                 settings=None) -> bool:
    """Assert the layout invariants; raise ``AssertionError`` when broken."""
    assert result.pages, "layout produced no pages"
    inset = PAGE_INSET
    for pi, page in enumerate(result.pages):
        items = []
        for p in page.prims:
            b = prim_bbox(p, settings)
            if b is None:
                continue
            # skip the full-page background rectangle
            if (p.kind == "rect" and p.fill and p.width > page.width * 0.5
                    and p.height > page.height * 0.5):
                continue
            items.append((p, b))
        for p, b in items:
            if p.meta.get("role") != "ruler":   # rulers span the whole page
                assert b[0] >= inset - tol, \
                    f"page {pi}: {p.kind} {p.text!r} left of margin ({b[0]:.1f})"
                assert b[2] <= page.width - inset + tol, \
                    f"page {pi}: {p.kind} {p.text!r} right of margin ({b[2]:.1f})"
            assert b[1] >= inset - tol, \
                f"page {pi}: {p.kind} {p.text!r} above margin ({b[1]:.1f})"
            assert b[3] <= page.height - inset + tol, \
                f"page {pi}: {p.kind} {p.text!r} below margin ({b[3]:.1f})"
        texts = [(p, b) for p, b in items if p.kind == "text" and p.text]
        for i in range(len(texts)):
            for j in range(i + 1, len(texts)):
                pi_, bi = texts[i]
                pj, bj = texts[j]
                if {pi_.meta.get("role"), pj.meta.get("role")} == {
                        "diagram_title", "diagram"} and (
                        pi_.text in ("x", "o") or pj.text in ("x", "o")):
                    continue  # x / o have no ascender; the ink stays clear
                assert not _overlap(bi, bj, tol), (
                    f"page {pi}: text overlap {pi_.text!r} {bi} "
                    f"vs {pj.text!r} {bj}")
        # (no tolerance: the line is thinner than one)
        for line, a in items:
            if line.meta.get("role") in ("volta", "volta_tick"):
                for p, b in items:
                    assert p.meta.get("role") not in ("mark", "alternate") \
                        or not _overlap(a, b, 0.0), (
                            f"page {pi}: volta line {a} cuts "
                            f"{p.meta['role']} {p.text!r} {b}")
        for p in page.prims:
            if p.meta.get("role") == "chord":
                b = prim_bbox(p, settings)
                box = p.meta.get("box")
                if b is None or not box:
                    continue
                assert b[0] >= box[0] - tol and b[2] <= box[1] + tol, (
                    f"chord {p.text!r} crosses a bar line: "
                    f"bbox {b} not in bar {box}")
    for ri, info in enumerate(result.rows):
        assert info.bottom >= info.top - tol, (
            f"row {ri}: negative vertical extent {info.top}..{info.bottom}")
        edges = info.edges
        if len(edges) < 2:
            continue
        for (x0, x1, first, last) in info.volta_spans:
            assert abs(x0 - edges[first]) <= tol, \
                f"row {ri}: volta left {x0} != bar {edges[first]}"
            assert abs(x1 - edges[last + 1]) <= tol, \
                f"row {ri}: volta right {x1} != bar {edges[last + 1]}"
        for x in list(info.repeat_open) + list(info.repeat_close):
            assert any(abs(x - e) <= tol for e in edges), \
                f"row {ri}: repeat mark {x} is not on a bar line {edges}"
    previous = {}
    for ri, info in enumerate(result.rows):
        prev = previous.get(info.page)
        if prev is not None:
            assert info.top >= prev.bottom - tol, (
                f"row {ri}: vertical overlap with previous row "
                f"({info.top} < {prev.bottom})")
        previous[info.page] = info
    return True
