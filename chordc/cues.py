"""Band cues (SPEC 1.1): ``!fill !build !break !hits`` and ``!"drums out"``,
small bold boxed text above the bar."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .marks import MarkRow

NAMES = ("fill", "build", "break", "hits", "text")


def draw(row: MarkRow) -> None:
    k, width = row.k, row.layout._text_width
    pad, gap = 3.0 * k, 3.0 * k
    lanes: list[list[tuple[float, float]]] = []     # taken (x0, x1), upwards
    for spot in row.spots:
        mark = spot.mark
        if mark.name not in NAMES:
            continue
        # a named cue may carry a detail: ``!break"2 bars"`` -> BREAK 2 bars
        name = "" if mark.name == "text" else mark.name.upper()
        text = " ".join(f"{name} {row.layout._transpose_text(mark.arg)}".split())
        if not text:
            continue
        size = 13.0 * k
        w = width(text, "section_bold", size) + 2 * pad
        if w > row.right - row.left:                # longer than the row
            size *= (row.right - row.left - 2 * pad) / (w - 2 * pad)
            w = row.right - row.left
        # over its chord; a trailing cue ends with its bar, short of a hook
        x = spot.x1 - w - 2.0 * k if mark.after else spot.x     # off the line
        x = max(row.left, min(x, row.right - w))
        for level, lane in enumerate(lanes):
            if all(x >= b + gap or x + w + gap <= a for a, b in lane):
                break
        else:
            level = len(lanes)
            lanes.append([])
        lanes[level].append((x, x + w))
        height = 13.0 * k * 1.3
        y = row.top - 2.0 * k - height - level * (height + gap)
        row.add("rect", x, y, width=w, height=height, line_width=0.9 * k,
                fill=False, meta={"at": (mark.line, mark.col)})
        # capitals centred: cap height is about 0.72 of the size
        row.add("text", x + pad, y + (height + 0.72 * size) / 2, text=text,
                font="section_bold", size=size,
                meta={"at": (mark.line, mark.col)})
