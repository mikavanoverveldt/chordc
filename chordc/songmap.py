"""The song map: the running order under the header (front matter ``map:``).

``map: auto`` lists the section titles with their bar counts; any other value
is the player's own order, one boxed chip per entry.
"""

from __future__ import annotations

import re

from .parser import ChordRow, SectionTitle, Warning

#: ``x2`` / ``2x``, alone or closing a name (``Chorus x2``, ``Cx2``, ``(2x)``);
#: not the end of a word, as in ``Sax2``
_TIMES = re.compile(
    r"\s*\(?(?:(?<!(?-i:[a-z]))[x×](\d+)|(?<![^\s(])(\d+)[x×])\)?$", re.I)


def _split_times(text: str) -> tuple[str, int]:
    m = _TIMES.search(text)
    if not m:
        return text.strip(), 1
    return text[:m.start()].strip(), int(m.group(1) or m.group(2))


def sections(lay) -> list:
    """``(name, times, bars)`` per section, from titles and ``<=`` floats."""
    out: list = []                  # [name, times, bars]
    for b in lay.doc.blocks:
        title, extra = None, []
        if isinstance(b, SectionTitle):
            title, extra = b.text, b.columns[b.box + 1:]
        elif isinstance(b, ChordRow) and b.delimiter:
            title = (b.float_left if b.float_left_boxed else b.float_right)
        if title and title.strip():
            name, times = _split_times(lay._transpose_text(title))
            for column in extra:            # ``: Chorus  x2``
                rest, n = _split_times(column)
                if column and not rest:
                    times = n
            if name:
                out.append([name, times, []])
        if isinstance(b, ChordRow) and out:
            out[-1][2].extend(b.bars)
    return [tuple(s) for s in out]


def _passes(label: str) -> int:
    """How often an ending is played: ``1.`` once, ``1.-3.`` three times."""
    total = 0
    for first, last in re.findall(r"(\d+)\.?(?:\s*-\s*(\d+))?", label):
        total += max(1, int(last) - int(first) + 1) if last else 1
    return max(1, total)


def _times(bar) -> int:
    digits = re.sub(r"\D", "", bar.repeat_times or "")
    return int(digits) if digits else 2


def bar_count(bars: list) -> tuple[int, int]:
    """``(bars, times)``: a section that is one plain repeat is ``(8, 2)``,
    anything else is the number of bars played, once."""
    if (bars and not any(b.volta for b in bars)
            and bars[0].repeat_open and bars[-1].repeat_close
            and sum(b.repeat_open for b in bars) == 1
            and sum(b.repeat_close for b in bars) == 1):
        return sum(b.length for b in bars), _times(bars[-1])
    # shortcut: a repeat that opens in one section and closes in the next is
    # counted from the start of the closing section
    stack = [0]                     # bars played, one level per open repeat
    endings: dict = {}              # volta_group -> [passes, length]

    def end_voltas():
        if not endings:
            return
        body = stack.pop()
        passes = [p for p, _n in endings.values()]
        # a lone ``1.`` ending: the body comes round once more without it
        total = sum(passes) + (1 if len(passes) == 1 else 0)
        played = body * total + sum(p * n for p, n in endings.values())
        if stack:
            stack[-1] += played
        else:
            stack.append(played)
        endings.clear()

    for bar in bars:
        if bar.volta:
            endings.setdefault(bar.volta_group,
                               [_passes(bar.volta), 0])[1] += bar.length
            continue
        end_voltas()
        if bar.repeat_open:
            stack.append(0)
        stack[-1] += bar.length
        if bar.repeat_close:
            inner = stack.pop() * _times(bar)
            if stack:
                stack[-1] += inner
            else:
                stack.append(inner)
    end_voltas()
    return sum(stack), 1


def auto_entries(lay) -> list[str]:
    merged: list = []               # [name, bars, times]
    for name, times, bars in sections(lay):
        count, repeats = bar_count(bars)
        times = repeats if repeats > 1 else times
        if merged and merged[-1][:2] == [name, count]:
            merged[-1][2] += times
        else:
            merged.append([name, count, times])
    return [name + (f" {count}" if count else "")
            + (f" x{times}" if times > 1 else "")
            for name, count, times in merged]


def _matches(entry: str, names: list[str]) -> bool:
    """``V``, ``V2``, ``PC``, ``Chor`` or the full name of a section."""
    want = entry.casefold().rstrip(".")
    if not want:
        return False
    for name in names:
        low = name.casefold()
        words = [w for w in re.split(r"[\s\-]+", low) if w]
        number = words.pop() if len(words) > 1 and words[-1].isdigit() else ""
        initials = "".join(w[0] for w in words)
        if want in (low, initials, initials + number) or low.startswith(want):
            return True
    return False


def own_entries(value: str) -> list[tuple[str, str]]:
    """``(name, chip text)``; commas allow names of several words."""
    parts = (re.split(r"[,|]", value) if re.search(r"[,|]", value)
             else value.split())
    out: list = []                  # [name, times]
    for part in parts:
        if part.strip() in ("", "-", "–", "—", "·", ">", "→"):
            continue
        name, times = _split_times(part)
        if name:
            out.append([name, times])
        elif out:
            out[-1][1] = times
    return [(name, name + (f" x{times}" if times > 1 else ""))
            for name, times in out]


def draw(lay) -> None:
    """Draw the map at the top of the first page and move the flow below it."""
    from .layout import Prim
    value = lay.doc.map.strip().strip("\"'[]").strip()
    if not value:
        return
    line = lay.doc.map_line
    auto = value.casefold() == "auto"
    if auto:
        items = auto_entries(lay)
        if not items:
            lay.warnings.append(Warning(
                line=line, col=1,
                message="map: auto found no section titles"))
    else:
        entries = own_entries(value)
        names = [name for name, _times_, _bars in sections(lay)]
        for name in dict.fromkeys(n for n, _ in entries):
            if not _matches(name, names):
                lay.warnings.append(Warning(
                    line=line, col=1,
                    message=f"map: {name!r} matches no section title"))
        items = [text for _name, text in entries]
    if not items:
        return

    size = lay.size["annotation"]
    left, right = lay.staff_left, lay.text_right
    height, pad = size * 1.45, 0.0 if auto else size * 0.35
    gap = lay._text_width(" - ", "body", size) if auto else size * 0.35
    x, top = left, lay._y + 3.5
    for k, item in enumerate(items):
        text, fitted = lay._shrink(item, "body", size,
                                   right - left - 2 * pad - gap, 0.6)
        width = lay._text_width(text, "body", fitted) + 2 * pad
        # in ``auto`` the dash that follows an entry stays on its line
        dash = auto and k + 1 < len(items)
        if x > left and x + width + (gap if dash else 0.0) > right:
            x, top = left, top + height + (0.0 if auto else gap)
        baseline = top + height * 0.72
        meta = {"role": "map", "line": line}
        if not auto:
            lay._cur.prims.append(Prim(
                "rect", x, top, width=width, height=height,
                color=lay.s.font_color, line_width=0.7,
                meta={"role": "map_box", "line": line}))
        lay._cur.prims.append(Prim(
            "text", x + pad, baseline, text=text, font="body", size=fitted,
            color=lay.s.font_color, meta=meta))
        if dash:
            lay._cur.prims.append(Prim(
                "text", x + width + gap / 2.0, baseline, text="-",
                font="body", size=size, color=lay.s.font_color,
                align="center", meta={"role": "map_dash", "line": line}))
        x += width + gap
    lay._y = top + height + 2.0
