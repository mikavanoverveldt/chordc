"""Shared compile pipeline: one implementation for the CLI and the editor.

Both entry points call :func:`compile_source`, so the PDF/HTML they produce is
identical by construction.  The function is pure: it takes the source text and
an explicit :class:`~chordc.config.Settings` and returns the layout result.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, replace
from typing import Optional

from .chord import note_to_pc
from .config import Settings
from .layout import Layout, LayoutResult
from .page_cue import add_cues
from .parser import Document, Warning, parse
from .simplify import LEVELS
from .pitch_pipe import pitch_metadata

__all__ = ["RenderOptions", "compile_source",
           "compile_document", "compile_sources", "diagnostics", "key_offset"]

#: key names accepted by ``--key`` / ``--source-key`` (``C``, ``Bb``, ``F#m``)
_KEY_RE = re.compile(
    r"^[A-Ga-hH][#b\u266f\u266d\u266e]{0,2}"
    r"(?:\s*(?:m|min|minor|maj|major))?$")


@dataclass
class RenderOptions:
    """Explicit overrides for one compile.

    Precedence, highest first: these fields, the document's front matter,
    :class:`~chordc.config.Settings`, then built-in defaults.  ``None`` (or an
    empty ``key``) means "not specified", so the lower layer wins.
    """

    transpose: int = 0
    key: Optional[str] = None
    source_key: Optional[str] = None
    nns: bool = False
    title: Optional[str] = None
    artist: Optional[str] = None
    kicker: Optional[str] = None
    url: Optional[str] = None
    date: Optional[str] = None
    show_diagrams: Optional[bool] = None
    one_page: bool = False
    #: share a single page's spare height between sections and rows
    fill_page: bool = False
    spelling: Optional[str] = None
    capo_shapes: bool = False
    #: beginner chords: ``""`` (as written), ``triads`` or ``sevenths``
    simplify: str = ""
    #: markdown lyrics page (SPEC 5.6); ``None`` falls back to front matter
    lyrics: Optional[str] = None
    #: contents page before a book of several charts (SPEC 5.6)
    toc: bool = False
    #: layout settings the caller set explicitly; the chart cannot replace them
    pinned: tuple = ()

    def merged(self, **overrides) -> "RenderOptions":
        known = {f for f in self.__dataclass_fields__}
        values = {k: v for k, v in overrides.items() if k in known}
        return replace(self, **values) if values else self

    def validate(self) -> "RenderOptions":
        """Reject malformed options early, with a user-facing message."""
        if (isinstance(self.transpose, bool)
                or not isinstance(self.transpose, int)):
            raise ValueError("transpose must be an integer number of semitones")
        for label, value in (("key", self.key),
                             ("source key", self.source_key)):
            if value and not _KEY_RE.match(str(value).strip()):
                raise ValueError(
                    f"invalid {label} {value!r}; expected e.g. C, Bb or F#m")
        if self.show_diagrams is not None and not isinstance(
                self.show_diagrams, bool):
            raise ValueError("show_diagrams must be true or false")
        if not isinstance(self.one_page, bool):
            raise ValueError("one_page must be true or false")
        if not isinstance(self.fill_page, bool):
            raise ValueError("fill_page must be true or false")
        if self.spelling not in (None, "auto", "sharps", "flats"):
            raise ValueError(
                "spelling must be auto, sharps or flats")
        if not isinstance(self.toc, bool):
            raise ValueError("toc must be true or false")
        if not isinstance(self.capo_shapes, bool):
            raise ValueError("capo_shapes must be true or false")
        if self.simplify not in LEVELS:
            raise ValueError("simplify must be triads or sevenths")
        if self.lyrics is not None and not isinstance(self.lyrics, str):
            raise ValueError("lyrics must be markdown text")
        if self.kicker is not None and not isinstance(self.kicker, str):
            raise ValueError("kicker must be text")
        return self


def _renumber_footers(pages, settings: Optional[Settings] = None) -> None:
    """Make every page-number footer count the combined page list."""
    from .layout import page_number_text
    mode = settings.page_numbers if settings is not None else "1/3"
    total = len(pages)
    for number, page in enumerate(pages, 1):
        for prim in page.prims:
            if prim.meta.get("role") == "footer_page":
                prim.text = page_number_text(number, total, mode)


def _append_lyrics(lay: Layout, result: LayoutResult, markdown: str,
                    settings: Settings) -> None:
    """Append lyrics pages after the chart pages and renumber footers."""
    if not markdown or not markdown.strip():
        return
    from .lyrics import render_lyrics
    pages, warnings = render_lyrics(markdown, settings, lay)
    if not pages:
        return
    result.pages.extend(pages)
    result.warnings.extend(warnings)
    _renumber_footers(result.pages, settings)




def key_offset(target: str, source: Optional[str], german: bool) -> int:
    """Shortest signed semitone offset from ``source`` to ``target``."""
    if not source:
        return 0
    try:
        a = note_to_pc(source, german)
        b = note_to_pc(target, german)
    except ValueError:
        return 0
    d = (b - a) % 12
    if d > 6:
        d -= 12
    return d


def compile_source(source: str, settings: Settings,
                   options: Optional[RenderOptions] = None,
                   **overrides) -> tuple[Layout, LayoutResult]:
    """Parse + lay out ``source``; returns ``(Layout, LayoutResult)``.

    ``overrides`` are keyword shortcuts for :class:`RenderOptions` fields,
    e.g. ``compile_source(text, settings, transpose=2)``.
    """
    return compile_document(parse(source, german=settings.german_read()),
                            settings, options, **overrides)


def compile_document(doc: Document, settings: Settings,
                     options: Optional[RenderOptions] = None,
                     **overrides) -> tuple[Layout, LayoutResult]:
    """Like :func:`compile_source` but for an already parsed ``Document``."""
    opts = (options or RenderOptions()).merged(**overrides).validate()
    doc = replace(doc, **{name: getattr(opts, name)
                          for name in ("title", "artist", "kicker", "url")
                          if getattr(opts, name) is not None})
    settings = settings.merged({k: v for k, v in doc.layout.items()
                                if k not in opts.pinned})
    transpose = opts.transpose
    if opts.key:
        base = opts.source_key or doc.key
        transpose += key_offset(opts.key, base, settings.german_read())
    date = settings.resolve_date(
        opts.date if opts.date is not None else doc.date)
    show_diagrams = (settings.show_diagrams if opts.show_diagrams is None
                     else opts.show_diagrams)
    spelling = opts.spelling or settings.spelling
    base = opts.source_key or doc.key or opts.key
    lay = Layout(doc, settings, transpose=transpose, source_key=base,
                 key=opts.key or doc.key, nns=opts.nns,
                 title=doc.title, artist=doc.artist, url=doc.url,
                 kicker=doc.kicker,
                 date=date, show_diagrams=show_diagrams,
                 spelling=spelling, capo_shapes=opts.capo_shapes,
                 fill_page=opts.fill_page, simplify=opts.simplify)
    result = lay.run()
    if opts.one_page and len(result.pages) > 1:
        presets = ["XL", "L", "M", "S", "XS"]
        start = presets.index(settings.font_size
                              if settings.font_size in presets else "M")
        for preset in presets[start + 1:]:
            trial_settings = settings.merged({"font_size": preset})
            trial = Layout(
                doc, trial_settings, transpose=transpose,
                key=opts.key or doc.key, nns=opts.nns,
                title=doc.title, artist=doc.artist, url=doc.url,
                kicker=doc.kicker,
                date=date, show_diagrams=show_diagrams, spelling=spelling,
                capo_shapes=opts.capo_shapes, source_key=base,
                fill_page=opts.fill_page, simplify=opts.simplify)
            trial_result = trial.run()
            lay, result = trial, trial_result
            if len(result.pages) <= 1:
                break
    if base:
        # ``key`` stays the name asked for; this is what the chords show
        result.metadata["sheet_key"] = lay.sheet_key(base)
    result.metadata.update(pitch_metadata(lay, base))
    warnings = list(doc.warnings)
    if opts.one_page and len(result.pages) > 1:
        warnings.append(Warning(
            line=1, col=1,
            message=f"--one-page: content needs {len(result.pages)} pages "
                    "even at XS"))
    result.warnings = warnings + list(result.warnings)
    _append_lyrics(lay, result,
                   opts.lyrics if opts.lyrics is not None else doc.lyrics,
                   settings)
    if settings.turn_cues:
        add_cues(lay, result.pages)
    return lay, result


def compile_sources(sources: list[str], settings: Settings,
                    options: Optional[RenderOptions] = None,
                    labels: Optional[list[str]] = None,
                    source_dates: Optional[list[str]] = None,
                    **overrides) -> tuple[Layout, LayoutResult]:
    """Compile several charts into one result, each starting on a new page.

    ``labels`` (usually the input paths) are attached to warnings so the CLI
    can report which file produced them.  ``source_dates`` may carry one
    pinned footer date per chart (normally the file's modification time);
    empty entries fall back to the normal front-matter precedence.  Page
    footers are renumbered across the whole book, and ``RowInfo.page`` is
    offset to the combined page list.
    """
    if not sources:
        raise ValueError("compile_sources needs at least one source")
    if labels is not None and len(labels) != len(sources):
        raise ValueError("labels must match the number of sources")
    if source_dates is not None and len(source_dates) != len(sources):
        raise ValueError("source_dates must match the number of sources")
    opts = (options or RenderOptions()).merged(**overrides).validate()
    # Book-level lyrics are appended once after every chart; per-chart front
    # matter lyrics still follow their own chart.
    child_opts = replace(opts, lyrics=None) if opts.lyrics else opts
    pages = []
    rows = []
    warnings = []
    first_lay = None
    metadata = {}
    entries = []
    for idx, source in enumerate(sources):
        chart_opts = child_opts
        if source_dates and source_dates[idx]:
            chart_opts = replace(child_opts, date=source_dates[idx])
        lay, result = compile_source(source, settings, chart_opts)
        if first_lay is None:
            first_lay = lay
            metadata = dict(result.metadata)
        if labels is not None:
            for warning in result.warnings:
                warning.file = labels[idx]
        offset = len(pages)
        name = os.path.splitext(os.path.basename(
            labels[idx] if labels else ""))[0]
        entries.append((lay.title or name or "Untitled", lay.artist,
                        result.metadata.get("sheet_key", ""), offset))
        for row in result.rows:
            row.page += offset
        pages.extend(result.pages)
        rows.extend(result.rows)
        warnings.extend(result.warnings)
    if opts.toc and len(sources) > 1:
        from .toc import contents_pages
        # the book's own settings: one chart's saved layout is not the book's
        contents = contents_pages(Layout(Document(), settings), settings,
                                  entries)
        for row in rows:
            row.page += len(contents)
        pages[:0] = contents
    _renumber_footers(pages, settings)
    metadata["title"] = first_lay.title if first_lay else metadata.get("title", "")
    metadata["artist"] = (first_lay.artist if first_lay
                          else metadata.get("artist", ""))
    metadata["kicker"] = (first_lay.kicker if first_lay
                          else metadata.get("kicker", ""))
    result = LayoutResult(pages=pages, warnings=warnings, rows=rows,
                          metadata=metadata)
    _append_lyrics(first_lay, result, opts.lyrics or "", settings)
    return first_lay, result


def diagnostics(result: LayoutResult) -> list[dict]:
    """Serialisable diagnostics for editors: one dict per warning.

    The historical ``line`` / ``column`` / ``message`` / ``severity`` keys are
    kept.  ``code``, ``end_line``/``end_col``, ``range`` and ``fix`` are the
    Tier 1.3 additions documented in ``API.md``.
    """
    from .api import diagnostic_to_dict
    return [diagnostic_to_dict(w) for w in result.warnings]
