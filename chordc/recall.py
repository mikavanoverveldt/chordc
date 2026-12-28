"""``@Chorus``: print an earlier section again (SPEC 1.6).

``@Name [+N] [chords]`` expands, while parsing, into copies of the blocks of
that section, so layout, rendering and transposition need to know nothing.
"""

from __future__ import annotations

import copy
import difflib
import re
from dataclasses import replace

from .chord import (Chord, key_prefers_flats, note_to_pc, pc_to_name,
                    transpose_note)
from .inline_lyrics import LyricLine
from .parser import ChordRow, DiagramLine, PageBreak, SectionTitle, TextLine

_MODIFIER_RE = re.compile(r"(?:\s+|(?=\+))([+-]\d{1,2}|chords)$", re.I)
#: a ``[D]`` marker inside free text, as the layout reads it
_BRACKET_RE = re.compile(r"\[([A-Ha-h](?:#|b|\u266f|\u266d)?)(m|-)?\]")


def _key(name: str) -> str:
    """Names compare without case, spacing or ``[D]`` brackets."""
    return " ".join(name.replace("[", "").replace("]", "").split()).casefold()


def _sections(blocks: list) -> list:
    """``(name, blocks)`` of every section written so far, in order.

    A ``:``/``=``/``+`` title or a ``<=``/``>=`` float starts one.  A float
    directly under a title is only its label, so the title section goes on.
    Reprinted blocks are never a source, and end the section above them.
    """
    found: list = []
    growing: list = []          # the block lists the next block belongs to
    for block in blocks:
        if getattr(block, "recalled", False):
            growing = []
        if getattr(block, "recalled", False) or isinstance(
                block, (PageBreak, DiagramLine)):
            continue
        name = None
        if isinstance(block, SectionTitle):
            name, growing = block.text, []
        elif isinstance(block, ChordRow) and block.delimiter:
            name = (block.float_left if block.float_left_boxed
                    else block.float_right)
            growing = [g for g in growing
                       if not any(isinstance(b, ChordRow) for b in g)]
        if name is not None:
            growing.append([])
            found.append((name, growing[-1]))
        for body in growing:
            body.append(block)
    return found


def recall(parser, line: str, lineno: int, col: int) -> list:
    """The blocks that the ``@`` line ``line`` (at 0-based ``col``) prints."""
    parser._reset_volta()
    text = re.split(r"\s+#", line[1:])[0].strip()
    sections = _sections(parser.doc.blocks)
    known = {_key(name): name for name, _body in sections}
    name, shift, chords_only = text, 0, False
    while _key(name) not in known:
        modifier = _MODIFIER_RE.search(name)
        if not modifier:
            break
        name = name[:modifier.start()]
        if modifier[1].lower() == "chords":
            chords_only = True
        else:
            shift += int(modifier[1])

    matches = [body for n, body in sections if _key(n) == _key(name)]
    if not matches:
        _warn_unknown(parser, line, name, known, lineno, col)
        # keep the cue on the page: the band can still read what comes here
        cue = SectionTitle(text=name, columns=[name], line=lineno)
        cue.recalled = True
        return [cue] if name else []

    # a bare title (itself a cue) loses to a section that has music
    body = ([m for m in matches
             if any(isinstance(b, (ChordRow, LyricLine)) for b in m)]
            or matches)[-1]
    while body and isinstance(body[-1], TextLine) and body[-1].blank:
        body = body[:-1]
    out = [copy.deepcopy(b) for b in body
           if not (chords_only and isinstance(b, TextLine))]
    if chords_only:
        # beside a chord grid ``~`` lines are just words; alone they are the
        # music, so their chords stay
        if any(isinstance(b, ChordRow) and b.bars for b in out):
            out = [b for b in out if not isinstance(b, LyricLine)]
        for block in out:
            if isinstance(block, LyricLine):
                block.parts = [(m, "  ") for m, _words in block.parts if m]
        out = [b for b in out if not isinstance(b, LyricLine) or b.parts]
    _rewrite(out, lineno, shift, parser)
    parser._bar_history.extend(
        bar for b in out if isinstance(b, ChordRow) for bar in b.bars)
    return out


def _warn_unknown(parser, line: str, name: str, known: dict, lineno: int,
                  col: int) -> None:
    msg, fix = f"no section {name!r} above this line", None
    close = difflib.get_close_matches(_key(name), list(known), n=1, cutoff=0.6)
    if not name:
        msg = "'@' needs the name of a section above, e.g. @Chorus"
    elif close:
        hint = known[close[0]]
        msg += f"; did you mean '@{hint}'?"
        start = col + line.index(name) + 1
        fix = {"range": {"line": lineno, "col": start, "end_line": lineno,
                         "end_col": start + len(name)},
               "replacement": hint}
    elif known:
        msg += "; sections so far: " + ", ".join(known.values())
    parser.warn(msg, lineno, col + 1, end_col=col + len(line) + 1,
                code="unknown_section", fix=fix)


def _move_key(key: str | None, shift: int, german: bool) -> tuple:
    """``(name, prefer_flats)`` of ``key`` moved ``shift`` semitones.

    The new key is spelled the usual way (up a step from G is Ab, not G#).
    """
    match = re.match(r"\s*([A-Ha-h][#b\u266f\u266d]?)(.*)", key or "")
    if not match:
        return key, None
    tonic, mode = match.groups()
    relative = 3 if re.match(r"m(?!aj)|-", mode.strip()) else 0
    pc = note_to_pc(tonic, german) + shift + relative
    flats = key_prefers_flats(pc_to_name(pc, pc % 12 != 6))
    return transpose_note(tonic, shift, flats, german) + mode, flats


def _rewrite(blocks: list, lineno: int, shift: int, parser) -> None:
    """Point copied blocks at the recall line and modulate them."""
    german = parser.german
    prefer = _move_key(parser.doc.key, shift, german)[1]

    def note(match) -> str:
        inner, minor = match[1], match[2] or ""
        if inner == "b" and not minor:          # ``[b]`` is the flat sign
            return match[0]
        flats = Chord._note_prefers_flats(inner, shift, prefer)
        return f"[{transpose_note(inner, shift, flats, german)}{minor}]"

    def moved(chord):
        if chord is None or not shift % 12:
            return chord
        # spelled like a written chord from here on
        return replace(chord.transposed(shift, prefer),
                       spelling=None, bass_spelling=None)

    def text(value):
        if not value or not shift % 12:
            return value
        return _BRACKET_RE.sub(note, value)

    for block in blocks:
        block.line = lineno
        block.recalled = True
        if getattr(block, "key", None) and shift % 12:
            block.key, prefer = _move_key(block.key, shift, german)
        if isinstance(block, LyricLine):
            for mark, _words in block.parts:
                if mark:
                    mark.col_start = mark.col_end = 0
                    mark.chord = moved(mark.chord)
        elif isinstance(block, TextLine):
            block.columns = [text(c) for c in block.columns]
        elif isinstance(block, SectionTitle):
            block.text = text(block.text)
            block.columns = [text(c) for c in block.columns]
        elif isinstance(block, ChordRow):
            block.float_left = text(block.float_left)
            block.float_right = text(block.float_right)
            for bar in block.bars:
                bar.line, bar.col_start, bar.col_end = lineno, 0, 0
                # road-map signs ($, coda, D.S., fine) stay where written
                if bar.fine:
                    bar.fine = bar.double_close = False
                bar.marker = bar.marker_kind = bar.end_marker = None
                bar.alternate = [moved(c) for c in bar.alternate]
                bar.alternate_src = (lineno, 0, 0)
                for item in bar.items:
                    item.col_start = item.col_end = 0
                    item.annotation = text(item.annotation)
                    item.chord = moved(item.chord)
                    for mark in item.marks:     # ``[C]`` in a cue or label
                        mark.arg = text(mark.arg)
