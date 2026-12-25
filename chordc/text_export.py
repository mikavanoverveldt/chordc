"""A chart as aligned monospace text, to paste into a chat or a mail."""

from __future__ import annotations

from typing import Optional

from .articulations import NAMES as ARTICULATIONS
from .compile import RenderOptions, compile_source
from .config import Settings
from .cues import NAMES as CUES
from .dynamics import NAMES as DYNAMICS
from .inline_lyrics import LyricLine, _mid_word
from .layout import Layout
from .lyrics import parse_markdown
from .marks import Mark
from .parser import (Bar, ChordRow, Item, PageBreak, SectionTitle, TextLine)
from .strum import Strum

__all__ = ["chart_text"]

_MARKS = {"$": "Segno", "\u00a7": "Segno", "o": "To Coda", "O": "Coda",
          "fine": "Fine"}


def _item(lay: Layout, it: Item) -> str:
    """One slot, with pushes and ties written as in a chart (SPEC 3)."""
    if it.simile is not None:
        text = "%%" if it.simile_wide else "%"
    elif it.rest:
        text = it.rest
    elif it.slash:
        text = "/"
    elif it.chord is None:
        text = ""
    elif it.chord.nc:
        text = "N.C."
    else:
        text = lay._chord_text(lay.chord_of(it))
    text = "(" * it.bracket_open + text + ")" * it.bracket_close
    if it.diamond:
        text = f"<{text}>"
    if it.push:
        text = "<" * it.push + text
    if it.tie:
        text += "^"
    if it.fermata:
        text = f"{text} (hold)".lstrip()
    return text


def _cell(lay: Layout, bar: Bar, volta: Optional[str]) -> str:
    parts = [volta or "", (bar.timesig or "").replace(":", "/"),
             *(_item(lay, it) for it in bar.items)]
    return " ".join(p for p in parts if p) + ("^" if bar.tie_over else "")


def _place(labels: list) -> str:
    """``(column, text)`` pairs on one line; a label never covers another."""
    line = ""
    for col, text in labels:
        gap = max(col - len(line), 1 if line else 0)
        line += " " * gap + text
    return line


def _mark(lay: Layout, m: Mark, of: str) -> str:
    """A mark without a place in the cue words, in brackets; ``of`` names its
    chord when the bar has several."""
    if m.name in ARTICULATIONS:
        words = m.name
    elif m.name == "span":
        words, of = lay._transpose_text(m.arg) or "bracket", ""
    elif m.name == "rhythm":
        words, of = f"rhythm {m.arg}", ""
    else:
        words, of = {"<": "cresc", ">": "dim", "end": "end hairpin",
                     "endspan": "end bracket"}.get(m.name, ""), ""
    return f"[{of} {words}]".replace("[ ", "[") if words else ""


def _above(lay: Layout, bar: Bar, word) -> list:
    """What the slots of ``bar`` print over it: notes and marks."""
    out = []
    for it in bar.items:
        of = _item(lay, it) if len(bar.items) > 1 else ""
        out.append(word(it.annotation or ""))
        for m in it.marks:
            if m.name in DYNAMICS:
                out.append(m.name)
            elif m.name in CUES:
                out.append(word(" ".join(
                    [m.name.upper()] * (m.name != "text") + [m.arg])))
            else:
                out.append(_mark(lay, m, of))
    return out


def _lyric(lay: Layout, block: LyricLine) -> list[str]:
    """A ``~`` line: its chords over the words, moved apart to fit."""
    above = words = ""
    for mark, text in block.parts:
        if mark:
            need = len(above) + 1 if above else 0
            if len(words) < need:
                split = _mid_word(words, text)
                words = words.ljust(need + split, "-" if split else " ")
            above = above.ljust(len(words)) + (
                lay._item_text(Item(chord=mark.chord)) if mark.chord
                else f"({mark.text})")
        words += text
    key = ["Key: " + lay._transpose_text(f"[{block.key}]")] * bool(block.key)
    return key + [x for x in (above, words) if x.strip()]


def _rows(lay: Layout) -> dict:
    """``id(block) -> rows`` of cells, transposed, for every chord row, and
    the finished lines of every lyric line."""
    out = {}
    volta = None
    for block in lay.doc.blocks:
        if not isinstance(block, (ChordRow, LyricLine)):
            continue
        if block.key:
            lay.key_pc = lay._row_key_pc(block.key)
        if isinstance(block, LyricLine):
            out[id(block)] = _lyric(lay, block)
            continue
        rows = []
        for chunk in lay._row_chunks(block):
            cells = []
            for bar in chunk.bars:
                cells += [None] * bar.indent
                instead = " ".join(lay._item_text(Item(chord=c))
                                   for c in bar.alternate)
                cells.append((bar, _cell(lay, bar, bar.volta
                                         if bar.volta != volta else None),
                              instead and f"({instead})"))
                volta = bar.volta
            rows.append((chunk, cells))
        out[id(block)] = rows
    return out


def _row(lay: Layout, row: ChordRow, cells: list, widths: list,
         repeats: bool) -> list[str]:
    note = lay._transpose_text
    out = []
    if row.key and not getattr(row, "_visual_tail", False):
        out.append("Key: " + note(f"[{row.key}]"))
    if row.float_left:
        out.append(note(row.float_left))
    line, above, times, previous = "", [], "", None
    for col, cell in enumerate(cells):
        if cell is None:
            line += "|" if previous else " "
            line += " " * (widths[col] + (4 if repeats else 2))
            previous = None
            continue
        bar, text, instead = cell
        line += "|"
        if repeats:
            line += ": " if bar.repeat_open else "  "
        else:
            line += " "
        start = len(line)
        line += text.ljust(widths[col])
        line += (" :" if bar.repeat_close else "  ") if repeats else " "
        def word(text):
            return note(" ".join(_MARKS.get(w, w) for w in text.split()))

        for text in (word((bar.marker_pos == "start" and bar.marker) or ""),
                     word(instead or ""), *_above(lay, bar, word),
                     word((bar.marker_pos == "end" and bar.marker) or ""),
                     word(bar.end_marker or "")):
            if text:
                above.append((start, text))
        if bar.repeat_close and bar.repeat_times:
            if col == len(cells) - 1:
                times = " " + bar.repeat_times
            else:
                above.append((start, bar.repeat_times))
        previous = bar
    if previous:
        line += "|" + times
    if row.float_right:
        line += "  " + note(row.float_right)
    if above:
        out.append(_place(above))
    out.append(line)
    return out


def chart_text(source: str, settings: Settings,
               options: Optional[RenderOptions] = None) -> str:
    """``source`` as plain text, with the chords the PDF would show."""
    lay, result = compile_source(source, settings, options)
    meta = result.metadata
    lay.key_pc = lay._key_pc(lay.key_name)  # layout left it at the last row's
    rows = _rows(lay)
    every = [row for block in lay.doc.blocks if isinstance(block, ChordRow)
             for row in rows[id(block)]]
    repeats = any(c and (c[0].repeat_open or c[0].repeat_close)
                  for _row_, cells in every for c in cells)
    widths = [1] * max((len(cells) for _row_, cells in every), default=0)
    for _chunk, cells in every:
        for col, cell in enumerate(cells):
            if cell:
                widths[col] = max(widths[col], len(cell[1]))

    head = [lay.kicker, " - ".join(x for x in (lay.title, lay.artist) if x)]
    tempo = str(lay.tempo).strip()
    head.append(", ".join(x for x in (
        meta.get("sheet_key") and f"Key: {meta['sheet_key']}",
        lay.capo and f"Capo {lay.capo}"
        + (" (shapes)" if lay.capo_shapes else ""),
        str(lay.time_signature).replace(":", "/"),
        f"{tempo} bpm" if tempo.isdigit() else tempo) if x))
    out = [x for x in head if x] + [""]

    for block in lay.doc.blocks:
        if isinstance(block, ChordRow):
            for chunk, cells in rows[id(block)]:
                out += _row(lay, chunk, cells, widths, repeats)
        elif isinstance(block, SectionTitle):
            cols = [lay._transpose_text(c) for c in block.columns]
            title = f"[{lay._transpose_text(block.text)}]"
            out += ["", "  ".join(
                [title, *(c for c in cols[block.box + 1:] if c)])]
        elif isinstance(block, LyricLine):
            out += rows[id(block)]
        elif isinstance(block, Strum):
            out.append("Strum: " + " ".join(
                stroke + ">" * accent for stroke, accent in block.strokes))
        elif isinstance(block, TextLine):
            text = lay._transpose_text(block.text)
            out.append(("  " if block.block and text else "") + text)
        elif isinstance(block, PageBreak):
            out.append("")

    lyrics = options.lyrics if options and options.lyrics is not None \
        else lay.doc.lyrics
    if lyrics and lyrics.strip():
        out.append("")
        out += ["".join(t for t, _style in b.spans)
                for b in parse_markdown(lyrics)]

    lines: list[str] = []
    for line in (x.rstrip() for x in out):
        if line or (lines and lines[-1]):
            lines.append(line)
    return "\n".join(lines).strip("\n") + "\n"
