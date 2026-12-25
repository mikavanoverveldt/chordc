"""Where on the sheet each piece of the source ended up.

The editor preview uses this to select exactly the chord or text that was
clicked, and to mark the line under the caret.  It only reads a finished
layout, so nothing here can change how a chart renders.
"""

from __future__ import annotations

import re
from typing import Optional

from .config import Settings
from .layout import LayoutResult, Prim
from .marks import MARK_RE
from .parser import FLOAT_RE, STYLE_RE, split_front_matter, text_columns
from .testing import prim_bbox

__all__ = ["sheet_map"]

#: header and footer text -> the front-matter key that wrote it
_FRONT = {"title": "title", "artist": "artist", "kicker": "kicker",
          "tempo": "tempo", "tempo_note": "tempo", "footer_url": "url",
          "footer_date": "date"}
#: what is drawn for one chord cell; ``meta['src']`` is the cell's span
_CELL = {"chord", "rest", "simile_slash", "simile_dot", "diamond", "fermata",
         "stroke", "push", "tie", "diagram"}
#: drawn words that are written out somewhere near their row
_LABELS = {"nav_label", "volta_label", "repeat_times", "diagram_title",
           "timesig"}


def _front_matter(text: str, lines: list, key: str) -> Optional[tuple]:
    meta, _body, _offset, locations, _warnings = split_front_matter(text)
    if not meta.get(key):
        return None
    line = locations[key][0]
    raw = lines[line - 1]
    start = raw.index(meta[key], raw.index(":") + 1)
    return line, start, start + len(meta[key])


def _cell(raw: str, start: int, end: int, role: str) -> tuple[int, int]:
    """Narrow a cell's span to the part that was clicked: a cell is the
    chord plus any ``"note"``, ``diamond`` or ``fermata`` written after it."""
    span = raw[start:end]
    mark = {"diamond": r"diamond|<>", "fermata": r"fermata"}.get(role)
    found = mark and re.search(mark, span)
    if not found:
        chord = span.split('"')[0]
        chord = re.sub(r"(\s*(\bdiamond\b|\bfermata\b|<>))+\s*$", "", chord)
        chord = chord.rstrip()
        return start, start + len(chord) if chord else end
    return start + found.start(), start + found.end()


def _text(raw: str, prim: Prim) -> Optional[tuple[int, int]]:
    """The span of a text line, one of its columns, or a section title."""
    stripped = raw.strip()
    indent = len(raw) - len(raw.lstrip())
    style = STYLE_RE.match(stripped)
    skip = len(style.group(1)) if style else 0
    role = prim.meta.get("role")
    if stripped[skip:skip + 1] in ("-", ";", ":", "=", "+"):
        if stripped.startswith("+") and stripped[1:].lstrip().startswith("="):
            skip = stripped.index("=")
        skip += 1
    elif stripped.startswith("<<<"):
        skip = 3
    else:       # a section or lyric line written without its marker
        at = raw.lower().find(prim.text.lower())
        return ((at, at + len(prim.text)) if at >= 0
                else (indent, indent + len(stripped)))
    base = indent + skip
    body = raw.rstrip()[base:]
    part = prim.meta.get("part")
    if role == "section" or part is not None:
        cols, starts = text_columns(body)
        if part is None:
            part = next((k for k, c in enumerate(cols) if c), 0)
        if part < len(cols):
            # a fourth column was merged into the third
            end = len(body) if part == 2 else starts[part] + len(cols[part])
            return base + starts[part], base + end
    lead = len(body) - len(body.lstrip())
    return base + lead, base + len(body)


def _span(text: str, lines: list, prim: Prim) -> Optional[tuple]:
    """``(line, start, end)`` of the source that drew ``prim``: the line is
    1-based, the columns are 0-based string indices."""
    role = prim.meta.get("role", "")
    if role in _FRONT:
        return _front_matter(text, lines, _FRONT[role])
    src = prim.meta.get("src") or {}
    if role in _CELL or role == "annotation":
        line = src.get("line") or 0
        if not 0 < line <= len(lines) or not src.get("col_start"):
            return None
        raw = lines[line - 1]
        start, end = src["col_start"] - 1, src["col_end"] - 1
        if role != "annotation":
            return (line, *_cell(raw, start, end, role))
        note = re.compile(r'"([^"]*)"?').search(raw, start, end)
        return (line, *note.span(1)) if note else (line, start, end)
    if role in ("lyric_chord", "alternate"):    # without ``[ ]`` / ``{ }``
        line = src.get("line") or 0
        if not 0 < line <= len(lines) or not src.get("col_start"):
            return None
        return line, src["col_start"], max(src["col_start"] + 1,
                                           src["col_end"] - 2)
    line = prim.meta.get("line") or 0
    if not 0 < line <= len(lines):
        return None
    raw = lines[line - 1]
    whole = (line, len(raw) - len(raw.lstrip()), len(raw.rstrip()))
    if role.startswith("strum_"):
        return whole
    if role == "mark" and "at" in prim.meta:    # cue boxes and span brackets
        if raw.lstrip().startswith("@"):        # reprinted: written by this line
            return whole
        line, col = prim.meta["at"]
        found = MARK_RE.match(lines[line - 1], col - 1)
        return (line, *found.span()) if found else None
    if role in _LABELS:
        # two marks written apart are printed joined: then take the first
        wants = ([r"\d+:\d+"] if role == "timesig" else
                 [r"(?<![\w.])" + re.escape(word)
                  for word in (prim.text, *prim.text.split()[:1])])
        # trailing marks and waiting time signatures sit on a nearby line
        for want in wants:
            for near in (line, line + 1, line + 2, line - 1, line - 2):
                if 0 < near <= len(lines):
                    found = re.search(want, lines[near - 1], re.I)
                    if found:
                        return (near, *found.span())
        return None
    if role in ("float", "float_box"):
        marker = FLOAT_RE.match(raw.strip())
        if not marker:
            return None
        label = raw.strip()[marker.end():].strip()
        at = raw.rfind(label)
        return line, at, at + len(label)
    if role == "key_label":
        found = re.search(r"\[\s*([^\]\s]+)", raw)
        return (line, *found.span(1)) if found else None
    if role in ("tab_line", "ruler"):
        # the token, which may share its line with chords
        found = re.search(r"\b(TAB|RULER|SOLID|DASHED|DOTTED)\d*", raw, re.I)
        return (line, *found.span()) if found else None
    if role in ("section", "section_inline") or (not role
                                                 and prim.kind == "text"):
        found = _text(raw, prim)
        return (line, *found) if found else None
    return None


def _units(text: str) -> int:
    """Length as the browser counts it (UTF-16)."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def sheet_map(text: str, result: LayoutResult, settings: Settings,
              rows: list) -> tuple[list, list]:
    """``(spots, rows)``: a clickable box per drawn piece of source, and
    ``rows`` completed so that every drawn source line can be marked."""
    text = re.sub(r"\r+\n|\r", "\n", text)
    lines = text.splitlines()
    spots = []
    for page, sheet in enumerate(result.pages):
        for prim in sheet.prims:
            span = _span(text, lines, prim)
            box = span and prim_bbox(prim, settings)
            if not box:
                continue
            line, start, end = span
            raw = lines[line - 1]
            spots.append({
                "page": page, "line": line,
                "col": _units(raw[:start]) + 1,
                "length": _units(raw[start:end]), "text": raw[start:end],
                "x0": round(box[0], 1), "y0": round(box[1], 1),
                "x1": round(box[2], 1), "y1": round(box[3], 1)})

    # text, titles, floats and the header have no chord row of their own
    own = {(row["page"], row["line"]) for row in rows}
    extra: dict = {}
    for spot in spots:
        key = (spot["page"], spot["line"])
        if key not in own:
            top, bottom = extra.get(key, (spot["y0"], spot["y1"]))
            extra[key] = min(top, spot["y0"]), max(bottom, spot["y1"])
    # title and artist share a band too: one row, never one on top of another
    for (page, line), (top, bottom) in extra.items():
        beside = next((row for row in rows if row["page"] == page
                       and row["top"] <= (top + bottom) / 2 <= row["bottom"]),
                      None)
        if beside:
            beside.setdefault("lines", []).append(line)
        else:
            rows.append({"page": page, "line": line, "top": round(top - 2, 2),
                         "bottom": round(bottom + 2, 2)})
    rows.sort(key=lambda row: (row["page"], row["top"]))
    return spots, rows
