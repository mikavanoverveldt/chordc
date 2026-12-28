"""Font handling.

The reference implementation uses custom (licensed) fonts.  We do a
**clean-room substitution** with bundled OFL fonts.  A chart has two choices:
``chord_font`` for chord symbols and ``text_font`` for everything else.
If the bundled files cannot be loaded, Helvetica is the fallback.  Licences:
see ``fonts_data/OFL*.txt``.
"""

from __future__ import annotations

import functools
import os
import struct
from typing import Optional

#: bundled OFL family (Patrick Hand default plus selectable families)
_FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts_data")
_BUNDLED_FILES = {
    "BonaNova": "BonaNova-Regular.ttf",
    "BonaNova-Bold": "BonaNova-Bold.ttf",
    "BonaNova-Italic": "BonaNova-Italic.ttf",
    "chordsheet-font": "chordsheet-font.ttf",
    "PatrickHand": "PatrickHand-Regular.ttf",
    "Inter": "Inter-Regular.ttf",
}
#: used when the bundle is unavailable; keeps output working everywhere
_BUNDLED_FALLBACK = {
    "BonaNova": "Helvetica",
    "BonaNova-Bold": "Helvetica-Bold",
    "BonaNova-Italic": "Helvetica-Oblique",
    "chordsheet-font": "Helvetica",
    "PatrickHand": "Helvetica",
    "Inter": "Helvetica",
}

#: what ``text_font`` and ``chord_font`` may be; the first is the default
TEXT_FONTS = ("PatrickHand", "BonaNova", "Inter")
CHORD_FONTS = ("chordsheet-font",) + TEXT_FONTS

#: logical text font -> style; only Bona Nova bundles bold and italic faces
_TEXT_STYLE = {
    "headline": "bold", "body": "", "footer": "", "section": "",
    "section_bold": "bold", "section_italic": "italic", "lyrics": "",
    "lyrics_bold": "bold", "lyrics_italic": "italic",
    "lyrics_bolditalic": "bold", "dynamic": "bold",
}
_SERIF_FACES = {"bold": "BonaNova-Bold", "italic": "BonaNova-Italic"}

#: ``None`` = not tried yet, otherwise whether registration succeeded
_bundled_ready: Optional[bool] = None

def _ensure_bundled() -> bool:
    """Register the bundled OFL fonts once; return whether they are usable."""
    global _bundled_ready
    if _bundled_ready is not None:
        return _bundled_ready
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except Exception:  # pragma: no cover - reportlab missing
        _bundled_ready = False
        return False
    try:
        for name, filename in _BUNDLED_FILES.items():
            path = os.path.join(_FONT_DIR, filename)
            if not os.path.exists(path):
                _bundled_ready = False
                return False
            font = TTFont(name, path)
            _lining_figures(font.face)
            pdfmetrics.registerFont(font)
    except Exception:  # pragma: no cover - broken/incompatible font
        _bundled_ready = False
        return False
    _bundled_ready = True
    return True


def bundled_path(name: str) -> str:
    """File of a bundled font."""
    return os.path.join(_FONT_DIR, _BUNDLED_FILES[name])


def _usable(name: str) -> str:
    """Fall back to a base-14 font when a bundled font is unavailable."""
    if name in _BUNDLED_FALLBACK:
        if _ensure_bundled():
            return name
        return _BUNDLED_FALLBACK[name]
    return name


def _choice(settings, attr: str, choices: tuple) -> str:
    value = getattr(settings, attr, None)
    return value if value in choices else choices[0]


def resolve(font: str, settings=None) -> str:
    """Map a *logical* font name to an actual (registered) font name."""
    if font == "chord":
        return _usable(_choice(settings, "chord_font", CHORD_FONTS))
    if font in _TEXT_STYLE:
        name = _choice(settings, "text_font", TEXT_FONTS)
        if name == "BonaNova":
            name = _SERIF_FACES.get(_TEXT_STYLE[font], name)
        return _usable(name)
    return _usable(font)


def synthetic_italic(font: str, settings=None) -> bool:
    """Whether ``font`` should be drawn with a synthetic oblique transform."""
    if font == "dynamic":           # slants Bona Nova's bold face too
        return True
    return ((_TEXT_STYLE.get(font) == "italic" or font == "lyrics_bolditalic")
            and _choice(settings, "text_font", TEXT_FONTS) != "BonaNova")


def synthetic_bold(font: str, settings=None) -> bool:
    """Whether ``font`` should be emboldened by stroking its outlines."""
    return (_TEXT_STYLE.get(font) == "bold"
            and _choice(settings, "text_font", TEXT_FONTS) != "BonaNova")


@functools.lru_cache(maxsize=16384)
def _lnum_glyphs(data: bytes) -> dict[int, int]:
    """Glyph substitutions of a GSUB ``lnum`` feature (single substitution)."""
    def u16(o: int) -> int:
        return struct.unpack_from(">H", data, o)[0]
    feats, lookups = u16(6), u16(8)
    indices: list[int] = []
    for i in range(u16(feats)):
        rec = feats + 2 + i * 6
        if data[rec:rec + 4] == b"lnum":
            ft = feats + u16(rec + 4)
            indices += [u16(ft + 4 + 2 * k) for k in range(u16(ft + 2))]
    out: dict[int, int] = {}
    for li in indices:
        lk = lookups + u16(lookups + 2 + 2 * li)
        for k in range(u16(lk + 4)):
            st, kind = lk + u16(lk + 6 + 2 * k), u16(lk)
            if kind == 7:                                   # extension
                kind = u16(st + 2)
                st += struct.unpack_from(">I", data, st + 4)[0]
            if kind != 1:
                continue
            cov = st + u16(st + 2)
            if u16(cov) == 1:
                glyphs = [u16(cov + 4 + 2 * j) for j in range(u16(cov + 2))]
            else:
                glyphs = [g for j in range(u16(cov + 2))
                          for g in range(u16(cov + 4 + 6 * j),
                                         u16(cov + 6 + 6 * j) + 1)]
            delta = struct.unpack_from(">h", data, st + 4)[0]
            for j, g in enumerate(glyphs):
                out[g] = ((g + delta) & 0xFFFF if u16(st) == 1
                          else u16(st + 6 + 2 * j))
    return out


def _lining_figures(face) -> None:
    """Map the digits to the font's lining figures (Bona Nova defaults to
    old-style ones).  reportlab cannot apply OpenType features, so the
    ``lnum`` substitution is baked into the character map instead."""
    try:
        subst = _lnum_glyphs(face.get_table("GSUB"))
        for ch in range(ord("0"), ord("9") + 1):
            g = subst.get(face.charToGlyph.get(ch))
            if g is not None:
                face.charToGlyph[ch] = g
                face.charWidths[ch] = (face.hmetrics[g][0] * 1000.0
                                       / face.unitsPerEm)
    except Exception:  # pragma: no cover - no or unusual GSUB table
        pass


def _string_width(txt: str, name: str, size: float) -> float:
    """Cached width of ``txt`` for an already resolved font name."""
    try:
        from reportlab.pdfbase import pdfmetrics
        return pdfmetrics.stringWidth(txt, name, size)
    except Exception:  # pragma: no cover - reportlab missing
        return len(txt) * size * 0.5


def text_width(txt: str, font: str, size: float, settings=None) -> float:
    """Width of ``txt`` in points, as drawn (after glyph replacement)."""
    txt = sanitize_text(txt, font, settings)[0]
    return sum(_string_width(run, face, size)
               for run, face in split_faces(txt, font, settings))


def _faces(font: str, ch: str, settings=None) -> list[str]:
    """The faces that may draw ``ch`` in ``font``: the selected one, then the
    bundled Bona Nova (in the same style) and Inter.  Music signs in chord
    text keep their ASCII fallback instead."""
    faces = [resolve(font, settings)]
    if font in _TEXT_STYLE or (font == "chord" and ch not in _MUSIC_FALLBACK):
        serif = _SERIF_FACES.get(_TEXT_STYLE.get(font), "BonaNova")
        faces += [_usable(serif), _usable("Inter")]
    return faces


def split_faces(txt: str, font: str, settings=None) -> list[tuple[str, str]]:
    """Split ``txt`` into ``(run, face)`` pairs so that each character is
    drawn by the first face that has it.  Measuring and drawing share this."""
    runs: list[tuple[str, str]] = []
    for ch in txt:
        faces = _faces(font, ch, settings)
        face = next((f for f in faces if _has(f, ch)), faces[0])
        if runs and runs[-1][1] == face:
            runs[-1] = (runs[-1][0] + ch, face)
        else:
            runs.append((ch, face))
    return runs


def place_parts(parts: list, font: str, size: float, settings=None
                ) -> tuple[list, float]:
    """Position chord display parts (:func:`chordc.chord.glyph_parts`).

    Returns ``([(text, x, dy, part_size), ...], width)`` in points relative
    to the chord origin.
    """
    out = []
    pen = 0.0
    for text, factor, dy, dx, advance in parts:
        if text:
            out.append((text, pen + dx * size, dy * size, size * factor))
        pen += (text_width(text, font, size * factor, settings)
                if advance is None else advance * size)
    return out, pen


def place_runs(txt: str, parts, font: str, size: float, settings=None
               ) -> tuple[list, float]:
    """What a renderer draws for one text primitive: ``([(text, face, x, dy,
    size), ...], width)``, relative to the text origin."""
    if parts:
        placed, width = place_parts(parts, font, size, settings)
    else:
        placed, width = [(txt, 0.0, 0.0, size)], text_width(txt, font, size,
                                                            settings)
    out = []
    for text, x, dy, part_size in placed:
        for run, face in split_faces(text, font, settings):
            out.append((run, face, x, dy, part_size))
            x += _string_width(run, face, part_size)
    return out, width


#: characters that have a sensible ASCII fallback in the built-in fonts
_MUSIC_FALLBACK = {
    "\u266d": "b",      # flat
    "\u266f": "#",      # sharp
    "\u266e": "",       # natural (implicit)
    "\u0394": "M",      # Greek delta (major 7)
    "\u2206": "M",      # increment (major 7)
    "\u25b3": "M",      # white up-pointing triangle (major 7)
    "\u00b0": "o",      # degree / diminished circle
}

#: logical fonts that are rendered with a PDF base-14 font
_BASE14 = {
    "Helvetica", "Helvetica-Bold", "Helvetica-Oblique",
    "Helvetica-BoldOblique", "Times-Roman", "Times-Bold", "Times-Italic",
    "Times-BoldItalic", "Courier", "Courier-Bold", "Courier-Oblique",
    "Courier-BoldOblique", "Symbol", "ZapfDingbats",
}


@functools.lru_cache(maxsize=None)
def _font_supports(name: str) -> Optional[frozenset]:
    """Set of supported characters for ``name`` (``None`` = assume all)."""
    try:
        from reportlab.pdfbase import pdfmetrics
        face = pdfmetrics.getFont(name).face
    except Exception:  # pragma: no cover - reportlab missing
        return None
    glyphs = getattr(face, "charToGlyph", None)
    if glyphs is not None and not isinstance(glyphs, dict):
        glyphs = None
    if glyphs:                                   # an embedded TTF
        return frozenset(chr(code) for code in glyphs if 0 <= code <= 0x10FFFF)
    if name in _BASE14 or name.startswith(("Helvetica", "Times", "Courier")):
        # base-14 fonts use WinAnsiEncoding
        out = set()
        for code in range(256):
            try:
                out.add(bytes([code]).decode("cp1252"))
            except UnicodeDecodeError:
                continue
        return frozenset(out)
    return None


def _has(face: str, ch: str) -> bool:
    supported = _font_supports(face)
    return supported is None or ch in supported


def supports_char(ch: str, font: str = "body", settings=None) -> bool:
    """Whether some face of ``font`` can draw ``ch`` (unknown = assume yes)."""
    return any(_has(face, ch) for face in _faces(font, ch, settings))


def sanitize_text(txt: str, font: str = "body",
                  settings=None) -> tuple[str, list[str]]:
    """Replace characters no face of ``font`` can draw.

    Musical accidental signs are mapped to their ASCII equivalents; every
    other unsupported character (CJK, emoji, controls) becomes ``?`` so no
    missing-glyph box is ever drawn.  Returns ``(clean_text, dropped_chars)``.
    """
    if not txt:
        return txt, []
    out: list[str] = []
    dropped: list[str] = []
    for ch in txt:
        if ch in ("\n", "\r", "\t"):
            out.append(" ")
            continue
        if supports_char(ch, font, settings):
            out.append(ch)
            continue
        mapped = _MUSIC_FALLBACK.get(ch, ch)
        if mapped == "":
            continue
        if ch in _MUSIC_FALLBACK and supports_char(mapped, font, settings):
            # a musical sign the font lacks, with an ASCII fallback: keep it
            out.append(mapped)
        else:
            out.append("?")
            dropped.append(ch)
    return "".join(out), dropped


def wrap_width(txt: str, font: str, size: float, width: float,
               settings=None) -> list[str]:
    """Greedy word-wrap (used by the lyrics page and long text lines)."""
    words = txt.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        probe = cur + " " + w
        if text_width(probe, font, size, settings) <= width:
            cur = probe
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines
