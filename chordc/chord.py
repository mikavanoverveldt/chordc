"""Chord and note model: parsing chord symbols, pitch spelling, transposition.

Everything here is written from scratch from the public behaviour description.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Optional

# --------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------

SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

#: semitone value for each natural letter
_LETTER_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11, "H": 11}

#: german nomenclature: reading side
_GERMAN_READ = {"H": "B", "B": "Bb"}
#: german nomenclature: writing side
_GERMAN_WRITE = {"B": "H", "Bb": "B"}

_ACCIDENTALS = {"#": 1, "b": -1, "\u266f": 1, "\u266d": -1, "\u266e": 0}

_NOTE_RE = re.compile(r"^([A-Ga-hH])([#b\u266f\u266d\u266e]*)(.*)$")


def note_to_pc(name: str, german: bool = False) -> int:
    """Pitch class 0-11 of a note name (``C``, ``Bb``, ``F#`` …).

    Anything after the note (``m``, `` minor``) is ignored.  ``german`` reads
    a ``B`` without accidental as B flat (``H`` is B natural either way).
    """
    m = _NOTE_RE.match(name)
    if not m:
        raise ValueError(f"not a note name: {name!r}")
    letter, acc, _rest = m.groups()
    pc = _LETTER_PC[letter.upper()]
    if german and letter.upper() == "B" and not acc:
        pc -= 1
    for sign in acc:                            # supports ## / bb as well
        pc += _ACCIDENTALS[sign]
    return pc % 12


def pc_to_name(pc: int, prefer_flats: bool = False, german: bool = False) -> str:
    """Spell a pitch class."""
    pc %= 12
    name = (FLAT_NAMES if prefer_flats else SHARP_NAMES)[pc]
    if german:
        name = _GERMAN_WRITE.get(name, name)
    return name


def transpose_note(name: str, semitones: int, prefer_flats: Optional[bool] = None,
                   german: bool = False) -> str:
    """Shift a note name.  ``prefer_flats=None`` ⇒ decide from ``semitones``."""
    if prefer_flats is None:
        prefer_flats = semitones < 0
    return pc_to_name(note_to_pc(name, german) + semitones, prefer_flats, german)


#: pitch classes of natural-named major keys -> prefer flats? (``None`` = C)
_MAJOR_KEY_FLATS = {0: None, 2: False, 4: False, 5: True, 7: False, 9: False,
                    11: False}


def key_prefers_flats(key: Optional[str], german: bool = False
                      ) -> Optional[bool]:
    """Spelling preference implied by a key name (``Am`` -> C -> neutral).

    An explicit accidental in the key name wins; minor keys use their
    relative major.  ``None`` means "no preference" (C / A minor).
    """
    if not key:
        return None
    name = key.strip()
    low = name.lower()
    minor = low.endswith(("m", "min", "-")) and not low.endswith("dim")
    tonic = name
    if minor:
        tonic = name[:-1] if low.endswith("m") else name
        tonic = tonic.rstrip("-")
    if not tonic:
        return None
    if "b" in tonic or "\u266d" in tonic:
        return True
    if "#" in tonic or "\u266f" in tonic:
        return False
    if german and tonic.startswith("B") and (not minor or len(tonic) == 1):
        return True                          # German B is B flat
    try:
        pc = note_to_pc(tonic, german)
    except ValueError:
        return None
    if minor:
        pc = (pc + 3) % 12                   # relative major
        if pc == 0 and not ("b" in tonic or "#" in tonic):
            # A minor has no key signature; sharps read better than a
            # surprise Gb for the very common F#m chord.
            return False
    return _MAJOR_KEY_FLATS.get(pc)


# --------------------------------------------------------------------------
# Chord
# --------------------------------------------------------------------------

#: canonical quality codes
MAJOR = "maj"
MINOR = "min"
DIM = "dim"
HDIM = "hdim"
AUG = "aug"
SUS = "sus"
POWER = "power"
NONE = "none"          # blank chord / NC

#: part classes of a chord label.  With the bundled chord font every part is
#: drawn by :func:`glyph_parts`; other fonts fake the raised and small looks
#: with the size and baseline factors of :data:`PART_CLASS`.
ROOT = "root"          # big letters on the chord baseline
RAISED = "raised"      # small, top at the cap height (7, ♭5, °, ø, △, add9)
WORD = "word"          # words at ~0.76 size on the baseline (maj, m, sus4)
ACC = "acc"            # the small raised ♭ / ♯ of a root or bass note
PAREN = "paren"        # the smaller parentheses of an optional chord

#: ``class -> (size factor, baseline offset factor)`` of the chord size
PART_CLASS = {
    ROOT:   (1.0, 0.0),
    WORD:   (0.76, 0.0),
    RAISED: (0.624, -0.3235),
    ACC:    (0.62, -0.30),
    PAREN:  (0.8, -0.04),
}

#: display glyphs for written accidentals
_ACC_GLYPH = {"b": "\u266d", "#": "\u266f"}
TRIANGLE = "\u25b3"   # hollow triangle: "major seventh"

#: private-use glyphs of the bundled chord font for chord words and figures
_PUA = {"maj": "\ue180", "mi": "\ue181", "11": "\ue182", "13": "\ue183",
        "dim": "\ue184", "sus": "\ue185", "+": "\ue186", "\u266d": "\ue188",
        "\u266f": "\ue189", "add": "\ue18b", "sus4": "\ue18d",
        "\u00b0": "\ue190", **{str(d): chr(0xE190 + d) for d in range(2, 10)}}
#: parts composed from other glyphs of the bundled chord font:
#: ``(source, size factor, x offset, raise, advance)`` in chord sizes
_COMPOSED = {
    TRIANGLE: ("\ue18a", 0.60, 0.137, 0.353, 0.715),
    "\u00f8": ("\ue18f", 0.75, 0.0, 0.398, 0.406),
    "(": ("(", 0.505, 0.032, 0.356, 0.145),
    ")": (")", 0.50, -0.010, 0.369, 0.127),
    "alt": ("alt", 0.515, 0.016, 0.345, 0.779),
    "/": ("/", 0.60, 0.0, 0.26, 0.17),
}
#: slash chords: all three groups at 26/34 of the chord size; the "/" and the
#: bass step down and tuck in (measured on a 34pt chord)
SLASH_SCALE = 26.0 / 34.0


def glyph_parts(runs: list[tuple[str, str]]) -> list[tuple]:
    """Display parts ``(text, size_factor, dy, dx, advance)`` of
    :meth:`Chord.parts` runs in the bundled chord font.

    All factors are in chord sizes; ``dy`` is negative upwards and an
    ``advance`` of ``None`` means the natural width of ``text``.
    """
    if ("/", ROOT) not in runs:
        return [p for text, cls in runs for p in _glyphs_of(text, cls)]
    at = runs.index(("/", ROOT))

    def group(chunk, dy, right=0.0):
        return [(t, f * SLASH_SCALE, y * SLASH_SCALE + dy / 34.0,
                 x * SLASH_SCALE + right / 34.0,
                 None if a is None else a * SLASH_SCALE)
                for text, cls in chunk for t, f, y, x, a in _glyphs_of(text, cls)]

    def shift(by):
        return ("", 1.0, 0.0, 0.0, by / 34.0)

    # without a chord above it, chordsheet.com measures a space in front of the
    # "/" but draws the rest 10 pt further right
    upper = group(runs[:at], -8.4)
    right = 0.0 if upper else 10.0
    upper = upper or [("", 1.0, 0.0, 0.0, 0.239 * SLASH_SCALE)]
    return (upper + [shift(-4.0)] + group([runs[at]], -0.3, right)
            + [shift(-3.7)] + group(runs[at + 1:], 6.7, right))


def _glyphs_of(text: str, cls: str) -> list[tuple]:
    """The display parts of one run: full size on the baseline, except the
    composed glyphs."""
    if cls == RAISED:
        tokens = re.findall("add|alt|11|13|.", text)
    elif text == "sus2":
        # a little narrower than E185, so the "2" does not touch it
        return [(_PUA["sus"], 0.93, 0.0, 0.0, 0.875),
                ("2", 0.60, 0.0, -0.057, 0.299)]
    elif text in ("j", "M"):                      # no reference: left as text
        return [(text, *PART_CLASS[WORD], 0.0, None)]
    else:
        tokens = [_PUA.get(text, text) if cls == WORD else text]
    out = []
    for token in tokens:
        if cls == RAISED and token in _COMPOSED:
            source, factor, dx, up, advance = _COMPOSED[token]
            out.append((source, factor, -up, dx, advance))
        else:
            out.append((_PUA.get(token, token) if cls == RAISED else token,
                        1.0, 0.0, 0.0, None))
    return out

#: How the "minor" and "major seven" families may be written in the input.
_MINOR_TOKENS = ("min", "mi", "m", "-")
_MAJ7_TOKENS = ("maj", "j", "M", "\u0394", "\u2206")


@dataclass(frozen=True)
class Chord:
    """A parsed chord.

    ``root``/``bass`` are *written* note names (without the accidental of the
    quality), ``suffix`` is the rendering suffix as it should appear after the
    root, e.g. ``m7``, ``maj7``, ``dim``, ``sus4``, ``7b5``.
    """

    root: Optional[str] = None
    suffix: str = ""
    bass: Optional[str] = None
    quality: str = MAJOR
    blank: bool = False
    nc: bool = False
    optional: bool = False
    #: accidental direction carried across a transposition so that ``+N``
    #: followed by ``-N`` reproduces the original spelling exactly.
    spelling: Optional[bool] = None          # True = flats, False = sharps
    bass_spelling: Optional[bool] = None
    #: voicing marks (``D'`` = 1): select a separately defined diagram
    marks: int = 0

    # -- rendering ---------------------------------------------------------
    def _styled_note(self, note: Optional[str], german: bool) -> str:
        """A note name as written, optionally in German nomenclature."""
        if not note:
            return ""
        if german and note[0] == "B":
            rest = note[1:]
            if not rest:
                return "H"
            if rest == "b":
                return "B"
            return "H" + rest
        return note

    def _styled_root(self, style: "ChordStyle", german: bool) -> str:
        root = self._styled_note(self.root, german)
        if root and self.quality in (MINOR, HDIM) \
                and style.minor_style in ("lower", "lowercase"):
            root = root[:1].lower() + root[1:]
        return root

    def text(self, style: "ChordStyle | None" = None, *,
             german: bool = False) -> str:
        """Render the chord symbol as text.

        ``german`` writes B natural as ``H`` and B-flat as ``B``.  Parsed
        chords always store international note names, so this flag only
        affects the output spelling.
        """
        if self.nc:
            return "N.C."
        if self.blank:
            return "" if not self.bass else "/" + self._styled_note(
                self.bass, german)
        style = style or ChordStyle()
        suf = self._styled_suffix(style)
        out = self._styled_root(style, german) + suf
        if self.bass:
            out += "/" + self._styled_note(self.bass, german)
        if self.optional:
            out = "(" + out + ")"
        return out

    def _styled_suffix(self, style: "ChordStyle") -> str:
        """The suffix after applying the configured spelling variants."""
        suf = self.suffix
        if style.hdim_style == "circle" and self.quality == HDIM:
            suf = suf.replace("m7b5", "\u00f87", 1)
        if style.maj7_style == "triangle":
            # the triangle alone means maj7; other numbers follow it
            suf = re.sub(r"maj7?", TRIANGLE, suf)
        elif style.maj7_style == "j":
            suf = suf.replace("maj7", "j7").replace("maj9", "j9")
        elif style.maj7_style == "M":
            suf = suf.replace("maj7", "M7").replace("maj9", "M9")
        if style.minor_style == "dash":
            if self.quality == MINOR or self.quality == HDIM:
                suf = _minor_suffix(suf, style.minor_style, self.quality)
        elif style.minor_style == "mi":
            suf = _minor_suffix(suf, style.minor_style, self.quality)
        elif style.minor_style == "min":
            suf = _minor_suffix(suf, style.minor_style, self.quality)
        elif style.minor_style in ("lower", "lowercase") \
                and self.quality == MINOR:
            # the lowercase root already says "minor"
            suf = _strip_minor(suf)
        if style.dim_style == "circle" and self.quality == DIM:
            suf = suf.replace("dim7", "\u00b07").replace("dim", "\u00b0")
        return suf

    def parts(self, style: "ChordStyle | None" = None, *,
              german: bool = False) -> list[tuple[str, str]]:
        """Split the symbol into display ``(text, part_class)`` runs.

        The classes say what each run is (root, quality word, extension,
        accidental); the layout maps them to the chord font.  Accidentals use
        display signs, so the parts can differ from :meth:`text` in those
        characters only.
        """
        if self.nc:
            return [("N.C.", ROOT)]
        if self.blank:
            return ([("/", ROOT)] + _note_parts(
                self._styled_note(self.bass, german))) if self.bass else []
        style = style or ChordStyle()
        out = _note_parts(self._styled_root(style, german))
        out.extend(_split_suffix_parts(self._styled_suffix(style)))
        if self.bass:
            out.append(("/", ROOT))
            out.extend(_note_parts(self._styled_note(self.bass, german)))
        return _wrap_optional(out, self.optional)

    @property
    def is_rest(self) -> bool:
        return False

    # -- transposition -----------------------------------------------------
    @staticmethod
    def _note_prefers_flats(note: Optional[str], semitones: int,
                            fallback: Optional[bool]) -> Optional[bool]:
        """Keep a note's existing accidental direction across transposition.

        This makes ``+N`` then ``-N`` reproduce the original spelling for
        chords that were written with sharps/flats.  Naturals fall back to
        the caller's preference (the target key), then to the shift sign.
        """
        if note:
            if "b" in note or "\u266d" in note:
                return True
            if "#" in note or "\u266f" in note:
                return False
        return fallback

    def transposed(self, semitones: int, prefer_flats: Optional[bool] = None,
                   german: bool = False,
                   force_spelling: bool = False) -> "Chord":
        if self.nc:
            # N.C. is a marker, not a pitch: transposition and NNS leave it
            # exactly as written.
            return self
        if semitones % 12 == 0 and not force_spelling:
            return self
        fallback = prefer_flats
        if fallback is None:
            fallback = semitones < 0
        if force_spelling and prefer_flats is not None:
            root_pf = bass_pf = prefer_flats
        else:
            root_pf = (self.spelling if self.spelling is not None else
                       self._note_prefers_flats(self.root, semitones, fallback))
            bass_pf = (self.bass_spelling if self.bass_spelling is not None
                       else self._note_prefers_flats(self.bass, semitones,
                                                     fallback))
        if self.blank:
            return replace(self, bass=(transpose_note(
                self.bass, semitones, bass_pf, german)
                if self.bass else None), bass_spelling=bass_pf)
        root = transpose_note(self.root, semitones, root_pf, german)
        bass = (transpose_note(self.bass, semitones, bass_pf, german)
                if self.bass else None)
        return replace(self, root=root, bass=bass, spelling=root_pf,
                       bass_spelling=bass_pf)

    # -- Nashville number system ------------------------------------------
    def to_nns(self, key_pc: int, style: "NNSStyle | None" = None,
               german: bool = False) -> str:
        """Render the chord as a Nashville number relative to ``key_pc``.

        The chord quality determines the suffix: minor chords use the
        configured ``minor`` style, diminished chords become ``°`` and half
        diminished chords ``ø``.  Non-diatonic degrees are spelled with the
        accidental carried by the chord (``#``/``b``) when ``style.accidental``
        is ``auto``.
        """
        return "".join(t for t, _c in self.nns_parts(key_pc, style, german,
                                                      display=False))

    def nns_parts(self, key_pc: int, style: "NNSStyle | None" = None,
                  german: bool = False, display: bool = True
                  ) -> list[tuple[str, str]]:
        """Nashville number as ``(text, part_class)`` runs.

        With ``display`` the suffix after the degree is set off by a space
        ("1 ⁷") and accidentals are ♭/♯ signs; without it the runs join to
        the plain :meth:`to_nns` text.
        """
        style = style or NNSStyle()
        if self.nc:
            return [("N.C.", ROOT)]
        if self.blank:
            if not self.bass:
                return []
            bass = _nns_note(self.bass, key_pc, style)
            return [("/", ROOT)] + _num_parts(
                bass if bass is not None else self.bass, display)
        if _degree_parts(self.root, key_pc, style.accidental) is None:
            return (self.parts(german=german) if display
                    else [(self.text(german=german), ROOT)])

        body = _nns_numeral(self.root, key_pc, style)
        suffix = self.suffix
        marker = ""
        if self.quality == MINOR:
            lower = (style.numerals == "roman"
                     and style.minor in ("lower", "lowercase"))
            body = _nns_numeral(self.root, key_pc, style, lower=lower)
            suffix = _strip_minor(suffix)
            if not lower:
                marker = "-" if style.minor == "dash" else "m"
        elif self.quality == DIM:
            body = _nns_numeral(self.root, key_pc, style,
                                lower=style.numerals == "roman")
            if suffix.startswith("dim7"):
                suffix = "7" + suffix[4:]
            elif suffix.startswith("dim"):
                suffix = suffix[3:]
            marker = "\u00b0"
        elif self.quality == HDIM:
            body = _nns_numeral(self.root, key_pc, style,
                                lower=style.numerals == "roman")
            suffix = suffix.replace("m7b5", "7", 1)
            marker = "\u00f8"

        out = _num_parts(body, display)
        if marker:
            if not display:
                out.append((marker, ROOT))
            else:
                out.append((marker, WORD if marker in ("m", "-") else RAISED))
        if suffix:
            if not display:
                out.append((suffix, ROOT))
            else:
                out.append((" ", ROOT))
                out.extend(_split_suffix_parts(suffix, power=False))
        if self.bass:
            bass = _nns_note(self.bass, key_pc, style)
            out.append(("/", ROOT))
            out.extend(_num_parts(bass if bass is not None else self.bass,
                                  display))
        if not display:
            txt = "".join(t for t, _c in out)
            return [("(" + txt + ")" if self.optional else txt, ROOT)]
        return _wrap_optional(out, self.optional)


@dataclass
class ChordStyle:
    """Rendering variations selectable in the settings."""

    maj7_style: str = "maj"        # maj | j | M | triangle
    minor_style: str = "m"         # m | dash | mi | min
    dim_style: str = "dim"         # dim | circle
    hdim_style: str = "m7b5"       # m7b5 | circle


@dataclass
class NNSStyle:
    numerals: str = "arabic"       # arabic | roman
    minor: str = "m"               # dash | m | lower | lowercase
    accidental: str = "auto"       # auto | b | #


_SUFFIX_PART_RE = re.compile(
    r"(?P<word>-|maj|min|mi|m|dim|aug|sus2|sus4|sus|j|M)"
    r"|(?P<raised>add(?:[#b])?(?:13|11|9|7|6|5|4|2)|alt|/(?=9)"
    r"|\([^)]*\)|[b#]?(?:13|11|9|7|6|5|4|2)"
    r"|[+\u00b0\u00f8\u0394\u2206\u25b3])"
    r"|(?P<other>.)"
)


def _glyphs(text: str) -> str:
    """Display ♭/♯ for the written ``b``/``#`` of an alteration."""
    return re.sub(r"[b#](?=\d)", lambda m: _ACC_GLYPH[m.group(0)], text)


def _split_suffix_parts(suffix: str, power: bool = True
                        ) -> list[tuple[str, str]]:
    """Split a styled suffix into display word / raised runs.

    Power chords and the ``2``/``4`` shorthands (``A5``, ``C2``) stay full
    size on the baseline; ``add…`` and ``alt`` are raised like extensions.
    """
    if power and suffix in ("5", "2", "4"):
        return [(suffix, ROOT)]
    out: list[tuple[str, str]] = []
    for m in _SUFFIX_PART_RE.finditer(suffix):
        kind = m.lastgroup or "other"
        text = m.group(0)
        if kind == "raised":
            out.append((_glyphs(text), RAISED))
        else:
            out.append((text, WORD))
    return out


def _note_parts(note: str) -> list[tuple[str, str]]:
    """A note name as a full-size letter plus small raised accidentals."""
    if not note:
        return []
    out = [(note[0], ROOT)]
    if note[1:]:
        out.append(("".join(_ACC_GLYPH.get(c, c) for c in note[1:]), ACC))
    return out


def _num_parts(num: str, display: bool = True) -> list[tuple[str, str]]:
    """A Nashville numeral with its leading accidental as a raised glyph."""
    acc = num[:1] if num[:1] in ("b", "#") else ""
    if not display or not acc:
        return [(num, ROOT)]
    return [(_ACC_GLYPH[acc], ACC), (num[1:], ROOT)]


def _wrap_optional(parts: list, optional: bool) -> list[tuple[str, str]]:
    if not optional:
        return parts
    return [("(", PAREN)] + parts + [(")", PAREN)]


def _minor_suffix(suffix: str, style: str, quality: str) -> str:
    repl = {"dash": "-", "mi": "mi", "min": "min", "m": "m"}[style]
    if quality == HDIM:
        return suffix.replace("m7b5", repl + "7b5")
    if suffix.startswith("m"):
        return repl + suffix[1:]
    return suffix


def _strip_minor(suffix: str) -> str:
    if suffix.startswith("m7b5"):
        return "7b5"
    if suffix.startswith("m"):
        return suffix[1:]
    return suffix


_ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"]

#: semitone interval -> (degree, accidental) using flats for non-diatonic notes
_NNS_FLAT = {0: (1, 0), 1: (2, -1), 2: (2, 0), 3: (3, -1), 4: (3, 0),
             5: (4, 0), 6: (5, -1), 7: (5, 0), 8: (6, -1), 9: (6, 0),
             10: (7, -1), 11: (7, 0)}
#: the same intervals spelled with sharps (b2 -> #1, b3 -> #2, ...)
_NNS_SHARP = {0: (1, 0), 1: (1, 1), 2: (2, 0), 3: (2, 1), 4: (3, 0),
              5: (4, 0), 6: (4, 1), 7: (5, 0), 8: (5, 1), 9: (6, 0),
              10: (6, 1), 11: (7, 0)}


def _degree_parts(note: Optional[str], key_pc: int,
                  accidental: str = "auto"):
    """``(diatonic degree, alteration)`` of ``note`` in the key, or ``None``.

    ``alteration`` is -1 for a flat degree or +1 for a sharp one.  With
    ``accidental == "auto"`` the note's own spelling decides the direction, so
    ``F#`` in C becomes ``#4`` rather than ``b5``; otherwise the caller's
    preference wins.
    """
    if note is None:
        return None
    try:
        pc = note_to_pc(note)
    except ValueError:
        return None
    iv = (pc - key_pc) % 12
    if accidental == "#":
        return _NNS_SHARP[iv]
    if accidental == "b":
        return _NNS_FLAT[iv]
    if iv in (1, 3, 6, 8, 10):
        if "#" in note or "\u266f" in note:
            return _NNS_SHARP[iv]
    return _NNS_FLAT[iv]


def _degree(note: str, key_pc: int) -> Optional[str]:
    """Interval of ``note`` from the key, as a 1-based degree string."""
    parts = _degree_parts(note, key_pc)
    if parts is None:
        return None
    num, alter = parts
    return ("b" if alter < 0 else "#" if alter > 0 else "") + str(num)


def _nns_numeral(note: Optional[str], key_pc: int,
                 style: NNSStyle, lower: bool = False) -> str:
    """The bare numeral (without accidental) for ``note``."""
    parts = _degree_parts(note, key_pc, style.accidental)
    if parts is None:
        return note or ""
    num, alter = parts
    acc = "b" if alter < 0 else "#" if alter > 0 else ""
    if style.numerals == "roman":
        body = _ROMAN[num - 1]
        if lower:
            body = body.lower()
    else:
        body = str(num)
    return acc + body


def _nns_note(note: Optional[str], key_pc: int,
              style: NNSStyle) -> Optional[str]:
    """Nashville numeral for a slash bass, or ``None`` if unparseable."""
    if not note or _degree_parts(note, key_pc, style.accidental) is None:
        return None
    return _nns_numeral(note, key_pc, style)


# --------------------------------------------------------------------------
# Chord symbol parsing
# --------------------------------------------------------------------------

_RE_BLANK = re.compile(r"^\*$")
_RE_NC = re.compile(r"^(?:NC|N\.C\.)$", re.I)

# Annotations in quotes are handled by the tokenizer, not here.
_RE_CHORD = re.compile(
    r"""^
    (?P<root>[A-Ha-h](?:[\#b\u266f\u266d\u266e]+)?)  # root (incl. ##/bb)
    (?P<rest>.*?)                                  # quality + alterations
    (?:/(?P<bass>[A-Ha-h](?:[\#b\u266f\u266d\u266e]+)?))?  # slash bass
    (?P<opt>\?)?                                   # optional chord
    $""",
    re.X,
)


def parse_chord(token: str, german: bool = False) -> Optional[Chord]:
    """Parse a single chord token.  Returns ``None`` if it is not a chord."""
    token = token.strip()
    if not token:
        return None
    optional = False
    if token.endswith("?") and token != "?":
        optional = True
        token = token[:-1]
    if _RE_BLANK.match(token):
        return Chord(root=None, suffix="", bass=None, quality=NONE,
                     blank=True, optional=optional)
    if _RE_NC.match(token):
        return Chord(nc=True, quality=NONE, optional=optional)
    m_blank_slash = re.match(
        r"^\*/([A-Ha-h](?:[#b\u266f\u266d\u266e]+)?)$", token)
    if m_blank_slash:
        bass = _norm_note(m_blank_slash.group(1))
        if german:
            bass = _GERMAN_READ.get(bass, bass)
        return Chord(root=None, suffix="", bass=bass, quality=MAJOR,
                     blank=True, optional=optional)
    if token.startswith("/"):
        # "/G" alone -> blank chord with a bass note
        bass = token[1:]
        if not re.fullmatch(r"[A-Ha-h](?:[#b\u266f\u266d\u266e]+)?", bass):
            return None
        bass = _norm_note(bass)
        if german:
            bass = _GERMAN_READ.get(bass, bass)
        return Chord(blank=True, bass=bass, quality=NONE,
                     optional=optional)
    m = _RE_CHORD.match(token)
    if not m:
        return None
    root_raw = m.group("root")
    rest = m.group("rest") or ""
    bass = m.group("bass")
    quality, suffix = _parse_quality(root_raw, rest)
    if quality is None:
        return None
    root = _norm_note(root_raw)
    if german:
        root = _GERMAN_READ.get(root, root)
    if bass:
        bass = _norm_note(bass)
        if german:
            bass = _GERMAN_READ.get(bass, bass)
    return Chord(root=root, suffix=suffix, bass=bass, quality=quality,
                 optional=optional)


def _norm_note(n: str) -> str:
    n = (n.replace("\u266f", "#").replace("\u266d", "b")
         .replace("\u266e", ""))
    return n[:1].upper() + n[1:]


#: a parenthesis written onto a chord that belongs to it: ``(add9)``,
#: ``(sus4)``, ``(b9,#11)``.  Any other ``(`` opens a repeat.
_PAREN_ITEM = r"(?:add[#b\u266f\u266d]?\d+|sus[24]?|[#b\u266f\u266d]?\d+)"
PAREN_PATTERN = r"\(%s(?:,?%s)*\)" % (_PAREN_ITEM, _PAREN_ITEM)

_TOKEN_RE = re.compile(
    r"""(?:
      (?P<hdim>m7b5|\u00f87|\u00f8)
    | (?P<dim>dim7|dim|o7|\u00b07|o|\u00b0)
    | (?P<maj>maj|Maj|MAJ|\u0394|\u2206|\u25b3|j|M)
    | (?P<min>min|mi|m|-)
    | (?P<aug>aug|\+)
    | (?P<sus>sus2|sus4|sus)
    | (?P<alt>alt)
    | (?P<add>add(?:[#b])?(?:13|11|9|7|6|5|4|2))
    | (?P<ext>/9|[b#]?(?:13|11|9|7|6|5|4|2))
    )""",
    re.X,
)
_RULE_ORDER = ("hdim", "dim", "maj", "min", "aug", "alt", "sus", "add", "ext")


def _parse_quality(root_raw: str, rest: str):
    """Return ``(quality, canonical_suffix)`` or ``(None, None)``."""
    lower_root = root_raw[:1].islower()
    rest = rest.replace("\u266f", "#").replace("\u266d", "b")
    # ``Am(maj7)`` reads as ``Ammaj7``
    rest = re.sub(r"\((maj|Maj|MAJ|j|M|\u0394|\u25b3)(7|9|11|13)\)",
                  r"\1\2", rest)
    # ``(add9)``/``(sus4)`` read as ``add9``/``sus4``, ``(b9,#11)`` as ``(b9#11)``
    rest = re.sub(r"\(((?:add|sus)[^(),]*)\)", r"\1", rest)
    rest = re.sub(r",(?=[^()]*\))", "", rest)
    # ``C7-9`` = C7b9, ``C7+5`` = C7#5 (only after a number: ``C-7``, ``C+7``)
    rest = re.sub(r"(?<=\d)-(?=5|9|11|13)", "b", rest)
    rest = re.sub(r"(?<=\d)\+(?=5|9|11)", "#", rest)

    quality = MAJOR
    parts: list[str] = []
    minor_marker = lower_root
    i = 0
    while i < len(rest):
        if rest[i] == "(":
            # parenthesized alteration(s), e.g. B(b5), Eb7(b9b13), A(b5)sus2
            k = rest.find(")", i)
            if k < 0:
                return None, None
            group = rest[i + 1:k]
            if not re.fullmatch(r"(?:[b#]?\d+)+", group):
                return None, None
            parts.append("(" + group + ")")
            i = k + 1
            continue
        m = _TOKEN_RE.match(rest, i)
        if m is None:
            return None, None
        kind = next(k for k in _RULE_ORDER if m.group(k) is not None)
        raw = m.group(kind)
        i = m.end()
        if kind == "hdim":
            quality = HDIM
            parts.insert(0, "m7b5")
        elif kind == "dim":
            if quality == MAJOR and not parts:
                quality = DIM
            parts.append("dim7" if raw.endswith("7") else "dim")
        elif kind == "maj":
            # a triangle with no number of its own means maj7 (SPEC 2.1)
            alone = raw in ("\u0394", "\u2206", "\u25b3") \
                and not re.match(r"\(?(?:6|7|9|11|13)|/9", rest[i:])
            parts.append("maj7" if alone else "maj")
        elif kind == "min":
            if quality == MAJOR and not parts:
                quality = MINOR
            minor_marker = False
        elif kind == "aug":
            if quality == MAJOR and not parts:
                quality = AUG
            else:
                parts.append("+")
        elif kind == "alt":
            parts.append("alt")
        elif kind == "add":
            parts.append(raw)
        elif kind == "sus":
            if quality == MAJOR and not parts and raw == "sus":
                quality = SUS
                parts.append("sus")
            else:
                parts.append("sus" if raw == "sus" else raw)
        elif kind == "ext":
            if raw in ("4", "2") and not parts:
                # shorthand for sus4/sus2, but rendered as plain digit
                parts.append(raw)
            elif raw == "5" and not parts:
                quality = POWER
                parts.append("5")
            else:
                parts.append(raw)

    if minor_marker and quality == MAJOR:
        quality = MINOR
    if quality == MAJOR and "+" in parts:
        # ``Ab7+`` reads as augmented: normalise to ``Ab+7``
        parts.remove("+")
        quality = AUG

    if quality == MINOR:
        suffix = "m" + "".join(parts)
    elif quality == HDIM:
        suffix = "m7b5" + "".join(p for p in parts if p != "m7b5")
    elif quality == DIM:
        extra = "".join(p for p in parts if p not in ("dim", "dim7"))
        suffix = ("dim7" if "dim7" in parts else "dim") + extra
    elif quality == AUG:
        suffix = "+" + "".join(parts)
    else:
        suffix = "".join(parts)
    return quality, suffix


def looks_like_chord(token: str) -> bool:
    """Cheap test used by the tokenizer to separate chords from words."""
    t = token.strip()
    if not t:
        return False
    if t in (".", ".."):
        return False
    if _RE_NC.match(t) or _RE_BLANK.match(t):
        return True
    if t.startswith("/"):
        return bool(re.match(r"^/[A-Ha-h]", t))
    return parse_chord(t) is not None
