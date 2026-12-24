"""Lyrics pages: the small markdown subset from SPEC 5.6.

Supported syntax:

* ``#`` .. ``####`` headings
* ``*italic*``, ``**bold**``, ``***both***`` inline spans
* ``---`` (or ``***`` / ``___``) horizontal rule
* ``>`` blockquote (indented, italic, with a left bar)
* ``+`` on its own line for a page break

The body font is auto-scaled: the largest size (from a sensible maximum down
to a readable minimum) at which every explicit page segment fits is used.
Long content then flows onto further pages at the minimum size.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .fonts import sanitize_text, text_width
from .layout import Layout, Page, Prim
from .parser import Document, Warning

#: logical fonts for inline styles (faces a font lacks are synthesized)
_STYLE_FONT = {
    "regular": "lyrics",
    "bold": "lyrics_bold",
    "italic": "lyrics_italic",
    "bolditalic": "lyrics_bolditalic",
}

#: heading level -> size factor relative to the body size
_HEAD_SCALE = {1: 1.80, 2: 1.45, 3: 1.20, 4: 1.05}

_LINE_FACTOR = 1.32
_QUOTE_INDENT = 18.0

_INLINE_RE = re.compile(
    r"\*\*\*(?P<both>.+?)\*\*\*"
    r"|\*\*(?P<bold>.+?)\*\*"
    r"|\*(?P<italic>.+?)\*",
    re.S,
)
_HEADING_RE = re.compile(r"^(#{1,4})\s+(.*)$")
_RULE_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")
_BREAK_RE = re.compile(r"^\s*\+\s*$")


@dataclass
class Block:
    kind: str                       # para | heading | quote | rule | blank | break
    level: int = 0
    spans: list = field(default_factory=list)
    line: int = 0


def parse_inline(text: str) -> list[tuple[str, str]]:
    """Split ``text`` into ``(text, style)`` runs."""
    spans: list[tuple[str, str]] = []
    pos = 0
    for m in _INLINE_RE.finditer(text):
        if m.start() > pos:
            spans.append((text[pos:m.start()], "regular"))
        if m.group("both") is not None:
            spans.append((m.group("both"), "bolditalic"))
        elif m.group("bold") is not None:
            spans.append((m.group("bold"), "bold"))
        else:
            spans.append((m.group("italic"), "italic"))
        pos = m.end()
    if pos < len(text):
        spans.append((text[pos:], "regular"))
    return spans or [("", "regular")]


def parse_markdown(text: str) -> list[Block]:
    """Parse the supported markdown subset into blocks."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    blocks: list[Block] = []
    for lineno, raw in enumerate(text.split("\n"), 1):
        line = raw.rstrip()
        if not line.strip():
            if blocks and blocks[-1].kind != "blank":
                blocks.append(Block("blank", line=lineno))
            continue
        if _BREAK_RE.match(line):
            blocks.append(Block("break", line=lineno))
            continue
        m = _HEADING_RE.match(line.strip())
        if m:
            spans = [(t, "bold" if s == "regular" else
                      "bolditalic" if s == "italic" else s)
                     for t, s in parse_inline(m.group(2).strip())]
            blocks.append(Block("heading", level=len(m.group(1)),
                                spans=spans, line=lineno))
            continue
        if _RULE_RE.match(line):
            blocks.append(Block("rule", line=lineno))
            continue
        m = _QUOTE_RE.match(line)
        if m:
            spans = [(t, "italic" if s == "regular" else s)
                     for t, s in parse_inline(m.group(1).strip())]
            blocks.append(Block("quote", spans=spans, line=lineno))
            continue
        blocks.append(Block("para", spans=parse_inline(line.strip()),
                            line=lineno))
    while blocks and blocks[0].kind == "blank":
        blocks.pop(0)
    while blocks and blocks[-1].kind == "blank":
        blocks.pop()
    return blocks


# --------------------------------------------------------------------------
# Measuring and wrapping
# --------------------------------------------------------------------------


def _chars(spans) -> list[tuple[str, str]]:
    return [(ch, style) for text, style in spans for ch in text]


def _runs(chars) -> list[tuple[str, str]]:
    """Merge a styled character list into ``(text, style)`` runs."""
    out: list[tuple[str, str]] = []
    for ch, style in chars:
        if out and out[-1][1] == style:
            out[-1] = (out[-1][0] + ch, style)
        else:
            out.append((ch, style))
    return out


def _char_width(ch: str, style: str, size: float, settings) -> float:
    return text_width(ch, _STYLE_FONT.get(style, "lyrics"), size, settings)


def _wrap(chars, size: float, width: float, settings) -> list[list]:
    """Greedy word wrap; long words are hard-broken."""
    lines: list[list] = []
    i = 0
    n = len(chars)
    while i < n:
        while i < n and chars[i][0] in " \t":
            i += 1
        if i >= n:
            break
        j = i
        used = 0.0
        last_space = None
        while j < n:
            ch = chars[j][0]
            cw = _char_width(ch, chars[j][1], size, settings)
            if used + cw > width and j > i:
                break
            used += cw
            if ch == " ":
                last_space = j
            j += 1
        if j >= n:
            end, nxt = n, n
        elif last_space is not None and last_space > i:
            end, nxt = last_space, last_space + 1
        else:
            end, nxt = j, j
        line = chars[i:end]
        while line and line[-1][0] == " ":
            line = line[:-1]
        if line:
            lines.append(line)
        i = nxt
    return lines or [[]]


def _font_size_for(block: Block, base: float) -> float:
    if block.kind == "heading":
        return base * _HEAD_SCALE.get(block.level, 1.0)
    return base


def _block_lines(block: Block, base: float, width: float, settings):
    """``(font_size, indent, lines)`` for a text block."""
    size = _font_size_for(block, base)
    indent = _QUOTE_INDENT if block.kind == "quote" else 0.0
    return size, indent, _wrap(_chars(block.spans), size, width - indent,
                               settings)


def _block_space(block: Block, base: float) -> tuple[float, float]:
    """``(space_before, space_after)`` for a block."""
    if block.kind == "heading":
        size = base * _HEAD_SCALE.get(block.level, 1.0)
        return size * 0.55, size * 0.22
    if block.kind == "quote":
        return 0.0, base * 0.35
    if block.kind == "para":
        return 0.0, base * 0.30
    return 0.0, 0.0


def _measure(blocks, base: float, width: float, settings) -> float:
    total = 0.0
    for block in blocks:
        if block.kind == "blank":
            total += base * 0.50
        elif block.kind == "rule":
            total += base * 1.10
        elif block.kind == "break":
            continue
        else:
            size, _indent, lines = _block_lines(block, base, width, settings)
            before, after = _block_space(block, base)
            total += before + len(lines) * size * _LINE_FACTOR + after
    return total


def _segments(blocks) -> list[list[Block]]:
    out: list[list[Block]] = [[]]
    for block in blocks:
        if block.kind == "break":
            out.append([])
        else:
            out[-1].append(block)
    return out


def choose_font_size(blocks, settings, width: float,
                     available: float) -> float:
    """Auto-scale to the largest size whose explicit page segments all fit."""
    fixed = getattr(settings, "lyrics_font_size", 0.0) or 0.0
    if fixed > 0:
        return float(fixed)
    base = settings.size()["text"]
    high = min(26.0, base * 1.60)
    low = max(10.5, base * 0.75)
    segments = _segments(blocks)
    size = high
    # half-point steps keep the search cheap and the result stable
    while size >= low:
        if all(_measure(seg, size, width, settings) <= available
               for seg in segments):
            return round(size, 1)
        size -= 0.5
    return round(low, 1)


# --------------------------------------------------------------------------
# Drawing
# --------------------------------------------------------------------------


def render_lyrics(markdown: str, settings, template=None
                  ) -> tuple[list[Page], list[Warning]]:
    """Lay out ``markdown`` as lyrics pages on the same paper/chrome."""
    blocks = parse_markdown(markdown)
    if not blocks or all(b.kind in ("blank", "break") for b in blocks):
        return [], []

    title = getattr(template, "title", "") or ""
    artist = getattr(template, "artist", "") or ""
    url = getattr(template, "url", "") or ""
    date = getattr(template, "date", "") or ""
    lay = Layout(Document(), settings, title=title, artist=artist,
                 url=url, date=date)
    width = lay.staff_width
    available = lay.bottom_limit - lay.m["content_top"]
    base = choose_font_size(blocks, settings, width, available)
    # never let an explicit lyrics_font_size overflow the page
    base = min(base, max(6.0, available / (_LINE_FACTOR * _HEAD_SCALE[1])))

    lay._new_page()
    draw_blocks(lay, blocks, base, settings)
    return lay.pages, lay.warnings


def draw_blocks(lay: Layout, blocks, base: float, settings) -> None:
    """Draw ``blocks`` from the current position of ``lay``."""
    width = lay.staff_width
    seen: set = set()
    for index, block in enumerate(blocks):
        if block.kind == "break":
            rest = blocks[index + 1:]
            if any(b.kind not in ("blank", "break") for b in rest) \
                    and lay._page_has_content:
                lay._new_page()
            continue
        if block.kind == "blank":
            if lay._page_has_content:
                lay._y += base * 0.50
            continue
        if block.kind == "rule":
            if lay._y + base > lay.bottom_limit and lay._page_has_content:
                lay._new_page()
            lay._y += base * 0.35
            y = lay._y
            lay._cur.prims.append(Prim(
                "line", lay.staff_left, y, x2=lay.staff_left + width, y2=y,
                line_width=0.8, color=settings.font_color,
                meta={"role": "lyrics_rule", "line": block.line}))
            lay._y += base * 0.75
            lay._page_has_content = True
            continue

        size, indent, lines = _block_lines(block, base, width, settings)
        before, after = _block_space(block, base)
        line_h = size * _LINE_FACTOR
        # keep a heading with at least the first line of what follows
        if block.kind == "heading" and lay._page_has_content:
            if lay._y + before + len(lines) * line_h + line_h \
                    > lay.bottom_limit:
                lay._new_page()
        if lay._page_has_content:
            if lay._y + before + line_h > lay.bottom_limit:
                lay._new_page()
            else:
                lay._y += before
        for line in lines:
            if lay._y + line_h > lay.bottom_limit and lay._page_has_content:
                lay._new_page()
            top = lay._y
            x = lay.staff_left + indent
            quote_x = lay.staff_left + 4.0
            for text, style in _runs(line):
                font = _STYLE_FONT.get(style, "lyrics")
                clean, dropped = sanitize_text(text, font, settings)
                if dropped:
                    chars = " ".join(sorted(set(dropped)))
                    msg = f"unsupported character(s) replaced: {chars}"
                    if (block.line, msg) not in seen:
                        seen.add((block.line, msg))
                        lay.warnings.append(Warning(
                            line=block.line, col=1, message=msg))
                if not clean:
                    continue
                lay._cur.prims.append(Prim(
                    "text", x, top + size * 0.82, text=clean, font=font,
                    size=size, color=settings.font_color,
                    meta={"role": "lyrics", "line": block.line}))
                x += text_width(clean, font, size, settings)
            if block.kind == "quote":
                lay._cur.prims.append(Prim(
                    "line", quote_x, top, x2=quote_x, y2=top + line_h,
                    line_width=2.0, color=settings.font_color,
                    meta={"role": "lyrics_quote", "line": block.line}))
            lay._y += line_h
            lay._page_has_content = True
        lay._y += after
