"""Source-text transposition for ``chordc transpose``.

The PDF path transposes the parsed :class:`~chordc.chord.Chord` model.  This
module keeps the *source* readable instead: only note names inside chord
symbols (and ``[square bracket]`` markers) change, while comments, lyrics,
annotations, decorations, spacing and line endings stay byte-for-byte intact.
"""

from __future__ import annotations

import re
from typing import Optional

from .chord import (PAREN_PATTERN, key_prefers_flats, parse_chord,
                    transpose_note)
from .inline_lyrics import CHORD_MARK_RE
from .marks import MARK_RE
from .parser import STYLE_RE, line_kind, scan_chord_line
from .pitch_pipe import shift_start
from .strum import scan as scan_strum

__all__ = ["transpose_source", "shift_key"]

#: characters that may follow a chord symbol without being part of it
_DECORATIONS = ",^.<>"

#: words that start with A-G but are navigation or prose, never chords
_NOT_CHORDS = {
    "al", "coda", "con", "dc", "ds", "d.c.", "d.s.", "fine", "rep.", "rep",
    "segno", "senza", "to", "x",
}

#: a word; an attached chord parenthesis (``C7(b9)``) stays inside it
_TOKEN_RE = re.compile(
    r"(?:[^\s()\[\]\"|%_{}]|(?<=[^\s(|_{])" + PAREN_PATTERN + r")+")
_NOTE_RE = re.compile(r"^([A-Ga-hH][#b\u266f\u266d\u266e]{0,2})(.*)$", re.S)


def _parse_chord(word: str):
    if word.strip().lower() in _NOT_CHORDS:
        return None
    try:
        chord = parse_chord(word)
    except (ValueError, AttributeError):
        return None
    return chord if chord is not None and chord.root else None


def shift_key(key: str, semitones: int, german: bool = False) -> str:
    """Transpose the tonic of a key name, keeping its mode suffix."""
    match = _NOTE_RE.match(key.strip())
    if not match:
        return key
    tonic, rest = match.groups()
    return transpose_note(tonic, semitones, None, german) + rest


def _replace_notes(base: str, chord, semitones: int,
                   prefer_flats: Optional[bool], german: bool) -> str:
    shifted = chord.transposed(semitones, prefer_flats, german)
    out = base
    if chord.root and out.startswith(chord.root) and shifted.root:
        out = shifted.root + out[len(chord.root):]
    if chord.bass and shifted.bass and "/" in out:
        head, old_bass = out.rsplit("/", 1)
        if old_bass == chord.bass:
            out = head + "/" + shifted.bass
    return out


def _transpose_token(token: str, semitones: int,
                     prefer_flats: Optional[bool], german: bool) -> str:
    chord = _parse_chord(token)
    decoration = ""
    if chord is None:
        base = token.rstrip(_DECORATIONS)
        if base == token:
            return token
        chord = _parse_chord(base)
        if chord is None:
            return token
        decoration = token[len(base):]
        token = base
    return _replace_notes(token, chord, semitones, prefer_flats,
                          german) + decoration


def _split_comment(line: str) -> tuple[str, str]:
    """Split ``line`` into code and trailing comment, respecting quotes."""
    quote = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == '"':
            quote = not quote
            i += 1
            continue
        if ch == "#" and not quote and (i == 0 or line[i - 1].isspace()):
            match = re.match(r"^#([0-9a-fA-F]{3,8})(?![0-9a-fA-F])",
                             line[i:])
            if match and re.search(r"(?:^|\s)[pP]\d\s*$", line[:i]):
                i += match.end()
                continue
            return line[:i], line[i:]
        i += 1
    return line, ""


def _mask_quotes(text: str) -> str:
    out = list(text)
    quote = False
    for i, ch in enumerate(text):
        if ch == '"':
            quote = not quote
            out[i] = " "
        elif quote:
            out[i] = " "
    return "".join(out)


def _is_marker(inner: str) -> bool:
    """``[D]``, as opposed to chords in a ``[ C G ]`` bracket."""
    return not re.search(r"\s", inner) and _parse_chord(inner) is not None


def _transpose_brackets(line: str, semitones: int,
                        prefer_flats: Optional[bool], german: bool) -> str:
    line, comment = _split_comment(line)
    masked = _mask_quotes(line)
    pieces = []
    pos = 0
    for match in re.finditer(r"\[([^\]]+)\]", masked):
        inner = line[match.start(1):match.end(1)]
        if not _is_marker(inner):
            continue
        chord = _parse_chord(inner)
        shifted = chord.transposed(semitones, prefer_flats, german)
        replacement = _replace_notes(inner, chord, semitones, prefer_flats,
                                     german) if shifted else inner
        pieces.append(line[pos:match.start(1)])
        pieces.append(replacement)
        pos = match.end(1)
    if not pieces:
        return line + comment
    pieces.append(line[pos:])
    return "".join(pieces) + comment


def _transpose_chord_line(line: str, semitones: int,
                          prefer_flats: Optional[bool], german: bool) -> str:
    code, comment = _split_comment(line)
    masked = _mask_quotes(code)
    # ``[D]`` markers are handled by the bracket pass, not as chord tokens
    masked = re.sub(r"\[([^\]]*)\]",
                    lambda m: " " * len(m[0]) if _is_marker(m[1]) else m[0],
                    masked)
    masked = MARK_RE.sub(lambda m: " " * len(m.group(0)), masked)   # ``!<C``
    pieces = []
    pos = 0
    for match in _TOKEN_RE.finditer(masked):
        token = code[match.start():match.end()]
        pushes = token[:len(token) - len(token.lstrip("<"))]
        replacement = pushes + _transpose_token(
            token[len(pushes):], semitones, prefer_flats, german)
        if replacement == token:
            continue
        pieces.append(code[pos:match.start()])
        pieces.append(replacement)
        pos = match.end()
    pieces.append(code[pos:])
    return _transpose_brackets("".join(pieces), semitones,
                               prefer_flats, german) + comment


def transpose_source(text: str, semitones: int = 0,
                     key: Optional[str] = None,
                     source_key: Optional[str] = None,
                     german: bool = False,
                     spell: Optional[str] = None) -> str:
    """Return ``text`` with chords (and the key) transposed.

    ``key`` sets the target key explicitly; otherwise ``semitones`` is used
    and any front-matter ``key:`` line is shifted too.  ``spell`` names the key
    whose sharps or flats to use, if not the new ``key:``.
    """
    lines = text.splitlines(keepends=True)

    # locate a well-formed leading front-matter block
    start = 0
    while start < len(lines) and lines[start].strip()[:1] in ("", "#"):
        start += 1
    end = None
    if start < len(lines) and lines[start].strip() == "---":
        for j in range(start + 1, len(lines)):
            if lines[j].strip() == "---":
                end = j
                break

    old_key = None
    if end is not None:
        for raw in lines[start + 1:end]:
            match = re.match(r"^\s*key\s*:\s*(.*)$", raw, re.I)
            if match:
                old_key = match.group(1).strip()
                break

    if key:
        target = key
        offset = semitones
        from .compile import key_offset
        offset += key_offset(target, source_key or old_key, german)
    else:
        target = None
        offset = semitones

    if target and semitones % 12:
        # an extra shift moves the chords past the target, so the key moves too
        target = shift_key(target, semitones, german)
    new_key = target or (shift_key(old_key, offset, german) if old_key else None)
    spell = spell or new_key
    prefer_flats = key_prefers_flats(spell, german) if spell else None

    body_start = end + 1 if end is not None else 0
    out: list[str] = []
    depth = 0                       # open repeat groups, as in the parser
    block = False                   # inside ``<<<`` free text
    for index, raw in enumerate(lines):
        newline = ""
        content = raw
        if raw.endswith("\r\n"):
            content, newline = raw[:-2], "\r\n"
        elif raw.endswith("\n"):
            content, newline = raw[:-1], "\n"
        elif raw.endswith("\r"):
            content, newline = raw[:-1], "\r"

        if end is not None and start < index < end:
            if new_key is not None:
                match = re.match(r"^(\s*key\s*:\s*)(.*)$", content, re.I)
                if match:
                    content = match.group(1) + new_key
            match = re.match(r"^(\s*start\s*:\s*)(.*)$", content, re.I)
            if match:
                content = match.group(1) + shift_start(
                    match.group(2), offset, prefer_flats, german)
            out.append(content + newline)
            continue
        if index < body_start or not content.strip():
            out.append(content + newline)
            continue

        stripped = content.lstrip()
        if stripped.startswith("#") or stripped.startswith("//"):
            out.append(content + newline)
            continue
        first = stripped[0]
        if first == "~" and not (block or stripped.startswith("<<<")):
            # quotes and ``#`` are lyrics here: only ``[chord]`` marks move
            out.append(CHORD_MARK_RE.sub(lambda m: m.group(0).replace(
                m.group(1).strip(), _transpose_token(
                    m.group(1).strip(), offset, prefer_flats, german)),
                content) + newline)
            continue
        is_float = first in "<>" and (
            len(stripped) == 1 or stripped[1].isspace()
            or stripped[1] in "-=")
        block = block or stripped.startswith("<<<")
        text = (block or first in "-;:=+@" or is_float
                or STYLE_RE.match(stripped) is not None
                or scan_strum(stripped)
                or (depth == 0
                    and line_kind(stripped.rstrip(), german)[0] != "chords"))
        block = block and not stripped.startswith(">>>")
        if text:
            content = _transpose_brackets(content, offset, prefer_flats,
                                          german)
        else:
            depth = scan_chord_line(_split_comment(stripped)[0], depth)[1]
            content = _transpose_chord_line(content, offset, prefer_flats,
                                            german)
        out.append(content + newline)

    result = "".join(out)

    # add a key line when the caller asked for one and front matter exists
    if (target and end is not None and old_key is None):
        newline = "\n"
        if lines[start].endswith("\r\n"):
            newline = "\r\n"
        insert = f"key: {target}{newline}"
        result = (result[:len(lines[start])] + insert
                  + result[len(lines[start]):])
    return result
