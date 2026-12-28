"""Public, JSON-friendly API for the editor and other integrations.

This module is additive-only: :mod:`chordc` keeps its historical functions
(``parse``, ``layout``, ``render_pdf``, ``compile_source`` …) and this facade
adds the stable editor contract documented in ``API.md``.

Coordinates are PDF points with a top-left origin (x right, y down), the same
system the layout engine uses internally.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Optional

from .inline_lyrics import CHORD_MARK_RE
from .layout import LayoutResult
from .fonts import CHORD_FONTS, TEXT_FONTS
from .parser import Warning

__all__ = ["api_version", "layout_json", "stable_json", "diagnostics",
           "locate", "rows_for_line", "chord_info", "diatonic_chords",
           "transpose_preview", "diagram", "compile", "schema", "tokens",
           "effective_options", "transpose_source", "lint", "compile_book",
           "lyrics_preview"]

#: Increment only for a breaking change to a documented shape.
api_version = 1


# --------------------------------------------------------------------------
# JSON helpers
# --------------------------------------------------------------------------


def _round(value: float) -> float:
    """Round a float deterministically; normalise ``-0.0``."""
    number = round(float(value), 3)
    return 0.0 if number == 0 else number


def jsonable(value: Any) -> Any:
    """Recursively convert dataclass-adjacent values to plain JSON data."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return 0.0
        return _round(value)
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(v) for v in value]
    if isinstance(value, Warning):
        return diagnostic_to_dict(value)
    if hasattr(value, "__dataclass_fields__"):
        return {k: jsonable(getattr(value, k))
                for k in value.__dataclass_fields__}
    return str(value)


def stable_json(payload: Any) -> str:
    """Stable JSON text: sorted keys, rounded floats, trailing newline."""
    return json.dumps(jsonable(payload), sort_keys=True, indent=2,
                      ensure_ascii=False) + "\n"


def empty_src() -> dict:
    """The neutral source span used by chrome and untied graphics."""
    return {"line": 0, "col_start": 0, "col_end": 0}


def _prim_json(p: Any) -> dict:
    meta = jsonable(p.meta)
    return {
        "kind": p.kind,
        "x": p.x,
        "y": p.y,
        "text": p.text,
        "font": p.font,
        "size": p.size,
        "color": p.color,
        "align": p.align,
        "width": p.width,
        "height": p.height,
        "x2": p.x2,
        "y2": p.y2,
        "line_width": p.line_width,
        "points": p.points,
        "fill": p.fill,
        "dash": p.dash,
        "meta": meta,
        "src": meta.get("src") or empty_src(),
    }


def _row_json(index: int, row: Any) -> dict:
    sources = list(row.bar_sources or [])
    bars = []
    for k, (x0, x1) in enumerate(row.bars):
        src = sources[k] if k < len(sources) else empty_src()
        bars.append({"x0": x0, "x1": x1, "src": src})
    return {
        "index": index,
        "page": row.page,
        "edges": row.edges,
        "bars": bars,
        "volta_spans": row.volta_spans,
        "repeat_open": row.repeat_open,
        "repeat_close": row.repeat_close,
        "repeat_continues": row.repeat_continues,
        "top": row.top,
        "bottom": row.bottom,
        "left": row.left,
        "right": row.right,
        "src": row.src or empty_src(),
    }


def _row_box(index: int, row: dict) -> dict:
    return {
        "row": index,
        "top": row["top"],
        "bottom": row["bottom"],
        "left": row["left"],
        "right": row["right"],
        "src": row["src"],
    }


def layout_json(result: LayoutResult) -> dict:
    """Serialise a :class:`LayoutResult` into stable, JSON-friendly data."""
    rows = [_row_json(index, row)
            for index, row in enumerate(result.rows)]
    pages = []
    for index, page in enumerate(result.pages):
        pages.append({
            "index": index,
            "width": page.width,
            "height": page.height,
            "rows": [_row_box(k, row) for k, row in enumerate(rows)
                     if row["page"] == index],
            "primitives": [_prim_json(p) for p in page.prims],
        })
    first = result.pages[0] if result.pages else None
    return {
        "api_version": api_version,
        "metadata": jsonable(result.metadata),
        "page_size": {
            "width": first.width if first else 0.0,
            "height": first.height if first else 0.0,
        },
        "pages": pages,
        "rows": rows,
    }


def _rows_data(result: Any) -> list:
    if isinstance(result, LayoutResult):
        return layout_json(result)["rows"]
    if isinstance(result, dict):
        rows = result.get("rows")
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    return []


def locate(result: Any, page: int, x: float, y: float) -> Optional[dict]:
    """Return the row box containing top-left point ``(page, x, y)``."""
    try:
        page = int(page)
        x = float(x)
        y = float(y)
    except (TypeError, ValueError):
        return None
    rows = _rows_data(result)
    for row in rows:
        try:
            if int(row.get("page", -1)) != page:
                continue
            if not (float(row["left"]) <= x <= float(row["right"])):
                continue
            if not (float(row["top"]) <= y <= float(row["bottom"])):
                continue
        except (KeyError, TypeError, ValueError):
            continue
        return row
    return None


def rows_for_line(result: Any, line: int) -> list[dict]:
    """Return every row whose source span covers 1-based ``line``."""
    try:
        line = int(line)
    except (TypeError, ValueError):
        return []
    out = []
    for row in _rows_data(result):
        src = row.get("src") or {}
        try:
            start = int(src.get("line") or 0)
            end = int(src.get("end_line") or start)
        except (TypeError, ValueError):
            continue
        if start and start <= line <= max(start, end):
            out.append(row)
    return out


# --------------------------------------------------------------------------
# Chord helpers
# --------------------------------------------------------------------------

_STYLE_FIELDS = ("maj7_style", "minor_style", "dim_style", "hdim_style")


def _chord_style(style: Any = None):
    from .chord import ChordStyle
    if style is None:
        return ChordStyle()
    if not isinstance(style, dict):
        raise ValueError("style must be an object")
    values = {k: style[k] for k in _STYLE_FIELDS if k in style}
    return ChordStyle(**values)


def _key_tonic(key: str) -> str:
    from .chord import note_to_pc
    name = str(key).strip()
    if not name:
        raise ValueError("empty key")
    note_to_pc(name)                      # validates the leading note name
    return name


def chord_info(name: str, style: Any = None, key: Optional[str] = None) -> dict:
    """Describe one chord symbol for the editor inspector.

    ``style`` may also be a flat options object (``style``/``key``/
    ``diagram_dict``/``show_diagrams``), which is what the editor sends.
    """
    if not isinstance(name, str):
        raise ValueError("chord name must be a string")
    from .chord import note_to_pc, parse_chord
    options = style if isinstance(style, dict) else {}
    if key is None and options.get("key"):
        key = str(options["key"])
    raw = name.strip()
    if not raw:
        return {"ok": False, "input": name, "error": "empty chord name"}
    german_read = options.get("note_reading") == "german"
    german_write = options.get("note_writing") == "german"
    try:
        chord = parse_chord(raw, german=german_read)
        styles = _chord_style(style)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "input": name, "error": str(exc)}
    if chord is None:
        return {"ok": False, "input": name,
                "error": f"not a chord symbol: {raw!r}"}
    item = {
        "ok": True,
        "input": name,
        "root": chord.root,
        "root_pc": note_to_pc(chord.root) if chord.root else None,
        "quality": chord.quality,
        "suffix": chord.suffix,
        "bass": chord.bass,
        "bass_pc": note_to_pc(chord.bass) if chord.bass else None,
        "optional": chord.optional,
        "blank": chord.blank,
        "nc": chord.nc,
        "text": chord.text(styles, german=german_write),
        "parts": [[text, kind] for text, kind
                  in chord.parts(styles, german=german_write)],
        "nns": None,
        "diagram": None,
    }
    if key:
        try:
            item["nns"] = chord.to_nns(
                note_to_pc(_key_tonic(key), german_read), german=german_write)
        except (ValueError, TypeError) as exc:
            return {"ok": False, "input": name, "error": str(exc)}
    dictionary = options.get("diagram_dict") or "guitar"
    if options.get("show_diagrams", True) and dictionary != "none":
        import dataclasses
        # look the shape up by its international symbol
        base = dataclasses.replace(chord, optional=False)
        shape = diagram(base.text(), dictionary)
        if shape.get("ok"):
            item["diagram"] = shape
    return item


#: interval, quality, triad suffix and seventh suffix of the two diatonic modes
_MODES = {
    "major": {
        "steps": [0, 2, 4, 5, 7, 9, 11],
        "quality": ["maj", "min", "min", "maj", "maj", "min", "dim"],
        "triad": ["", "m", "m", "", "", "m", "dim"],
        "seventh": ["maj7", "m7", "m7", "maj7", "7", "m7", "m7b5"],
        "roman": ["I", "ii", "iii", "IV", "V", "vi", "vii"],
    },
    "minor": {
        "steps": [0, 2, 3, 5, 7, 8, 10],
        "quality": ["min", "dim", "maj", "min", "min", "maj", "maj"],
        "triad": ["m", "dim", "", "m", "m", "", ""],
        "seventh": ["m7", "m7b5", "maj7", "m7", "m7", "maj7", "7"],
        "roman": ["i", "ii", "III", "iv", "v", "VI", "VII"],
    },
}

_NNS_MARK = {"maj": "", "min": "m", "dim": "\u00b0", "aug": "+",
             "hdim": "\u00f8"}


def _split_key(key: str) -> tuple[str, str]:
    """``"F#m"`` -> ``("F#", "minor")``; raises ``ValueError`` if invalid."""
    import re
    name = str(key).strip()
    match = re.fullmatch(
        r"([A-Ga-hH](?:[#b\u266f\u266d\u266e]{0,2}))"
        r"(?:\s*(major|minor|maj|min|m|-))?", name, re.I)
    if not match:
        raise ValueError(f"not a key: {key!r}")
    tonic, suffix = match.group(1), (match.group(2) or "").lower()
    mode = "minor" if suffix in ("minor", "min", "m", "-") else "major"
    from .chord import note_to_pc
    note_to_pc(tonic)
    return tonic, mode


def diatonic_chords(key: str) -> dict:
    """The seven triads/sevenths of a major or natural-minor key."""
    if not isinstance(key, str):
        raise ValueError("key must be a string")
    from .chord import key_prefers_flats, note_to_pc, pc_to_name
    try:
        tonic, mode = _split_key(key)
        key_pc = note_to_pc(tonic)
    except ValueError as exc:
        return {"ok": False, "key": key, "error": str(exc)}
    # use a plain mode suffix so ``key_prefers_flats`` recognises "C minor"
    prefer_flats = bool(key_prefers_flats(
        tonic + ("m" if mode == "minor" else "")))
    table = _MODES[mode]
    chords = []
    for i, step in enumerate(table["steps"]):
        pc = (key_pc + step) % 12
        root = pc_to_name(pc, prefer_flats)
        quality = table["quality"][i]
        chords.append({
            "degree": str(i + 1),
            "roman": table["roman"][i],
            "root": root,
            "pc": pc,
            "quality": quality,
            "triad": root + table["triad"][i],
            "seventh": root + table["seventh"][i],
            "nns": str(i + 1) + _NNS_MARK.get(quality, ""),
        })
    return {
        "ok": True,
        "key": key,
        "mode": mode,
        "tonic": pc_to_name(key_pc, prefer_flats),
        "tonic_pc": key_pc,
        "chords": chords,
    }


def _front_matter_key(text: str) -> Optional[str]:
    lines = text.splitlines()
    start = 0
    while start < len(lines) and lines[start].strip()[:1] in ("", "#"):
        start += 1
    if start >= len(lines) or lines[start].strip() != "---":
        return None
    for raw in lines[start + 1:]:
        if raw.strip() == "---":
            return None
        match = re.match(r"^\s*key\s*:\s*(.*)$", raw, re.I)
        if match:
            return match.group(1).strip() or None
    return None


def transpose_preview(text: str, by: Optional[int] = None,
                      key: Optional[str] = None,
                      source_key: Optional[str] = None) -> dict:
    """Preview a source transposition with a per-chord change list."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    from .chord import key_prefers_flats, note_to_pc, parse_chord
    from .compile import key_offset
    from .transpose import shift_key, transpose_source

    try:
        offset = 0 if by is None else int(by)
    except (TypeError, ValueError):
        raise ValueError("by must be an integer")
    resolved_source = source_key or _front_matter_key(text)
    target = key
    if target is not None:
        try:
            note_to_pc(str(target))
        except (ValueError, TypeError) as exc:
            return {"ok": False, "source": text, "error": str(exc)}
        if resolved_source:
            try:
                offset += key_offset(str(target), resolved_source, False)
            except (ValueError, TypeError):
                offset = 0
    if target:
        target_key = shift_key(target, int(by)) if by and int(by) % 12 else target
    else:
        target_key = (shift_key(resolved_source, offset)
                      if resolved_source else None)
    prefer_flats = (key_prefers_flats(target_key)
                    if target_key else None)
    try:
        new_text = transpose_source(text, 0 if by is None else int(by), key=target,
                                    source_key=resolved_source)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "source": text, "error": str(exc)}

    changes = []
    for span in tokens(text)["spans"]:
        if span["type"] != "chord":
            continue
        chord = parse_chord(span["text"])
        if chord is None:
            continue
        shifted = chord.transposed(offset, prefer_flats)
        changes.append({
            "line": span["line"],
            "col": span["col"],
            "from": span["text"],
            "to": shifted.text(),
        })
    from .parser import parse
    warnings = [diagnostic_to_dict(w) for w in parse(text).warnings]
    return {
        "ok": True,
        "by": offset,
        "source_key": resolved_source,
        "target_key": target_key,
        "source": text,
        "text": new_text,
        "chords": changes,
        "warnings": warnings,
    }


def diagram(name: str, dictionary: str = "guitar") -> dict:
    """Return a built-in chord diagram as JSON-friendly data."""
    if not isinstance(name, str):
        raise ValueError("chord name must be a string")
    if not isinstance(dictionary, str):
        raise ValueError("dictionary must be a string")
    from .chord import parse_chord
    from .diagrams import _plot, lookup, parse_frets
    from . import bass_diagrams
    raw = name.strip()
    # ``Am7?`` is an optional chord: look up the shape for ``Am7``.
    if raw.endswith("?") and len(raw) > 1:
        raw = raw[:-1]
    bass = bass_diagrams.arpeggio(dictionary, parse_chord(raw)) \
        if dictionary in bass_diagrams.TUNINGS else None
    frets_text = bass.frets if bass else lookup(dictionary, raw)
    if not frets_text:
        return {"ok": False, "name": name, "dictionary": dictionary}
    frets = parse_frets(frets_text)
    if not frets:
        return {"ok": False, "name": name, "dictionary": dictionary}
    base_fret, rows = _plot(bass.positions() if bass else frets)
    # built-in dictionaries carry fret numbers only; custom fingerings are
    # not part of this helper (the layout path reads them from the document).
    fingering = None
    positions = [{"string": i + 1, "fret": fret, "finger": None}
                 for i, fret in enumerate(frets)]
    if bass:                    # possibly two notes on a string, each marked
        positions = [{"string": i + 1, "fret": fret, "finger": None,
                      "label": label} for i, fret, label in bass.dots]
    return {
        "ok": True,
        "name": name,
        "dictionary": dictionary,
        "strings": len(frets),
        "frets": frets,
        "frets_text": frets_text,
        "fingering": fingering,
        "base_fret": base_fret,
        "rows": rows,
        "positions": positions,
    }


# --------------------------------------------------------------------------
# Diagnostics
# --------------------------------------------------------------------------


def diagnostic_to_dict(w: Warning, file: Optional[str] = None) -> dict:
    """One diagnostic in the stable editor shape (see ``API.md``)."""
    line = max(0, int(getattr(w, "line", 0) or 0))
    col = max(0, int(getattr(w, "col", 0) or 0))
    end_line = int(getattr(w, "end_line", 0) or 0) or line
    end_col = int(getattr(w, "end_col", 0) or 0)
    if not end_col:
        end_col = col + 1 if col else 0
    item = {
        "severity": getattr(w, "severity", "warning") or "warning",
        "code": getattr(w, "code", "") or "warning",
        "message": str(getattr(w, "message", w)),
        "line": line,
        "column": col,
        "col": col,
        "end_line": end_line,
        "end_column": end_col,
        "end_col": end_col,
        "range": {"line": line, "col": col, "end_line": end_line,
                  "end_col": end_col},
    }
    fix = getattr(w, "fix", None)
    if fix:
        item["fix"] = jsonable(fix)
    label = file or getattr(w, "file", "")
    if label:
        item["file"] = label
    return item


def diagnostics(result: LayoutResult) -> list[dict]:
    """Serialisable diagnostics (compat wrapper around the compile module)."""
    return [diagnostic_to_dict(w) for w in result.warnings]


# --------------------------------------------------------------------------
# Options schema
# --------------------------------------------------------------------------

GROUPS = ["Page", "Chords", "Transposition", "Nashville", "Diagrams",
          "Text", "Output"]

_MISSING = object()


def _entry(name: str, label: str, group: str, type_: str, *,
           enum: Optional[list] = None, minimum: Any = None,
           maximum: Any = None, default: Any = _MISSING, help: str = "",
           cli: Optional[list] = None, target: str = "settings",
           hidden: bool = False) -> dict:
    if default is _MISSING:
        from .config import Settings
        from .compile import RenderOptions
        if name in Settings.__dataclass_fields__:
            default = getattr(Settings(), name)
        elif name in RenderOptions.__dataclass_fields__:
            default = getattr(RenderOptions(), name)
        else:
            default = None
    return {
        "name": name,
        "label": label,
        "group": group,
        "type": type_,
        "enum": enum,
        "min": minimum,
        "max": maximum,
        "default": jsonable(default),
        "help": help,
        "cli": list(cli or []),
        "target": target,
        "hidden": hidden,
    }


#: The single source of truth for option metadata.  Every CLI flag in every
#: subcommand must appear in one ``cli`` list (enforced by the test suite).
_OPTION_SPECS: list[dict] = [
    # -- Page ----------------------------------------------------------
    _entry("paper", "Paper size", "Page", "enum",
           enum=["a4", "letter", "legal"], default="a4",
           help="paper size", cli=["--paper"]),
    _entry("orientation", "Orientation", "Page", "enum",
           enum=["portrait", "landscape"], default="portrait",
           help="page orientation", cli=["--orientation"]),
    _entry("font_size", "Font size", "Page", "enum", enum=["XL", "L", "M", "S", "XS"],
           default="M", help="chord/text size preset (L, XL: large print)",
           cli=["--font-size"]),
    _entry("bars_per_row", "Bars per row", "Page", "integer", minimum=1,
           maximum=16, default=4,
           help="default number of bars per row", cli=["--bars-per-row"]),
    _entry("bar_numbers", "Bar numbers", "Page", "enum",
           enum=["off", "row", "section"], default="off",
           help="number the first bar of each row", cli=["--bar-numbers"]),
    _entry("align", "Chord alignment", "Page", "enum",
           enum=["left", "center", "right"], default="left",
           help="chord alignment inside a bar", cli=["--align"]),
    _entry("footer", "Footer", "Page", "boolean", default=True,
           help="draw the footer line", cli=["--no-footer"]),
    _entry("show_copyright", "Always print copyright", "Page", "boolean",
           default=False, cli=["--show-copyright"],
           help="print the copyright line even without a CCLI number"),
    _entry("page_numbers", "Page numbers", "Page", "enum",
           enum=["1", "1/3", "off"], default="1/3",
           help="footer page-number format", cli=["--page-numbers"]),
    _entry("turn_cues", "Page turn cues", "Page", "boolean", default=False,
           help="'turn: ...' at the foot of a page, '(cont.)' on the next",
           cli=["--turn-cues"]),
    _entry("footer_url", "Footer URL", "Page", "text", default="",
           help="left footer text when the chart has no url"),
    _entry("offset_left", "Left grid offset", "Page", "number", default=0.0,
           help="narrow the chord grid from the left (pt)"),
    _entry("offset_right", "Right grid offset", "Page", "number",
           default=0.0, help="narrow the chord grid from the right (pt)"),
    _entry("canvas_color", "Canvas colour", "Page", "text",
           default="#ffffff", help="page background colour"),
    _entry("font_color", "Ink colour", "Page", "text", default="#000000",
           help="default foreground colour"),

    # -- Chords --------------------------------------------------------
    _entry("note_reading", "Note reading", "Chords", "enum",
           enum=["international", "german"], default="international",
           help="how chord roots are read", cli=["--note-reading"]),
    _entry("note_writing", "Note writing", "Chords", "enum",
           enum=["international", "german"], default="international",
           help="how transposed chord roots are written",
           cli=["--note-writing"]),
    _entry("spelling", "Spelling", "Chords", "enum",
           enum=["auto", "sharps", "flats"], default="auto",
           help="preferred output spelling (default: follow the key)",
           cli=["--spelling", "--sharps", "--flats"], target="render"),
    _entry("simplify", "Simplify chords", "Chords", "enum",
           enum=["", "triads", "sevenths"],
           help="beginner chords: triads or sevenths (default: as written)",
           cli=["--simplify"], target="render"),
    _entry("maj7_style", "Major seventh style", "Chords", "enum",
           enum=["maj", "j", "M", "triangle"], default="maj",
           help="how major sevenths are written", cli=["--maj7-style"]),
    _entry("minor_style", "Minor style", "Chords", "enum",
           enum=["m", "dash", "mi", "min"], default="m",
           help="how minor chords are written", cli=["--minor-style"]),
    _entry("dim_style", "Diminished style", "Chords", "enum",
           enum=["dim", "circle"], default="dim",
           help="how diminished chords are written", cli=["--dim-style"]),
    _entry("hdim_style", "Half-diminished style", "Chords", "enum",
           enum=["m7b5", "circle"], default="m7b5",
           help="how half-diminished chords are written",
           cli=["--hdim-style"]),
    _entry("color_palette", "Colour palette", "Chords", "boolean",
           default=True, help="enable pN/PN colour markers"),
    _entry("color_chords", "Colour per chord", "Chords", "boolean",
           default=False, help="give each distinct chord its own colour",
           cli=["--color-chords"]),
    _entry("chord_font", "Chord font", "Chords", "enum",
           enum=list(CHORD_FONTS), default=CHORD_FONTS[0],
           help="font for chord symbols", cli=["--chord-font"]),
    _entry("text_font", "Text font", "Chords", "enum",
           enum=list(TEXT_FONTS), default=TEXT_FONTS[0],
           help="font for all other text", cli=["--text-font"]),

    # -- Transposition -------------------------------------------------
    _entry("transpose", "Transpose", "Transposition", "integer",
           minimum=-48, maximum=48, default=0,
           help="transpose all chords by N semitones",
           cli=["-t", "--transpose"], target="render"),
    _entry("key", "Target key", "Transposition", "text", default=None,
           help="transpose the chart into this key",
           cli=["-k", "--key"], target="render"),
    _entry("source_key", "Source key", "Transposition", "text", default=None,
           help="key the chart is written in (default: front matter)",
           cli=["--source-key"], target="render"),
    _entry("capo_shapes", "Capo shapes", "Transposition", "boolean",
           default=False,
           help="show chords as capo-relative shapes (front-matter capo)",
           cli=["--capo-shapes"], target="render"),
    _entry("transpose_by", "Transpose by", "Transposition", "integer",
           minimum=-48, maximum=48, default=None,
           help="shift by N semitones (source transposition)",
           cli=["--by"], target="command"),

    # -- Nashville -----------------------------------------------------
    _entry("nns", "Nashville numbers", "Nashville", "boolean", default=False,
           help="render chords as Nashville numbers",
           cli=["--nns"], target="render"),
    _entry("nns_numerals", "NNS numerals", "Nashville", "enum",
           enum=["arabic", "roman"], default="arabic",
           help="Arabic or Roman numerals"),
    _entry("nns_minor", "NNS minor marker", "Nashville", "enum",
           enum=["m", "dash", "lower", "lowercase"], default="m",
           help="how minor Nashville numbers are written"),

    # -- Diagrams ------------------------------------------------------
    _entry("diagram_dict", "Diagram dictionary", "Diagrams", "enum",
           enum=["guitar", "ukulele", "mandolin", "dadgad", "bass", "bass5",
                 "none"], default="guitar",
           help="built-in chord diagram dictionary", cli=["--diagram-dict"]),
    _entry("show_diagrams", "Show diagrams", "Diagrams", "boolean",
           default=True, help="draw chord diagrams",
           cli=["--no-diagrams"], target="render"),
    _entry("chord_legend", "Chords in this song", "Diagrams", "boolean",
           help="a diagram of every chord in the song under the header",
           cli=["--chord-legend"]),

    # -- Text ----------------------------------------------------------
    _entry("title", "Title", "Text", "text", default=None,
           help="override the title", cli=["--title"], target="render"),
    _entry("artist", "Artist", "Text", "text", default=None,
           help="override the artist", cli=["--artist"], target="render"),
    _entry("kicker", "Kicker", "Text", "text", default=None,
           help="small line drawn above the title", cli=["--kicker"],
           target="render"),
    _entry("url", "URL", "Text", "text", default="",
           help="footer text for the left slot", cli=["--url"],
           target="render"),
    _entry("date", "Date", "Text", "text", default="",
           help="footer 'last edited' date", cli=["--date"],
           target="render"),
    _entry("lyrics", "Lyrics page", "Text", "text", default=None,
           help="append a markdown lyrics page", cli=["--lyrics"],
           target="render"),
    _entry("section_style", "Section style", "Text", "enum",
           enum=["regular", "bold", "italic"], default="regular",
           help="section title style", cli=["--section-style"]),
    _entry("info_line", "Info line", "Text", "boolean", default=False,
           help="print key, time, feel and capo under the header",
           cli=["--info-line"]),
    _entry("rehearsal_letters", "Rehearsal letters", "Text", "boolean",
           default=False, help="put boxed letters before section titles",
           cli=["--rehearsal-letters"]),
    _entry("lyrics_font_size", "Lyrics font size", "Text", "number",
           minimum=0, maximum=72, default=0.0,
           help="fixed lyrics body size (0 = auto)"),

    # -- Output --------------------------------------------------------
    _entry("one_page", "One page", "Output", "boolean", default=False,
           help="retry smaller presets until the chart fits one page",
           cli=["--one-page"], target="render"),
    _entry("toc", "Contents page", "Output", "boolean", default=False,
           help="start a book of several charts with a contents page",
           cli=["--toc"], target="render"),
    _entry("keep_sections", "Keep sections together", "Output", "boolean",
           default=False,
           help="start a section on the next page instead of splitting it",
           cli=["--keep-sections"]),
    _entry("fill_page", "Fill the page", "Output", "boolean", default=False,
           help="share a one-page chart's spare height between sections "
                "and rows",
           cli=["--fill-page"], target="render"),
    _entry("output", "Output file", "Output", "path", default=None,
           help="output PDF file", cli=["-o", "--output"],
           target="command"),
    _entry("html", "HTML preview", "Output", "path", default=None,
           help="also write an HTML preview", cli=["--html"],
           target="command"),
    _entry("no_html", "Disable HTML", "Output", "boolean", default=False,
           help="suppress the HTML preview", cli=["--no-html"],
           target="command", hidden=True),
    _entry("midi", "MIDI backing track", "Output", "path", default=None,
           help="also write a MIDI backing track", cli=["--midi"],
           target="command"),
    _entry("click", "MIDI click", "Output", "boolean", default=False,
           help="add a click track and count-in to the MIDI file",
           cli=["--click"], target="command"),
    _entry("config", "Config file", "Output", "path", default=None,
           help="YAML configuration file", cli=["--config"],
           target="command"),
    _entry("quiet", "Quiet", "Output", "boolean", default=False,
           help="suppress warnings", cli=["--quiet"], target="command"),
    _entry("warnings_json", "Warnings JSON", "Output", "boolean",
           default=False, help="print warnings as a JSON array",
           cli=["--warnings-json"], target="command"),
    _entry("version", "Version", "Output", "boolean", default=False,
           help="print the version and exit", cli=["--version"],
           target="command"),
    _entry("interval", "Watch interval", "Output", "number",
           minimum=0.01, maximum=3600, default=0.5,
           help="poll interval in seconds", cli=["--interval"],
           target="command"),
    _entry("once", "Watch once", "Output", "boolean", default=False,
           help="compile once and exit", cli=["--once"], target="command"),
    _entry("folder", "Editor folder", "Output", "text", default=".",
           help="folder holding the .txt charts", cli=["--folder"],
           target="command"),
    _entry("host", "Editor host", "Output", "text", default="127.0.0.1",
           help="interface to listen on", cli=["--host"], target="command"),
    _entry("port", "Editor port", "Output", "integer", minimum=1,
           maximum=65535, default=8080, help="port to listen on",
           cli=["--port"], target="command"),
    _entry("no_browser", "No browser", "Output", "boolean", default=False,
           help="do not open a browser window on start",
           cli=["--no-browser"], target="command"),
    _entry("drive", "Google Drive", "Output", "boolean", default=False,
           help="open the Google Drive library instead of --folder",
           cli=["--drive"], target="command"),
]


def schema() -> dict:
    """Describe every compile option and every CLI flag (see ``API.md``)."""
    return {
        "api_version": api_version,
        "groups": list(GROUPS),
        "options": [dict(entry) for entry in _OPTION_SPECS],
    }


# --------------------------------------------------------------------------
# Effective options
# --------------------------------------------------------------------------


def _front_matter_values(text: str) -> dict:
    """Values the leading front matter can supply, by option name."""
    from .chart_layout import read_layout
    from .parser import split_front_matter
    try:
        meta, _body, _offset, _locations, _warnings = \
            split_front_matter(text or "")
    except Exception:
        return {}
    capo = None
    if "capo" in meta:
        try:
            capo = int(meta["capo"])
        except ValueError:
            capo = None
        if capo is not None and capo < 0:
            capo = None
    values = {
        "title": meta.get("title", ""),
        "artist": meta.get("artist", ""),
        "kicker": meta.get("kicker", ""),
        "key": meta.get("key") or None,
        "capo": capo,
        "tempo": meta.get("tempo") or None,
        "time_signature": (meta.get("time_signature")
                           or meta.get("time") or None),
        "url": meta.get("url", ""),
        "date": meta.get("date", ""),
        "lyrics": meta.get("lyrics", ""),
        **read_layout(meta)[0],
    }
    return {k: v for k, v in values.items() if v not in (None, "")}


def _config_settings(options: dict, base=None):
    """Settings from defaults + optional config file, with source labels."""
    from .config import Settings, load_config
    base = base or Settings()
    path = options.get("config")
    if path:
        try:
            base = load_config(path)
        except Exception:
            pass
    defaults = Settings()
    sources = {name: ("default" if getattr(base, name) == getattr(defaults, name)
                      else "config") for name in base.__dataclass_fields__}
    return base, sources


def effective_options(text: str, options: Optional[dict] = None, *,
                      settings=None) -> dict:
    """Report each option's effective value and where it came from."""
    options = dict(options or {})
    from .compile import RenderOptions
    from .config import Settings
    settings, sources = _config_settings(options, settings)
    nested = options.get("settings")
    if isinstance(nested, dict):
        options = {**nested, **{k: v for k, v in options.items()
                                if k != "settings"}}
    settings_keys = set(Settings.__dataclass_fields__)
    render_keys = set(RenderOptions.__dataclass_fields__)
    render_values = RenderOptions()
    for name in settings_keys:
        if name in options:
            try:
                settings = settings.merged({name: options[name]})
                sources[name] = "override"
            except Exception:
                pass
    for name in render_keys:
        if name in options:
            setattr(render_values, name, options[name])
    front = _front_matter_values(text)

    reported = {}
    for entry in _OPTION_SPECS:
        name = entry["name"]
        if entry["target"] == "command":
            value = options.get(name, entry["default"])
            source = "override" if name in options else "default"
        elif name in render_keys:
            value = getattr(render_values, name)
            if value is None and name in front:
                value = front[name]
                source = "front_matter"
            elif name in options:
                source = "override"
            elif value is None and name == "show_diagrams":
                value = settings.show_diagrams
                source = sources.get("show_diagrams", "default")
            elif value is None and name == "spelling":
                value = settings.spelling
                source = sources.get("spelling", "default")
            else:
                source = "default" if value in (None, "", 0, False) else \
                    "override"
                if name in front and value in (None, "", 0, False):
                    value = front[name]
                    source = "front_matter"
        elif name in settings_keys:
            value = getattr(settings, name)
            source = sources.get(name, "default")
        else:
            value = entry["default"]
            source = "default"
        # Front matter is a lower layer than explicit overrides.
        if name in front and name not in options and name not in render_keys:
            value, source = front[name], "front_matter"
        reported[name] = {"value": jsonable(value), "source": source}
    return {"api_version": api_version, "options": reported}


# --------------------------------------------------------------------------
# Compilation facade
# --------------------------------------------------------------------------


def _split_options(options: dict, settings=None):
    """Turn a flat API options dict into ``(Settings, RenderOptions)``.

    Keys are matched against both dataclasses; the same spelling is used by
    :func:`effective_options` and :func:`schema`.  ``config`` loads a YAML
    file first (explicit overrides win) and ``settings`` is a nested alias.
    """
    from .chart_layout import LAYOUT_KEYS
    from .compile import RenderOptions
    from .config import Settings, load_config
    settings = settings or Settings()
    path = options.get("config")
    if path:
        if not isinstance(path, str):
            raise ValueError("config must be a file path")
        settings = load_config(path)
    flat: dict = {}
    nested = options.get("settings")
    if isinstance(nested, dict):
        flat.update(nested)
    for key, value in options.items():
        if key not in ("config", "settings"):
            flat[str(key).replace("-", "_")] = value
    settings_keys = set(Settings.__dataclass_fields__)
    settings_over = {k: v for k, v in flat.items() if k in settings_keys}
    if settings_over:
        settings = settings.merged(settings_over)
    render_keys = set(RenderOptions.__dataclass_fields__)
    render = RenderOptions(**{k: v for k, v in flat.items()
                              if k in render_keys})
    render.pinned = tuple(k for k in LAYOUT_KEYS if flat.get(k) is not None)
    return settings, render.validate()


def _error_diagnostic(message: str, code: str = "compile_error",
                      file: Optional[str] = None) -> dict:
    return diagnostic_to_dict(
        Warning(line=1, col=1, message=str(message), severity="error",
                code=code),
        file=file)


def _safe_effective(text: str, options: Any) -> dict:
    """``effective_options`` for the facade: never raises."""
    try:
        return effective_options(text, options if isinstance(options, dict)
                                 else {})
    except Exception as exc:
        return {"api_version": api_version, "options": {},
                "error": str(exc)}


def _empty_layout() -> dict:
    return {
        "api_version": api_version,
        "metadata": {},
        "page_size": {"width": 0.0, "height": 0.0},
        "pages": [],
        "rows": [],
    }


def _payload(sources: list, labels: Optional[list],
             options: Any) -> dict:
    """Shared implementation for ``compile`` and ``compile_book``."""
    from .compile import compile_source, compile_sources
    from .render_pdf import render_pdf_bytes

    if options is None:
        options = {}
    if not isinstance(options, dict):
        return {
            "api_version": api_version,
            "pdf_bytes": b"",
            "pdf_base64": "",
            "layout": _empty_layout(),
            "diagnostics": [_error_diagnostic(
                "options must be an object", code="invalid_options")],
            "effective_options": _safe_effective("", {}),
            "metadata": {},
        }
    representative = sources[0] if sources else ""
    try:
        settings, render = _split_options(options)
    except Exception as exc:
        return {
            "api_version": api_version,
            "pdf_bytes": b"",
            "pdf_base64": "",
            "layout": _empty_layout(),
            "diagnostics": [_error_diagnostic(exc, code="invalid_options")],
            "effective_options": _safe_effective(representative, options),
            "metadata": {},
        }
    try:
        if len(sources) == 1 and labels is None:
            lay, result = compile_source(sources[0], settings, render)
        else:
            dates = None
            if (labels is not None and not render.date
                    and not settings.resolve_date()):
                dates = [_source_date(source, label)
                         for source, label in zip(sources, labels)]
                if not any(dates):
                    dates = None
            lay, result = compile_sources(
                sources, settings, render,
                labels=labels if labels is not None else None,
                source_dates=dates)
        pdf = render_pdf_bytes(result, settings, title=lay.title,
                               artist=lay.artist)
        layout = layout_json(result)
        diagnostics = [diagnostic_to_dict(w) for w in result.warnings]
        metadata = jsonable(result.metadata)
    except Exception as exc:
        return {
            "api_version": api_version,
            "pdf_bytes": b"",
            "pdf_base64": "",
            "layout": _empty_layout(),
            "diagnostics": [_error_diagnostic(exc)],
            "effective_options": _safe_effective(representative, options),
            "metadata": {},
        }
    import base64
    return {
        "api_version": api_version,
        "pdf_bytes": pdf,
        "pdf_base64": base64.b64encode(pdf).decode("ascii"),
        "layout": layout,
        "diagnostics": diagnostics,
        "effective_options": _safe_effective(representative, options),
        "metadata": metadata,
    }


def compile(text: Any, options: Any = None) -> dict:
    """Compile one chart; never raises, failed builds become diagnostics."""
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    return _payload([text], None, options)


def _read_path(path: str) -> str:
    """Read a UTF-8 chart, accepting a BOM like the CLI does."""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return re.sub(r"\r+\n|\r", "\n", fh.read())


def _book_item(item: Any) -> tuple[Optional[str], str, Optional[str]]:
    """Resolve one ``compile_book`` item into ``(source, label, error)``."""
    if isinstance(item, str):
        if item and _is_file(item):
            try:
                return _read_path(item), item, None
            except (OSError, UnicodeError) as exc:
                return None, item, str(exc)
        return item, "", None
    if isinstance(item, dict):
        label = item.get("label") or item.get("path") or ""
        label = "" if label is None else str(label)
        source = item.get("source")
        if isinstance(source, str):
            return source, label, None
        if source is not None:
            return None, label, "source must be a string"
        if label and _is_file(label):
            try:
                return _read_path(label), label, None
            except (OSError, UnicodeError) as exc:
                return None, label, str(exc)
        return None, label, "book item needs a source or an existing path"
    return None, "", "book item must be a string or an object"


def _is_file(path: str) -> bool:
    import os
    try:
        return os.path.isfile(path)
    except (OSError, ValueError):
        return False


def _source_date(source: str, label: str) -> str:
    """Pinned date for a book item: front matter, else file mtime."""
    from .parser import split_front_matter

    if not label or not _is_file(label):
        return ""
    meta, *_rest = split_front_matter(source)
    if meta.get("date"):
        return ""
    import datetime
    import os
    try:
        stamp = os.stat(label).st_mtime
    except OSError:
        return ""
    try:
        return datetime.date.fromtimestamp(stamp).isoformat()
    except (OverflowError, OSError, ValueError):
        return ""


def compile_book(items: Any, options: Any = None) -> dict:
    """Compile several charts into one PDF; never raises."""
    if isinstance(items, (str, bytes)):
        items = [items]
    try:
        items = list(items)
    except TypeError:
        return {
            "api_version": api_version,
            "pdf_bytes": b"",
            "pdf_base64": "",
            "layout": _empty_layout(),
            "diagnostics": [_error_diagnostic(
                "items must be a list", code="invalid_options")],
            "effective_options": _safe_effective("", {}),
            "metadata": {},
        }
    sources: list = []
    labels: list = []
    errors: list = []
    for item in items:
        source, label, error = _book_item(item)
        if error is not None:
            errors.append(_error_diagnostic(error, code="file_error",
                                            file=label or None))
            continue
        sources.append(source)
        labels.append(label)
    if not sources:
        payload = {
            "api_version": api_version,
            "pdf_bytes": b"",
            "pdf_base64": "",
            "layout": _empty_layout(),
            "diagnostics": errors or [_error_diagnostic(
                "compile_book needs at least one source")],
            "effective_options": _safe_effective("", options),
            "metadata": {},
        }
        return payload
    payload = _payload(sources, labels, options)
    if errors:
        payload["diagnostics"] = errors + payload["diagnostics"]
    return payload


def transpose_source(text: Any, semitones: int = 0,
                     key: Optional[str] = None,
                     source_key: Optional[str] = None) -> str:
    """Transpose chart source text (chords, brackets and the key line)."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if isinstance(semitones, bool) or not isinstance(semitones, int):
        raise ValueError("semitones must be an integer")
    for name, value in (("key", key), ("source_key", source_key)):
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{name} must be a string")
    from .transpose import transpose_source as _transpose
    return _transpose(text, semitones, key=key, source_key=source_key)


def lint(files: Any, options: Any = None) -> dict:
    """Parse and lay out files (or ``{"path", "text"}`` objects); run lint."""
    if isinstance(files, (str, dict)):
        files = [files]
    try:
        files = list(files)
    except TypeError:
        return {
            "api_version": api_version,
            "ok": False,
            "files": [],
            "diagnostics": [_error_diagnostic(
                "files must be a list", code="invalid_options")],
        }
    if options is None:
        options = {}
    if not isinstance(options, dict):
        return {
            "api_version": api_version,
            "ok": False,
            "files": [],
            "diagnostics": [_error_diagnostic(
                "options must be an object", code="invalid_options")],
        }
    from .compile import compile_source
    try:
        settings, render = _split_options(options)
    except Exception as exc:
        return {
            "api_version": api_version,
            "ok": False,
            "files": [],
            "diagnostics": [_error_diagnostic(exc, code="invalid_options")],
        }
    reports = []
    all_diagnostics: list = []
    ok = True
    for item in files:
        label = ""
        source = None
        error = None
        if isinstance(item, dict):
            label = str(item.get("path") or item.get("label") or "")
            value = item.get("text", item.get("source"))
            if isinstance(value, str):
                source = value
            elif value is not None:
                error = "text must be a string"
            elif label and _is_file(label):
                try:
                    source = _read_path(label)
                except (OSError, UnicodeError) as exc:
                    error = str(exc)
            elif label == "-":
                import sys
                try:
                    source = sys.stdin.read()
                except Exception as exc:            # pragma: no cover
                    error = str(exc)
            else:
                error = "file not found: " + (label or "<unnamed>")
        elif isinstance(item, str):
            label = "<stdin>" if item == "-" else item
            if item == "-":
                import sys
                try:
                    source = sys.stdin.read()
                except Exception as exc:            # pragma: no cover
                    error = str(exc)
            else:
                try:
                    source = _read_path(item)
                except (OSError, UnicodeError) as exc:
                    error = str(exc)
        else:
            error = "file must be a path or an object"
        if error is not None or source is None:
            ok = False
            diagnostic = _error_diagnostic(
                error or "could not read file", code="file_error",
                file=label or None)
            diagnostics = [diagnostic]
        else:
            try:
                _lay, result = compile_source(source, settings, render)
                diagnostics = [diagnostic_to_dict(w, file=label or None)
                               for w in result.warnings]
            except Exception as exc:
                diagnostics = [_error_diagnostic(exc)]
            if diagnostics:
                ok = False
        all_diagnostics.extend(diagnostics)
        reports.append({
            "path": label,
            "warning_count": len(diagnostics),
            "diagnostics": diagnostics,
        })
    return {
        "api_version": api_version,
        "ok": ok,
        "files": reports,
        "diagnostics": all_diagnostics,
    }


def lyrics_preview(markdown: Any) -> dict:
    """Parse the supported lyrics markdown subset into a block tree."""
    if not isinstance(markdown, str):
        markdown = "" if markdown is None else str(markdown)
    from .lyrics import parse_markdown
    blocks = []
    for block in parse_markdown(markdown):
        blocks.append({
            "kind": block.kind,
            "level": int(block.level or 0),
            "line": int(block.line or 0),
            "spans": [{"text": str(text), "style": str(style)}
                      for text, style in block.spans],
        })
    return {"api_version": api_version, "blocks": blocks}


# --------------------------------------------------------------------------
# Source tokenizer (highlighting)
# --------------------------------------------------------------------------

_TOKEN_TYPES = {
    "chord", "chord_root", "chord_quality", "bass", "section_title",
    "text_line", "literal_line", "comment", "annotation", "repeat_paren",
    "repeat_count", "volta", "nav", "split_glue", "front_matter_key",
    "front_matter_value", "column_gap", "rest", "symbol", "marker", "colour",
    "diagram", "tab", "ruler", "mark", "unknown",
}

#: span type for each non-chord event of ``parser._scan_word``
_EVENT_TYPES = {"push": "marker", "diamond": "marker", "rest": "rest",
                "open": "repeat_paren", "close": "repeat_paren",
                "open_box": "symbol", "close_box": "symbol"}

#: span type for each word kind of ``parser.classify_word``
_WORD_TYPES = {"nav": "nav", "nav_sym": "nav", "rest": "rest", "tabrow": "tab",
               "multirest": "rest",
               "ruler": "ruler", "dots": "diagram", "diamond": "marker",
               "fermata": "marker"}

_ROOT_RE = re.compile(r"^[A-Ha-h](?:[#b\u266f\u266d\u266e]{0,2})")
_BASS_RE = re.compile(r"/([A-Ha-h](?:[#b\u266f\u266d\u266e]{0,2}))$")


def _line_offsets(text: str):
    starts = []
    offset = 0
    for raw in text.splitlines(keepends=True):
        starts.append(offset)
        offset += len(raw)
    return starts


def _span(kind: str, text: str, line_no: int, start: int, end: int,
          line_start: int) -> dict:
    return {
        "type": kind if kind in _TOKEN_TYPES else "unknown",
        "text": text,
        "line": line_no,
        "col": start + 1,
        "col_end": end + 1,
        "offset": line_start + start,
    }


def _section_spans(line: str, indent: int, line_no: int, line_start: int,
                   spans: list) -> None:
    """Emit ``section_title`` / ``column_gap`` / ``text_line`` spans."""
    end = len(line)
    match = re.search(r"\s{2,}", line[indent:end])
    if not match:
        spans.append(_span("section_title", line[indent:end], line_no,
                           indent, end, line_start))
        return
    a = indent + match.start()
    b = indent + match.end()
    spans.append(_span("section_title", line[indent:a], line_no,
                       indent, a, line_start))
    spans.append(_span("column_gap", line[a:b], line_no, a, b, line_start))
    if b < end:
        spans.append(_span("text_line", line[b:end], line_no, b, end,
                           line_start))


def _text_spans(line: str, indent: int, line_no: int, line_start: int,
                spans: list) -> None:
    """Text line: segments separated by a double space (column gaps)."""
    cursor = indent
    end = len(line)
    for m in re.finditer(r"\s{2,}", line[indent:end]):
        a = indent + m.start()
        b = indent + m.end()
        if a > cursor:
            spans.append(_span("text_line", line[cursor:a], line_no,
                               cursor, a, line_start))
        spans.append(_span("column_gap", line[a:b], line_no, a, b,
                           line_start))
        cursor = b
    if cursor < end:
        spans.append(_span("text_line", line[cursor:end], line_no, cursor,
                           end, line_start))


def _lyric_spans(line: str, indent: int, line_no: int, line_start: int,
                 spans: list) -> None:
    """``~`` line: chords (or ``[*notes]``) among the words."""
    from .chord import parse_chord

    spans.append(_span("marker", "~", line_no, indent, indent + 1,
                       line_start))
    cursor = indent + 1
    for m in CHORD_MARK_RE.finditer(line, cursor):
        if m.start() > cursor:
            spans.append(_span("text_line", line[cursor:m.start()], line_no,
                               cursor, m.start(), line_start))
        a, b = m.start(1), m.end(1)
        spans.append(_span("symbol", "[", line_no, a - 1, a, line_start))
        if parse_chord(m.group(1).strip()) is None:
            spans.append(_span("annotation", m.group(1), line_no, a, b,
                               line_start))
        else:
            _chord_word_spans(m.group(1), a, line_no, line_start, spans)
        spans.append(_span("symbol", "]", line_no, b, b + 1, line_start))
        cursor = m.end()
    if cursor < len(line.rstrip()):
        spans.append(_span("text_line", line[cursor:], line_no, cursor,
                           len(line), line_start))


def _mask_nav_phrases(line: str, line_no: int, line_start: int,
                      spans: list) -> str:
    """Blank out multi-word nav phrases, emitting ``nav`` spans in place."""
    from .parser import _NAV_PHRASES
    work = list(line)
    low = line.lower()
    used: list[tuple[int, int]] = []
    for phrase, _token in sorted(_NAV_PHRASES, key=lambda p: -len(p[0])):
        start = low.find(phrase)
        while start >= 0:
            end = start + len(phrase)
            before_ok = start == 0 or not low[start - 1].isalnum()
            after_ok = end >= len(low) or not low[end].isalnum()
            overlap = any(start < b and a < end for a, b in used)
            if before_ok and after_ok and not overlap:
                used.append((start, end))
                spans.append(_span("nav", line[start:end], line_no, start,
                                   end, line_start))
                for k in range(start, end):
                    work[k] = " "
            start = low.find(phrase, start + 1)
    return "".join(work)


def _find_comment(line: str) -> int:
    """Index of a trailing ``#`` comment, or -1 (hex colours stay code)."""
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
            if match:
                previous = line[:i].rstrip()
                if re.search(r"(?:^|\s)[pP]\d$", previous):
                    i += match.end()
                    continue
            return i
        i += 1
    return -1


def _chord_word_spans(word: str, pos: int, line_no: int, line_start: int,
                      spans: list) -> None:
    """Split one chord token into root/quality/bass spans (greedy parser)."""
    from .parser import _REPEAT_TIMES_RE, _scan_word

    parts = []
    start = 0
    for match in re.finditer(r"_", word):
        parts.append((start, match.start()))
        spans.append(_span("split_glue", "_", line_no, pos + match.start(),
                           pos + match.end(), line_start))
        start = match.end()
    parts.append((start, len(word)))

    for a, b in parts:
        segment = word[a:b]
        if not segment:
            continue
        base = pos + a
        covered = [False] * len(segment)

        def mark(kind: str, start: int, end: int) -> None:
            if end > start:
                spans.append(_span(kind, segment[start:end], line_no,
                                   base + start, base + end, line_start))
                covered[start:end] = [True] * (end - start)

        # decorations the parser strips before scanning (same order):
        # ``,`` strokes, a ``^`` tie, ``.`` diagram dots, leading ``<`` pushes
        end = len(segment)
        while end > 0 and segment[end - 1] == ",":
            end -= 1
        mark("symbol", end, len(segment))
        if end > 0 and segment[end - 1] == "^":
            end -= 1
            mark("symbol", end, end + 1)
        dots = re.search(r"\.+$", segment[:end])
        if dots and not re.match(r"^(nc|N\.C\.|.*r(16|[1248])\.)$",
                                 segment[:end], re.I):
            mark("diagram", dots.start(), end)
            end = dots.start()
        lead = 0
        while segment.startswith("<", lead) and \
                not segment.startswith("<>", lead) and lead < end:
            lead += 1
        mark("marker", 0, lead)
        xs = re.match(r"X+(?=[A-H*])", segment[lead:end])
        if xs:
            lead += xs.end()      # ``XXCD``: indent cells stay unknown-coloured
        core = segment[lead:end]
        events, _consumed = _scan_word(core)
        for ev in events:
            kind = ev[0]
            if kind == "push":
                mark("marker", lead + ev[2], lead + ev[2] + ev[1])
            elif kind == "diamond":
                mark("marker", lead + ev[1], lead + ev[1] + 2)
            elif kind == "stroke":
                mark("symbol", lead + ev[3], lead + ev[3] + 1)
            elif kind == "rest":
                mark("rest", lead + ev[3], lead + ev[3] + ev[4])
            elif kind in ("open", "open_box", "close_box"):
                mark(_EVENT_TYPES[kind], lead + ev[1], lead + ev[1] + 1)
            elif kind == "close":
                mark("repeat_paren", lead + ev[2], lead + ev[2] + 1)
                count = _REPEAT_TIMES_RE.match(core[ev[2] + 1:])
                if count:
                    mark("repeat_count", lead + ev[3], lead + ev[2] + 1
                         + count.end())
        for ev in events:
            if ev[0] != "chord":
                continue
            off, length = lead + ev[3], ev[4]
            text = segment[off:off + length]
            cstart, cend = base + off, base + off + length
            spans.append(_span("chord", text, line_no, cstart, cend,
                               line_start))
            covered[off:off + length] = [True] * length
            root = _ROOT_RE.match(text)
            root_end = root.end() if root else 0
            if root:
                spans.append(_span("chord_root", text[:root_end], line_no,
                                   cstart, cstart + root_end, line_start))
            bass = _BASS_RE.search(text)
            slash = bass.start() if bass else len(text)
            quality = text[root_end:slash]
            if quality:
                spans.append(_span("chord_quality", quality, line_no,
                                   cstart + root_end, cstart + slash,
                                   line_start))
            if bass:
                spans.append(_span("bass", bass.group(1), line_no,
                                   cstart + bass.start(1),
                                   cstart + bass.end(1), line_start))
        # characters the parser drops stay unknown
        k = 0
        while k < len(segment):
            if covered[k]:
                k += 1
                continue
            start = k
            while k < len(segment) and not covered[k]:
                k += 1
            spans.append(_span("unknown", segment[start:k], line_no,
                               base + start, base + k, line_start))


def _chord_line_spans(line: str, line_no: int, line_start: int,
                      spans: list, depth: int = 0) -> int:
    """Spans of a chord line; returns the repeat groups still open."""
    from .parser import (classify_word, scan_chord_line, _REPEAT_TIMES_RE)
    ci = _find_comment(line)
    code = line if ci < 0 else line[:ci]
    masked = _mask_nav_phrases(code, line_no, line_start, spans)
    toks, depth = scan_chord_line(masked, depth)
    for tok in toks:
        pos = tok.pos
        if tok.kind == "annotation":
            end = line.find('"', pos + 1)
            end = len(line) if end < 0 else end + 1
            spans.append(_span("annotation", line[pos:end], line_no, pos,
                               end, line_start))
        elif tok.kind == "mark":
            spans.append(_span("mark", line[pos:pos + tok.n], line_no, pos,
                               pos + tok.n, line_start))
        elif tok.kind == "alternate":
            if tok.extra == "stray":
                spans.append(_span("unknown", "}", line_no, pos, pos + 1,
                                   line_start))
                continue
            end = pos + 1 + len(tok.value)
            spans.append(_span("marker", "{", line_no, pos, pos + 1,
                               line_start))
            for word in scan_chord_line(tok.value)[0]:
                if word.kind == "word":
                    _chord_word_spans(word.value, pos + 1 + word.pos, line_no,
                                      line_start, spans)
            if tok.extra != "unclosed":
                spans.append(_span("marker", "}", line_no, end, end + 1,
                                   line_start))
        elif tok.kind == "group_open":
            width = 1
            if tok.extra == "|:":       # its position is past the two columns
                pos, width = line.rfind("|:", 0, pos), 2
            spans.append(_span("repeat_paren", "(", line_no, pos, pos + width,
                               line_start))
        elif tok.kind == "group_close":
            width = 1
            if line[pos:pos + 1] != ")":        # ``:|``, likewise
                pos, width = line.rfind(":|", 0, pos), 2
            spans.append(_span("repeat_paren", ")", line_no, pos, pos + width,
                               line_start))
            m = _REPEAT_TIMES_RE.match(masked[pos + width:])
            if m:
                raw = m.group(0)
                lead = len(raw) - len(raw.lstrip())
                a = pos + width + lead
                b = pos + width + m.end()
                spans.append(_span("repeat_count", line[a:b], line_no, a, b,
                                   line_start))
        elif tok.kind == "volta":
            spans.append(_span("volta", tok.value, line_no, pos,
                               pos + len(tok.value), line_start))
        elif tok.kind in ("simile", "reprint"):
            if tok.kind == "reprint":
                end = pos + 1 + len(str(tok.n))
            else:
                end = pos + max(1, int(tok.n or 1))
            spans.append(_span("symbol", line[pos:end], line_no, pos, end,
                               line_start))
        elif tok.kind == "barline":
            spans.append(_span("symbol", line[pos:pos + tok.n], line_no,
                               pos, pos + tok.n, line_start))
        elif tok.kind == "timesig":
            spans.append(_span("marker", tok.value, line_no, pos,
                               pos + len(tok.value), line_start))
        elif tok.kind in ("color", "hexcolor"):
            end = pos + 1 + len(tok.value)
            spans.append(_span("colour", line[pos:end], line_no, pos, end,
                               line_start))
        elif tok.kind == "word":
            kind = classify_word(tok.value).kind
            if kind == "chordword":
                _chord_word_spans(tok.value, pos, line_no, line_start, spans)
            else:
                spans.append(_span(_WORD_TYPES.get(kind, "unknown"),
                                   tok.value, line_no, pos,
                                   pos + len(tok.value), line_start))
    if ci >= 0:
        spans.append(_span("comment", line[ci:], line_no, ci, len(line),
                           line_start))
    return depth


def _tokenize(text: str, spans: list, line_numbers: list) -> None:
    raw_lines = text.splitlines(keepends=True)
    starts = _line_offsets(text)
    lines = []
    for raw in raw_lines:
        content = raw
        if content.endswith("\r\n"):
            content = content[:-2]
        elif content.endswith(("\n", "\r")):
            content = content[:-1]
        lines.append(content)
    line_numbers.append(len(lines))

    i = 0
    while i < len(lines) and lines[i].strip()[:1] in ("", "#"):
        i += 1
    body_start = 0
    if i < len(lines) and lines[i].strip() == "---":
        j = i + 1
        while j < len(lines) and lines[j].strip() != "---":
            j += 1
        if j < len(lines):
            # front matter block
            for k in range(j + 1):
                line = lines[k]
                n = k + 1
                start = starts[k]
                stripped = line.strip()
                indent = len(line) - len(line.lstrip())
                if not stripped:
                    continue
                if stripped == "---":
                    spans.append(_span("unknown", stripped, n, indent,
                                       indent + len(stripped), start))
                elif stripped.startswith("#"):
                    spans.append(_span("comment", stripped, n, indent,
                                       len(line), start))
                elif ":" in line:
                    key, value = line.split(":", 1)
                    ks = len(key) - len(key.lstrip())
                    ke = len(key.rstrip())
                    if ke > ks:
                        spans.append(_span("front_matter_key",
                                           line[ks:ke], n, ks, ke, start))
                    vs = len(value) - len(value.lstrip())
                    ve = len(value.rstrip())
                    if ve > vs:
                        a = len(key) + 1 + vs
                        b = len(key) + 1 + ve
                        spans.append(_span("front_matter_value",
                                           line[a:b], n, a, b, start))
                else:
                    spans.append(_span("unknown", stripped, n, indent,
                                       len(line), start))
            body_start = j + 1

    from .parser import FLOAT_RE, STYLE_RE, line_kind
    from .strum import scan as scan_strum
    in_block = False
    depth = 0
    for k in range(body_start, len(lines)):
        line = lines[k]
        if not line.strip():
            continue
        n = k + 1
        start = starts[k]
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if k < body_start:
            continue
        # ``<<<`` ... ``>>>`` free-text block and ``X`` spacer: verbatim
        if in_block or stripped.startswith("<<<") or stripped == "X":
            in_block = (in_block or stripped.startswith("<<<"))                 and not stripped.startswith(">>>")
            spans.append(_span("literal_line", stripped, n, indent,
                               len(line), start))
            continue
        if stripped.startswith("~"):
            _lyric_spans(line, indent, n, start, spans)
            continue
        style_m = STYLE_RE.match(stripped)
        if style_m:
            # ``bu- text``: classify by the prefix after the style letters
            indent += len(style_m.group(1))
            stripped = stripped[len(style_m.group(1)):]
        first = stripped[0]
        if first == "#":
            spans.append(_span("comment", stripped, n, indent, len(line),
                               start))
            continue
        if stripped.startswith("//"):
            spans.append(_span("unknown", stripped, n, indent, len(line),
                               start))
            continue
        if first == "+" and not re.match(r"^\+\s*\d", stripped):
            _section_spans(line, indent, n, start, spans)
            continue
        if first in ";":
            spans.append(_span("literal_line", stripped, n, indent,
                               len(line), start))
            continue
        if first in ":=":
            _section_spans(line, indent, n, start, spans)
            continue
        if first == "@":
            end = len(line)
            comment = re.search(r"\s#", line)
            if comment:
                end = comment.start()
                spans.append(_span("comment", line[end + 1:], n, end + 1,
                                   len(line), start))
            spans.append(_span("section_title", line[indent:end].rstrip(), n,
                               indent, len(line[:end].rstrip()), start))
            continue
        if first == "-":
            _text_spans(line, indent, n, start, spans)
            continue
        if FLOAT_RE.match(stripped) and len(stripped) > 1                 and not stripped[1].isspace():
            spans.append(_span("section_title", stripped, n, indent,
                               len(line), start))
            continue
        kind = "chords"
        if scan_strum(stripped):            # also between the rows of a repeat
            kind = "strum"
        elif depth == 0 and not FLOAT_RE.match(stripped):
            kind = line_kind(stripped)[0]
        if kind == "section":
            spans.append(_span("section_title", stripped, n, indent,
                               indent + len(stripped), start))
        elif kind == "strum":
            words = [(0, "STRUM", True), *scan_strum(stripped)]
            for at, word, ok in words:
                spans.append(_span("tab" if ok else "unknown", word, n,
                                   indent + at, indent + at + len(word),
                                   start))
            end = words[-1][0] + len(words[-1][1])
            if "#" in stripped[end:]:
                at = stripped.index("#", end)
                spans.append(_span("comment", stripped[at:], n, indent + at,
                                   indent + len(stripped), start))
        elif kind == "lyrics":
            _text_spans(line.rstrip(), indent, n, start, spans)
        else:
            # padded back so columns count from the start of the line
            depth = _chord_line_spans(" " * indent + stripped, n, start,
                                      spans, depth)


def tokens(text: str) -> dict:
    """Classify every source span for editor highlighting; never raises."""
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    spans: list = []
    line_numbers: list = []
    try:
        _tokenize(text, spans, line_numbers)
    except Exception:
        # Highlighting must never take the editor down.  Keep whatever was
        # classified and mark the rest of the source as unknown.
        if not spans and text:
            spans.append({
                "type": "unknown", "text": text, "line": 1, "col": 1,
                "col_end": len(text.splitlines()[0]) + 1 if text else 1,
                "offset": 0,
            })
    spans.sort(key=lambda s: (s["offset"], -(s["col_end"] - s["col"])))
    # drop exact duplicates (outer/inner spans at the same range)
    unique = []
    seen = set()
    for span in spans:
        key = (span["type"], span["offset"], span["col_end"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(span)
    try:
        from .parser import parse
        diags = diagnostics(parse(text))
    except Exception:
        diags = []
    return {"api_version": api_version, "spans": unique,
            "diagnostics": diags}
