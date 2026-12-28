"""Layout engine: turns a parsed Document into positioned drawing primitives.

Primitives use a **top-left origin** coordinate system (like HTML/CSS);
the PDF renderer flips them.  The engine is a pure function of its inputs:
``layout(doc, settings, **options) -> LayoutResult``.  No global state, all
options are explicit parameters (transpose, key, title, ...).

Every text primitive carries enough geometry for :func:`chordc.check_layout`
to verify the layout invariants (see ``tests/layout_check.py``).
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Optional

from .bass_diagrams import row_diagram
from .chord import Chord, ChordStyle, NNSStyle, MAJOR, MINOR, DIM, HDIM, AUG, \
    SUS, POWER, NONE, PART_CLASS, glyph_parts, transpose_note, parse_chord
from .config import Settings
from . import alternate_changes, inline_lyrics, multirest, songmap, strum, \
    symbols
from .inline_lyrics import LyricLine
from .marks import DRAW, MarkRow, Spot
from .bar_numbers import bar_numbers, draw_bar_number
from .chord_colors import chord_color
from .chord_legend import draw_chord_legend
from .credits import HEIGHT as CREDITS_HEIGHT, credits_text
from .fill_page import fill_page
from .simplify import simplify_chord
from .diagrams import (DIAGRAM_FONT, _defined, _plot, diagram_extent,
                       diagram_prims, get_diagram, parse_frets)
from .fonts import place_parts, sanitize_text, supports_char
from .info_line import info_line_text
from .keep_sections import keep_section
from .page_cue import continued, row_section
from .spacing import (BOTTOM_MARGIN, LANES, PAGE_INSET, ROW_MIN, ROW_STEP,
                      LINE_H, TEXT_BOTTOM_MARGIN, metrics as spacing_metrics,
                      tab_height)
from .parser import (Bar, ChordRow, DiagramDef, DiagramLine, Document, Item,
                     Marker, PageBreak, Ruler, SectionTitle, TabRow, TextLine,
                     Warning)
from .rehearsal import rehearsal_letters

# --------------------------------------------------------------------------
# Primitives
# --------------------------------------------------------------------------


@dataclass
class Prim:
    kind: str
    x: float = 0.0
    y: float = 0.0
    text: str = ""
    font: str = "body"
    size: float = 10.0
    color: str = "#000000"
    align: str = "left"
    width: float = 0.0
    height: float = 0.0
    x2: float = 0.0
    y2: float = 0.0
    line_width: float = 1.0
    points: list = field(default_factory=list)
    fill: bool = False
    dash: Optional[list] = None
    meta: dict = field(default_factory=dict)
    #: chord display parts (see :func:`chordc.chord.glyph_parts`);
    #: ``text`` is always the complete readable string.
    parts: list = field(default_factory=list)


@dataclass
class Page:
    width: float
    height: float
    prims: list[Prim] = field(default_factory=list)
    #: what the page was measured with; a chart may choose its own fonts
    settings: Optional[Settings] = field(default=None, compare=False)
    #: title of the section this page opens with (for turn cues)
    head: str = ""


@dataclass
class RowInfo:
    """Geometry record of one chord row (used by ``check_layout``)."""

    page: int = 0
    edges: list = field(default_factory=list)          # n+1 x positions
    bars: list = field(default_factory=list)           # (x0, x1) per bar
    volta_spans: list = field(default_factory=list)    # (x0, x1, first, last)
    repeat_open: list = field(default_factory=list)    # x positions on bar lines
    repeat_close: list = field(default_factory=list)   # x positions on bar lines
    repeat_continues: bool = False                     # row ends mid-repeat
    #: vertical extent in top-left coordinates (row content reserve)
    top: float = 0.0
    bottom: float = 0.0
    #: horizontal extent and source span (Tier 1.5)
    left: float = 0.0
    right: float = 0.0
    src: dict = field(default_factory=dict)
    #: one source span per entry of ``bars`` (parallel list)
    bar_sources: list = field(default_factory=list)
    #: bars of music, an ``R8`` counting as eight
    length: int = 0


@dataclass
class LayoutResult:
    pages: list[Page] = field(default_factory=list)
    warnings: list = field(default_factory=list)
    rows: list[RowInfo] = field(default_factory=list)
    #: document metadata for the PDF Info dictionary and outline
    metadata: dict = field(default_factory=dict)


# -- vertical metrics live in chordc/spacing.py -----------------------------

# -- autofit constants ------------------------------------------------------
MAX_ROW_BARS = 16           # a source line splits only past 16 bars (8.13)
TEXT_FLOOR = 0.70            # autofit floor for text lines / annotations (c)
HEAD_FLOOR = 0.60            # autofit floor for title / artist (d)
SMALL_CAP = 0.72             # title / artist lowercase, drawn as capitals


def page_number_text(number: int, total: int, mode: str = "1/3") -> str:
    """Footer page-number label for the ``page_numbers`` option."""
    mode = str(mode)
    if mode == "off":
        return ""
    if mode == "1":
        return str(number)
    return f"page {number} of {total}"


class Layout:
    def __init__(self, doc: Document, settings: Settings, *,
                 transpose: int = 0, key: Optional[str] = None,
                 nns: bool = False, title: str = "", artist: str = "",
                 kicker: str = "",
                 url: str = "", date: str = "", show_diagrams: bool = True,
                 tempo: str = "", time_signature: str = "",
                 capo: Optional[int] = None, spelling: str = "auto",
                 capo_shapes: bool = False, source_key: str = "",
                 fill_page: bool = False, simplify: str = ""):
        self.simplify = simplify
        self.doc = doc
        self.fill_page = fill_page
        #: extra room above blocks and split rows (see :mod:`.fill_page`)
        self.gaps: dict = {}
        self.row_gap = 0.0
        self.s = settings
        self.size = settings.size()
        self.m = spacing_metrics(settings.font_size)
        self.transpose = transpose
        self.nns = nns
        self.key_name = key
        from .chord import key_prefers_flats
        self.prefer_flats = {"sharps": False, "flats": True}.get(spelling)
        self.key_prefer_flats = (
            self.prefer_flats if self.prefer_flats is not None
            else (key_prefers_flats(key, settings.german_read())
                  if key else None))
        self.key_pc = self._key_pc(key)
        self.title = title or doc.title
        self.artist = artist or doc.artist
        self.kicker = kicker or getattr(doc, "kicker", "")
        self.url = url or doc.url
        self.date = date or doc.date
        self.credits = credits_text(doc.copyright, doc.ccli,
                                    settings.show_copyright) \
            if settings.footer else ""
        self.tempo = tempo or getattr(doc, "tempo", "") or ""
        self.time_signature = (time_signature
                               or getattr(doc, "time_signature", "") or "")
        self.capo = capo if capo is not None else getattr(doc, "capo", None)
        self.capo_shapes = bool(capo_shapes and self.capo)
        if self.capo_shapes:
            # sounding chords -> shapes the player fingers with the capo on
            self.transpose -= self.capo
        self.show_diagrams = (show_diagrams and settings.show_diagrams
                              and settings.diagram_dict != "none")
        self.chord_style = ChordStyle(maj7_style=settings.maj7_style,
                                      minor_style=settings.minor_style,
                                      dim_style=settings.dim_style,
                                      hdim_style=settings.hdim_style)
        self.nns_style = NNSStyle(numerals=settings.nns_numerals,
                                  minor=settings.nns_minor)
        self.warnings: list = []
        if nns and not (key or doc.key):
            first = next((b for b in doc.blocks
                          if isinstance(b, LyricLine)
                          or isinstance(b, ChordRow) and b.bars), None)
            if first is None or not first.key:
                self.warnings.append(Warning(
                    line=first.line if first else 0, col=1,
                    message="Nashville numbers need a key; assuming C "
                            "(set 'key:' or add a [key] line)"))
        self.bar_numbers = bar_numbers(doc.blocks, settings.bar_numbers)
        self._chord_colors: dict = {}   # color_chords: chord -> index
        self.pages: list[Page] = []
        self.rows: list[RowInfo] = []
        #: ``(prim, chord, line, width)`` per chord symbol (``chordshapes``)
        self.chord_spots: list = []
        self._cur: Optional[Page] = None
        self._y = 0.0
        #: whether the current page has any real content yet (used to drop
        #: redundant page breaks that would otherwise produce blank pages)
        self._page_has_content = False
        self._cur_line = 0
        #: the section being laid out and the index of the current block
        self._section: Optional[SectionTitle] = None
        self._idx = 0
        #: whether a "+" also repeats the running section's title
        self._cont_after_break = True
        self._footer_prims: list[Prim] = []
        #: whether the row currently being drawn asked for diagrams
        self._row_diagrams = False
        #: scale of the reference chord size; used for the measured offsets
        k = self.size["chord"] / 34.0
        self.k = k
        #: large print grows chord diagrams too; S and XS keep their size
        self.zoom = max(1.0, k)
        #: what the next block follows: None (page top), "row", "title",
        #: "text" or "other"; titles and text also leave their right edge
        self._above: Optional[str] = None
        self._above_right = 0.0
        #: ``(x0, x1)`` of every piece of the title or text above
        self._above_spans: list = []
        self._above_ink: list = []
        #: right edge of the title box above (0 after a text line)
        self._above_box = 0.0
        self._above_volta = False
        self._overflow = False
        #: ``(rank, prims)`` of the marks around the row being drawn
        self._marks: list = []
        #: text under the header rule ("" when off) and the room it takes
        self.info = (info_line_text(self, source_key or key or doc.key or "")
                     if settings.info_line else "")
        self.info_h = self.size["annotation"] * 1.35 if self.info else 0.0
        self._letters = (rehearsal_letters(doc.blocks)
                         if settings.rehearsal_letters else {})

    def _row_key_pc(self, key: str) -> int:
        """Displayed tonic of a ``[A]`` key line (it transposes too)."""
        from .chord import note_to_pc
        try:
            return (note_to_pc(key, self.s.german_read())
                    + self.transpose) % 12
        except ValueError:
            return self.key_pc

    def _key_pc(self, key: Optional[str]) -> int:
        if not key:
            key = self.doc.key
        if not key:
            return 0
        from .chord import note_to_pc
        try:
            return note_to_pc(key, self.s.german_read())
        except ValueError:
            return 0

    # -- geometry ------------------------------------------------------
    @property
    def page_w(self) -> float:
        return self.s.page_size()[0]

    @property
    def page_h(self) -> float:
        return self.s.page_size()[1]

    @property
    def staff_left(self) -> float:
        return 28.84

    @property
    def staff_width(self) -> float:
        return round(self.page_w - 55.3)

    @property
    def staff_right(self) -> float:
        return self.staff_left + self.staff_width

    @property
    def text_right(self) -> float:
        """Right anchor of text columns (533.28 pt right of the left one)."""
        return self.staff_right - 6.72

    @property
    def grid_left(self) -> float:
        """Left edge of the chord grid (``offset_left`` narrows it)."""
        return self.staff_left + max(0.0, self.s.offset_left)

    @property
    def grid_width(self) -> float:
        return max(10.0, self.staff_width - max(0.0, self.s.offset_left)
                   - max(0.0, self.s.offset_right))

    @property
    def margin(self) -> float:
        """Left edge of the header rule (a little left of the staff)."""
        return 26.0

    @property
    def rule_right(self) -> float:
        return self.page_w - 21.0

    @property
    def content_right(self) -> float:
        """Right edge of header/footer *text* (inside the rule)."""
        return self.page_w - 23.16

    @property
    def footer_y(self) -> float:
        return self.page_h - 9.35

    @property
    def centre_x(self) -> float:
        return self.page_w / 2.0 + 2.84

    @property
    def bottom_limit(self) -> float:
        first = self.credits and len(self.pages) <= 1
        return self.page_h - BOTTOM_MARGIN - (CREDITS_HEIGHT if first else 0)

    # -- source spans ---------------------------------------------------
    @staticmethod
    def _span(line: int, start: int, end: int) -> dict:
        line = max(0, int(line or 0))
        start = max(0, int(start or 0))
        end = max(0, int(end or 0))
        if not line:
            return {"line": 0, "col_start": 0, "col_end": 0}
        return {"line": line, "col_start": start, "col_end": end}

    def _line_span(self, line: int) -> dict:
        if not line:
            return self._span(0, 0, 0)
        span = self.doc.line_spans.get(line)
        if not span:
            return self._span(0, 0, 0)
        return self._span(line, span[0], span[1])

    def _item_span(self, it: Optional[Item], line: int) -> dict:
        if it is None or not it.col_start:
            return self._line_span(line)
        return self._span(line, it.col_start, it.col_end or it.col_start + 1)

    def _bar_span(self, bar: Optional[Bar], line: int) -> dict:
        if bar is None or not bar.col_start:
            return self._line_span(line)
        return self._span(bar.line or line, bar.col_start,
                          bar.col_end or bar.col_start + 1)

    def _row_span(self, row: ChordRow, bar_sources: list) -> dict:
        spans = [s for s in bar_sources if s.get("col_start")]
        if not spans:
            return self._line_span(row.line or self._cur_line)
        first = spans[0]
        return self._span(
            first["line"],
            min(s["col_start"] for s in spans),
            max(s["col_end"] for s in spans))

    def _tag_prims(self, start: int, src: dict) -> None:
        """Give every primitive drawn since ``start`` a source span."""
        row = len(self.rows) - 1
        for prim in self._cur.prims[start:]:
            prim.meta.setdefault("src", src)
            if row >= 0:
                prim.meta.setdefault("row", row)

    # -- public --------------------------------------------------------
    def _break_before(self, need: float) -> bool:
        """Start a new page if ``need`` does not fit here but fits on one."""
        if not self._fits(need) and need <= self._content_height():
            self._new_page()
            self._overflow = True
            self._continue_section(self._idx, need)
            return True
        return False

    def _continue_section(self, start: int, need: float = 0.0) -> None:
        """Repeat a running section's title on the page just started."""
        if not (self.s.turn_cues and self._section):
            return
        title = continued(self._section, self.doc.blocks[start:])
        # never at the price of what had to fit on this page
        if title and need + self.m["sect"] + self.m["lead"] \
                <= self._content_height():
            self._cur.head = self._transpose_text(title.text)
            line = self._cur_line
            self._draw_section(title, "section_cont", self._section)
            self._cur_line = line

    def _enter_section(self, section: SectionTitle) -> None:
        self._section = section if section.text else None
        if not self._page_has_content:
            self._cur.head = self._transpose_text(section.text)

    def run(self) -> LayoutResult:
        self._mark_volta_continuations(self.doc.blocks)
        self._mark_section_delimiters(self.doc.blocks)
        start = self.m["row"], self.key_pc, list(self.warnings)

        def fit(cont_after_break: bool) -> bool:
            self.m["row"], self.key_pc = start[:2]
            self.warnings = list(start[2])
            self._cont_after_break = cont_after_break
            return self._fit_pages()

        if (not fit(True) and self.s.turn_cues
                and any(isinstance(b, PageBreak) for b in self.doc.blocks)):
            # rather no "(cont.)" after a "+" than a page more because of it
            count = len(self.pages)
            fit(False)
            if len(self.pages) >= count:
                fit(True)
        if self.fill_page:
            fill_page(self, start[2], start[1])
        if self.s.color_chords:
            alternate_changes.colour(self.pages, self.s)
        total = len(self.pages)
        for k, prim in enumerate(self._footer_prims):
            prim.text = page_number_text(k + 1, total, self.s.page_numbers)
        self._sanitize_pages()
        self._fill_source_spans()
        metadata = {
            "title": self.title,
            "artist": self.artist,
            "kicker": self.kicker,
            "key": self.key_name or "",
            "tempo": self.tempo,
            "time_signature": self.time_signature,
            "capo": self.capo if self.capo is not None else "",
            "url": self.url,
            "date": self.date,
        }
        return LayoutResult(pages=self.pages, warnings=self.warnings,
                            rows=self.rows, metadata=metadata)

    def _fit_pages(self) -> bool:
        """Flow the chart.  When it spills over a page (between explicit
        ``+`` breaks), use the widest row pitch at which nothing does; if
        even the tightest does not help, keep the default pitch.

        Returns whether nothing spilled."""
        natural = self.m["row"]
        key_pc, warnings = self.key_pc, list(self.warnings)
        done: dict = {}

        def flow(pitch: float) -> bool:
            if pitch not in done:
                self.m["row"] = pitch
                self.pages, self.rows, self._footer_prims = [], [], []
                self.warnings, self.key_pc = list(warnings), key_pc
                self._overflow = False
                self._flow()
                done[pitch] = (not self._overflow, self.pages, self.rows,
                               self.warnings, self._footer_prims)
            self.m["row"] = pitch
            (fits, self.pages, self.rows, self.warnings,
             self._footer_prims) = done[pitch]
            return fits

        if flow(natural):
            return True
        pitches = []
        pitch = natural - ROW_STEP
        while pitch > ROW_MIN * self.k - 0.01:
            pitches.append(pitch)
            pitch -= ROW_STEP
        if not pitches or not flow(pitches[-1]):
            flow(natural)
            return False
        lo, hi = 0, len(pitches) - 1         # pitches[hi] is known to fit
        while lo < hi:
            mid = (lo + hi) // 2
            if flow(pitches[mid]):
                hi = mid
            else:
                lo = mid + 1
        return flow(pitches[lo])

    def _flow(self, blocks=None) -> None:
        if blocks is None:
            self._section = None
            self._new_page()
            self.meter = self.time_signature    # follows per-bar changes
            songmap.draw(self)
            if self.s.chord_legend and self.show_diagrams:
                draw_chord_legend(self)
            blocks = self.doc.blocks
        groups = self._repeat_groups(blocks)
        for idx, b in enumerate(blocks):
            self._idx = idx
            # (filling means one page, so nothing can split)
            if self.s.keep_sections and not self.gaps:
                keep_section(self, blocks, idx)
            self._y += self.gaps.get(idx, 0.0)
            if isinstance(b, PageBreak):
                # a break at the top of an empty page (first line, or two
                # consecutive breaks) is redundant: never emit blank pages
                if self._page_has_content:
                    self._new_page()
                    if self._cont_after_break:
                        self._continue_section(idx + 1)
            elif isinstance(b, ChordRow):
                if b.key:
                    self.key_pc = self._row_key_pc(b.key)
                if idx in groups:
                    self._break_before(
                        self._height_of(blocks, idx, groups[idx]))
                chunks = self._row_chunks(b)
                self.meter = next((bar.timesig for bar in reversed(b.bars)
                                   if bar.timesig), self.meter)
                for n, chunk in enumerate(chunks):
                    if n:
                        self._y += self.row_gap
                    # only the ink has to fit, not the room below it
                    self._break_before(
                        self._row_est_height(chunk) - self._row_tail())
                    opened = chunk is chunks[0] and row_section(b)
                    if opened:
                        self._enter_section(opened)
                    self._draw_row(chunk)
            if isinstance(b, SectionTitle):
                # keep the heading with its first content blocks; never leave
                # a section title (or a single following line) orphaned
                self._break_before(self._section_keep_height(blocks, idx))
                self._enter_section(b)
                self._draw_section(b)
            elif isinstance(b, TextLine):
                if b.blank:
                    # an empty source line only spaces two text lines
                    if not b.gap or (idx + 1 < len(blocks) and isinstance(
                            blocks[idx + 1], (TextLine, LyricLine))):
                        self._y += self._row_h(b)
                    continue
                self._break_before(self._text_est_height(b)
                                   + TEXT_BOTTOM_MARGIN - BOTTOM_MARGIN)
                self._draw_text(b)
            elif isinstance(b, LyricLine):
                inline_lyrics.draw(self, b)
            elif isinstance(b, TabRow):
                self._break_before(tab_height(self.m, b.lines))
                self._draw_tab(b)
                self._y += tab_height(self.m, b.lines)
                self._above = "other"
            elif isinstance(b, strum.Strum):
                strum.draw(self, b, strum.meter_after(blocks[idx + 1:],
                                                     self.meter))
                self._above = "strum"       # counts right down to its foot
            elif isinstance(b, Ruler):
                self._break_before(self.m["ruler"])
                self._draw_ruler(b)
                self._y += self.m["ruler"]
                self._above = "other"
            elif isinstance(b, DiagramLine):
                self._diagram_line(b)
                self._above = "other"

    def _fill_source_spans(self) -> None:
        """Ensure every primitive carries ``meta['src']``.

        Text drawing attaches precise spans; chrome and graphics fall back to
        the row or source line they were drawn for, then to the empty span.
        """
        empty = self._span(0, 0, 0)
        for page in self.pages:
            for prim in page.prims:
                if prim.meta.get("src"):
                    continue
                row = prim.meta.get("row")
                if isinstance(row, int) and 0 <= row < len(self.rows) \
                        and self.rows[row].src:
                    prim.meta["src"] = self.rows[row].src
                    continue
                line = prim.meta.get("line")
                if line:
                    prim.meta["src"] = self._line_span(int(line))
                else:
                    prim.meta["src"] = empty

    def _sanitize_pages(self) -> None:
        """Replace glyphs the active fonts cannot draw (Tier 1.6).

        Runs after fitting so the geometry is already safe: a replacement is
        never wider than the missing-glyph box it replaces.
        """
        seen: set = set()
        for page in self.pages:
            for p in page.prims:
                if p.kind != "text" or not p.text or (
                        p.parts and p.meta.get("role") not in ("title",
                                                               "artist")):
                    continue          # chord parts are mapped when built
                clean, dropped = sanitize_text(p.text, p.font, self.s)
                if not dropped:
                    if clean != p.text:
                        p.text = clean
                    continue
                p.text = clean
                line = int(p.meta.get("line") or 1)
                chars = " ".join(sorted(set(dropped)))
                msg = f"unsupported character(s) replaced: {chars}"
                if (line, msg) not in seen:
                    seen.add((line, msg))
                    self.warnings.append(Warning(line=line, col=1,
                                                 message=msg))

    # -- page flow helpers ---------------------------------------------
    def _fits(self, h: float) -> bool:
        return self._y + h <= self.bottom_limit

    def _content_height(self) -> float:
        return self.bottom_limit - self.m["content_top"] - self.info_h

    def _block_height(self, b) -> float:
        if isinstance(b, ChordRow) and b.bars:
            return self._row_est_height(b)
        if isinstance(b, SectionTitle):
            return self.m["sect"]
        if isinstance(b, TextLine):
            return self._text_est_height(b)
        if isinstance(b, LyricLine):
            return inline_lyrics.height(self, b)
        if isinstance(b, TabRow):
            return tab_height(self.m, b.lines)
        if isinstance(b, strum.Strum):
            return strum.height(self.k, b, self.meter)
        if isinstance(b, Ruler):
            return self.m["ruler"]
        return 0.0

    def _text_est_height(self, b: TextLine) -> float:
        """Height of a text block after the same fitting the drawer uses."""
        if b.blank:
            return self._row_h(b)
        size = self.size["text"]
        font = self._style_font(b.style, "body")
        if b.literal:
            txt = self._transpose_text(b.columns[0] if b.columns else "")
            lines, s, _indent = self._fit_paragraph(
                txt, font, size, self.staff_width - self._block_indent(b),
                TEXT_FLOOR, literal=True)
            return self._row_h(b) + max(0, len(lines) - 1) * s * LINE_H
        cols = list(b.columns)
        boxes = self._text_boxes(cols, font, size)
        max_extra = 0.0
        for c, (_x, width, _align) in zip(cols, boxes):
            if not c:
                continue
            lines, s, _indent = self._fit_paragraph(
                self._transpose_text(c), font, size, width, TEXT_FLOOR)
            max_extra = max(max_extra, max(0, len(lines) - 1) * s * LINE_H)
        return self.m["text"] + max_extra

    def _row_h(self, b: TextLine) -> float:
        """Advance for one text line; ``<<<`` block lines sit tight."""
        if not b.block:
            if b.blank:
                return self.m["gap"] if b.gap else self.m["blank"]
            return self.m["text"]
        h = self.size["text"] * LINE_H * 1.25
        return h / 2 if b.blank else h

    @staticmethod
    def _block_indent(b: TextLine) -> float:
        """``<<<`` free-text blocks sit slightly indented (SPEC 1.6)."""
        return 8.0 if b.block else 0.0

    def _section_keep_height(self, blocks, idx: int,
                             count: int = 2) -> float:
        """Height of a section title plus its first ``count`` content blocks."""
        h = self.m["sect"]
        tail = 0.0
        kept = 0
        j = idx + 1
        while j < len(blocks) and kept < count:
            b = blocks[j]
            if isinstance(b, PageBreak):
                break
            bh = self._block_height(b)
            if bh:
                h += bh
                kept += 1
                tail = self._row_tail() if isinstance(b, ChordRow) else 0.0
            j += 1
        return h - tail

    def _height_of(self, blocks, a: int, b: int) -> float:
        return sum(self._block_height(blocks[k]) for k in range(a, b + 1)) \
            - self._row_tail()           # block ``b`` is a chord row

    def _row_tail(self) -> float:
        """Part of a row's pitch below its bar lines."""
        return self.m["row"] - self.m["row_off"] - 4.76 * self.k

    def _lead(self) -> float:
        return self.m["lead"] if self._above in ("title", "text") else 0.0

    def _row_est_height(self, row: ChordRow) -> float:
        """The height :meth:`_draw_row` would use here: draw, then undo."""
        prims, rows, y = len(self._cur.prims), len(self.rows), self._y
        state = (self._above, self._above_volta, self._page_has_content,
                 len(self.warnings), len(self.doc.warnings))
        self._draw_row(row)
        height = self._y - y
        del self._cur.prims[prims:], self.rows[rows:]
        self._y = y
        self._above, self._above_volta, self._page_has_content = state[:3]
        del self.warnings[state[3]:], self.doc.warnings[state[4]:]
        return height

    def _gap(self) -> float:
        """Clear space from what is above down to the next row's bar top."""
        if self._above in ("title", "text"):
            return 6.2 * self.k
        if self._above is None:
            return 7.0                      # the header rule
        return self.m["row"] - 34.0 * self.k

    def _row_shift(self, row: ChordRow, ann_items: list,
                   xs: list) -> float:
        """Extra room above the bar lines for the marks this row uses.

        Lanes overlap rather than stack.  After a title or text much of a
        mark fits in the room already there; whatever the table says, a mark
        never reaches the bar lines of the row above.
        """
        k = self.k
        below_block = self._above in ("title", "text")
        gap = self._gap()

        bars, items = row.bars, [it for bar in row.bars for it in bar.items]
        markers = [t for bar in bars for t in (bar.marker, bar.end_marker)
                   if t]
        labels = [t.lstrip("$oO").strip().lower() for t in markers]
        used = [name for name, on in (
            ("push", any(it.push for it in items)),
            ("volta", any(bar.volta for bar in bars)),
            ("repeat", any(bar.repeat_close and bar.repeat_times
                           for bar in bars)),
            ("annotation", bool(ann_items)),
            ("fermata", any(it.fermata for it in items)),
            ("diamond", any(it.diamond for it in items)),
            ("sign", any(t[0] in "$oO" for t in markers)),
            ("fine", "fine" in labels),
            ("nav_text", any(t and t != "fine" for t in labels)),
        ) if on]
        extra = 0.0
        for name in used:
            after_row, after_block, ink = (v * k for v in LANES[name])
            if below_block:
                need = after_block
                if name == "fermata" and self._above == "text":
                    need = 0.0              # there is already room
                # marks written under the title or text have to clear it
                left = None
                if name == "annotation":
                    left = min(a[0] for a in ann_items)
                elif name in ("volta", "fine", "nav_text") and xs:
                    left = next((xs[c] for c, bar in
                                 enumerate(self._row_slots(row))
                                 if bar is not None and (
                                     bar.volta if name == "volta"
                                     else bar.marker or bar.end_marker)),
                                None)
                elif name in ("push", "diamond", "fermata") and xs:
                    left = next((xs[c] for c, bar in
                                 enumerate(self._row_slots(row))
                                 if bar is not None and any(
                                     getattr(it, name) for it in bar.items)),
                                None)
                if left is not None and left < self._above_right:
                    # end texts and endings need a visible gap under a box
                    air = 3.0 * k if left < self._above_box and name in (
                        "volta", "fine", "nav_text") else 1.0
                    need = max(need, ink + air - gap)
            else:
                if name == "volta" and self._above_volta:
                    after_row -= 5.0 * k
                need = max(after_row, ink + 1.0 - gap)
            extra = max(extra, need)
        lines = max((len(a[1]) for a in ann_items), default=0)
        return extra + max(0, lines - 1) * self.size["annotation"] * LINE_H

    # -- inline diagrams: reserved vertical space -----------------------
    #: string spacing of inline diagrams and of ``//`` diagram rows
    INLINE_GAP = 6.0
    ROW_GAP = 10.0

    def _diagram_lift(self, row_shift: float) -> float:
        """How far inline diagrams move up to clear the row's volta,
        annotation or mark lane."""
        return (row_shift + self.m["row_off"] - 25.0 * self.zoom
                if row_shift else 0.0)

    def _diagram_raise(self, d, row_shift: float) -> float:
        """Distance of ``d`` above the usual place: the lane, plus any fret
        rows past the fourth so the grid never reaches the chord."""
        rows = _plot(d.positions())[1]
        return self._diagram_lift(row_shift) \
            + max(0, rows - 4) * 1.5 * self.INLINE_GAP * self.zoom

    def _diagram_shift(self, d, row_shift: float) -> float:
        """Extra row height for inline diagrams: 40 pt on a plain row."""
        return max(40.0 * self.zoom,
                   73.0 * self.zoom + self._diagram_raise(d, row_shift)
                   - self.m["row_off"] - row_shift)

    def _item_diagram(self, it: Item, row_diagrams: Optional[bool] = None,
                      line: Optional[int] = None):
        """The diagram to draw for ``it`` in this row, if any."""
        if not self.show_diagrams or it is None or it.chord is None:
            return None
        if row_diagrams is None:
            row_diagrams = self._row_diagrams
        if not (getattr(it, "show_diagram", False) or row_diagrams):
            return None
        ch = self.chord_of(it)
        if ch is None:
            return None
        d = get_diagram(self.doc, self.s, ch,
                        self._cur_line if line is None else line)
        if d is None or not d.frets or d.frets.lower().count("x") == len(
                d.frets):
            return None
        return d

    def _row_diagram_reserve(self, row: ChordRow, row_shift: float) -> float:
        """Extra row height for inline diagrams (page-flow estimate)."""
        if not self.show_diagrams:
            return 0.0
        show_row = getattr(row, "show_diagrams", False)
        reserve = 0.0
        for bar in row.bars:
            for it in bar.items:
                d = self._item_diagram(it, show_row, row.line)
                if d is not None:
                    reserve = max(reserve, self._diagram_shift(d, row_shift))
        return reserve

    def _repeat_groups(self, blocks) -> dict:
        """``{start_block_index: end_block_index}`` for multi-row repeats."""
        groups: dict[int, int] = {}
        start = None
        for k, b in enumerate(blocks):
            if not isinstance(b, ChordRow):
                continue
            opened = any(bar.repeat_open for bar in b.bars)
            closed = any(bar.repeat_close for bar in b.bars)
            if opened and start is None:
                start = k
            if closed and start is not None:
                if k != start:
                    groups[start] = k
                start = None
        return groups

    def _mark_volta_continuations(self, blocks) -> None:
        rows = [b for b in blocks if isinstance(b, ChordRow) and b.bars]
        for r in rows:
            r.volta_cont_from = False        # type: ignore[attr-defined]
            r.volta_cont_to = False          # type: ignore[attr-defined]
        for a, b in zip(rows, rows[1:]):
            la = self._last_volta(a)
            fb = self._first_volta(b)
            if la is not None and la == fb:
                b.volta_cont_from = True     # type: ignore[attr-defined]
                a.volta_cont_to = True       # type: ignore[attr-defined]
        # an explicit page/row break also ends a continuation
        prev = None
        for blk in blocks:
            if isinstance(blk, ChordRow) and blk.bars:
                prev = blk
            elif isinstance(blk, (PageBreak,)):
                if prev is not None:
                    prev.volta_cont_to = False  # type: ignore[attr-defined]
                prev = None

    def _mark_section_delimiters(self, blocks) -> None:
        """Mark the double bars of ``=`` and ``<=`` sections (SPEC 5.2).

        A ``=`` title or ``<=`` float closes the row before it and opens the
        next chord row.  A ``:`` title draws no bar, and the end of the chart
        closes nothing, except that both do close a ``<=`` section.
        """
        floated = False
        pending_open = False
        last_row = None

        def close():
            if last_row is not None:
                bar = last_row.bars[-1]
                bar.double_close = bar.section_close = True

        for blk in blocks:
            if isinstance(blk, SectionTitle):
                if blk.delimiter or floated:
                    close()
                pending_open = bool(blk.delimiter)
                floated = False
            elif isinstance(blk, ChordRow) and blk.bars:
                if blk.delimiter:
                    close()
                    floated = pending_open = True
                if pending_open:
                    blk.bars[0].double_open = blk.bars[0].section_open = True
                    pending_open = False
                last_row = blk
        if floated:
            close()

    def _first_volta(self, row: ChordRow):
        for bar in row.bars:
            if bar.volta:
                return bar.volta
        return None

    def _last_volta(self, row: ChordRow):
        for bar in reversed(row.bars):
            if bar.volta:
                return bar.volta
        return None

    # ------------------------------------------------------------------
    def _new_page(self) -> None:
        p = Page(width=self.page_w, height=self.page_h, settings=self.s)
        self.pages.append(p)
        self._cur = p
        self._y = self.m["content_top"]
        self._page_has_content = False
        self._above = None
        self._draw_chrome(p)
        self._y += self.info_h

    def _draw_chrome(self, p: Page) -> None:
        s = self.s
        p.prims.append(Prim("rect", 0, 0, width=p.width, height=p.height,
                            color=s.canvas_color, fill=True, line_width=0))
        self._draw_headline(p)
        self._draw_kicker(p)
        self._draw_tempo_kicker(p)
        rule = self.m["content_top"] - 3.0625   # under a taller headline
        p.prims.append(Prim("line", self.margin, rule,
                            x2=self.rule_right, y2=rule,
                            line_width=0.5, color=s.font_color,
                            meta={"role": "header_rule"}))
        if self.credits and len(self.pages) == 1:
            text, size = self._shrink(
                self.credits, "footer", self.size["footer"] * 0.8,
                self.content_right - self.staff_left, TEXT_FLOOR)
            # one footer line up (20.5 pt from the bottom at M)
            y = self.footer_y - 1.115 * self.size["footer"]
            p.prims.append(Prim("text", self.staff_left, y,
                                text=text, font="footer", size=size,
                                color=s.font_color,
                                meta={"role": "credits"}))
        said = False                      # the info line shows it all
        if self.info:
            text, size = self._shrink(
                self.info, "body", self.size["annotation"],
                self.content_right - self.staff_left, TEXT_FLOOR)
            p.prims.append(Prim(
                "text", self.staff_left, rule + self.size["annotation"] * 1.15,
                text=text, font="body", size=size, color=s.font_color,
                meta={"role": "info_line"}))
            said = text == self.info      # not if the end was cut off
        if s.footer:
            n = 1  # fixed up after the whole document is laid out
            fy = self.footer_y
            left = self.url or s.footer_url
            capo = f"Capo {self.capo}" if self.capo and not said else ""
            if left:    # keep clear of the page number (or the date)
                size = self.size["footer"]
                if s.page_numbers != "off":
                    end = self.centre_x - self._text_width(
                        page_number_text(99, 99, s.page_numbers),
                        "footer", size) / 2
                elif self.date:
                    end = self.content_right - self._text_width(
                        f"last edited {self.date}", "footer", size)
                else:
                    end = self.content_right
                room = end - self.staff_left - 8
                if capo:
                    room -= self._text_width(" · " + capo, "footer", size)
                if self._text_width(left, "footer", size) > room:
                    left = self._truncate(left, "footer", size, room)
            left = " · ".join(part for part in (left, capo) if part)
            if left:
                p.prims.append(Prim("text", self.staff_left, fy, text=left,
                                    font="footer", size=self.size["footer"],
                                    color=s.font_color,
                                    meta={"role": "footer_url"}))
            prim = Prim("text", self.centre_x, fy,
                        text=page_number_text(n, n, s.page_numbers),
                        font="footer", size=self.size["footer"],
                        color=s.font_color, align="center",
                        meta={"role": "footer_page"})
            prim.points = [self.centre_x]  # centre x, for the fix-up pass
            if s.page_numbers != "off":
                p.prims.append(prim)
                self._footer_prims.append(prim)
            if self.date:
                p.prims.append(Prim("text", self.content_right, fy,
                                    text=f"last edited {self.date}",
                                    font="footer", size=self.size["footer"],
                                    color=s.font_color, align="right",
                                    meta={"role": "footer_date"}))

    def title_x(self) -> float:
        return self.staff_left

    def _draw_headline(self, p: Page) -> None:
        """Title left, artist right: small caps, one shared size.

        ``Prim.text`` keeps the text as written; ``parts`` draws it.
        """
        title = unicodedata.normalize("NFC", self.title)
        artist = unicodedata.normalize("NFC", self.artist)
        base = self.size["headline"]
        avail = self.content_right - self.title_x()
        if title and artist:
            avail -= 9.0
        tw = self._headline_width(title, base)
        aw = self._headline_width(artist, base)
        size = base * min(1.0, avail / max(1.0, tw + aw))
        floor = min(base, 20.0) * HEAD_FLOOR  # large print truncates no sooner
        if size < floor:
            # both truncate; the artist keeps at least 36% if it needs it
            size = floor
            share = min(aw * size / base,
                        max(avail * 0.36, avail - tw * size / base))
            artist = self._shrink(artist, "headline", size, share, 1.0)[0]
            title = self._shrink(title, "headline", size, avail - share,
                                 1.0)[0]
        for text, x, align, role in (
                (title, self.title_x(), "left", "title"),
                (artist, self.content_right, "right", "artist")):
            if text:
                p.prims.append(Prim(
                    "text", x, 19.8 + size, text=text, font="headline",
                    size=size, color=self.s.font_color, align=align,
                    meta={"role": role}, parts=self._small_caps(text)))

    def _small_caps(self, txt: str) -> list[tuple]:
        """``parts`` for ``txt``: lowercase as capitals at a reduced size."""
        from .fonts import sanitize_text
        runs: list = []
        for ch in txt:
            if runs and unicodedata.combining(ch):
                runs[-1][0] += ch
                continue
            factor = SMALL_CAP if ch.islower() else 1.0
            if runs and runs[-1][1] == factor:
                runs[-1][0] += ch.upper()
            else:
                runs.append([ch.upper(), factor])
        return [(sanitize_text(t, "headline", self.s)[0], factor, 0.0, 0.0,
                 None) for t, factor in runs]

    def _headline_width(self, txt: str, size: float) -> float:
        return sum(self._text_width(t, "headline", size * factor)
                   for t, factor, *_ in self._small_caps(txt))

    def _draw_kicker(self, p: Page) -> None:
        """Small front-matter kicker above the title."""
        raw = (self.kicker or "").strip()
        if not raw:
            return
        size = self.size["footer"]
        avail = self.content_right - self.title_x()
        label = self._tempo_label()
        if label:
            note, rest = label
            avail -= (self._text_width(rest, "chord", self.size["annotation"])
                      + self._text_width(note, "chordsheet-font",
                                         self.size["annotation"]) + 12.0)
        text, s = self._shrink(raw, "body", size, max(1.0, avail),
                               TEXT_FLOOR)
        if text:
            p.prims.append(Prim(
                "text", self.title_x(), 20.69, text=text, font="body", size=s,
                color=self.s.font_color, align="left",
                meta={"role": "kicker"}))

    def _tempo_label(self) -> Optional[tuple[str, str]]:
        """``(note glyph, text)``; only a bare number gets the note."""
        raw = self.tempo.strip()
        if not raw:
            return None
        if re.fullmatch(r"\d+(?:[.,]\d+)?", raw):
            return "\ue1d5", "=" + raw
        return "", raw

    def _draw_tempo_kicker(self, p: Page) -> None:
        """Tempo marking above the artist: quarter note, then ``=96``."""
        label = self._tempo_label()
        if not label:
            return
        note, text = label
        size = self.size["annotation"]
        col = self.s.font_color
        p.prims.append(Prim(
            "text", self.content_right, 20.69, text=text, font="chord",
            size=size, color=col, align="right", meta={"role": "tempo"}))
        if note:
            x = self.content_right - self._text_width(text, "chord", size)
            p.prims.append(Prim(
                "text", x, 23.69, text=note, font="chordsheet-font",
                size=size, color=col, align="right",
                meta={"role": "tempo_note"}))

    # -- text fitting ---------------------------------------------------
    def _shrink(self, txt: str, font: str, size: float, width: float,
                floor: float) -> tuple[str, float]:
        """Shrink ``txt`` to fit ``width``; truncate below ``floor``."""
        if not txt:
            return txt, size
        measure = (self._headline_width if font == "headline" else
                   lambda t, s: self._text_width(t, font, s))
        w = measure(txt, size)
        if w <= width:
            return txt, size
        s = size * width / w
        if s >= size * floor:
            return txt, s
        s = size * floor
        return self._truncate(txt, font, s, width), s

    def _truncate(self, txt: str, font: str, size: float,
                  width: float) -> str:
        ell = "\u2026" if supports_char("\u2026", font, self.s) else "..."
        measure = (self._headline_width if font == "headline" else
                   lambda t, s: self._text_width(t, font, s))
        lo, hi = 0, len(txt)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if measure(txt[:mid] + ell, size) <= width:
                lo = mid
            else:
                hi = mid - 1
        return txt[:lo].rstrip() + ell

    # ------------------------------------------------------------------
    # Blocks
    # ------------------------------------------------------------------
    def _draw_section(self, b: SectionTitle, role: str = "section",
                      of: Optional[SectionTitle] = None) -> None:
        self._page_has_content = True
        self._cur_line = b.line
        text = self._transpose_text(b.text)
        col = self.s.font_color
        size = self.size["section"]
        style = self.s.section_style
        font = "section"
        if style == "bold":
            font = "section_bold"
        elif style == "italic":
            font = "section_italic"
        font = self._style_font(b.style, font)
        bold = font == "section_bold"
        # a rehearsal letter has its own box, left of the title's
        letter = self._letters.get(id(of or b), "")  # "(cont.)" keeps it
        letter_w = pre = 0.0
        if letter:
            letter_w = max(size * (1.35 if bold else 1.32), self._text_width(
                letter, "section_bold", size) + 8.0)
            pre = letter_w + 4.0
        # boxes and columns are sized by the bold width, whatever the style
        wide = max(("section_bold", font),
                   key=lambda f: self._text_width(text, f, size))
        text, size = self._shrink(text, wide, size,
                                  self.staff_width - 14.0 - pre, TEXT_FLOOR)
        bw = self._bold_width(text, font, size)
        tw = self._text_width(text, font, size)
        # the box sits in its column (SPEC 1.3): left, centre or right
        if b.box == 0:
            w = bw + 8.0
            box_left = self.staff_left - 2.84
        elif b.box == 1:
            w = bw + 4.0
            box_left = self.staff_left + 265.8 / 533.28 * (
                self.text_right - self.staff_left) - (pre + w) / 2.0
        else:
            w = bw + 4.0
            box_left = self.text_right + 1.16 - w - pre
        top = self._y + self.m["sect_box_top"]
        start = len(self._cur.prims)
        if letter:
            meta = {"line": b.line, "role": "rehearsal_letter"}
            y = self._title_box(box_left, top, letter_w, size, bold, meta)
            self._styled_text(
                box_left + (letter_w - self._text_width(
                    letter, "section_bold", size)) / 2.0,
                y, letter, "section_bold", size, "", dict(meta))
            box_left += pre
        y = self._title_box(box_left, top, w, size, bold, {})
        first_text = len(self._cur.prims)
        self._styled_text(box_left + (w - tw) / 2.0, y, text, font, size,
                          b.style, {"line": b.line, "role": role})
        # inline text uses the text columns, the title taking its own
        inline_font = self._style_font(b.style, "body")
        inline_size = self.size["section"]
        cols = [self._transpose_text(c) if k > b.box else ""
                for k, c in enumerate(b.columns)]
        widths = [self._bold_width(c, inline_font, inline_size) if c else 0.0
                  for c in cols]
        widths += [0.0] * (b.box + 1 - len(widths))
        widths[b.box] = pre + bw
        xs = self._column_xs(widths)
        region_left = box_left + w + 10.0
        for k, inline in enumerate(cols):
            if not inline:
                continue
            if xs:
                tx, text_in, size_in = xs[k], inline, inline_size
            else:
                # too long for the line: fill the room after the box
                text_in, size_in = self._shrink(
                    inline, inline_font, inline_size,
                    max(1.0, self.text_right - region_left), TEXT_FLOOR)
                tw = self._text_width(text_in, inline_font, size_in)
                tx = self.text_right - tw
                if k == 1:
                    tx = max(region_left,
                             (self.staff_left + self.text_right - tw) / 2.0)
                region_left = tx + tw + 10.0
            self._styled_text(tx, y, text_in, inline_font, size_in, b.style,
                              {"line": b.line, "role": "section_inline",
                               "part": k})
        title_color = self._chord_color(Item(color=b.color))
        for p in self._cur.prims[first_text:]:
            p.color = title_color
        self._above = "title"
        self._above_box = box_left + w
        self._above_right = self._text_edge(start)
        self._y += self.m["sect"]

    def _text_edge(self, start: int) -> float:
        """Right edge of the title or text drawn since primitive ``start``;
        its pieces are kept for the marks of the next row."""
        self._above_spans = [
            (p.x, p.x + (p.width if p.kind == "rect" else
                         self._text_width(p.text, p.font, p.size)))
            for p in self._cur.prims[start:]]
        from .testing import prim_bbox
        self._above_ink = [prim_bbox(p, self.s)
                           for p in self._cur.prims[start:]
                           if p.kind == "text" and p.text]
        return max((x1 for _x0, x1 in self._above_spans), default=0.0)

    def _bold_width(self, text: str, font: str, size: float) -> float:
        """Layout width of ``text``: the bold face, or its own if wider."""
        return max(self._text_width(text, "section_bold", size),
                   self._text_width(text, font, size))

    def _title_box(self, left: float, top: float, width: float, size: float,
                   bold: bool, meta: dict) -> float:
        """Draw a title box; returns the baseline of the text inside it."""
        lw = size * (0.1 if bold else 0.07)
        self._cur.prims.append(Prim(
            "rect", left, top, width=width, height=size * 1.25 + lw,
            color=self.s.font_color, line_width=lw, fill=False, meta=meta))
        return top + size * (1.042 if bold else 1.013)

    def _style_font(self, style: str, default: str) -> str:
        """Font for ``b``/``i``/``r`` style letters (bold wins over italic)."""
        if "b" in style:
            return "section_bold"
        if "i" in style:
            return "section_italic"
        if "r" in style:
            return "body" if default == "body" else "section"
        return default

    def _styled_text(self, x: float, y: float, text: str, font: str,
                     size: float, style: str, meta: dict) -> None:
        """A text primitive, underlined when ``style`` contains ``u``."""
        self._cur.prims.append(Prim("text", x, y, text=text, font=font,
                                    size=size, color=self.s.font_color,
                                    meta=meta))
        if "u" in style and text.strip():
            self._cur.prims.append(Prim(
                "rect", x, y + size * 0.05,
                width=self._text_width(text, font, size), height=size * 0.05,
                color=self.s.font_color, fill=True, line_width=0,
                meta={"line": meta.get("line"), "role": "underline"}))

    def _text_boxes(self, cols: list, font: str = "body",
                    size: float = 0.0) -> list[tuple[float, float, str]]:
        """``(x, width, align)`` per text column.

        Columns are placed by their bold widths (:meth:`_column_xs`).  Only
        when they cannot share one line do they fall back to thirds, where
        they are shrunk and wrapped.
        """
        boxes = self._column_boxes(len(cols))
        filled = [k for k, c in enumerate(cols) if c]
        nat = [self._bold_width(self._transpose_text(c), font, size)
               if c else 0.0 for c in cols] + [0.0]
        xs = self._column_xs(nat[:len(cols)])
        if xs:
            return [(x, w, "left") for x, w in zip(xs, nat)]
        left, right = self.staff_left, self.text_right
        if len(filled) == 1:
            k = filled[0]
            boxes[k] = (left, right - left, boxes[k][2])
            return boxes
        gap = self.staff_width * 0.03
        mid = (left + right) / 2.0
        if cols[1] and nat[1] > boxes[1][1]:
            w = min(nat[1], right - left - 2 * (max(nat[0], nat[2]) + gap))
            if w > boxes[1][1]:
                boxes[1] = (mid - w / 2.0, w, "center")
        used_mid = (boxes[1][0], boxes[1][0] + boxes[1][1])
        if cols[1]:
            cw = min(nat[1], boxes[1][1])
            used_mid = (mid - cw / 2.0, mid + cw / 2.0)
        if cols[0] and nat[0] > boxes[0][1]:
            stop = used_mid[0] - gap if cols[1] else (
                right - nat[2] - gap if len(cols) > 2 and cols[2] else right)
            if stop - left > boxes[0][1]:
                boxes[0] = (left, stop - left, "left")
        if len(cols) > 2 and cols[2] and nat[2] > boxes[2][1]:
            start = used_mid[1] + gap if cols[1] else (
                left + min(nat[0], boxes[0][1]) + gap)
            if right - start > boxes[2][1]:
                boxes[2] = (start, right - start, "right")
        return boxes

    def _column_xs(self, widths: list) -> Optional[list[float]]:
        """Text x of columns 1-3, or ``None`` when one line cannot hold them.

        Left, centred and right-aligned by ``widths``; a centre column that
        would run into a neighbour is centred in the gap between them.
        """
        left, right = self.staff_left, self.text_right
        if len(widths) > 3 or sum(widths) > right - left:
            return None
        w1, w2, w3 = list(widths) + [0.0] * (3 - len(widths))
        x2 = (left + right - w2) / 2.0
        if x2 < left + w1 or x2 + w2 > right - w3:
            x2 = (left + w1 + right - w3 - w2) / 2.0
        return [left, x2, right - w3]

    def _column_boxes(self, n: int) -> list[tuple[float, float, str]]:
        """Fallback ``(x, width, align)`` thirds for ``n`` text columns."""
        left = self.staff_left
        w = self.text_right - left
        gap = w * 0.03
        if n <= 1:
            return [(left, w, "left")]
        third = w / 3.0
        # positional columns: 1 left, 2 centre, 3 right
        out = [(left, third - gap, "left"),
               (left + third, third, "center"),
               (left + 2 * third, third, "right")]
        while len(out) < n:                       # >3 columns: extra left slots
            out.insert(1, (left + third, third, "left"))
        return out[:n]

    def _break_word(self, word: str, font: str, size: float,
                    width: float) -> list[str]:
        """Hard-break an unbroken word so it can never overflow the margin."""
        chunks: list[str] = []
        cur = ""
        for ch in word:
            probe = cur + ch
            if cur and self._text_width(probe, font, size) > width:
                chunks.append(cur)
                cur = ch
            else:
                cur = probe
        chunks.append(cur)
        return chunks

    def _wrap_hanging(self, txt: str, font: str, size: float, avail: float,
                      indent: float) -> list[str]:
        words = txt.split()
        if not words:
            return [""]
        lines: list[str] = []
        cur = ""
        for word in words:
            limit = avail - (indent if lines else 0.0)
            probe = (cur + " " + word).strip()
            if cur and self._text_width(probe, font, size) <= limit:
                cur = probe
                continue
            if cur:
                lines.append(cur)
                limit = avail - indent
            if self._text_width(word, font, size) <= limit:
                cur = word
            else:
                parts = self._break_word(word, font, size, limit)
                lines.extend(parts[:-1])
                cur = parts[-1]
        lines.append(cur)
        return lines

    def _wrap_literal(self, txt: str, font: str, size: float, avail: float,
                      indent: float) -> list[str]:
        """Wrap literal text without collapsing runs of spaces.

        Only the space where a line breaks is dropped; spaces *inside* a
        line are preserved so ``;`` lines keep their intentional spacing.
        """
        tokens = re.findall(r"[ \t]+|\S+", txt)
        if not tokens:
            return [""]
        lines: list[str] = []
        cur = ""
        pending = ""
        for tok in tokens:
            if tok[0] in " \t":
                pending += tok
                continue
            limit = avail - (indent if lines else 0.0)
            probe = cur + pending + tok
            if cur and self._text_width(probe, font, size) <= limit:
                cur = probe
                pending = ""
                continue
            if cur:
                lines.append(cur.rstrip())
                limit = avail - indent
                lead = ""
            else:
                lead = pending
            cand = lead + tok
            if self._text_width(cand, font, size) <= limit:
                cur = cand
                pending = ""
                continue
            room = limit - self._text_width(lead, font, size)
            parts = self._break_word(tok, font, size, max(room, 1.0))
            if lead:
                parts[0] = lead + parts[0]
            lines.extend(parts[:-1])
            cur = parts[-1]
            pending = ""
        lines.append(cur)
        return lines

    def _fit_paragraph(self, txt: str, font: str, size: float, avail: float,
                       floor: float, literal: bool = False,
                       ) -> tuple[list[str], float, float]:
        """Shrink then wrap-with-hanging-indent.  Returns (lines, size, indent)."""
        w = self._text_width(txt, font, size)
        if w <= avail:
            return [txt], size, 0.0
        s = size * avail / w
        if s >= size * floor:
            return [txt], s, 0.0
        s = size * floor
        indent = s * 0.8
        wrap = self._wrap_literal if literal else self._wrap_hanging
        lines = wrap(txt, font, s, avail, indent)
        if len(lines) > 3:
            lines = lines[:3]
            # continuation lines start after the hanging indent
            lines[-1] = self._truncate(lines[-1], font, s,
                                       max(1.0, avail - indent))
        return lines, s, indent

    def _draw_text(self, b: TextLine) -> None:
        self._page_has_content = True
        self._cur_line = b.line
        size = self.size["text"]
        font = self._style_font(b.style, "body")
        start = len(self._cur.prims)
        self._above, self._above_box = "text", 0.0
        if b.literal:
            txt = self._transpose_text(b.columns[0] if b.columns else "")
            left = self._block_indent(b)
            lines, s, indent = self._fit_paragraph(
                txt, font, size, self.staff_width - left, TEXT_FLOOR,
                literal=True)
            line_h = s * LINE_H
            y = self._y + self.m["text_off"]
            for k, line in enumerate(lines):
                x = self.staff_left + left + (indent if k else 0.0)
                self._styled_text(x, y, line, font, s, b.style,
                                  {"line": b.line})
                y += line_h
            self._above_right = self._text_edge(start)
            self._y += self._row_h(b) + max(0, len(lines) - 1) * line_h
            return
        cols = list(b.columns)
        boxes = self._text_boxes(cols, font, size)
        y0 = self._y + self.m["text_off"]
        max_extra = 0.0
        for part, (c, (x, width, align)) in enumerate(zip(cols, boxes)):
            if not c:
                continue
            txt = self._transpose_text(c)
            lines, s, indent = self._fit_paragraph(txt, font, size, width,
                                                   TEXT_FLOOR)
            line_h = s * LINE_H
            # anchor right/centre columns at their outer edge
            for k, line in enumerate(lines):
                lw = self._text_width(line, font, s)
                if align == "right":
                    lx = x + width - lw
                elif align == "center":
                    lx = x + (width - lw) / 2.0
                else:
                    lx = x
                if k:
                    lx += indent if align == "left" else 0.0
                self._styled_text(lx, y0 + k * line_h, line, font, s,
                                  b.style, {"line": b.line, "part": part})
            max_extra = max(max_extra, max(0, len(lines) - 1) * line_h)
        self._above_right = self._text_edge(start)
        self._y += self.m["text"] + max_extra

    def _draw_tab(self, b: TabRow) -> None:
        self._page_has_content = True
        n = b.lines
        top = self._y + self.m["tab_pad"]
        for k in range(n):
            y = top + k * self.m["tab_pitch"]
            self._cur.prims.append(Prim(
                "line", self.staff_left, y,
                x2=self.staff_left + self.staff_width, y2=y,
                line_width=0.2, color=self.s.font_color,
                meta={"role": "tab_line", "line": b.line, "lines": n,
                      "staff_line": k + 1}))

    def _draw_ruler(self, b: Ruler) -> None:
        self._page_has_content = True
        col = self.s.font_color
        y = self._y + 2.7 * self.k          # clear of the text above
        if self._above == "title":
            y += 3.0 * self.k               # and of the title box
        dash = None
        n = min(9, max(1, int(b.width)))
        if b.kind.startswith("dash"):
            dash = [5.0 + n, (8, 8, 9, 9, 10, 10, 10, 11, 11)[n - 1]]
        elif b.kind.startswith("dot"):
            dash = [0, n]               # round dots (both renderers cap them)
        self._cur.prims.append(Prim(
            "line", 0.0, y, x2=self.page_w, y2=y,
            line_width=float(b.width) * 0.5, color=col, dash=dash,
            meta={"role": "ruler", "line": b.line, "style": b.kind,
                  "width": b.width}))

    # ------------------------------------------------------------------
    # Chord rows
    # ------------------------------------------------------------------
    def _row_slots(self, row: ChordRow) -> list[Optional[Bar]]:
        slots: list[Optional[Bar]] = []
        for b in row.bars:
            for _ in range(b.indent):
                slots.append(None)
            slots.append(b)
        if slots:
            slots.extend([None] * row.spacers)
        n = max(self.s.bars_per_row, len(slots)) if slots else 0
        while len(slots) < n:
            slots.append(None)
        return slots

    def _item_text(self, it: Item) -> str:
        if it is None or it.rest or it.simile is not None or it.chord is None:
            return ""
        return self._chord_text(self.chord_of(it), permanent_color=it.color)

    def _item_parts(self, it: Item, chord_size: float) -> list[tuple]:
        """Rendered chord parts, as :func:`~chordc.chord.glyph_parts`.

        A chord font without the bundled font's glyphs gets scaled plain text.
        """
        if it is None or it.rest or it.simile is not None or it.chord is None:
            return []
        ch = self.chord_of(it)
        if ch is None:
            return []
        if self.nns:
            runs = ch.nns_parts(self.key_pc, self.nns_style,
                                self.s.german_write())
        else:
            runs = ch.parts(self.chord_style, german=self.s.german_write())
        if supports_char("\ue180", "chord", self.s):
            return glyph_parts(runs)
        return [(sanitize_text(text, "chord", self.s)[0], *PART_CLASS[cls],
                 0.0, None) for text, cls in runs]

    def _parts_width(self, parts: list[tuple], size: float) -> float:
        return place_parts(parts, "chord", size, self.s)[1]

    def _bar_item_widths(self, bar: Bar) -> list[float]:
        """Natural (unscaled) width of every item in a bar, as chordsheet.com
        lays it out: glyph advances, blank beats and rests included."""
        base = self.size["chord"]
        items = bar.items or [Item()]
        widths: list[float] = []
        for it in items:
            if it.chord is not None and it.chord.nc:
                widths.append(self._text_width("N.C.", "chord",
                                                self.size["nc"]))
            elif it.multirest:
                widths.append(0.0)         # it fills the cell, see _bar_layout
            elif it.rest:
                # a dot follows a space: 13.498 pt more at M
                widths.append((_RESTS[it.rest.rstrip(".")] + (
                    13.498 if it.rest.endswith(".") else 0.0)) * self.k)
            elif it.slash:
                widths.append(18.054 * self.k)
            elif it.simile is not None:
                widths.append(_SIMILE_W[it.simile_wide] * self.k)
            else:
                parts = self._item_parts(it, base)
                if parts:
                    widths.append(self._parts_width(parts, base))
                elif it.chord is not None and it.chord.blank:
                    widths.append(self._text_width(" ", "chord", base))
                else:
                    widths.append(0.0)
            if it.bracket_open or it.bracket_close:
                widths[-1] += (it.bracket_open + it.bracket_close) * (
                    self._text_width("( ", "chord", base))
        return widths

    def _row_slice(self, row: ChordRow, start: int, end: int) -> ChordRow:
        """A visual row containing ``row.bars[start:end]``.

        Splitting is only used when a physical source line has more bars than
        ``bars_per_row``.  Row-level decorations belong to the edge chunk they
        touch; interior chunks end with a continuation bar line.
        """
        chunk = replace(row, bars=row.bars[start:end])
        n = len(row.bars)
        if start:
            chunk.float_left = None
            chunk._visual_tail = True  # type: ignore[attr-defined]
            prev_volta = row.bars[start - 1].volta
            first_volta = row.bars[start].volta
            chunk.volta_cont_from = bool(  # type: ignore[attr-defined]
                prev_volta and first_volta and prev_volta == first_volta)
        else:
            chunk.volta_cont_from = bool(  # type: ignore[attr-defined]
                getattr(row, "volta_cont_from", False))
        if end < n:
            chunk.float_right = None
            chunk.spacers = 0
            chunk._visual_continuation = True  # type: ignore[attr-defined]
            depth = 0
            for bar in row.bars[:end]:
                if bar.repeat_open:
                    depth += 1
                if bar.repeat_close:
                    depth = max(0, depth - 1)
            chunk._repeat_continuation = depth > 0  # type: ignore[attr-defined]
            last_volta = row.bars[end - 1].volta
            next_volta = row.bars[end].volta
            chunk.volta_cont_to = bool(  # type: ignore[attr-defined]
                last_volta and next_volta and last_volta == next_volta)
        else:
            chunk.volta_cont_to = bool(  # type: ignore[attr-defined]
                getattr(row, "volta_cont_to", False))
        return chunk

    def _row_chunks(self, row: ChordRow) -> list[ChordRow]:
        """Split a line with more bars than ``bars_per_row``.

        Equal-width cells only get wider when the number of bars in the row
        drops to ``bars_per_row``, so a row with no more bars than that is
        never split; its bars are fitted individually instead.  Beyond that,
        consecutive chunks of at most ``bars_per_row`` bars give every cell
        the full row width.
        """
        bpr = MAX_ROW_BARS
        if not row.bars or len(row.bars) <= bpr:
            return [row]
        n = len(row.bars)
        spans = [(start, min(n, start + bpr))
                 for start in range(0, n, bpr)]
        return [self._row_slice(row, a, b) for a, b in spans]

    def _place_bar(self, bar: Bar, width: float,
                   first: bool) -> tuple[float, list[float]]:
        """``(scale, xs)``: the size factor of a bar's chords and the left
        edge of every item, relative to the bar line.

        chordsheet.com's rule: a row of chords and weighted spacers.  Chords
        that leave less than 5 pt per spacer shrink, in this bar only.  The
        constants are points at every font size (SPEC 5.2).  With seven or
        more cells in the row a left-aligned single chord is centred.
        """
        items = bar.items or [Item()]
        widths = self._bar_item_widths(bar)
        total = sum(widths)
        pads = [2.0 if it.chord is not None and self.chord_of(it).bass else 0.0
                for it in items]
        if len(items) > 1:
            lead, spacers = 1, len(items) + 1
        else:
            align = self.s.align
            if align == "left" and self.grid_width > 6.5 * width:
                align = "center"
            lead, spacers = {"center": (1, 2), "right": (6, 7)}.get(
                align, (1, 7))

        def ceil(v: float) -> int:
            return math.ceil(v - 0.001)

        def solve(cell: float) -> tuple[float, list[float]]:
            scale = 1.0
            used = ceil(total + sum(pads))
            gap = (cell - used) / spacers
            if total > 0 and used > cell - 5 * spacers - 1:
                gap = 5.0
                scale = (cell - gap * spacers - 1 - sum(pads)) / total
                if scale < 0.5:          # absurdly narrow: give up the gaps
                    gap = 1.0
                    scale = (cell - gap * spacers - 1 - sum(pads)) / total
                scale = max(0.05, min(1.0, scale))
            # never on the opening bar line, however small the gaps
            xs = [max(min(2.0, gap) + gap * lead, self._barline_geom(0.0)[2]
                      + 0.75)]
            for w, pad in zip(widths[:-1], pads):
                xs.append(xs[-1] + ceil(w * scale) + pad + gap)
            # never across the closing bar line
            end = xs[-1] + widths[-1] * scale
            if end > cell - 1 > 0:
                f = (cell - 1) / end
                scale, xs = scale * f, [x * f for x in xs]
            return scale, xs

        # room for the dots of a closing ``:|``
        cell = width - (12.0 * self.k if bar.repeat_close else 0.0)
        scale, xs = solve(cell)
        if bar.timesig and not self._ts_outside(bar, first):
            # 7 pt more in front of the chords, spread like a spacer's
            # share, and at least enough to clear a wide signature
            clear = (self._timesig_left(bar) + self._timesig_width(bar.timesig)
                     + 0.5 * self.k)
            shift = max(7.0 * self.k * (spacers - lead) / spacers,
                        clear - xs[0])
            shift = min(shift, max(0.0, cell - 12.0))
            if xs[-1] + widths[-1] * scale + shift > cell:
                scale, xs = solve(cell - shift)
            xs = [shift + x for x in xs]
        return scale, xs

    def _cells(self, slots: list) -> tuple[list, list]:
        """``(widths, xs)`` of a row's equal cells."""
        # whole points, as chordsheet.com's cells
        widths = [float(int(self.grid_width / len(slots) + 0.01))
                  for _ in slots]
        return widths, [self.grid_left + c * w for c, w in enumerate(widths)]

    @cached_property
    def _mark_log(self) -> tuple[list, dict]:
        """Every ``!mark`` of the chart, and how many precede each bar."""
        marks: list = []
        start: dict = {}
        for block in self.doc.blocks:
            for bar in getattr(block, "bars", []):
                start[id(bar)] = len(marks)
                marks += [m for it in bar.items for m in it.marks]
        return marks, start

    def _draw_marks(self, slots: list, bar_layout: list, info: RowInfo,
                    y: float) -> float:
        """Call the draw function of every ``!mark`` met so far; returns the
        extra row height for what went below the bars."""
        log, start = self._mark_log
        if not log or not bar_layout:
            return 0.0
        spots = [Spot(m, tx, tx + width * scale, x0, x0 + w)
                 for c, x0, w, scale, item_xs in bar_layout
                 for it, tx, width in zip(slots[c].items, item_xs,
                                          self._bar_item_widths(slots[c]))
                 for m in it.marks]
        first = start[id(slots[bar_layout[0][0]])]
        before, later = log[:first], log[first + len(spots):]
        used = {DRAW.get(m.name) for m in before + [s.mark for s in spots]}
        size = self.size["chord"]
        foot = self._barline_geom(y)[0] + self._barline_geom(y)[1]
        meta = {"role": "mark", "line": self._cur_line,
                "row": len(self.rows) - 1}
        placed: list = []               # ink boxes of the lane below
        # in DRAW order, so that every row stacks them the same way
        for draw in dict.fromkeys(DRAW.values()):
            if draw not in used:
                continue
            lanes: dict = {"above": [], "below": [], "on": []}

            def add(kind, x, y, lane="above", **fields):
                prim = Prim(kind, x, y,
                            **{"color": self.s.font_color, **fields})
                if kind == "text" and not prim.text:
                    return              # ``!box`` without an argument
                prim.meta = {**meta, **prim.meta}
                lanes[lane].append(prim)
                self._cur.prims.append(prim)

            draw(MarkRow(add, spots, before, later, info.bars, info.left,
                         info.right, self._barline_geom(y)[0],
                         y + 0.25 * size, self.k, self,
                         [slots[c] for c, *_ in bar_layout]))
            # above: stacked with the other marks of the row by _settle;
            # prims with a meta "stack" move with that stack only
            stacks: dict = {}
            for prim in lanes["above"]:
                stacks.setdefault(prim.meta.get("stack"), []).append(prim)
            # a mark on its own chord stays on it: under the alternates (0.5)
            self._marks += [(4 if at is None else 0.4, g)
                            for at, g in stacks.items()]
            self._marks.append((0, lanes["on"]))
            boxes = [self._ink(p) for p in lanes["below"]]
            drop = max([0.0] + [b[3] + 2.0 * self.k - a[1]
                                for a in boxes for b in placed
                                if a[0] < b[2] and b[0] < a[2]])
            self._move(lanes["below"], drop)
            boxes = [(a, b + drop, c, d + drop) for a, b, c, d in boxes]
            if boxes and "rhythm" in lanes["below"][0].meta:
                # one strip across the row: dynamics and hairpins go under it,
                # level with each other, not between its notes
                boxes = [(info.left, min(b[1] for b in boxes),
                          info.right, max(b[3] for b in boxes))]
            placed += boxes
        deep = max((box[3] for box in placed), default=foot) - foot
        return deep + 3.0 * self.k if deep > 0 else 0.0

    def _draw_row(self, row: ChordRow) -> None:
        if row.bars or row.float_left or row.float_right:
            self._page_has_content = True
        self._cur_line = row.line
        page_idx = len(self.pages) - 1
        self._row_top = self._y
        self._row_diagrams = getattr(row, "show_diagrams", False)
        slots = self._row_slots(row)
        if not slots and not (row.float_left or row.float_right):
            return
        widths, xs = self._cells(slots)
        occ = [i for i, s in enumerate(slots) if s is not None]
        first_prim = len(self._cur.prims)
        self._marks = []
        bar_layout, ann_items = self._bar_layout(slots, occ, widths, xs)
        # inline diagrams sit above the chords and any lane over them
        row_shift = self._row_shift(row, ann_items, xs)
        self._row_diagram_lane = row_shift
        diagram_shift = 0.0
        for (c, _x0, _w, _scale, _item_xs) in bar_layout:
            for it in slots[c].items:
                d = self._item_diagram(it)
                if d is not None:
                    diagram_shift = max(diagram_shift,
                                        self._diagram_shift(d, row_shift))
        shift = self._lead() + row_shift + diagram_shift
        y = self._row_top + self.m["row_off"] + shift
        self._row_baseline = y

        info = self._row_info(row, slots, occ, xs, widths, y, page_idx)

        # -- chords and decorations --------------------------------------
        base = self.size["chord"]
        for (c, x0, w, scale, item_xs) in bar_layout:
            bar = slots[c]
            items = bar.items or [Item()]
            # theirs: baseline 0.131 sizes above the bar's foot, and shrunk
            # chords hang from the same top
            chord_y = y + base * (0.009 - 1.05 * (1.0 - scale))
            # diagrams sharing a bar narrow so that they stay apart
            gap = self.INLINE_GAP * self.zoom
            strings = max((len(parse_frets(d.frets)) for d in
                           map(self._item_diagram, items) if d), default=0)
            if strings > 1 and len(items) > 1:
                gap = min(gap, (w / len(items) - 8.0) / (strings - 1))
            for k, (it, tx) in enumerate(zip(items, item_xs)):
                # inline diagrams sit on the equal split of the bar
                self._draw_item(it, tx, chord_y, scale, info, x0, w,
                                diagram_x=x0 + k * w / len(items),
                                diagram_gap=gap)
            if bar.marker:
                self._draw_marker(bar.marker, bar.marker_pos, x0, y, w)
            if bar.end_marker:
                self._draw_marker(bar.end_marker, "end", x0, y, w)
            if bar.timesig:
                self._draw_timesig(bar, x0, y, outside=c == 0)
            if bar.alternate:
                # level across the row: shrunk chords hang from this same top
                alternate_changes.draw(self, bar, x0, w, item_xs[0],
                                       y + base * 0.009)
            if bar.tie_over:
                # centred on the bar line, sitting on its top end
                self._draw_tie(x0 + w - 8.15 * self.k,
                               self._barline_geom(y)[0], 18.3 * self.k,
                               7.25 * self.k, self.s.font_color)
        if ann_items:
            self._draw_annotations(ann_items, y)

        # -- voltas / repeats / floats ------------------------------------
        self._volta_cont_from_row = bool(getattr(row, "volta_cont_from", False))
        self._volta_cont_to_row = bool(getattr(row, "volta_cont_to", False))
        info.volta_spans = self._draw_voltas(slots, xs, widths, y)
        self._draw_repeat_labels(row, slots, xs, widths, y)
        self._draw_floats(row, slots, y, info.left, info.right)
        below = self._draw_marks(slots, bar_layout, info, y)
        over = self._settle(y, row_shift + diagram_shift)
        if over:
            self._move(self._cur.prims[first_prim:], over)
            shift += over
        if occ and self.bar_numbers:
            draw_bar_number(self, slots[occ[0]], info.left, y + over)
        self._y += self.m["row"] + shift + below
        info.bottom = self._y
        self._above = "row"
        self._above_volta = any(bar.volta for bar in row.bars)

    def _bar_layout(self, slots: list, occ: list[int], widths: list,
                    xs: list) -> tuple[list, list]:
        """Per-bar item positions and the fitted annotations of one row.

        ``bar_layout`` items are ``(col, x0, w, scale, item_xs)``;
        ``ann_items`` are ``(x, lines, size, indent, line_h, src, dy)``.
        """
        bar_layout = []
        ann_items = []
        notes, stops = [], []
        for c in occ:
            bar = slots[c]
            items = bar.items or [Item()]
            scale, offsets = self._place_bar(bar, widths[c], c == 0)
            item_xs = [xs[c] + x for x in offsets]
            if len(items) == 1 and items[0].simile is not None:
                item_xs = [xs[c] if items[0].simile_wide else xs[c] + (
                    widths[c] - _SIMILE_W[False] * self.k) / 2.0]
            elif items[0].multirest:
                item_xs = [xs[c] + multirest.margin(self, bar, widths[c],
                                                    c == 0)]
            bar_layout.append((c, xs[c], widths[c], scale, item_xs))
            for it, tx in zip(items, item_xs):
                if it.annotation:
                    dy = -self.size["chord"]
                    if it.simile is not None:
                        # flush with the left edge of the sign
                        if it.simile_wide:
                            tx = xs[c] - _SIMILE_W[True] / 2 * self.k
                        dy = -31.25 * self.k
                    elif it.fermata:
                        dy = -53.0 * self.k
                    elif it.diamond:
                        dy = -47.0 * self.k
                    notes.append((tx, dy, it))
            for end, text in ((True, bar.marker), (True, bar.end_marker)):
                label = text.lstrip("$Oo").strip() if text else ""
                if label and (bar.marker_pos != "start" or
                              text is bar.end_marker):
                    stops.append(xs[c] + widths[c] - self._text_width(
                        label, "chord", self._nav_size(label)))
        # annotations keep their size and may run past bar lines; they only
        # wrap before the next annotation, sign text or the page edge
        # (a stop leaving less than a word is ignored: _settle lifts instead)
        size = self.size["annotation"]
        for tx, dy, it in notes:
            text = self._transpose_text(it.annotation)
            word = max((self._text_width(w, "chord", size)
                        for w in text.split()), default=0.0)
            stop = min([x - 3.0 for x in stops + [n[0] for n in notes]
                        if x - 3.0 - tx >= word and x > tx]
                       + [self.page_w - PAGE_INSET])
            lines, s, indent = self._fit_paragraph(
                text, "chord", size, max(1.0, stop - tx), 1.0)
            ann_items.append((tx, lines, s, indent, s * LINE_H,
                              self._item_span(it, self._cur_line), dy))
        return bar_layout, ann_items

    def _row_info(self, row: ChordRow, slots: list, occ: list[int], xs: list,
                  widths: list, y: float, page_idx: int) -> RowInfo:
        """Record the row geometry and draw its bar lines."""
        info = RowInfo(
            page=page_idx,
            repeat_continues=bool(
                getattr(row, "repeat_continues", False)
                or getattr(row, "_repeat_continuation", False)),
            top=self._row_top)
        self.rows.append(info)
        if occ:
            info.edges = [xs[c] for c in occ] + [xs[occ[-1]] + widths[occ[-1]]]
            info.bars = [(xs[c], xs[c] + widths[c]) for c in occ]
            info.bar_sources = [self._bar_span(slots[c], row.line)
                                for c in occ]
            info.length = sum(slots[c].length for c in occ)
            info.left = info.edges[0]
            self._barline(xs[occ[0]], y, row, slots, occ[0], info)
            for c in occ[1:]:
                self._grid_barline(xs[c], y, slots, c, info)
            right_edge = xs[occ[-1]] + widths[occ[-1]]
            self._final_barline(right_edge, y, row, info)
        else:
            info.left = self.grid_left
            right_edge = self.grid_left + self.grid_width
        info.right = right_edge
        info.src = self._row_span(row, info.bar_sources)
        return info

    def _draw_annotations(self, ann_items: list, y: float) -> None:
        for (ax, lines, s, indent, lh, asrc, dy) in ann_items:
            start = len(self._cur.prims)
            ay = y + dy
            nlines = len(lines)
            for k, line in enumerate(lines):
                self._cur.prims.append(Prim(
                    "text", ax + (indent if k else 0.0),
                    ay - (nlines - 1 - k) * lh,
                    text=line, font="chord", size=s,
                    color=self.s.font_color,
                    meta={"row": len(self.rows) - 1, "role": "annotation",
                          "line": self._cur_line, "src": asrc}))
            self._mark(4, start)

    def _mark(self, rank: int, start: int) -> None:
        """Note what was drawn since ``start`` as one mark around the row."""
        self._marks.append((rank, self._cur.prims[start:]))

    def _ink(self, p: Prim) -> tuple:
        """``(x0, y0, x1, y1)`` of a mark's ink (tighter than its font box)."""
        from .testing import prim_bbox
        if p.meta.get("role") == "mark":
            # check_layout's box, with air: what it meets is measured by ink
            x0, y0, x1, y1 = prim_bbox(p, self.s)
            return (x0, y0 - 3.0 * self.k, x1, y1)
        if p.kind != "text" or p.parts:
            return prim_bbox(p, self.s)
        w = self._text_width(p.text, p.font, p.size)
        x = p.x - w * {"left": 0.0, "center": 0.5, "right": 1.0}[p.align]
        low = 0.22 if set(p.text) & set("gjpqy()[],;/") else 0.02
        return (x, p.y - 0.72 * p.size, x + w, p.y + low * p.size)

    @staticmethod
    def _move(prims: list, dy: float) -> None:
        for p in prims:
            p.y += dy
            if p.kind == "line":
                p.y2 += dy
            if p.kind == "path":
                p.points = [[(x, y + dy) for x, y in c] for c in p.points]
            elif p.points:              # poly, polyline
                p.points = [(x, y + dy) for x, y in p.points]
            if "cy" in p.meta:
                p.meta["cy"] += dy

    def _settle(self, y: float, room: float) -> float:
        """Keep the marks of a row apart, and clear of what is above.

        Marks of rank 0 (on a chord) stay.  The others are taken in rank
        order, and one whose ink meets an earlier one moves up until it is
        free.  Returns how much further down the row has to start, given
        the ``room`` already added above it.
        """
        placed: list = []
        columns: list = []      # marks and alternates, down to the chords
        for rank, prims in sorted(self._marks, key=lambda m: m[0]):
            boxes = [self._ink(p) for p in prims]
            lift = 0.0
            while rank:
                # touching by less than 0.5 pt is not a collision
                # an ending brackets the marks of its bars: its lines go
                # over them all, never into a gap under one
                need = [a[3] - lift - b[1] for p, a in zip(prims, boxes)
                        for b in (placed + columns if p.meta.get("role")
                                  in ("volta", "volta_tick") else placed)
                        if a[0] < b[2] - 0.5 and b[0] < a[2] - 0.5
                        and a[1] - lift < b[3] - 0.5
                        and b[1] < a[3] - lift - 0.5]
                if not need:
                    break
                lift += max(need) + 3.0 * self.k      # and clear of descenders
            if lift:
                self._move(prims, -lift)
            placed += [(a, b - lift, c, d - lift) for a, b, c, d in boxes]
            columns += [(a, b - lift - 1.0, c, float("inf"))
                        for p, (a, b, c, _d) in zip(prims, boxes)
                        if p.meta.get("role") in ("mark", "alternate")]
        below = self._above in ("title", "text")
        top = self._barline_geom(y)[0] - self._gap() - room
        # a strum pattern counts right down to its foot; a ruler is a line
        # there too, which only the newer marks can reach
        if self._above == "strum" or self._above == "other" and any(
                p.meta.get("role") in ("mark", "alternate")
                for _rank, prims in self._marks for p in prims):
            top = self._row_top
        over = max([0.0] + [
            top - y0 for x0, y0, x1, _y1 in placed if not below or any(
                x0 < right + 4.0 * self.k and left - 4.0 * self.k < x1
                for left, right in self._above_spans)])
        # pushed further than the lanes foresaw: leave a little air too
        shift = over + 2.0 * self.k if over else 0.0
        if below:
            # descenders reach further down than the gap allows for: a text
            # still met after that shift pushes the row on
            from .testing import _overlap, prim_bbox
            hit = max([0.0] + [
                a[3] - b[1] - shift for _rank, prims in self._marks
                for p in prims if p.kind == "text" and p.text
                for b in [prim_bbox(p, self.s)]
                for a in self._above_ink
                if _overlap(a, (b[0], b[1] + shift, b[2], b[3] + shift), 1.0)])
            shift += hit + 2.0 * self.k if hit else 0.0
        return shift

    def _draw_floats(self, row: ChordRow, slots: list, y: float,
                     left_edge: float,
                     right_edge: float) -> None:
        """Floating ``<`` / ``>`` labels beside the row (SPEC 1.2).

        Text size, vertically centred on the bar lines.  A left float starts
        at the page edge (further in when ``offset_left`` makes room), moving
        left or shrinking to stay clear of the first bar; a right float ends
        at the page margin.  Either sits just above its end of the row when
        the row leaves no room for it.
        """
        chord = self.size["chord"]
        if row.key and not getattr(row, "_visual_tail", False):
            # a ``[A]`` key line: label in the left margin, by the bar top
            # large print draws it above the bars, not just in the margin
            width = left_edge - 5.84 if self.zoom == 1.0 else 4.0 * chord
            key, ks = self._shrink(
                "[" + self._transpose_text("[" + row.key + "]") + "]", "body",
                self.size["text"] + 2.0, max(1.0, width), 0.5)
            start = len(self._cur.prims)
            # in large print it would cover the opening bar line: sit above
            up = 0.73 if self.zoom == 1.0 else 0.93
            self._styled_text(3.84, y - chord * up, key, "body", ks, "",
                              {"line": row.key_line, "role": "key_label"})
            # raised in large print, it moves on up clear of a push or fermata
            self._mark(0 if self.zoom == 1.0 else 8, start)
        size = self.size["text"]
        base = y - chord * 0.36 + size * 0.35
        if row.float_left:
            txt = self._transpose_text(row.float_left)
            style = row.float_left_style
            font = self._style_font(style, "body")
            if not style and txt.strip().isdigit():
                font = "section_italic"
            boxed = row.float_left_boxed
            pad = 3.0 if boxed else 2.84
            limit = left_edge - 5.0            # clear of a double bar
            first = slots[0] if slots else None
            if first is not None:
                reach = self._open_reach(first)[0]
                limit = min(limit, left_edge - reach - 1.5)
                if first.timesig and self._ts_outside(first, True):
                    limit = left_edge - reach - 3.0 - self._timesig_width(
                        first.timesig)
            wide = font
            if boxed and (self._text_width(txt, "section_bold", size)
                          > self._text_width(txt, font, size)):
                wide = "section_bold"
            room = limit - PAGE_INSET - pad
            by = base
            if self._text_width(txt, wide, size) * TEXT_FLOOR > room:
                # no room beside the row: above its left end instead
                by = y - chord * 0.86 - 4.0 - pad
                room = self.page_w - left_edge - PAGE_INSET - pad - 3.0
            txt, s = self._shrink(txt, wide, size, max(1.0, room), 0.5)
            w = (self._bold_width if boxed else self._text_width)(txt, font, s)
            if by != base:
                x = left_edge
            else:
                x = self.staff_left - 2.84 if self.s.offset_left > 0 else 4.0
                x = max(PAGE_INSET, min(x, limit - w - pad))
                if not boxed:
                    x += 2.84
            start = len(self._cur.prims)
            self._float_text(x, by, w, txt, font, s, style, boxed,
                             row.float_left_line)
            self._mark(6, start)
        if row.float_right:
            txt = self._transpose_text(row.float_right)
            style = row.float_right_style
            font = self._style_font(style, "body")
            boxed = row.float_right_boxed
            pad = 3.0 if boxed else 0.0
            right = self.rule_right - (1.97 if boxed else 2.14)
            by = base
            if right - self._bold_width(txt, font, size) - pad < right_edge + 6.0:
                right = right_edge
                by = y - chord * 0.86 - 4.0 - pad
            wide = max(("section_bold", font),
                       key=lambda f: self._text_width(txt, f, size))
            txt, s = self._shrink(txt, wide, size,
                                  max(1.0, right - PAGE_INSET - pad), 0.5)
            w = self._bold_width(txt, font, s)
            start = len(self._cur.prims)
            self._float_text(right - w - pad, by, w, txt, font, s, style,
                             boxed, row.float_right_line)
            self._mark(6, start)

    def _float_text(self, x: float, y: float, width: float, txt: str,
                    font: str, size: float, style: str, boxed: bool,
                    line: int) -> None:
        """One float label at ``x``; ``<=`` / ``>=`` centre it in a box."""
        tx = x
        if boxed:
            bold = "b" in style
            self._title_box(x, y - size * (1.042 if bold else 1.013),
                            width + 3.0, size, bold,
                            {"line": line, "role": "float_box"})
            tx = x + (width + 3.0 - self._text_width(txt, font, size)) / 2.0
        self._styled_text(tx, y, txt, font, size, style,
                          {"line": line, "role": "float"})

    # -- bar lines ------------------------------------------------------
    def _barline_geom(self, y: float):
        """Measured bar-line box: ``(top, height, width)``."""
        size = self.size["chord"]
        scale = size / 34.0
        return y - size * 0.86, size * 1.0, 0.0375 * size + 0.98

    def _barline_prim(self, x: float, y: float, kind: str = "single",
                      double: bool = False, meta: Optional[dict] = None,
                      offsets: tuple = (0.0, 0.0)) -> None:
        """``offsets``: left edges of a double bar's strokes, in pt at M."""
        col = self.s.font_color
        top, height, w = self._barline_geom(y)
        scale = self.size["chord"] / 34.0
        md = dict(meta or {})
        md.setdefault("role", "barline")
        md.setdefault("kind", kind)
        if self.rows:
            md.setdefault("row", len(self.rows) - 1)
        md["x"] = x

        def rect(px, pw, m=None):
            self._cur.prims.append(Prim("rect", px, top, width=pw, height=height,
                                        color=col, fill=True, line_width=0,
                                        meta=m or md))

        if kind in ("double_open", "double_close"):
            # always two thin strokes with a clear gap (never a thick bar)
            for dx in offsets:
                rect(x + dx * scale, 1.25 * scale)
            return
        if kind == "fine":
            rect(x - 3.0 * scale, 1.25 * scale)
            rect(x, w)
            return
        if kind == "repeat_open":
            rect(x - 7.95 * scale, 4.2 * scale)
            rect(x - 1.47 * scale, 1.32 * scale)
            self._repeat_dots(x + 2.79 * scale, y, col, scale)
            return
        if kind == "repeat_close":
            self._repeat_dots(x - 4.25 * scale, y, col, scale)
            rect(x - 1.27 * scale, 1.32 * scale)
            rect(x + 2.33 * scale, 4.2 * scale)
            return
        if kind == "repeat_both":
            # ``:|:`` dots, thin, thick, thin, dots centred on x
            self._repeat_dots(x - 8.66 * scale, y, col, scale)
            rect(x - 5.7 * scale, 1.32 * scale)
            rect(x - 2.1 * scale, 4.2 * scale)
            rect(x + 4.38 * scale, 1.32 * scale)
            self._repeat_dots(x + 8.66 * scale, y, col, scale)
            return
        rect(x, w)

    def _repeat_dots(self, x: float, y: float, col: str, scale: float) -> None:
        cy = self._barline_geom(y)[0] + self.size["chord"] / 2.0
        for dy in (-4.25, 4.25):
            r = 1.68 * scale
            meta = {"role": "repeat_dot"}
            if self.rows:
                meta["row"] = len(self.rows) - 1
            self._cur.prims.append(Prim("circle", x, cy + dy * scale,
                                        width=r, height=r, color=col,
                                        fill=True, line_width=0, meta=meta))

    def _barline(self, x: float, y: float, row: ChordRow, grid, c: int,
                 info: RowInfo) -> None:
        first = grid[c] if c < len(grid) else None
        if first is None:
            for b in grid[c:]:
                if b is not None:
                    first = b
                    break
        if first is None:
            self._barline_prim(x, y, "single")
            return
        if first.repeat_open:
            self._barline_prim(x, y, "repeat_open",
                               meta={"role": "repeat_open"})
            info.repeat_open.append(x)
        elif first.double_open:
            # ``||`` hangs right of the row's first cell, else left of the line
            offsets = ((-2.5, 0.0) if first.section_open
                       else (0.0, 3.6) if c == 0 else (-6.0, -2.4))
            self._barline_prim(x, y, "double_open", offsets=offsets)
        else:
            self._barline_prim(x, y, "single")

    def _grid_barline(self, x: float, y: float, grid, c: int,
                      info: RowInfo) -> None:
        prev = None
        for k in range(c - 1, -1, -1):
            if grid[k] is not None:
                prev = grid[k]
                break
        nxt = None
        for k in range(c, len(grid)):
            if grid[k] is not None:
                nxt = grid[k]
                break
        prev_close = prev.double_close if prev else False
        prev_repeat = prev.repeat_close if prev else False
        nxt_open = nxt.double_open if nxt else False
        nxt_repeat = nxt.repeat_open if nxt else False
        if prev_repeat and nxt_repeat:
            # adjacent repeat groups share one ``:|:`` bar line
            self._barline_prim(x - 1.55 * self.k, y, "repeat_both",
                               meta={"role": "repeat_close"})
            info.repeat_close.append(x)
            info.repeat_open.append(x)
            return
        if prev_repeat:
            # room for the bracket of an ending that starts at this line
            new_ending = nxt and nxt.volta and nxt.volta != prev.volta
            self._barline_prim(x - 4.0 * self.k if new_ending else x, y,
                               "repeat_close", meta={"role": "repeat_close"})
            info.repeat_close.append(x)
            return
        if prev_close or nxt_open:
            if (prev and prev.section_close) or (nxt and nxt.section_open):
                self._barline_prim(x, y, "double_close", offsets=(-2.5, 0.0))
            elif prev and prev.fine:
                self._barline_prim(x, y, "fine")
            else:
                self._barline_prim(x, y, "double_close", offsets=(-6.0, -2.4))
            return
        if nxt_repeat:
            self._barline_prim(x, y, "repeat_open",
                               meta={"role": "repeat_open"})
            info.repeat_open.append(x)
            return
        self._barline_prim(x, y, "single")

    def _final_barline(self, x: float, y: float, row: ChordRow,
                       info: RowInfo) -> None:
        last = None
        for b in reversed(row.bars):
            last = b
            break
        if last is not None and last.repeat_close:
            self._barline_prim(x, y, "repeat_close",
                               meta={"role": "repeat_close"})
            info.repeat_close.append(x)
        elif last is not None and last.section_close:
            self._barline_prim(x, y, "double_close", offsets=(1.0, 3.5))
        elif last is not None and last.fine:
            self._barline_prim(x, y, "fine")
        elif last is not None and last.double_close:
            self._barline_prim(x, y, "double_close", offsets=(-6.0, -2.4))
        else:
            # an ordinary row edge, also at the chart end (no final bar)
            self._barline_prim(x, y, "single")

    # -- one item --------------------------------------------------------
    def _draw_item(self, it: Item, tx: float, y: float, scale: float,
                   info: RowInfo, bar_x0: float, bar_w: float,
                   diagram_x: float, diagram_gap: float) -> None:
        """One item at ``tx`` on the baseline ``y``, in a bar whose chords
        are drawn at ``scale`` times the preset size."""
        col = self._chord_color(it)
        text = self._item_text(it)
        src = self._item_span(it, self._cur_line)
        chordsize = self.size["chord"] * scale
        start = len(self._cur.prims)
        if it.simile is not None:
            # the sign keeps the preset size and baseline
            self._draw_simile(bar_x0 if it.simile_wide else tx,
                              self._row_baseline, it)
            self._tag_prims(start, src)
            return
        if it.multirest:
            self._draw_multirest(it, tx, 2 * bar_x0 + bar_w - tx, y)
            self._tag_prims(start, src)
            return
        if it.rest and not text:
            self._draw_rest(tx, y, it, self.k * scale)
            self._tag_prims(start, src)
            return
        if it.slash:
            self._draw_stroke(tx, y, col, self.k * scale)
            self._tag_prims(start, src)
            return
        meta = {"row": len(self.rows) - 1, "role": "chord",
                "box": (bar_x0, bar_x0 + bar_w),
                "line": self._cur_line, "src": src}
        if it.chord is not None and it.chord.nc:
            size = self.size["nc"] * scale
            cw = self._text_width("N.C.", "chord", size)
            self._cur.prims.append(Prim("text", tx, y, text="N.C.",
                                        font="chord", size=size,
                                        color=col, meta=meta))
        else:
            parts = self._item_parts(it, chordsize)
            cw = (self._parts_width(parts, chordsize) if parts else
                  self._text_width(text or " ", "chord", chordsize))
            if it.bracket_open:
                pw = self._text_width("( ", "chord", chordsize)
                self._cur.prims.append(Prim(
                    "text", tx, y, text="(", font="chord", size=chordsize,
                    color=col, meta={"role": "bracket"}))
                tx += pw
            if text:
                self._cur.prims.append(Prim("text", tx, y, text=text,
                                            font="chord", size=chordsize,
                                            color=col, meta=meta,
                                            parts=parts))
                self.chord_spots.append((self._cur.prims[-1], self.chord_of(it),
                                         self._cur_line, cw))
                if self._item_diagram(it) is None:
                    self._voicing_marks(self.chord_of(it), tx, y - chordsize * 0.97,
                                        col)
        if it.bracket_close:
            self._cur.prims.append(Prim("text", tx + cw + self._text_width(
                    " ", "chord", chordsize), y, text=")",
                                        font="chord", size=chordsize,
                                        color=col, meta={"role": "bracket"}))
        mark = len(self._cur.prims)
        if it.push:
            self._draw_push(tx, y, it.push, col)
        # diamond and fermata start at the left edge of the chord symbol
        if it.diamond:
            self._draw_diamond(tx, y, col)
        if it.fermata:
            self._draw_fermata(tx, y, col)
        self._mark(0, mark)
        if it.tie:
            self._draw_tie(tx + cw + 4.0 * self.k, y - 7.0 * self.k,
                           12.44 * self.k, 4.93 * self.k, col)
        d = self._item_diagram(it)
        if d is not None:
            mark = len(self._cur.prims)
            self._inline_diagram(d, diagram_x, y, diagram_gap)
            if self.s.color_chords:
                self._color_shape(mark, col)
            self._mark(7, mark)
        self._tag_prims(start, src)

    def _path(self, contours: list, col: str, meta: dict) -> None:
        x0, y0 = symbols.bounds(contours)[:2]
        self._cur.prims.append(Prim("path", x0, y0, points=contours,
                                    color=col, fill=True, meta=meta))

    def _symbol(self, shape: list, x: float, y: float, w: float, h: float,
                col: str, meta: dict) -> None:
        """``shape`` with its ink in the box ``(x, y, w, h)``."""
        self._path(symbols.fit(shape, x, y, w, h), col, meta)

    def _draw_simile(self, x: float, y: float, it: Item) -> None:
        """``%`` with its left edge at ``x``; ``%%`` centred on the bar line
        ``x`` it shares with the previous bar."""
        col = self._chord_color(it)
        if it.simile_wide:
            self._simile_glyph(x, y, col, 2)
        else:
            self._simile_glyph(x + _SIMILE_W[False] * self.k / 2.0, y, col, 1)

    def _simile_glyph(self, cx: float, y: float, col: str,
                      slashes: int) -> None:
        """Dot, one or two 45 degree slashes, dot; centred on ``cx``."""
        k = self.k
        width, size = _SIMILE_W[slashes == 2] * k, _SIMILE_W[False] * k
        left, top = cx - width / 2.0, y - 22.0 * k
        for n in range(slashes):
            self._symbol(symbols.outline(symbols.SLASH), left + n * 9.4 * k,
                         top, size, size, col, {"role": "simile_slash"})
        for px, py in ((left + 2.55 * k, top + 5.8 * k),
                       (left + width - 2.55 * k, top + 16.0 * k)):
            self._cur.prims.append(Prim("circle", px, py, width=2.55 * k,
                                        height=2.55 * k, color=col,
                                        fill=True, line_width=0,
                                        meta={"role": "simile_dot"}))

    def _draw_multirest(self, it: Item, x0: float, x1: float,
                        y: float) -> None:
        col = self._chord_color(it)
        meta = {"role": "multirest", "rest": it.rest,
                "row": len(self.rows) - 1, "line": self._cur_line}
        for px, py, w, h in multirest.shapes(x0, x1, y, self.k):
            self._cur.prims.append(Prim("rect", px, py, width=w, height=h,
                                        color=col, fill=True, line_width=0,
                                        meta=dict(meta)))
        number, size = str(it.multirest), 19.0 * self.k
        self._cur.prims.append(Prim(
            "text", (x0 + x1 - self._text_width(number, "chord", size)) / 2.0,
            y - 16.0 * self.k, text=number, font="chord", size=size,
            color=col, meta=dict(meta)))

    def _draw_rest(self, x: float, y: float, it: Item, k: float) -> None:
        """An engraved rest whose ink starts at the beat."""
        col = self.s.font_color
        kind = it.rest.rstrip(".")
        meta = {"role": "rest", "rest": it.rest,
                "row": len(self.rows) - 1, "line": self._cur_line}
        origin = y - 14.42 * k
        dx, dy, w, h, shape = {
            "r1": (-2.2, -0.7, 17.5, 5.24, symbols.WHOLE_REST),
            "r2": (-2.2, -4.9, 17.5, 5.3, symbols.HALF_REST),
            "r4": (0.0, -12.85, 9.15, 25.57, symbols.QUARTER_REST),
            "r8": (0.0, -5.98, 8.4, 14.48, symbols.EIGHTH_REST),
            "r16": (0.0, -6.15, 10.88, 23.12, symbols.SIXTEENTH_REST),
        }[kind]
        self._symbol(symbols.outline(shape), x + dx * k, origin + dy * k,
                     w * k, h * k, col, meta)
        if it.rest.endswith("."):
            self._symbol(symbols.glyph(symbols.DOT),
                         x + (_RESTS[kind] + 10.098) * k, origin - 1.7 * k,
                         3.4 * k, 3.37 * k, col, meta)

    def _draw_diamond(self, x: float, y: float, col: str) -> None:
        """A hollow diamond over the chord that starts at ``x``."""
        k = self.k
        self._symbol(symbols.outline(symbols.DIAMOND), x, y - 45.0 * k,
                     17.0 * k, 17.07 * k, col, {"role": "diamond"})

    def _draw_fermata(self, x: float, y: float, col: str) -> None:
        k = self.k
        self._symbol(symbols.outline(symbols.FERMATA), x + 0.1 * k,
                     y - 51.3 * k, 20.47 * k, 11.42 * k, col,
                     {"role": "fermata"})

    def _draw_tie(self, x: float, bottom: float, w: float, h: float,
                  col: str) -> None:
        self._symbol(symbols.outline(symbols.TIE), x, bottom - h, w, h, col,
                     {"role": "tie"})

    def _draw_push(self, tx: float, y: float, flags: int, col: str) -> None:
        """An eighth (one flag) or sixteenth note with a small tie,
        above-left of the chord it pushes."""
        k = self.k
        code, w = ((symbols.NOTE8, 14.43) if flags < 2
                   else (symbols.NOTE16, 14.82))
        self._symbol(symbols.glyph(code), tx - 20.0 * k, y - 64.3 * k, w * k,
                     26.09 * k, col, {"role": "push"})
        self._symbol(symbols.outline(symbols.TIE), tx - 10.0 * k,
                     y - 41.38 * k, 12.44 * k, 4.93 * k, col,
                     {"role": "push"})

    def _draw_stroke(self, x: float, y: float, col: str, k: float) -> None:
        """A beat slash ``/``."""
        self._symbol(symbols.outline(symbols.STROKE), x + 0.4 * k,
                     y - 23.02 * k, 18.02 * k, 17.07 * k, col,
                     {"role": "stroke"})

    # -- voltas ----------------------------------------------------------
    def _draw_volta(self, bar: Bar, x0: float, x1: float, y: float,
                    label: bool, left_tick: bool) -> None:
        col = self.s.font_color
        # the bracket sits above the bar lines; its label hangs inside, next
        # to the left hook.  The right end stays open.
        k = self.k
        top = self._barline_geom(y)[0] - 25.0 * k
        self._cur.prims.append(Prim("line", x0, top, x2=x1, y2=top,
                                    line_width=0.5, color=col,
                                    meta={"role": "volta"}))
        if left_tick:
            self._cur.prims.append(Prim("line", x0, top, x2=x0,
                                        y2=top + 10.0 * k, line_width=0.5,
                                        color=col, meta={"role": "volta_tick"}))
        if label:
            self._cur.prims.append(Prim("text", x0 + 5.0 * k,
                                        top + 12.7 * k,
                                        text=bar.volta, font="section_bold",
                                        size=16.0 * k, color=col,
                                        meta={"role": "volta_label",
                                              "line": self._cur_line}))

    def _draw_voltas(self, grid, xs, widths, y) -> list:
        occ = [c for c, b in enumerate(grid) if b is not None]
        if not occ:
            return []
        ordinal = {c: i for i, c in enumerate(occ)}
        groups: list[list] = []
        for c in occ:
            v = grid[c].volta
            if groups and groups[-1][0] == v and groups[-1][0] is not None:
                groups[-1][1].append(c)
            else:
                groups.append([v, [c]])
        spans = []
        start_prim = len(self._cur.prims)
        for i, (v, cols) in enumerate(groups):
            if v is None:
                continue
            first, last = cols[0], cols[-1]
            x0 = xs[first]
            if i + 1 < len(groups):
                x1 = xs[groups[i + 1][1][0]]
            else:
                x1 = xs[occ[-1]] + widths[occ[-1]]
            cont_from = bool(getattr(self, "_volta_cont_from_row", False)) \
                and first == occ[0]
            # it stops short of the bar line; a continuation starts there
            start = x0 - (3.0 * self.k if cont_from else 0.0)
            self._draw_volta(grid[first], start, x1 - 3.0 * self.k, y,
                             label=not cont_from, left_tick=not cont_from)
            spans.append((x0, x1, ordinal[first], ordinal[last]))
        self._mark(5, start_prim)           # a row's endings move together
        return spans

    # -- markers ---------------------------------------------------------
    def _draw_marker(self, txt: str, pos: str, x0: float, y: float,
                     w: float) -> None:
        col = self.s.font_color
        right = x0 + w
        top = self._barline_geom(y)[0]
        k = self.k
        sym = None
        label = txt
        if txt.startswith("$"):
            sym, label = "segno", txt[1:].strip()
        elif txt.startswith("O"):
            sym, label = "coda_to", txt[1:].strip()
        elif txt.startswith("o"):
            sym, label = "coda_from", txt[1:].strip()
        if pos == "start":
            # a marker written before the chords: the sign sits in the left
            # margin above the start of the row
            if sym:
                mark = len(self._cur.prims)
                self._draw_nav_symbol(
                    "segno" if sym == "segno" else "coda_to", x0, top, col)
                self._mark(1, mark)
            if label:
                mark = len(self._cur.prims)
                self._cur.prims.append(Prim(
                    "text", x0, top - self.size["text"] * 0.95, text=label,
                    font="body", size=self.size["text"], color=col,
                    align="left",
                    meta={"role": "nav_label", "edge": x0, "pos": "start",
                          "line": self._cur_line}))
                self._mark(3, mark)
            return
        x = right - 1.0 * k
        if sym:
            # a trailing sign hangs just left of the bar line
            mark = len(self._cur.prims)
            x = self._draw_nav_symbol(
                "segno_end" if sym == "segno" else "coda_end",
                right, top, col) - 2.0 * k
            self._mark(1, mark)
        if label:
            # D.C./D.S./fine: chord font, ending just before the bar line,
            # shrunk to stay inside its own bar
            label, fs = self._shrink(label, "chord", self._nav_size(label),
                                     max(1.0, x - x0 - 3.0), 0.0)
            mark = len(self._cur.prims)
            self._cur.prims.append(Prim(
                "text", x, top - 3.7 * k, text=label,
                font="chord", size=fs, color=col, align="right",
                meta={"role": "nav_label", "edge": right, "pos": "end",
                      "line": self._cur_line}))
            self._mark(3, mark)

    def _nav_size(self, label: str) -> float:
        return (10.0 if label.lower() == "fine" else 12.0) * self.k

    def _draw_nav_symbol(self, sym: str, x: float, top: float,
                         col: str) -> float:
        """Draw a segno / coda sign for the bar line at ``x``, whose top is
        ``top``; return the left edge of its ink."""
        k = self.k
        # ink offsets from the bar line: left, top, width, height
        dx, dy, w, h = {
            "segno": (-13.8, -21.15, 10.92, 15.92),
            "segno_end": (-12.55, -17.15, 10.92, 15.92),
            "coda_to": (-21.04, -23.99, 19.16, 21.38),
            "coda_end": (-15.6, -19.99, 19.16, 21.38),
        }[sym]
        name, code = (("segno", symbols.SEGNO) if sym.startswith("segno")
                      else ("coda", symbols.CODA))
        box = (max(PAGE_INSET, x + dx * k), top + dy * k, w * k, h * k)
        self._symbol(symbols.glyph(code), *box, col,
                     {"role": name, "cx": box[0] + box[2] / 2,
                      "cy": box[1] + box[3] / 2})
        return box[0]

    def _ts_outside(self, bar: Bar, first: bool) -> bool:
        """At row start the signature sits left of a repeat or double bar
        line, unless it was written after the repeat ``(``."""
        return (first and not bar.timesig_inside
                and bool(bar.repeat_open or bar.double_open))

    def _open_reach(self, bar: Bar) -> tuple:
        """How far a bar's opening bar line reaches left and right of x0."""
        scale = self.size["chord"] / 34.0
        if bar.repeat_open:
            return 7.95 * scale, (2.79 + 1.68) * scale
        if bar.double_open:
            # mid-row the double is drawn to the right of the grid line
            return 2.5 * scale, 8.5 * scale
        return 0.0, 0.0

    def _timesig_left(self, bar: Bar) -> float:
        """Left edge, from the bar line, of a signature inside its bar."""
        if bar.repeat_open:
            return 6.0 * self.k
        return self._open_reach(bar)[1] + 4.0 * self.k

    def _timesig_width(self, ts: str) -> float:
        return max(self._digits_width(p) for p in ts.split(":"))

    def _digits_width(self, number: str) -> float:
        return sum(6.47 if ch == "1" else 9.46 for ch in number) * self.k

    def _draw_timesig(self, bar: Bar, x0: float, y: float,
                      outside: bool = False) -> None:
        """Heavy numerator stacked on the denominator inside the bar."""
        col = self.s.font_color
        top = self._barline_geom(y)[0]
        k = self.k
        width = self._timesig_width(bar.timesig)
        reach_left = self._open_reach(bar)[0]
        if self._ts_outside(bar, outside):
            # never off the page, however narrow the margin
            left = max(0.0, x0 - reach_left - 1.5 - width)
        else:
            left = x0 + self._timesig_left(bar)
        num, _, den = bar.timesig.partition(":")
        for number, dy in ((num, 4.0), (den, 15.25)):
            x = left + (width - self._digits_width(number)) / 2.0
            for ch in number:
                w = self._digits_width(ch)
                self._symbol(symbols.digit(ch), x, top + dy * k, w, 11.25 * k,
                             col, {"line": self._cur_line, "role": "timesig",
                                   "digit": ch})
                x += w

    def _draw_repeat_labels(self, row: ChordRow, grid, xs, widths,
                            y: float) -> None:
        # centred on the closing ``:|``, standing on the bar top, in the user's
        # form (``4x`` / ``x3``); the row reserves a lane for it
        baseline = self._barline_geom(y)[0]
        for c, bar in enumerate(grid):
            if bar is not None and bar.repeat_close and bar.repeat_times:
                x, align = xs[c] + widths[c], "center"
                nxt = next((b for b in grid[c + 1:] if b is not None), None)
                if bar.end_marker or (bar.marker and bar.marker_pos == "end"):
                    x, align = x - 3.0 * self.k, "left"    # clear ``D.C.``
                elif nxt and nxt.volta and nxt.volta != bar.volta:
                    x -= 4.0 * self.k      # with the sign, clear of ``2.``
                self._cur.prims.append(Prim(
                    "text", x, baseline, text=bar.repeat_times,
                    font="body", size=18.0 * self.k, color=self.s.font_color,
                    align=align,
                    meta={"role": "repeat_times", "bar": c,
                          "line": self._cur_line}))
                self._mark(2, len(self._cur.prims) - 1)

    # -- inline chord diagrams ------------------------------------------
    def _inline_diagram(self, d, x: float, y: float, gap: float) -> None:
        """Draw ``d`` above the bar (or equal bar part) starting at ``x``;
        all grids of a row start 65 pt above the baseline."""
        width, _h = diagram_extent(d, gap)
        x0 = min(float(int(x + 14.17)), self._cur.width - PAGE_INSET - width - 4.0)
        top = (y - 70.65 * self.zoom
               - self._diagram_raise(d, self._row_diagram_lane))
        self._diagram_prims(d, x0, top, gap)

    def _voicing_marks(self, ch, x: float, y: float, col: str) -> None:
        """Voicing marks (``C7'``): 1-3 small asterisks above the chord,
        eight spokes with a dot at each tip."""
        k = self.k
        spoke, tip = 3.0 * k, 0.8 * k
        for i in range(min(3, getattr(ch, "marks", 0) or 0)):
            cx = x + 3.9 * k + i * 8.6 * k
            for j in range(8):
                ex = cx + spoke * math.cos(j * math.pi / 4)
                ey = y + spoke * math.sin(j * math.pi / 4)
                self._cur.prims.append(Prim(
                    "line", cx, y, x2=ex, y2=ey, line_width=0.7 * k,
                    color=col))
                self._cur.prims.append(Prim(
                    "circle", ex, ey, width=tip, color=col, fill=True,
                    line_width=0))

    def _diagram_line(self, b: DiagramLine) -> None:
        """A ``//`` row: up to five diagrams per row, titled with the
        literal name in bold sans, drawn where the line stands."""
        if not self.show_diagrams:
            return
        z = self.zoom
        gap = self.ROW_GAP * z
        pitch = min(114.0, (self.staff_width - 72.0) / 4.0)
        title = 15.0 * z
        drawn = []
        seen = set()
        for name, d in b.entries:
            if self.simplify:
                simpler = self._simpler_name(name)
                if simpler != name:
                    name, d = simpler, None
                shape = (name, d.frets if d else "")
                if shape in seen:           # ``C Cmaj7`` is one shape now
                    continue
                seen.add(shape)
            if d is None:
                d = _defined(self.doc, name, b.line)
                if d is None:
                    marks = len(name) - len(name.rstrip("'"))
                    ch = parse_chord(name[:len(name) - marks] or name,
                                     self.s.german_read())
                    if ch is not None:
                        d = get_diagram(self.doc, self.s,
                                        replace(ch, marks=marks), b.line)
            if isinstance(d, DiagramDef):
                d = row_diagram(self.s, name, d)
            if d is not None and d.frets:
                drawn.append((name, d))
        self._cur_line = b.line
        for k in range(0, len(drawn), 5):
            chunk = drawn[k:k + 5]
            # 85 pt per row; deep shapes need more to clear the next title
            row_h = max(85.0 * z, max(
                diagram_extent(d, gap)[1] + (16.5 if d.fingering else 12.0) * z
                + (3.5 * z if d.dots else 0.0)
                for _n, d in chunk))
            self._break_before(row_h)
            self._page_has_content = True
            top = self._y + 28.0 * z                   # top fret line
            for j, (name, d) in enumerate(chunk):
                x = self.staff_left + 17.16 + j * pitch
                half = self._text_width(name, DIAGRAM_FONT, title) / 2.0
                col = self.s.font_color
                if self.s.color_chords:
                    # the title is literal, so is the chord it is coloured as
                    ch = parse_chord(name.rstrip("'"), self.s.german_read())
                    if ch is not None and not ch.nc:
                        col = chord_color(self._chord_colors, ch,
                                          self.s.canvas_color)
                self._cur.prims.append(Prim(
                    "text", max(x + 17.5, PAGE_INSET + half), top - 9.6 * z,
                    text=name, font=DIAGRAM_FONT, size=title,
                    color=col, align="center",
                    meta={"role": "diagram_title", "line": b.line}))
                # bass marks open notes above the nut: keep them off the title
                drop = 3.5 * z if d.dots else 0.0
                mark = len(self._cur.prims)
                self._diagram_prims(d, x, top - gap * 0.9 + drop, gap)
                if col != self.s.font_color:
                    self._color_shape(mark, col)
            self._y += row_h

    def _simpler_name(self, name: str) -> str:
        """A ``//`` row entry under ``--simplify``."""
        ch = parse_chord(name.rstrip("'"), self.s.german_read())
        if ch is None:
            return name
        simpler = simplify_chord(ch, self.simplify)
        return name if simpler is ch else simpler.text(
            german=self.s.german_read())

    def _diagram_prims(self, d, x: float, y: float, gap: float) -> None:
        diagram_prims(self._cur.prims, d, x, y, gap)

    def _color_shape(self, start: int, col: str) -> None:
        """Give the dots and barres drawn since ``start`` their chord's
        colour; the grid stays neutral."""
        for p in self._cur.prims[start:]:
            if p.kind in ("circle", "rect"):
                p.color = col

    # ------------------------------------------------------------------
    def chord_of(self, it: Item) -> Optional[Chord]:
        """The chord of ``it`` as printed: transposed, then simplified."""
        if it.chord is None:
            return None
        return simplify_chord(self._transposed(it.chord), self.simplify)

    def _transposed(self, ch: Chord) -> Chord:
        force = self.prefer_flats is not None
        if not self.transpose and not force:
            return ch
        # parsed roots are already international, so never re-read them with
        # German nomenclature here (``B`` is B natural, not B-flat)
        return ch.transposed(
            self.transpose,
            prefer_flats=(self.prefer_flats if force
                          else self.key_prefer_flats),
            german=False, force_spelling=force)

    def sheet_key(self, source: str) -> str:
        """The key the chart is written in, as the sheet's chords spell it
        after transposition, target key, capo shapes and spelling."""
        match = re.match(r"\s*([A-Ha-h][#b\u266f\u266d\u266e]{0,2})(.*)", source)
        if not match:
            return source
        tonic, mode = match.groups()
        tonic = tonic[0].upper() + tonic[1:]
        if self.s.german_read():
            tonic = {"H": "B", "B": "Bb"}.get(tonic, tonic)
        root = self._transposed(parse_chord(tonic))
        return root.text(self.chord_style,
                         german=self.s.german_write()) + mode

    def _chord_text(self, ch: Chord, permanent_color: Optional[str] = None) -> str:
        if self.nns:
            return ch.to_nns(self.key_pc, self.nns_style, self.s.german_write())
        return ch.text(self.chord_style, german=self.s.german_write())

    def _chord_color(self, it: Item) -> str:
        col = it.color
        if (not col or not self.s.color_palette
                or (col == "0" and it.color_permanent)):
            # no pN mark (or ``P0``): the chord's own colour, if asked for
            if self.s.color_chords and it.chord and not it.chord.nc:
                return chord_color(self._chord_colors, self.chord_of(it),
                                   self.s.canvas_color)
            return self.s.font_color
        if col == "0":
            return self.s.font_color
        if col.startswith("#"):
            return col
        from .config import PALETTE
        if col.startswith("p"):
            try:
                return PALETTE[int(col[1:])]
            except (ValueError, KeyError):
                return self.s.font_color
        return col

    def _transpose_text(self, txt: str) -> str:
        """Transpose notes written as ``[D]`` inside free text.

        The brackets are never printed; ``[#]`` and ``[b]`` print as the
        sharp and flat signs (SPEC 4).
        """
        if not txt or "[" not in txt:
            return txt

        def repl(m):
            inner, minor = m.group(1), m.group(2) or ""
            if inner in ("#", "b") and not minor:
                return "♯" if inner == "#" else "♭"
            if not self.transpose and self.prefer_flats is None:
                return inner + minor
            if self.prefer_flats is not None:
                prefer = self.prefer_flats
            else:
                prefer = Chord._note_prefers_flats(
                    inner, self.transpose, self.key_prefer_flats)
            try:
                note = transpose_note(inner, self.transpose, prefer,
                                      german=self.s.german_read())
            except ValueError:
                return inner + minor
            return note + minor

        import re as _re
        return _re.sub(r"\[(#|b|[A-Ha-h](?:#|b|\u266f|\u266d)?)(m|-)?\]",
                       repl, txt)

    def _text_width(self, txt: str, font: str, size: float) -> float:
        from .fonts import text_width
        return text_width(txt, font, size, self.s)


#: rest glyph advances at chord size 34
_RESTS = {"r1": 9.588, "r2": 9.588, "r4": 9.18, "r8": 8.5, "r16": 10.88}
#: width of the ``%`` and ``%%`` signs at chord size 34 (both 21.71 high)
_SIMILE_W = {False: 21.71, True: 31.09}

# --------------------------------------------------------------------------
# Pure library entry point
# --------------------------------------------------------------------------


def layout(doc: Document, settings: Optional[Settings] = None,
           **options) -> LayoutResult:
    """Lay out ``doc`` into primitives.  ``options`` are the CLI/API knobs
    (``transpose``, ``key``, ``nns``, ``title``, ``artist``, ...)."""
    return Layout(doc, settings or Settings(), **options).run()
