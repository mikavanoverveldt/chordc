"""Tokenizer + parser: chord-chart source text -> AST."""

from __future__ import annotations

import copy
import difflib
import re
from dataclasses import dataclass, field, replace
from typing import Optional

from . import alternate_changes, strum
from .chart_layout import LAYOUT_KEYS, read_layout
from .chord import PAREN_PATTERN, Chord, parse_chord
from .articulations import NAMES as ARTICULATIONS
from .bar_span import settle as settle_spans
from .duration import parse_duration
from .dynamics import NAMES as DYNAMICS
from .inline_lyrics import LyricLine, parse_line as parse_lyric_line
from .marks import DRAW, MARK_RE, Mark
from .pitch_pipe import start_midi
from .rhythm import check as check_rhythm

#: marks that wait for the next bar when no chord follows them on their line
#: (a hairpin opener too, so that ``!p !<`` there stay together)
NEXT_BAR = (*DYNAMICS, "<", ">")
#: ... and before a ``)`` or the next ending
OPENERS = (*NEXT_BAR, "span")

# --------------------------------------------------------------------------
# AST
# --------------------------------------------------------------------------


#: stable diagnostic codes, derived from the message only when a creation site
#: did not pass one explicitly (see ``API.md``).
_CODE_HINTS = [
    ("dropped unknown token", "unknown_token"),
    ("dropped trailing text", "dropped_text"),
    ("read as lyrics", "lyric_line"),
    ("unclosed repeat group", "unclosed_repeat"),
    ("unmatched ')'", "unmatched_repeat_close"),
    ("empty repeat group", "empty_repeat"),
    ("deeply nested repeat groups", "nested_repeat"),
    ("invalid repeat count", "invalid_repeat_count"),
    ("repeat count 0", "zero_repeat_count"),
    ("looks wrong", "large_repeat_count"),
    ("volta marking without a repeat", "volta_without_repeat"),
    ("unclosed '[' bracket", "unclosed_bracket"),
    ("simile mark with no preceding bar", "simile_without_bar"),
    ("invalid reprint count", "invalid_reprint"),
    ("reprint of", "short_reprint"),
    ("token too long", "token_too_long"),
    ("unknown front matter field", "unknown_front_matter"),
    ("malformed front matter", "malformed_front_matter"),
    ("invalid layout value", "invalid_layout"),
    ("invalid capo", "invalid_capo"),
    ("capo cannot be negative", "negative_capo"),
    ("invalid starting note", "invalid_start"),
    ("more than three text columns", "too_many_columns"),
    ("invalid chord diagram definition", "invalid_diagram"),
    ("unsupported character", "unsupported_character"),
    ("--one-page", "one_page_overflow"),
    ("could not draw", "render_error"),
]


def diagnostic_code(message: str) -> str:
    for needle, code in _CODE_HINTS:
        if needle in message:
            return code
    return "warning"


@dataclass
class Warning:
    """A non-fatal parser/layout warning.

    Warnings never change rendering; they are collected so the CLI can print
    them to stderr (and tests can assert on them).  ``file`` is filled in by
    multi-file compilation so diagnostics can point at the source file.

    The original API — ``(line, column, message)`` tuple access and the
    ``line``/``col``/``message`` attributes — is preserved.  ``severity``,
    ``code``, ``end_line``/``end_col`` and ``fix`` are additive (Tier 1.3).
    """

    line: int = 0
    col: int = 0
    message: str = ""
    file: str = ""
    severity: str = "warning"
    code: str = ""
    end_line: int = 0
    end_col: int = 0
    fix: Optional[dict] = None

    def __post_init__(self) -> None:
        if not self.code:
            self.code = diagnostic_code(self.message)
        if not self.end_line:
            self.end_line = self.line
        if not self.end_col:
            self.end_col = self.col + 1 if self.col else 0

    def __str__(self) -> str:
        if self.line:
            return f"line {self.line}, col {self.col}: {self.message}"
        return self.message

    # -- historical tuple access: ``line, col, message = warning`` ---------
    def __iter__(self):
        return iter((self.line, self.col, self.message))

    def __len__(self) -> int:
        return 3

    def __getitem__(self, index):
        return (self.line, self.col, self.message)[index]


@dataclass
class Item:
    """One chord slot inside a bar (a bar may hold several split changes)."""

    chord: Optional[Chord] = None
    rest: Optional[str] = None          # 'r1' .. 'r16', '.' = dotted
    slash: bool = False                 # ',' stroke: a beat slash
    simile: Optional[int] = None        # 1 = '%', 2 = '%%'
    simile_wide: bool = False           # "%%" spans two bars
    push: int = 0                       # 1 = <  (8th) 2 = <<  (16th)
    diamond: bool = False
    fermata: bool = False
    tie: bool = False
    annotation: Optional[str] = None
    color: Optional[str] = None
    color_permanent: bool = False
    show_diagram: bool = False
    bracket_open: bool = False          # '[' ... visible parenthesis
    bracket_close: bool = False         # ']'
    raw: str = ""
    #: 1-based source columns of the token that produced this item
    col_start: int = 0
    col_end: int = 0
    marks: list[Mark] = field(default_factory=list)   # ``!name``

    @property
    def multirest(self) -> int:
        """Bar count of a multi-bar rest (``R8``), else 0."""
        return int(self.rest[1:]) if (self.rest or "")[:1] == "R" else 0

    def is_empty(self) -> bool:
        return (self.chord is None and self.rest is None and self.simile is None
                and not self.slash and not self.diamond and not self.fermata)


@dataclass
class Bar:
    items: list[Item] = field(default_factory=list)
    indent: int = 0
    double_open: bool = False
    double_close: bool = False
    #: the double bar belongs to a section (``=``, ``<=``), not to ``||``
    section_open: bool = False
    section_close: bool = False
    fine: bool = False                  # ``fine``: thin + ordinary bar line
    repeat_open: bool = False
    repeat_close: bool = False
    repeat_times: Optional[str] = None
    volta: Optional[str] = None
    volta_group: int = 0
    timesig: Optional[str] = None
    #: written after a repeat ``(``: drawn inside the bar even at row start
    timesig_inside: bool = False
    marker: Optional[str] = None        # nav marker printed above the bar
    marker_kind: Optional[str] = None
    #: ``start`` markers sit above a bar's left edge (segno/coda at the start
    #: of a line); ``end`` markers are right-aligned at its right edge
    marker_pos: str = "end"
    #: an end marker on a bar whose ``marker`` is a start marker
    end_marker: Optional[str] = None
    line: int = 0
    repeat_of: Optional[int] = None     # index of the first bar of the repetition
    tie_over: bool = False              # tie over the bar line into next bar
    #: ``{Em7_A7}`` chords printed above the bar, and their source
    #: ``(line, col_start, col_end)`` (the braces may be on a later line)
    alternate: list[Chord] = field(default_factory=list)
    alternate_src: tuple = (0, 0, 0)
    #: 1-based source span covered by this bar's tokens
    col_start: int = 0
    col_end: int = 0

    @property
    def length(self) -> int:
        """How many bars of music this cell stands for."""
        return (self.items[0].multirest or 1) if self.items else 1

    @property
    def main(self) -> Item:
        return self.items[0] if self.items else Item()

    def label(self) -> str:
        return " ".join(it.raw for it in self.items if it.raw)



def _add_end_marker(bar: Bar, text: str, kind: Optional[str]) -> None:
    """Attach a trailing nav marker to ``bar`` (right edge)."""
    if bar.marker and bar.marker_pos == "start":
        bar.end_marker = f"{bar.end_marker} {text}" if bar.end_marker else text
    else:
        bar.marker = f"{bar.marker} {text}" if bar.marker else text
        bar.marker_kind = kind
        bar.marker_pos = "end"
    if text.lower() == "fine":
        bar.double_close = True             # ``fine`` ends with a double bar
        bar.fine = True

@dataclass
class ChordRow:
    bars: list[Bar] = field(default_factory=list)
    line: int = 0
    float_left: Optional[str] = None
    float_right: Optional[str] = None
    float_left_boxed: bool = False
    float_right_boxed: bool = False
    float_left_style: str = ""
    float_right_style: str = ""
    repeat_group: Optional[int] = None
    repeat_continues: bool = False      # row ends inside an open repeat group
    show_diagrams: bool = False
    delimiter: bool = False             # ``<=``/``>=`` float: a new section
    spacers: int = 0                    # trailing ``X`` empty cells
    key: Optional[str] = None           # ``[A]`` key line before this row
    #: source lines of the floats and the key line above the row
    float_left_line: int = 0
    float_right_line: int = 0
    key_line: int = 0


@dataclass
class TextLine:
    columns: list[str] = field(default_factory=list)
    literal: bool = False
    blank: bool = False
    line: int = 0
    bg_color: Optional[str] = None
    #: style letters from a ``b- i; u-`` prefix (b/i/u/r, SPEC 1.5)
    style: str = ""
    #: a line of a ``<<<`` ... ``>>>`` free-text block (indented, verbatim)
    block: bool = False
    #: an empty source line after text: half a line, only before more text
    gap: bool = False

    @property
    def text(self) -> str:
        return "  ".join(c for c in self.columns if c) if not self.literal \
            else (self.columns[0] if self.columns else "")


@dataclass
class SectionTitle:
    text: str = ""
    #: positional columns (SPEC 1.3/1.4); ``columns[box]`` is the boxed title
    columns: list[str] = field(default_factory=list)
    box: int = 0
    delimiter: bool = False
    line: int = 0
    bg_color: Optional[str] = None
    style: str = ""
    color: Optional[str] = None         # the lasting ``P1``..``P9`` colour


@dataclass
class PageBreak:
    title: Optional[str] = None
    delimiter: bool = False
    line: int = 0


@dataclass
class TabRow:
    lines: int = 6
    line: int = 0


@dataclass
class Ruler:
    kind: str = "solid"                 # solid | dashed | dotted
    width: int = 1
    line: int = 0


@dataclass
class DiagramDef:
    chord: str = ""
    frets: str = ""
    fingering: Optional[str] = None
    scope: str = "chart"                # chart (// ///) | from (//// /////)
    line: int = 0


@dataclass
class DiagramLine:
    """A ``//`` or ``////`` line: a row of diagrams drawn where it stands.

    ``entries`` holds ``(name, DiagramDef or None)``; ``None`` = bare name
    drawn from the definitions or the dictionary.
    """

    entries: list = field(default_factory=list)
    line: int = 0


@dataclass
class Marker:
    """A navigational marker on a line of its own."""

    text: str = ""
    line: int = 0


@dataclass
class Directives:
    show_diagrams_for_line: bool = False


@dataclass
class Document:
    blocks: list = field(default_factory=list)
    #: name -> definitions in source order (see ``diagrams.get_diagram``)
    diagrams: dict[str, list] = field(default_factory=dict)
    title: str = ""
    artist: str = ""
    tags: str = ""  # library labels, never printed
    kicker: str = ""
    key: Optional[str] = None
    time_signature: Optional[str] = None
    tempo: Optional[str] = None
    feel: str = ""
    capo: Optional[int] = None
    start: str = ""                     # ``start:`` note, see pitch_pipe
    duration: str = ""
    url: str = ""
    date: str = ""
    copyright: str = ""
    ccli: str = ""
    lyrics: str = ""
    map: str = ""                       # song map: ``auto`` or an order
    map_line: int = 0
    #: layout settings from the front matter (``chart_layout``)
    layout: dict = field(default_factory=dict)
    source: str = ""
    warnings: list = field(default_factory=list)
    #: absolute 1-based line -> ``(col_start, col_end)`` of the source line
    line_spans: dict = field(default_factory=dict)


# --------------------------------------------------------------------------
# Front matter
# --------------------------------------------------------------------------

_FRONT_KEYS = {"title", "artist", "kicker", "key", "capo", "time_signature",
               "time", "tempo", "feel", "duration", "url", "date", "lyrics",
               "subtitle", "copyright", "ccli", "start", "map", "tags",
               *LAYOUT_KEYS}


def split_front_matter(text: str):
    """Return ``(meta, rest, line_offset, locations, warnings)``.

    Front matter is a leading ``---`` block (blank and ``#`` comment lines
    may precede it).  ``line_offset`` is the number
    of physical lines consumed before ``rest`` so diagnostics can report
    absolute line numbers.  ``locations`` maps each accepted key to its
    ``(line, column)`` and ``warnings`` lists unknown/malformed entries.
    """
    lines = text.splitlines()
    meta: dict[str, str] = {}
    locations: dict[str, tuple[int, int]] = {}
    issues: list[Warning] = []
    i = 0
    while i < len(lines) and lines[i].strip()[:1] in ("", "#"):
        i += 1
    if i < len(lines) and lines[i].strip() == "---":
        j = i + 1
        while j < len(lines) and lines[j].strip() != "---":
            raw = lines[j]
            col = len(raw) - len(raw.lstrip()) + 1
            if raw.lstrip().startswith("#"):
                j += 1
                continue
            if ":" in raw:
                k, v = raw.split(":", 1)
                k = k.strip().lower()
                if k in _FRONT_KEYS:
                    meta[k] = v.strip()
                    locations[k] = (j + 1, col)
                else:
                    issues.append(Warning(
                        line=j + 1, col=col,
                        message=f"unknown front matter field {k!r}"))
            elif raw.strip():
                issues.append(Warning(
                    line=j + 1, col=col,
                    message="malformed front matter line (expected 'key: value')"))
            j += 1
        if j < len(lines):
            return (meta, "\n".join(lines[j + 1:]), j + 1, locations, issues)
    return meta, text, 0, locations, issues


# --------------------------------------------------------------------------
# Line scanner
# --------------------------------------------------------------------------

_TS_RE = re.compile(r"^(\d+:\d+)")
_VOLTA_RE = re.compile(r"^(\+?\d+(?:\.-\d+)?\.)")
_COLOR_RE = re.compile(r"^([pP])(\d)")
_COLOR_CSS_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9]*$")
_HEX_RE = re.compile(r"^#([0-9a-fA-F]{3,8})(?![0-9a-fA-F])")
_REPEAT_TIMES_RE = re.compile(r"^\s*(?:(\d+)\s*x|x\s*(\d+))", re.I)
_SIMPLE_WORDS = {"fine", "$", "\u00a7", "o", "O"}
_NAV_WORDS = {
    "d.c.", "dc", "d.s.", "ds", "d.c. al fine", "d.s. al fine",
    "d.c. al coda", "d.s. al coda", "d.c. al coda con rep.",
    "d.s. al coda con rep.", "d.c. al coda senza rep.",
    "d.s. al coda senza rep.", "to coda", "segno", "coda", "fine",
    "d.c. al fine con rep.", "d.c. al fine senza rep.",
}


@dataclass
class Tok:
    kind: str
    value: str = ""
    n: int = 0
    extra: object = None
    pos: int = 0
    line: int = 0       # only when not the logical line's first


def _is_group_close(line: str, i: int) -> bool:
    """True when the ')' at ``i`` closes a repeat group (not a chord's paren)."""
    depth = 0
    j = i
    while j >= 0:
        if line[j] == ")":
            depth += 1
        elif line[j] == "(":
            depth -= 1
            if depth == 0:
                return j == 0 or line[j - 1].isspace()
        j -= 1
    return False


_STRUCT_CHARS = '"%|{}\x01\x02'

#: Multi-word navigational phrases.  Each is replaced by a placeholder of
#: the **same length** so positions after it stay accurate.
_NAV_SOURCE = [
    ("d.c. al coda con rep.", "D.C. al coda con rep."),
    ("d.s. al coda con rep.", "D.S. al coda con rep."),
    ("d.c. al coda senza rep.", "D.C. al coda senza rep."),
    ("d.s. al coda senza rep.", "D.S. al coda senza rep."),
    ("d.c. al fine con rep.", "D.C. al fine con rep."),
    ("d.c. al fine senza rep.", "D.C. al fine senza rep."),
    ("d.c. al fine", "D.C. al fine"),
    ("d.s. al fine", "D.S. al fine"),
    ("d.c. al coda", "D.C. al coda"),
    ("d.s. al coda", "D.S. al coda"),
    ("d.c. al coda", "D.C. al coda"),
    ("d.c.", "D.C."),
    ("d.s.", "D.S."),
    ("to coda", "To Coda"),
]

#: Private-use characters keep every placeholder unique and non-colliding;
#: repeating one fills the original width.
_NAV_PHRASES = [
    (phrase, chr(0xE000 + i) * len(phrase))
    for i, (phrase, _text) in enumerate(_NAV_SOURCE)
]
_NAV_TEXT = {token: text for (_, text), (_, token)
             in zip(_NAV_SOURCE, _NAV_PHRASES)}


def _collapse_nav(line: str) -> str:
    low = line.lower()
    for phrase, token in _NAV_PHRASES:
        idx = low.find(phrase)
        while idx >= 0:
            end = idx + len(phrase)
            before_ok = idx == 0 or not low[idx - 1].isalnum()
            after_ok = end >= len(line) or not low[end].isalnum()
            if before_ok and after_ok:
                line = line[:idx] + token + line[end:]
                low = line.lower()
                idx = low.find(phrase)
            else:
                idx = low.find(phrase, idx + 1)
    return line


def scan_chord_line(line: str, depth: int = 0):
    """Tokenise one physical chord line.

    Returns ``(tokens, depth)`` where ``depth`` is the number of repeat groups
    still open at the end of the line.
    """
    source = line
    line = _collapse_nav(line)
    line = line.replace("|:", "\x01").replace(":|", "\x02")
    toks: list[Tok] = []
    i, n = 0, len(line)
    while i < n:
        c = line[i]
        if c.isspace():
            i += 1
            continue
        if c == '"':
            j = line.find('"', i + 1)
            unclosed = j < 0
            if unclosed:
                j = n
            toks.append(Tok("annotation", line[i + 1:j], pos=i,
                            extra="unclosed" if unclosed else None))
            i = j + 1
            continue
        if c == "!" and (m := MARK_RE.match(line, i)):
            # read it from the source: ``|:`` and nav phrases were replaced
            at = i + line.count("\x01", 0, i) + line.count("\x02", 0, i)
            found = MARK_RE.match(source, at)
            name, arg, text = found.groups()
            toks.append(Tok("mark", name or "text", pos=i,
                            n=len(found.group()), extra=arg or text or ""))
            i = m.end()
            continue
        if c == "{":                    # alternate changes
            j = line.find("}", i + 1)
            unclosed = j < 0
            if unclosed:
                j = n
            toks.append(Tok("alternate", line[i + 1:j], pos=i,
                            extra="unclosed" if unclosed else None))
            i = j + 1
            continue
        if c == "}":
            toks.append(Tok("alternate", pos=i, extra="stray"))
            i += 1
            continue
        if c == "(" and (i == 0 or line[i - 1].isspace()):
            toks.append(Tok("group_open", pos=i))
            depth += 1
            i += 1
            continue
        if c == ")" and (depth > 0 or _is_group_close(line, i)):
            depth = max(0, depth - 1)
            j = i + 1
            times = None
            count_at = 0
            m = _REPEAT_TIMES_RE.match(line[j:])
            if m:
                times = re.sub(r"\s+", "", m.group(0)).lower()
                k = j
                while k < n and line[k].isspace():
                    k += 1
                count_at = k - i
                j += m.end()
            toks.append(Tok("group_close", extra=times, pos=i, n=count_at))
            i = j
            continue
        if c == "%":
            j = i
            while j < n and line[j] == "%":
                j += 1
            count = j - i
            m = re.match(r"^(\d+)", line[j:])
            if m:
                # '%1' / '%2' / '%4': reprint the preceding n bars
                toks.append(Tok("reprint", n=int(m.group(1)), pos=i))
                i = j + m.end()
            else:
                toks.append(Tok("simile", n=count, extra=count, pos=i))
                i = j
            continue
        if c == "|":
            j = i
            while j < n and line[j] == "|":
                j += 1
            toks.append(Tok("barline", n=j - i, pos=i))
            i = j
            continue
        if c in "\x01\x02":
            i += 1
            times = None
            m = _REPEAT_TIMES_RE.match(line[i:])
            if m:
                times = re.sub(r"\s+", "", m.group(0)).lower()
                i += m.end()
            toks.append(Tok("group_open" if c == "\x01" else "group_close",
                            extra="|:" if c == "\x01" else times, pos=i))
            continue
        if c == "#":
            m = _HEX_RE.match(line[i:])
            if m and toks and toks[-1].kind == "color":
                toks.append(Tok("hexcolor", m.group(1), pos=i))
                i += m.end()
            else:
                # a ``#`` that is not right after a colour marker starts a
                # comment line: the rest of the physical line is ignored
                break
            continue
        m = _TS_RE.match(line[i:])
        if m and (i == 0 or line[i - 1].isspace()
                  or (toks and toks[-1].kind == "group_open")):
            toks.append(Tok("timesig", m.group(1), pos=i))
            i += m.end()
            continue
        m = _VOLTA_RE.match(line[i:])
        if m:
            toks.append(Tok("volta", m.group(1), pos=i))
            i += m.end()
            continue
        m = _COLOR_RE.match(line[i:])
        if m and (i + 2 >= n or line[i + 2].isspace() or line[i + 2] == "#"):
            perma = m.group(1) == "P"
            toks.append(Tok("color", m.group(2), n=1 if perma else 0, pos=i))
            i += m.end()
            continue
        # a word
        j = i
        while j < n:
            ch = line[j]
            if ch == "(" and j > i:
                m = _PAREN_RE.match(line, j)
                if m:               # ``C(add9)``: part of the chord
                    j = m.end()
                    continue
            if ch.isspace() or ch in _STRUCT_CHARS:
                break
            # ``Dm7_!p G7``: a mark for the second half of a split bar
            if ch == "!" and line[j - 1] == "_" and MARK_RE.match(line, j):
                break
            if ch == ")" and (depth > 0 or _is_group_close(line, j)):
                break
            if ch == "(" and j > i and line[j - 1].isspace():
                break
            j += 1
        if j == i:
            j = i + 1
        word = line[i:j]
        i = j
        toks.append(Tok("word", word, pos=i - len(word)))
    # each ``|:`` / ``:|`` was two columns wide: keep source positions right
    marks = [k for k, c in enumerate(line) if c in "\x01\x02"]
    if marks:
        for tok in toks:
            tok.pos += sum(k < tok.pos for k in marks)
    return toks, depth


# --------------------------------------------------------------------------
# Word classification
# --------------------------------------------------------------------------


#: words a typo could plausibly have meant (used for "did you mean" hints)
_DID_YOU_MEAN = frozenset(
    [w for w in ("TAB", "RULER", "SOLID", "DASHED", "DOTTED", "NC", "N.C.",
                 "diamond", "fermata", "fine", "segno", "coda", "D.C.", "D.S.",
                 "to coda")]
    + [root + suffix
       for root in ("C", "D", "E", "F", "G", "A", "B", "Bb", "Eb", "F#", "Ab")
       for suffix in ("", "m", "7", "m7", "maj7", "M7", "maj9", "9", "11", "13",
                      "6", "m6", "dim", "dim7", "m7b5", "aug", "sus4", "sus2",
                      "add9", "5", "m9", "/G", "/E", "/F#")])


def did_you_mean(token: str) -> Optional[str]:
    """Closest known token, if the typo is close enough to be worth a hint."""
    word = token.strip()
    if len(word) < 3:
        return None
    matches = difflib.get_close_matches(word, _DID_YOU_MEAN, n=1, cutoff=0.8)
    return matches[0] if matches else None


def classify_word(word: str) -> Tok:
    w = word
    if w == "X" or set(w) == {"X"}:
        return Tok("indent", w)
    if w in ("<>",):
        return Tok("diamond", w)
    if w == "." or w == ".." or w == "...":
        return Tok("dots", w)
    if w.lower() == "diamond":
        return Tok("diamond", w)
    if w.lower() == "fermata":
        return Tok("fermata", w)
    if re.fullmatch(r"R(?:[2-9]|[1-9]\d{1,2})", w):
        return Tok("multirest", w)          # capital R only: ``r8`` is a rest
    if re.fullmatch(r"r(?:16|[1248])\.?", w, re.I):
        return Tok("rest", w.lower())
    m = re.fullmatch(r"TAB(\d*)", w, re.I)
    if m:
        return Tok("tabrow", w, n=int(m.group(1)) if m.group(1) else 6)
    m = re.fullmatch(r"(?:(SOLID|DASHED|DOTTED|RULER))(\d*)", w, re.I)
    if m:
        kind = (m.group(1) or "ruler").upper()
        return Tok("ruler", kind, n=int(m.group(2)) if m.group(2) else 1,
                   extra=w)
    if w in _NAV_TEXT:
        return Tok("nav", _NAV_TEXT[w])
    if w.lower() in _NAV_WORDS:
        return Tok("nav", w)
    if w in _SIMPLE_WORDS:
        return Tok("nav_sym", w)
    return Tok("chordword", w)


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------


_PAREN_RE = re.compile(PAREN_PATTERN)

#: longest chord spelling we bother to try (real chords are far shorter).
#: Without this cap the greedy longest-match scan is cubic on long tokens.
_MAX_CHORD_LEN = 40

#: a whole whitespace token longer than this is truncated (with a warning):
#: pasted blobs must not turn into thousands of bars.
_MAX_TOKEN_LEN = 256


def _scan_word(word: str, german: bool = False) -> tuple[list[tuple], int]:
    """Scan one whitespace-separated token into an event stream.

    Mirrors the reference behaviour: chords are parsed greedily from the
    current position (``Cmaj7``, ``f`` -> minor); after a chord the scan
    continues directly at the next character (``bar`` -> Bm, Am; ``hello``
    -> Hm, Em) and *stops* at the first character that cannot start another
    chord (``xfoo`` -> nothing at all).  ``_`` glues two chords into the same
    bar; ``<``/``<<`` push the next chord; ``(``/``)`` open/close repeat
    groups; ``[``/``]`` add visible parentheses; ``<>`` adds a diamond.

    Returns ``(events, consumed)`` where ``consumed`` is the number of
    characters actually interpreted (the caller warns about the remainder).

    Events: ``("chord", Chord, join_next)`` | ``("push", n)`` |
    ``("open",)`` | ``("close", times)`` | ``("open_box",)`` |
    ``("close_box",)`` | ``("diamond",)`` | ``("tie",)``.
    """
    out: list[tuple] = []
    i, n = 0, len(word)

    def join_last() -> None:
        for k in range(len(out) - 1, -1, -1):
            if out[k][0] in _CONTENT:
                out[k] = (out[k][0], out[k][1], True, out[k][3], out[k][4])
                return

    while i < n:
        c = word[i]
        if c == "_":
            join_last()
            i += 1
            continue
        if c == ",":
            # a stroke: a "/" beat slot in the same bar as what precedes it
            # and what follows it directly (``A,B`` = A / B)
            join_last()
            out.append(("stroke", "/", False, i, 1))
            i += 1
            continue
        if i and word[i - 1] == ",":
            join_last()
        rest_match = _REST_RE.match(word, i)
        if rest_match and (i == 0 or (
                out and out[-1][0] in _CONTENT and out[-1][2])):
            kind = rest_match.group(0).lower()
            out.append(("rest", kind, False, i, len(kind)))
            i += len(kind)
            continue
        if word.startswith("<>", i):
            out.append(("diamond", i))
            i += 2
            continue
        if c == "^" and out:
            out.append(("tie", i))
            i += 1
            continue
        if c == "<":
            start = i
            j = i
            while j < n and word[j] == "<":
                j += 1
            out.append(("push", j - i, start))
            i = j
            continue
        if c == "(":
            out.append(("open", i))
            i += 1
            continue
        if c == ")":
            start = i
            i += 1
            times = None
            count_at = 0
            m = _REPEAT_TIMES_RE.match(word[i:])
            if m:
                times = re.sub(r"\s+", "", m.group(0)).lower()
                k = i
                while k < n and word[k].isspace():
                    k += 1
                count_at = k
                i += m.end()
            out.append(("close", times, start, count_at))
            continue
        if c == "[":
            out.append(("open_box", i))
            i += 1
            continue
        if c == "]":
            out.append(("close_box", i))
            i += 1
            continue
        hit = None
        start = i
        for L in range(min(n - i, _MAX_CHORD_LEN), 0, -1):
            ch = parse_chord(word[i:i + L], german)
            # ``Bo`` is diminished, the ``o`` of ``Bolero`` is not
            if ch is not None and not (word[i + L - 1] == "o"
                                       and word[i + L:i + L + 1].islower()):
                hit = (ch, L)
                break
        if hit is None:
            break
        # the trailing offsets are used by the editor tokenizer and the
        # source-map metadata; the parser only reads ``ev[1]``/``ev[2]``.
        ch, length = hit
        marks = len(word[i + length:]) - len(word[i + length:].lstrip("'"))
        if marks:
            ch = replace(ch, marks=marks)
            length += marks
        out.append(("chord", ch, False, start, length))
        i += length
        if word.startswith("._", i):
            # ``D._G``: a diagram dot on a split part
            out.append(("dot", i))
            i += 1
    return out, i


#: event kinds that occupy a beat slot in a bar
_CONTENT = ("chord", "rest", "stroke")
_REST_RE = re.compile(r"r(?:16|[1248])\.?(?=[_,]|$)", re.I)


# --------------------------------------------------------------------------
# Pasted songs: section headings and unmarked lyric lines (SPEC 1.0)
# --------------------------------------------------------------------------

_SECTION_NAME = (r"(?:verse|chorus|pre[ -]?chorus|bridge|intro|outro|tag|interlude"
                 r"|solo|refrain|instrumental|ending)(?:\s*\d+)?")
_SECTION_LINE_RE = re.compile(
    r"^(?:\[\s*(%s)\s*\]|(%s)\s*:)$" % (_SECTION_NAME, _SECTION_NAME), re.I)
#: ``|`` ``_`` ``%`` quotes, ``!marks`` and repeat counts only occur in charts
_CHART_SYNTAX_RE = re.compile(
    r'[|_%"]|(?<!\w)(?:x\d+|\d+x)(?!\w)|(?<![^\s(])![<>a-z]', re.I)
_COMMENT_RE = re.compile(r"(?:^|\s)#(?![0-9a-fA-F]{3}).*")
#: letters only, with inner apostrophes, hyphens and dots
_PROSE_WORD_RE = re.compile(
    r"^['\u2019]?[^\W\d_]+(?:['\u2019.\-]+[^\W\d_]+)*['\u2019]?$")
#: a chord or a mistyped one (``Amm``, ``Gmaj8``), or a Nashville number
_CHORDISH_RE = re.compile(
    r"^(?:[A-H](?:maj|min|mi|dim|aug|sus|add|alt|[mMj#b\u266f\u266d+\-\u00b0"
    r"\u00f8\u25b3/*?()]|\d)*|[#b]?[1-7](?:maj|m|-)?7?)$")
#: chords that are also everyday words: no evidence of a chord line
_WORD_CHORDS = {"A", "Am", "am", "Do", "do", "Add", "add", "Dim", "dim"}


def _word_evidence(word: str, german: bool) -> str:
    """``"prose"``, ``"chord"`` (strong evidence), ``"clean"`` or ``""``."""
    if word == "a" or not any(c.isalnum() for c in word):
        return ""                       # the article or A minor: undecidable
    core = _strip_decorations(word)[0].lstrip("(").rstrip("!;:\u2026")
    if re.match(r"X+[A-H]", core):
        core = core.lstrip("X")
    if core.count(")") > core.count("("):
        core = core.rstrip(")")
    core = core.strip("[]")
    if not core or classify_word(core).kind != "chordword":
        return "clean"
    clean = parse_chord(core, german) is not None
    if not clean:
        # glued chords (``CG``, ``AmF``) have capital roots; ``cafe`` does not
        events, used = _scan_word(core, german)
        chords = [e for e in events if e[0] == "chord"]
        clean = (used == len(core) and bool(chords)
                 and all(core[e[3]].isupper() for e in chords))
    if clean or _CHORDISH_RE.match(core):
        return "clean" if core in _WORD_CHORDS else "chord"
    return "prose" if _PROSE_WORD_RE.match(core.strip(",.?")) else "clean"


def line_kind(line: str, german: bool = False) -> tuple[str, str]:
    """What an unprefixed, stripped line outside a repeat group is.

    ``("strum", "")`` for a ``STRUM D U ...`` pattern,

    ``("section", name)`` for ``[Chorus]`` / ``Verse 2:``, ``("lyrics", "")``
    for obvious prose, else ``("chords", "")``.  Conservative: hiding a real
    chord line is worse than missing a lyric line.
    """
    heading = _SECTION_LINE_RE.match(line)
    if heading:
        name = heading.group(1) or heading.group(2)
        return "section", " ".join(name.split())
    if strum.scan(line):
        return "strum", ""
    code = _COMMENT_RE.sub("", line)
    if not _CHART_SYNTAX_RE.search(code):
        found = [_word_evidence(w, german)
                 for w in _collapse_nav(code).split()]
        prose = found.count("prose")
        clean = found.count("chord") + found.count("clean")
        if found.count("chord") < 2 and prose >= 2 and prose >= 2 * clean:
            return "lyrics", ""
    return "chords", ""


def _diagram_shape(tok: str):
    """``x32010`` / ``35343xt4132x`` -> ``(frets, fingering)``, else None.

    Frets: ``0-9``, ``a-f`` (10-15), ``x`` muted, any case.  A token of 8, 10
    or 12 characters whose second half is a fingering (``0-4``, ``t``, ``x``)
    is split in two.  A token that reads as a chord (``Cadd9``) is a name.
    """
    frets = r"[0-9a-fA-FxX]+"
    if len(tok) < 4 or not re.search(r"[0-9xX]", tok) \
            or parse_chord(tok) is not None:
        return None
    half = len(tok) // 2
    if len(tok) in (8, 10, 12) and re.fullmatch(frets, tok[:half]) \
            and re.fullmatch(r"[0-4tTxX]+", tok[half:]):
        return tok[:half], tok[half:]
    if re.fullmatch(frets, tok):
        return tok, None
    return None


#: style letters before a text or title prefix: ``b- i= bu: r;`` (SPEC 1.5)
STYLE_RE = re.compile(r"^([biur]{1,4})(?=[-=:;])")
#: a float marker: ``<``/``>``, optional style letters, optional ``-=:``
FLOAT_RE = re.compile(r"^([<>])(?:([biur]{0,4})([-=:])|(?=\s|$))")


def text_columns(body: str) -> tuple[list[str], list[int]]:
    """Positional columns of a text body and their 0-based starts.

    Columns are separated by two or more spaces.  Leading spaces select the
    first column (SPEC 1.3): two or more leave column 1 empty, five or more
    leave columns 1 and 2 empty.
    """
    lead = len(body) - len(body.lstrip())
    cols = [""] * (2 if lead >= 5 else 1 if lead >= 2 else 0)
    starts = [lead] * len(cols)
    for m in re.finditer(r"\S+(?:\s\S+)*", body):
        cols.append(m.group())
        starts.append(m.start())
    return cols, starts


def _attach_floats(row: ChordRow, floats: list) -> None:
    """Attach pending ``(side, text, boxed, style, delimiter, line)`` floats."""
    for side, txt, boxed, style, delimiter, line in floats:
        row.delimiter = row.delimiter or delimiter
        if side == "left" and row.float_left is None:
            row.float_left, row.float_left_boxed = txt, boxed
            row.float_left_style, row.float_left_line = style, line
        elif side == "right" and row.float_right is None:
            row.float_right, row.float_right_boxed = txt, boxed
            row.float_right_style, row.float_right_line = style, line


class Parser:
    def __init__(self, german: bool = False):
        self.german = german
        self.doc = Document()
        self._group_stack: list[int] = []
        self._group_id = 0
        self._volta_counter = 0
        self._bar_history: list[Bar] = []
        #: volta state that (deliberately) survives line breaks: value = label
        #: text, group = id, last_bar = last bar created while it was active
        self._volta_state: dict = {"value": None, "group": 0, "last_bar": None}
        #: bookkeeping for unbalanced constructs (Tier 1.3)
        self._open_positions: list[tuple] = []   # (line, col, n_bars) of '('
        self._group_depth = 0
        self._box_open_pos: Optional[tuple] = None
        self._box_pending = False        # next chord takes the '('
        self._box_last: Optional[Item] = None    # ']' goes after it
        self._volta_active = False
        self._volta_has_close = False
        self._volta_pos: Optional[tuple] = None
        #: a time signature at the end of a line applies to the next bar,
        #: which may live on a following line
        self._pending_timesig: Optional[str] = None
        #: marks of a line without chords wait for the next one
        self._pending_marks: list[Mark] = []
        #: the colour of the last ``P1``..``P9``, kept until changed or ``P0``
        self._color: Optional[tuple[str, bool]] = None

    # -- helpers ----------------------------------------------------------
    def warn(self, msg: str, line: int = 0, col: int = 0, *,
             end_line: int = 0, end_col: int = 0, code: str = "",
             severity: str = "warning", fix: Optional[dict] = None):
        self.doc.warnings.append(Warning(
            line=line, col=col, message=msg, severity=severity, code=code,
            end_line=end_line, end_col=end_col, fix=fix))

    @staticmethod
    def _indent_of(raw: str) -> int:
        """Number of leading whitespace *characters* (a tab counts as one)."""
        return len(raw) - len(raw.lstrip())

    def _reset_volta(self):
        """A section break ends any open volta."""
        self._volta_state["value"] = None
        self._volta_state["last_bar"] = None
        self._volta_active = False

    def _end_box(self):
        """A section break ends an unclosed '['."""
        if self._box_open_pos is not None:
            self.warn("unclosed '[' bracket", *self._box_open_pos)
        self._box_open_pos = self._box_last = None
        self._box_pending = False

    def _warn_repeat_times(self, times: Optional[str], line: int,
                           col: int) -> Optional[str]:
        """Validate a ``xN`` repeat label; returns the label or ``None``."""
        if not times:
            return times
        digits = re.sub(r"\D", "", times)
        if not digits:
            self.warn(f"invalid repeat count {times!r}", line, col)
            return None
        n = int(digits)
        if n <= 0:
            self.warn("repeat count 0 has no effect; ignored", line, col)
            return None
        if n > 99:
            self.warn(f"repeat count {n} looks wrong", line, col)
        return times

    def _warn_open_quote(self, toks: list, raw: str, line: int) -> None:
        if any(t.kind == "annotation" and t.extra == "unclosed" for t in toks):
            self.warn('missing closing quote: everything after this " is '
                      'read as a note, not as chords', line,
                      raw.rfind('"') + 1)

    def _open_group(self, line: int, col0: int, token: str = "(") -> None:
        # two levels (a nested or adjacent group) are supported and render as
        # separate repeat spans; deeper nesting is flattened.
        if self._volta_active and self._volta_has_close:
            self._reset_volta()         # an ending that has had its ``:|``
        if self._group_depth >= 2:
            self.warn("deeply nested repeat groups are flattened", line,
                      col0 + 1)
        self._group_depth += 1
        self._open_positions.append((line, col0 + 1, len(self._bar_history),
                                     token))

    def _close_group(self, line: int, col0: int) -> None:
        if self._open_positions:
            off_line, off_col, nbars, _tok = self._open_positions.pop()
            self._group_depth = max(0, self._group_depth - 1)
            if len(self._bar_history) == nbars:
                self.warn("empty repeat group", off_line, off_col)
        else:
            self._group_depth = 0
            self.warn("unmatched ')'", line, col0 + 1)

    def parse(self, text: str) -> Document:
        # one line ending: ``\r\r\n`` (chordsheet exports) is one line
        text = re.sub(r"\r+\n|\r", "\n", text)
        self.doc.line_spans = {
            n: (1, len(line) + 1)
            for n, line in enumerate(text.splitlines(), 1)
        }
        meta, body, line_offset, locations, front_warnings = \
            split_front_matter(text)
        self.doc.warnings.extend(front_warnings)
        self.doc.title = meta.get("title", "")
        self.doc.artist = meta.get("artist", "")
        self.doc.tags = meta.get("tags", "")
        self.doc.kicker = meta.get("kicker", "")
        self.doc.key = meta.get("key") or None
        self.doc.time_signature = (meta.get("time_signature")
                                   or meta.get("time") or None)
        self.doc.tempo = meta.get("tempo") or None
        self.doc.feel = meta.get("feel", "")
        self.doc.duration = meta.get("duration", "")
        if self.doc.duration and not parse_duration(self.doc.duration):
            self.warn(f"invalid duration {self.doc.duration!r}; expected "
                      "minutes:seconds, like 3:45",
                      *locations.get("duration", (1, 1)))
        self.doc.url = meta.get("url", "")
        self.doc.date = meta.get("date", "")
        self.doc.copyright = meta.get("copyright", "")
        self.doc.ccli = meta.get("ccli", "")
        self.doc.lyrics = meta.get("lyrics", "")
        self.doc.map = meta.get("map", "")
        self.doc.map_line = locations.get("map", (0, 0))[0]
        self.doc.layout, problems = read_layout(meta)
        for key, message in problems:
            self.warn(message, *locations[key])
        if "capo" in meta:
            line, col = locations.get("capo", (1, 1))
            try:
                capo = int(meta["capo"])
            except ValueError:
                self.warn(f"invalid capo {meta['capo']!r}; expected a "
                          "non-negative integer", line, col)
            else:
                if capo < 0:
                    self.warn("capo cannot be negative", line, col)
                else:
                    self.doc.capo = capo
        if meta.get("start"):
            if start_midi(meta["start"]) is None:
                self.warn(f"invalid starting note {meta['start']!r}; expected "
                          "a note such as E4 or Bb3",
                          *locations["start"])
            else:
                self.doc.start = meta["start"]
        self.doc.source = body

        lines = body.splitlines()
        # join chord lines that leave a repeat group open
        i = 0
        pending_floats: list[tuple[str, str]] = []
        pending_key: Optional[str] = None
        while i < len(lines):
            raw = lines[i]
            lineno = i + 1 + line_offset
            i += 1
            stripped = raw.strip()
            if not stripped:
                last = self.doc.blocks[-1] if self.doc.blocks else None
                if isinstance(last, LyricLine) or (
                        isinstance(last, TextLine) and not last.blank
                        and not last.block):
                    self.doc.blocks.append(TextLine(blank=True, gap=True,
                                                    line=lineno))
                continue
            first = stripped[0]
            if first == "#":
                continue
            if first == "@":        # reprint an earlier section
                from .recall import recall
                self._end_box()
                blocks = recall(self, stripped, lineno, self._indent_of(raw))
                keyed = next((b for b in blocks if isinstance(b, LyricLine)
                              or isinstance(b, ChordRow) and b.bars), None)
                if keyed is not None:
                    keyed.key, pending_key = pending_key or keyed.key, None
                row = next((b for b in blocks
                            if isinstance(b, ChordRow) and b.bars), None)
                if row is not None:
                    _attach_floats(row, pending_floats)
                    pending_floats = []
                    # marks waiting for a chord start with the reprint
                    it = next((b.items[0] for b in row.bars if b.items), None)
                    if it is not None:
                        it.marks = self._pending_marks + it.marks
                        self._pending_marks = []
                self.doc.blocks.extend(blocks)
                continue
            if stripped.startswith("//"):
                self._parse_diagram_def(stripped, lineno, self._indent_of(raw))
                continue
            if first == "+" and not re.match(r"^\+\s*\d", stripped):
                label = stripped[1:].strip()
                self._reset_volta()
                self._end_box()
                if label:
                    body = stripped[1:]
                    if label.startswith("="):
                        body = label[1:]
                    self.doc.blocks.append(PageBreak(title=label,
                                                     delimiter=label.startswith("="),
                                                     line=lineno))
                    self.doc.blocks.append(self._section(
                        body, True, "", lineno,
                        self._indent_of(raw) + len(stripped) - len(body)))
                else:
                    self.doc.blocks.append(PageBreak(line=lineno))
                continue
            if stripped.startswith("<<<"):
                # free-text block: verbatim lines up to ``>>>`` (or the end)
                i = self._parse_block(stripped[3:], lines, i, line_offset)
                continue
            if stripped == "X":
                # ``X`` alone: an empty row of chord-row height (no bars)
                self.doc.blocks.append(TabRow(lines=0, line=lineno))
                continue
            if first == "~":
                self._parse_lyric(stripped, lineno, self._indent_of(raw))
                if stripped != "~":
                    self.doc.blocks[-1].key, pending_key = pending_key, None
                continue
            style_m = STYLE_RE.match(stripped)
            if style_m or first in "-;:=":
                style = style_m.group(1) if style_m else ""
                if stripped[len(style)] in ":=":
                    self._reset_volta()
                    self._end_box()
                self._parse_text_line(stripped[len(style):], lineno,
                                      self._indent_of(raw) + len(style),
                                      style)
                continue
            float_m = FLOAT_RE.match(stripped)
            if float_m:
                # ``<- <= <: < `` (and ``>`` forms), optionally styled
                # (``<b=``); ``<Chord`` is a push, not a float.
                side = "left" if first == "<" else "right"
                boxed = float_m.group(3) in ("=", ":")
                if float_m.group(3) == "=":
                    self._end_box()
                pending_floats.append((side, stripped[float_m.end():].strip(),
                                       boxed, float_m.group(2) or "",
                                       float_m.group(3) == "=", lineno))
                continue
            key_line = re.fullmatch(r"\[\s*([A-H][#b]?(?:m|-)?)\s*\]",
                                    stripped)
            if key_line:
                # ``[A]`` alone: key change for the rows that follow (NNS)
                pending_key, key_at = key_line.group(1), lineno
                continue
            indent = self._indent_of(raw)
            kind, name = line_kind(stripped, self.german)
            if kind == "section":
                self._reset_volta()
                self._end_box()
                self.doc.blocks.append(
                    self._section(name, False, "", lineno, indent))
                continue
            if kind == "strum":
                self._parse_strum(stripped, lineno, indent)
                continue
            if kind == "lyrics":
                self.warn("read as lyrics; start the line with - to say so",
                          lineno, indent + 1,
                          end_col=indent + len(stripped) + 1)
                self._parse_text_line("- " + stripped, lineno, indent - 2)
                continue
            # chord line (possibly continuing over the next lines)
            toks, depth = scan_chord_line(stripped)
            self._warn_open_quote(toks, raw, lineno)
            for tk in toks:                     # absolute 0-based columns
                tk.pos += indent
            inside: list = []       # ``~`` and STRUM lines between the rows
            while depth > 0 and i < len(lines):
                raw_nxt = lines[i]
                nxt = raw_nxt.strip()
                i += 1
                if not nxt or nxt[0] == "#":
                    continue
                if nxt[0] == "~" or strum.scan(nxt):
                    parse_one = (self._parse_lyric if nxt[0] == "~"
                                 else self._parse_strum)
                    parse_one(nxt, i + line_offset, self._indent_of(raw_nxt))
                    inside.append(self.doc.blocks.pop())
                    continue
                more, depth = scan_chord_line(nxt, depth)
                self._warn_open_quote(more, raw_nxt, i + line_offset)
                for tk in more:
                    tk.pos += self._indent_of(raw_nxt)
                    tk.line = i + line_offset
                toks.append(Tok("rowbreak", n=i + line_offset))
                toks.extend(more)
            rows = self._build_rows(toks, lineno)
            if rows and isinstance(rows[0], Marker):
                last = None
                for b in reversed(self.doc.blocks):
                    if isinstance(b, ChordRow) and b.bars:
                        last = b
                        break
                if last is not None:
                    _add_end_marker(last.bars[-1], rows[0].text, "nav")
                    continue
                rows = [TextLine(columns=[rows[0].text], line=lineno)]
            for r in rows:
                while inside and inside[0].line < r.line:
                    self.doc.blocks.append(inside.pop(0))
                if pending_key and isinstance(r, ChordRow) and r.bars:
                    r.key, r.key_line, pending_key = pending_key, key_at, None
                # floats wait for the next chord row (TAB, ruler and text
                # blocks cannot carry them)
                if pending_floats and isinstance(r, ChordRow):
                    _attach_floats(r, pending_floats)
                    pending_floats = []
                self.doc.blocks.append(r)
            self.doc.blocks.extend(inside)
        if pending_floats:
            # floats with no chord row after them: they still render at the
            # position the next row would have (no bar lines are drawn)
            row = ChordRow(line=len(lines) + line_offset)
            _attach_floats(row, pending_floats)
            self.doc.blocks.append(row)
        last = next((b for b in reversed(self._bar_history) if b.items), None)
        if last is not None:            # marks after the last chord of all
            for mark in self._pending_marks:
                mark.after = True
                last.items[-1].marks.append(mark)
        settle_spans(self.doc.blocks, self.warn)
        check_rhythm(self.doc, self.warn)
        # unbalanced constructs (Tier 1.3): warn, but the chart still renders
        if self._open_positions:
            line, col, _n, tok = self._open_positions[0]
            self.warn(f"unclosed repeat group '{tok}'", line, col)
        self._end_box()
        if self._volta_active and not self._volta_has_close \
                and self._volta_pos is not None:
            line, col = self._volta_pos
            self.warn("volta marking without a repeat", line, col)
        return self.doc

    # -- diagram definitions ---------------------------------------------
    def _parse_diagram_def(self, s: str, lineno: int, base_col: int = 0):
        m = re.match(r"^(/{2,5})\s*(.*)$", s)
        if not m:
            return
        slashes, rest = m.group(1), m.group(2).strip()
        if rest.lower().startswith("def"):
            rest = rest[3:].strip()
        if not rest:
            return
        n = len(slashes)
        scope = "chart" if n <= 3 else "from"
        entries: list = []
        for tok in rest.split():
            shape = _diagram_shape(tok)
            if shape and entries and entries[-1][1] is None:
                name = entries[-1][0]
                d = DiagramDef(chord=name, frets=shape[0], fingering=shape[1],
                               scope=scope, line=lineno)
                self.doc.diagrams.setdefault(name, []).append(d)
                entries[-1] = (name, d)
            elif not shape:
                entries.append((tok, None))
        if not entries:
            self.warn(f"invalid chord diagram definition: {rest}", lineno,
                      base_col + 1)
            return
        if n in (2, 4):
            self.doc.blocks.append(DiagramLine(entries=entries, line=lineno))

    def _parse_lyric(self, s: str, lineno: int, indent: int):
        if s == "~":
            self.doc.blocks.append(TextLine(blank=True, line=lineno))
            return
        block = parse_lyric_line(s[1:], lineno, indent + 1, self.german,
                                 self.warn)
        block.color = self._color[0] if self._color else None
        self.doc.blocks.append(block)

    def _parse_strum(self, s: str, lineno: int, indent: int):
        block = strum.Strum(line=lineno)
        for start, word, ok in strum.scan(s):
            if ok:
                block.strokes.append(strum.stroke(word))
            else:
                self.warn(f"dropped unknown token '{word}'; strokes are "
                          "D U x - and > for an accent", lineno,
                          indent + start + 1)
        self.doc.blocks.append(block)

    # -- text lines --------------------------------------------------------
    def _columns(self, body: str, lineno: int, body_col: int) -> list[str]:
        """Positional columns of ``body``; a fourth one merges into the third."""
        cols, starts = text_columns(body)
        if len(cols) > 3:                       # spec: at most three columns
            self.warn("more than three text columns; extra columns merged",
                      lineno, body_col + starts[3] + 1)
            cols = cols[:2] + [" ".join(cols[2:])]
        return cols

    def _section(self, body: str, delimiter: bool, style: str, lineno: int,
                 body_col: int) -> SectionTitle:
        """A ``:``/``=``/``+`` title: the box is the first non-empty column."""
        cols = self._columns(body, lineno, body_col)
        box = next((k for k, c in enumerate(cols) if c), 0)
        return SectionTitle(text=cols[box] if cols else "", columns=cols,
                            box=box, delimiter=delimiter, line=lineno,
                            style=style,
                            color=self._color[0] if self._color else None)

    def _parse_block(self, first: str, lines: list[str], i: int,
                     line_offset: int) -> int:
        """A ``<<<`` free-text block; returns the index after ``>>>``."""
        body = [(first.strip(), i + line_offset)] if first.strip() else []
        while i < len(lines):
            raw = lines[i]
            i += 1
            if raw.strip().startswith(">>>"):
                break
            body.append((raw, i + line_offset))
        for raw, lineno in body:
            text = raw.rstrip()
            self.doc.blocks.append(TextLine(
                columns=[text] if text else [], literal=True, block=True,
                blank=not text.strip(), line=lineno))
        return i

    def _parse_text_line(self, s: str, lineno: int, base_col: int = 0,
                         style: str = ""):
        kind = s[0]
        body = s[1:]
        if kind == ":" or kind == "=":
            self.doc.blocks.append(self._section(
                body, kind == "=", style, lineno, base_col + 1))
            return
        if kind == ";":
            self.doc.blocks.append(TextLine(columns=[body.strip("\n")],
                                            literal=True, line=lineno,
                                            style=style))
            return
        # '-' text line
        if not body.strip():
            self.doc.blocks.append(TextLine(columns=[], blank=True, line=lineno))
            return
        self.doc.blocks.append(TextLine(
            columns=self._columns(body, lineno, base_col + 1), line=lineno,
            style=style))

    def _build_rows(self, toks: list[Tok], lineno: int) -> list:
        """Build rows (and TAB/ruler blocks) for one logical chord line."""
        return _RowBuilder(self, lineno).build(toks)


def _strip_decorations(word: str) -> tuple[str, int, bool, bool, int]:
    """Split ``<<C^.,,`` into ``(word, strokes, tie, show_diagram, push)``."""
    strokes = 0
    while word.endswith(","):
        strokes += 1
        word = word[:-1]
    tie = word.endswith("^")
    if tie:
        word = word[:-1]
    show_diagram = False
    dotm = re.search(r"\.+$", word)
    if dotm and not re.match(r"^(nc|N\.C\.)$", word, re.I):
        if re.search(r"(^|_)r(16|[1248])\.+$", word, re.I):
            word = word[:dotm.start() + 1]      # a dotted rest keeps its dot
        else:
            show_diagram = True
            word = word[:dotm.start()]
    push = 0
    while word.startswith("<") and not word.startswith("<>"):
        push += 1
        word = word[1:]
    if word.startswith("<>"):
        push = 0
    return word, strokes, tie, show_diagram, push


class _RowBuilder:
    """Turns the tokens of one logical chord line into rows and blocks.

    Repeat groups, voltas, boxes, the bar history and a trailing time
    signature carry across lines, so they live on the :class:`Parser`.
    Each token kind is handled by the ``_on_<kind>`` method of that name.
    """

    def __init__(self, parser: Parser, lineno: int) -> None:
        self.p = parser
        self.lineno = lineno
        self.out: list = []
        self.rows: list[ChordRow] = []
        self.row = ChordRow(line=lineno)
        self.all_bars: list[Bar] = []
        self.cur: Optional[Bar] = None
        self.last_bar: Optional[Bar] = None
        self.last_item: Optional[Item] = None
        self.join_open = False
        self.pending_push = 0
        self.indent = 0
        self.open_double = False
        self.group_pending = False
        self.pending_color = parser._color
        self.pending_marker: list[str] = []
        self.pending_alternate: list = []     # ``{..}`` before its bar
        self.pending_ts: Optional[str] = parser._pending_timesig
        parser._pending_timesig = None
        self.pending_marks: list[Mark] = parser._pending_marks
        parser._pending_marks = []
        self.ts_inside = False
        self.volta = parser._volta_state

    @property
    def bars(self) -> list[Bar]:
        return self.row.bars

    def build(self, toks: list[Tok]) -> list:
        prev = ""
        for t in toks:
            prev, after = t.kind, prev
            if t.kind == "word":
                # only the word right after a marker can name its colour
                if after == "color" and self._css_colour(t):
                    continue
                classified = classify_word(t.value)
                classified.pos = t.pos
                t = classified
            handler = getattr(self, "_on_" + t.kind, None)
            if handler is not None:
                handler(t)
        self._flush_row()
        self.out.extend(self.rows)
        if self.pending_marker and not self.out:
            self.out.append(Marker(text=" ".join(self.pending_marker),
                                   line=self.lineno))
        if self.pending_alternate:
            # ``{..}`` on a line of its own belongs to the bar before it
            if self.p._bar_history:
                self._take_alternate(self.p._bar_history[-1])
            else:
                self.p.warn("alternate changes with no bar to go above",
                            self.lineno, 1)
        # a trailing signature waits for the next chord line
        self.p._pending_timesig = self.pending_ts
        self.p._pending_marks = self.pending_marks
        return self.out

    # -- bars, rows and spans ----------------------------------------------
    def _last_bar(self) -> Optional[Bar]:
        return self.cur if self.cur is not None else (
            self.bars[-1] if self.bars else None)

    @staticmethod
    def _touch_bar(bb: Optional[Bar], it: Item) -> None:
        if bb is None:
            return
        bb.col_start = min(bb.col_start or it.col_start, it.col_start)
        bb.col_end = max(bb.col_end, it.col_end)

    def _set_span(self, it: Item, start: int, end: int,
                  bar: Optional[Bar] = None) -> None:
        """Record a 1-based source span on an item and its bar."""
        it.col_start = max(1, start)
        it.col_end = max(it.col_start + 1, end)
        self._touch_bar(bar if bar is not None else self._last_bar(), it)

    def _extend_span(self, it: Item, start: int, end: int) -> None:
        it.col_start = min(it.col_start or start, start) if it.col_start \
            else max(1, start)
        it.col_end = max(it.col_end, end)
        self._touch_bar(self._last_bar(), it)

    def _make_bar(self) -> Bar:
        b = Bar(indent=self.indent, line=self.lineno)
        self.indent = 0
        b.double_open = self.open_double
        b.repeat_open = self.group_pending
        b.volta = self.volta["value"]
        b.volta_group = self.volta["group"]
        if self.volta["value"] is not None:
            self.volta["last_bar"] = b
        b.timesig = self.pending_ts
        b.timesig_inside = self.ts_inside
        self.pending_ts, self.ts_inside = None, False
        if self.pending_marker:
            b.marker = " ".join(self.pending_marker)
            b.marker_kind = "nav"
            b.marker_pos = "start"
            self.pending_marker.clear()
        self.group_pending = False
        self.open_double = False
        self._take_alternate(b)
        self.bars.append(b)
        self.all_bars.append(b)
        self.p._bar_history.append(b)
        self.cur = b
        return b

    def _ensure_bar(self) -> Bar:
        return self.cur if self.cur is not None else self._make_bar()

    def _take_marks(self, it: Item) -> None:
        it.marks = self.pending_marks + it.marks
        self.pending_marks = []

    def _trail_marks(self, wait: tuple) -> None:
        """Marks no chord follows trail the last one, except those in ``wait``."""
        last = next((b for b in reversed(self.bars) if b.items), None)
        if last is not None:
            for mark in self.pending_marks:
                if mark.name not in wait:
                    mark.after = True
                    last.items[-1].marks.append(mark)
            self.pending_marks = [m for m in self.pending_marks
                                  if m.name in wait]

    def _flush_row(self) -> None:
        self._trail_marks(NEXT_BAR)     # no chord follows these on the line
        if self.bars:
            depth = 0
            for bb in self.all_bars:
                depth += bb.repeat_open - bb.repeat_close
            self.row.repeat_continues = depth > 0
            for bb in self.row.bars:
                if bb.items and bb.items[-1].tie:
                    # a tie after the last chord crosses the bar line
                    bb.items[-1].tie, bb.tie_over = False, True
            self.row.spacers = self.indent
            self.indent = 0
            self.rows.append(self.row)
        self.row = ChordRow(line=self.lineno)
        self.cur = None
        self.last_bar = None
        self.join_open = False

    def _add_item(self, it: Item, start: int, end: int,
                  join_next: bool) -> None:
        """Append a chord or rest; after ``_`` it joins the previous bar."""
        if self.join_open and self.last_bar is not None:
            bar = self.last_bar
        else:
            bar = self._make_bar()
        self._set_span(it, start, end, bar)
        self._take_marks(it)
        bar.items.append(it)
        self.last_bar = bar
        self.last_item = it
        self.join_open = join_next

    def _decorate(self, t: Tok, attr: str, value, extra: int) -> None:
        """Attach an annotation/diamond/fermata to the last item."""
        end = t.pos + len(t.value) + extra
        if self.bars and self.bars[-1].items:
            it = self.bars[-1].items[-1]
            setattr(it, attr, value)
            self._extend_span(it, t.pos + 1, end)
        else:
            it = Item(**{attr: value})
            bar = self._ensure_bar()
            self._set_span(it, t.pos + 1, end)
            bar.items.append(it)

    # -- repeats, voltas and boxes ------------------------------------------
    def _close_repeat(self, target: Optional[Bar], times_text,
                      col: int) -> None:
        if target is None and self.rows and self.rows[-1].bars:
            target = self.rows[-1].bars[-1]     # close after a row break
        if target is not None:
            # when the repeat was already closed at a volta boundary we do
            # not draw another repeat barline, but the label and the close
            # still apply to this bar
            # after the last ending the group closes with a plain bar: only
            # the earlier endings repeat (``:|`` was set when they ended)
            if not (self.volta["value"] is not None
                    and self.p._volta_has_close):
                target.repeat_close = True
            if self.p._volta_active:
                self.p._volta_has_close = True
            times = self.p._warn_repeat_times(times_text, self.lineno, col)
            if times:
                target.repeat_times = times
        self.group_pending = False

    def _end_volta(self) -> None:
        self.volta["value"] = None
        self.volta["last_bar"] = None
        self.indent = 0

    def _structural_event(self, ev: tuple, t: Tok,
                          in_chord_word: bool) -> bool:
        """Apply a push/group/box event from ``_scan_word``; False if other.

        In a token without any chord these only open or close: they do not
        end the volta.
        """
        kind = ev[0]
        if kind == "push":
            self.pending_push += ev[1]
        elif kind == "open":
            self.p._open_group(self.lineno, t.pos + ev[1])
            self.group_pending = True
        elif kind == "open_box":
            self.p._box_pending = True
            self.p._box_last = None
            if self.p._box_open_pos is None:
                self.p._box_open_pos = (self.lineno, t.pos + ev[1] + 1)
        elif kind == "close_box":
            if self.p._box_last is not None:
                self.p._box_last.bracket_close = True
            self.p._box_pending = False
            self.p._box_last = None
            self.p._box_open_pos = None
        elif kind == "close":
            self.p._close_group(self.lineno, t.pos + ev[2])
            target = self.last_bar if self.last_bar is not None else (
                self.bars[-1] if self.bars else None)
            self._close_repeat(target, ev[1], t.pos + ev[3] + 1)
            if in_chord_word:
                self._end_volta()
        else:
            return False
        return True

    # -- token handlers ------------------------------------------------------
    def _css_colour(self, t: Tok) -> bool:
        """``P1 yellowgreen``: a named CSS colour after a colour marker."""
        if not (self.pending_color and _COLOR_CSS_RE.match(t.value)):
            return False
        try:
            is_chord = parse_chord(t.value) is not None
        except (ValueError, AttributeError):
            is_chord = False
        if is_chord or classify_word(t.value).kind == "multirest":
            return False
        self._set_color(t.value, self.pending_color[1])
        return True

    def _on_hexcolor(self, t: Tok) -> None:
        if self.pending_color:
            self._set_color("#" + t.value, self.pending_color[1])

    def _on_color(self, t: Tok) -> None:
        col = "0" if t.value == "0" else "p" + t.value
        self._set_color(col, bool(t.n))

    def _set_color(self, col: str, lasting: bool) -> None:
        self.pending_color = (col, lasting)
        if lasting:
            self.p._color = None if col == "0" else self.pending_color

    def _on_rowbreak(self, t: Tok) -> None:
        self._flush_row()
        self.lineno = self.row.line = t.n
        self.indent = 0
        self.open_double = False

    def _on_indent(self, t: Tok) -> None:
        if self.cur is None:
            self.indent += len(t.value)

    def _on_dots(self, t: Tok) -> None:
        if self.bars and self.bars[-1].items:
            self.bars[-1].items[-1].show_diagram = True
        else:
            self.row.show_diagrams = True

    def _on_volta(self, t: Tok) -> None:
        volta, p = self.volta, self.p
        if volta["last_bar"] is not None:
            # a new volta section begins: the previous one is closed with a
            # repeat-right barline at its last bar (site behaviour, also
            # without an explicit repeat group)
            self._trail_marks(OPENERS)  # ... and keeps its marks
            volta["last_bar"].repeat_close = True
            if p._volta_active:
                p._volta_has_close = True
            volta["value"] = t.value
            volta["group"] += 1
        elif volta["value"] is None:
            volta["value"] = t.value
            volta["group"] += 1
            p._volta_active = True
            p._volta_has_close = False
            p._volta_pos = (self.lineno, t.pos + 1)
        else:
            # consecutive volta tokens merge into one label,
            # e.g. "1.-3." "+5." "+8." -> "1.-3.+5.+8."
            volta["value"] = volta["value"] + t.value
        volta["last_bar"] = None

    def _on_timesig(self, t: Tok) -> None:
        self.join_open = False
        self.pending_ts = t.value
        self.ts_inside = self.group_pending
        if self.cur is not None:
            self.cur.timesig = t.value

    def _on_barline(self, t: Tok) -> None:
        self.join_open = False
        if t.n >= 2:
            last = self._last_bar()
            if last is not None:
                last.double_close = True
            self.open_double = True

    def _on_group_open(self, t: Tok) -> None:
        self.p._open_group(self.lineno, t.pos, t.extra or "(")
        self.group_pending = True

    def _on_group_close(self, t: Tok) -> None:
        self.p._close_group(self.lineno, t.pos)
        self._trail_marks(OPENERS)      # a mark inside the repeat stays in it
        self._close_repeat(self._last_bar(), t.extra, t.pos + t.n + 1)
        self._end_volta()

    def _on_mark(self, t: Tok) -> None:
        line = t.line or self.lineno
        if t.value not in DRAW:
            near = difflib.get_close_matches(t.value.lower(), DRAW, n=1)
            hint = f"; did you mean !{near[0]}?" if near else ""
            self.p.warn(f"unknown mark !{t.value}{hint}", line, t.pos + 1,
                        end_col=t.pos + t.n + 1, code="unknown_mark")
        mark = Mark(t.value, t.extra, line=line, col=t.pos + 1)
        marks = self.pending_marks
        # articulations follow their chord, as ``fermata`` does; so does
        # ``!rhythm``, which gives the hits of that chord's bar
        if t.value in (*ARTICULATIONS, "rhythm") \
                and self.bars and self.bars[-1].items:
            marks = self.bars[-1].items[-1].marks
            mark.after = t.value == "rhythm"
        marks.append(mark)

    def _on_alternate(self, t: Tok) -> None:
        chords = alternate_changes.read(self.p, t, self.lineno)
        if chords:
            self.pending_alternate.append(
                (chords, (self.lineno, t.pos + 1, t.pos + len(t.value) + 3)))
            bar = self._last_bar()
            if bar is not None:
                self._take_alternate(bar)

    def _take_alternate(self, bar: Bar) -> None:
        for chords, src in self.pending_alternate:
            if not bar.alternate:
                bar.alternate_src = src
            bar.alternate = bar.alternate + chords
        self.pending_alternate.clear()

    def _on_annotation(self, t: Tok) -> None:
        self._decorate(t, "annotation", t.value, 3)

    def _on_diamond(self, t: Tok) -> None:
        self._decorate(t, "diamond", True, 1)

    def _on_fermata(self, t: Tok) -> None:
        self._decorate(t, "fermata", True, 1)

    def _on_rest(self, t: Tok) -> None:
        self._add_item(Item(rest=t.value, raw=t.value), t.pos + 1,
                       t.pos + len(t.value) + 1, False)
        self.cur = None

    def _on_multirest(self, t: Tok) -> None:
        # always a bar of its own: ``_`` glue on either side does not join it
        self.join_open = False
        self._add_item(Item(rest=t.value, raw=t.value), t.pos + 1,
                       t.pos + len(t.value) + 1, False)
        self._take_color(self.last_item)
        self.cur = self.last_bar = None

    def _on_simile(self, t: Tok) -> None:
        if not self.p._bar_history:
            self.p.warn("simile mark with no preceding bar to repeat",
                        self.lineno, t.pos + 1)
        if t.n > 1:
            # ``%%`` covers two bars; its glyph sits on their shared bar line
            self._make_bar()
            self.cur = None
        if self.cur is None:
            self._make_bar()
        it = Item(simile=1 if t.n <= 1 else 2, simile_wide=t.n > 1, raw="%")
        self._set_span(it, t.pos + 1, t.pos + 2, self.cur)
        self._take_color(it)
        self._take_marks(it)
        self.cur.items.append(it)
        self.cur = None

    def _on_reprint(self, t: Tok) -> None:
        n = t.n if t.n is not None else 1
        if n <= 0:
            self.p.warn("invalid reprint count 0", self.lineno, t.pos + 1)
            return
        srcs, left = [], n                  # (bar, how many of its bars)
        for bar in reversed(self.p._bar_history):
            if left <= 0:
                break
            srcs.insert(0, (bar, min(bar.length, left)))
            left -= bar.length
        if left > 0:
            self.p.warn(f"reprint of {n} bars but only {n - left} exist",
                        self.lineno, t.pos + 1)
        # Expand exactly the bars that exist; a short history never leaves
        # empty placeholder bars behind (SPEC 1.1).
        for src, take in srcs:
            nb = Bar(line=self.lineno)
            nb.items = [copy.deepcopy(it) for it in src.items]
            if nb.items:
                self._take_marks(nb.items[0])
            nb.alternate, nb.alternate_src = src.alternate, src.alternate_src
            if take < src.length:           # the tail of a multi-bar rest
                nb.items[0].rest = f"R{take}" if take > 1 else "r1"
            for it in nb.items:
                self._set_span(it, t.pos + 1, t.pos + 1 + len(f"%{n}"), nb)
            self.bars.append(nb)
            self.p._bar_history.append(nb)
            self.last_bar = nb
        self.cur = None

    def _on_nav(self, t: Tok) -> None:
        if not self.bars and self.cur is None:
            self.pending_marker.append(t.value)
            return
        _add_end_marker(self.bars[-1], t.value, t.kind)

    _on_nav_sym = _on_nav

    def _on_tabrow(self, t: Tok) -> None:
        """``TAB1``..``TAB7`` and ruler tokens end the row with a block."""
        self.cur = None
        token_text = t.extra if t.extra else t.value
        if t.kind == "tabrow" and not 1 <= t.n <= 7:
            self.p.warn(f"invalid TAB line count {t.n}; use TAB1..TAB7",
                        self.lineno, t.pos + 1,
                        end_col=t.pos + len(token_text) + 1)
            return
        if t.kind == "ruler" and not 1 <= t.n <= 9:
            self.p.warn(f"invalid ruler width {t.n}; use 1..9",
                        self.lineno, t.pos + 1,
                        end_col=t.pos + len(token_text) + 1)
            return
        self._flush_row()
        if t.kind == "tabrow":
            self.out.append(TabRow(lines=t.n, line=self.lineno))
        else:
            self.out.append(Ruler(kind=t.value.lower(), width=t.n,
                                  line=self.lineno))

    _on_ruler = _on_tabrow

    def _on_chordword(self, t: Tok) -> None:
        word = t.value
        token_end = t.pos + len(word)
        if len(word) > _MAX_TOKEN_LEN:
            self.p.warn(f"token too long ({len(word)} chars); truncated",
                        self.lineno, t.pos + 1, end_col=token_end + 1,
                        code="token_too_long")
            word = word[:_MAX_TOKEN_LEN]
        word, strokes, tie, show_diagram, push = _strip_decorations(word)
        if word and set(word) == {"_"}:
            # lenient glue: a standalone ``_`` between two cells joins them
            # into one split bar; it is not an unknown token.
            self.join_open = True
            return
        if word.startswith("_"):
            self.join_open = True
        if word == "]" and tie:     # ``[ C G ]^``
            self._structural_event(("close_box", 0), t, in_chord_word=False)
            word = ""
        if not word and not strokes and tie:
            # stand-alone ``^``: tie over the bar line into the next bar
            bar = self._last_bar() or (self.rows[-1].bars[-1]
                                       if self.rows else None)
            if bar is not None:
                bar.tie_over = True
            return
        off = push
        xs = re.match(r"X+(?=[A-H*])", word)
        if xs:
            # ``XXCD`` = ``X X C D``: leading indent cells without spaces
            self.indent += xs.end()
            word = word[xs.end():]
            off += xs.end()
        events, consumed = _scan_word(word, self.p.german)
        if not strokes and not any(e[0] in _CONTENT for e in events):
            self._chordless_word(t, word, events, push, token_end)
            return
        if consumed < len(word):
            self.p.warn(f"dropped trailing text {word[consumed:]!r}",
                        self.lineno, t.pos + consumed + 1,
                        end_col=token_end + 1, code="dropped_text")
        last_chord = next((e for e in reversed(events) if e[0] == "chord"), None)
        for ev in events:
            if self._structural_event(ev, t, in_chord_word=True):
                continue
            if ev[0] == "dot":
                if self.last_item is not None:
                    self.last_item.show_diagram = True
            elif ev[0] == "diamond":
                if self.last_item is not None:
                    self.last_item.diamond = True
                    self._extend_span(self.last_item, t.pos + ev[1] + 1,
                                      t.pos + ev[1] + 3)
            elif ev[0] == "tie":
                if self.last_item is not None:
                    self.last_item.tie = True
            elif ev[0] in ("rest", "stroke"):
                start = t.pos + off + ev[3] + 1
                it = (Item(rest=ev[1], raw=ev[1]) if ev[0] == "rest"
                      else Item(slash=True, raw="/"))
                self._add_item(it, start, start + ev[4], ev[2])
            else:
                # ``D_B7.``: the dot marks only the chord it follows (2.3)
                it = self._chord_item(ev[1], push,
                                      tie and ev is last_chord,
                                      show_diagram and ev is last_chord)
                start = t.pos + off + ev[3] + 1
                self._add_item(it, start, start + ev[4], ev[2])
                push = 0
        # trailing ``,`` strokes belong to the last part only (``A_B,,``)
        start = t.pos + off + len(word) + (1 if tie else 0) + 1
        for k in range(strokes):
            if k == 0 and events and self.last_item is not None:
                self.join_open = True
            self._add_item(Item(slash=True, raw="/"), start + k, start + k + 1,
                           k < strokes - 1)
        self.cur = None

    def _chordless_word(self, t: Tok, word: str, events: list, push: int,
                        token_end: int) -> None:
        # no chord in this token: it is dropped entirely (the site ignores
        # e.g. ``-foo``, ``xfoo``), but ``<``, group and bracket markers
        # still apply to what follows
        if not any(e[0] in ("push", "open", "close", "open_box", "close_box")
                   for e in events):
            # a dropped token never leaves ``_`` glue behind
            self.join_open = False
            hint = did_you_mean(word)
            msg = f"dropped unknown token {t.value!r}"
            fix = None
            if hint:
                msg += f"; did you mean {hint!r}?"
                fix = {"range": {"line": self.lineno, "col": t.pos + 1,
                                 "end_line": self.lineno,
                                 "end_col": token_end + 1},
                       "replacement": hint}
            self.p.warn(msg, self.lineno, t.pos + 1, end_col=token_end + 1,
                        code="unknown_token", fix=fix)
        for ev in events:
            self._structural_event(ev, t, in_chord_word=False)
        self.pending_push += push

    def _chord_item(self, ch, push: int, tie: bool,
                    show_diagram: bool) -> Item:
        it = Item(chord=ch)
        it.push = push + self.pending_push
        self.pending_push = 0
        it.tie = tie
        it.show_diagram = show_diagram
        it.raw = ch.text()
        if self.p._box_pending:
            it.bracket_open = True
            self.p._box_pending = False
        if self.p._box_open_pos is not None:
            self.p._box_last = it
        self._take_color(it)
        return it

    def _take_color(self, it: Item) -> None:
        if self.pending_color:
            it.color, it.color_permanent = self.pending_color
            if not self.pending_color[1]:
                self.pending_color = self.p._color


def parse(text: str, german: bool = False) -> Document:
    return Parser(german=german).parse(text)
