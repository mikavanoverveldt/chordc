"""Command line interface: ``chordc input.txt -o output.pdf``."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from typing import Optional

from .chart_layout import LAYOUT_KEYS
from .compile import (RenderOptions, compile_source, compile_sources,
                      diagnostics)
from .config import Settings, config_dir, load_config
from .fonts import CHORD_FONTS, TEXT_FONTS
from .parser import Warning, split_front_matter
from .render_html import render_html
from .render_pdf import render_pdf, render_pdf_bytes

__all__ = ["main", "compile_source"]


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="chordc",
        description="Compile a plain-text chord chart into a chord-sheet PDF.",
    )
    p.add_argument("input", nargs="*", metavar="FILE",
                   help="input text file(s), '-' for stdin (default: stdin)")
    p.add_argument("-o", "--output", default=None,
                   help="output PDF file (default: input with .pdf)")
    p.add_argument("--html", nargs="?", const="", default=None, metavar="FILE",
                   help="also write an HTML preview (default: next to the PDF)")
    p.add_argument("--no-html", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--midi", default=None, metavar="FILE",
                   help="also write a MIDI backing track (chords and bass)")
    p.add_argument("--click", action="store_true",
                   help="add a click track and count-in to --midi")
    p.add_argument("-t", "--transpose", type=int, default=0, metavar="N",
                   help="transpose all chords by N semitones")
    p.add_argument("-k", "--key", default=None, metavar="KEY",
                   help="transpose the chart into this key")
    p.add_argument("--source-key", default=None, metavar="KEY",
                   help="key the chart is written in (default: from the "
                        "front matter)")
    p.add_argument("--nns", action="store_true",
                   help="render chords as Nashville numbers")
    p.add_argument("--lyrics", default=None, metavar="FILE",
                   help="append a markdown lyrics page ('-' for stdin)")
    p.add_argument("--title", default=None, help="override the title")
    p.add_argument("--artist", default=None, help="override the artist")
    p.add_argument("--kicker", default=None,
                   help="small line above the title")
    p.add_argument("--url", default=None, metavar="TEXT",
                   help="footer text for the left slot")
    p.add_argument("--date", default=None, metavar="DATE",
                   help="pin the footer 'last edited' date (YYYY-MM-DD); "
                        "defaults to the file's modification date")
    p.add_argument("--no-footer", action="store_true",
                   help="do not draw the footer line")
    p.add_argument("--show-copyright", action="store_true",
                   help="print the copyright line even without a CCLI number")
    p.add_argument("--page-numbers", default=None,
                   choices=["1", "1/3", "off"],
                   help="footer page-number format (default: 1/3)")
    p.add_argument("--turn-cues", action="store_true",
                   help="name what follows at the foot of each page and "
                        "mark run-over sections '(cont.)'")
    p.add_argument("--paper", default=None,
                   choices=["a4", "letter", "legal"], help="paper size")
    p.add_argument("--orientation", default=None,
                   choices=["portrait", "landscape"])
    p.add_argument("--font-size", default=None, choices=["XL", "L", "M", "S", "XS"],
                   help="chord/text size preset (L, XL: large print)")
    p.add_argument("--bars-per-row", type=int, default=None, metavar="N",
                   help="default number of bars per row")
    p.add_argument("--bar-numbers", default=None,
                   choices=["off", "row", "section"],
                   help="number the first bar of each row; section restarts "
                        "at every section title")
    p.add_argument("--align", default=None, choices=["left", "center", "right"],
                   help="chord alignment inside a bar")
    p.add_argument("--section-style", default=None,
                   choices=["regular", "bold", "italic"],
                   help="section title style")
    p.add_argument("--info-line", action="store_true",
                   help="print key, time, feel and capo under the header")
    p.add_argument("--rehearsal-letters", action="store_true",
                   help="put boxed letters A, B, C before section titles")
    p.add_argument("--note-reading", default=None,
                   choices=["international", "german"],
                   help="how chord roots are read")
    p.add_argument("--note-writing", default=None,
                   choices=["international", "german"],
                   help="how transposed chord roots are written")
    p.add_argument("--chord-font", default=None, choices=CHORD_FONTS,
                   help="font for chord symbols")
    p.add_argument("--text-font", default=None, choices=TEXT_FONTS,
                   help="font for all other text")
    p.add_argument("--spelling", default=None,
                   choices=["auto", "sharps", "flats"],
                   help="preferred output spelling (default: follow the key)")
    p.add_argument("--sharps", action="store_const", const="sharps",
                   dest="spelling", help="alias for --spelling sharps")
    p.add_argument("--flats", action="store_const", const="flats",
                   dest="spelling", help="alias for --spelling flats")
    p.add_argument("--maj7-style", default=None,
                   choices=["maj", "j", "M", "triangle"],
                   help="how major sevenths are written")
    p.add_argument("--minor-style", default=None,
                   choices=["m", "dash", "mi", "min"],
                   help="how minor chords are written")
    p.add_argument("--dim-style", default=None,
                   choices=["dim", "circle"],
                   help="how diminished chords are written")
    p.add_argument("--hdim-style", default=None,
                   choices=["m7b5", "circle"],
                   help="how half-diminished chords are written")
    p.add_argument("--diagram-dict", default=None,
                   choices=["guitar", "ukulele", "mandolin", "dadgad", "bass",
                            "bass5", "none"],
                   help="built-in chord diagram dictionary")
    p.add_argument("--no-diagrams", action="store_true",
                   help="do not draw chord diagrams")
    p.add_argument("--toc", action="store_true",
                   help="start a book of several charts with a contents page")
    p.add_argument("--chord-legend", action="store_true",
                   help="draw a diagram of every chord in the song under the header")
    p.add_argument("--one-page", action="store_true",
                   help="retry with smaller presets until the chart fits one page")
    p.add_argument("--keep-sections", action="store_true",
                   help="start a section on the next page instead of splitting it")
    p.add_argument("--fill-page", action="store_true",
                   help="spread a one-page chart down the page")
    p.add_argument("--color-chords", action="store_true",
                   help="give each distinct chord its own colour")
    p.add_argument("--capo-shapes", action="store_true",
                   help="show chords as capo-relative shapes (front-matter capo)")
    p.add_argument("--simplify", default="", choices=["triads", "sevenths"],
                   help="beginner chords: reduce every chord to its triad "
                        "(no slash bass) or its seventh")
    p.add_argument("--config", default=None, metavar="FILE",
                   help="YAML configuration file")
    p.add_argument("--quiet", action="store_true", help="no warnings")
    p.add_argument("--warnings-json", action="store_true",
                   help="print warnings as a JSON array (stdout, or stderr "
                        "when the PDF is written to stdout)")
    p.add_argument("--version", action="version",
                   version="chordc " + __import__("chordc").__version__)
    return p


def _settings_from_args(args) -> Settings:
    """Config file first, then explicit CLI flags (CLI wins)."""
    settings = load_config(args.config)
    overrides = {}
    if args.paper:
        overrides["paper"] = args.paper
    if args.orientation:
        overrides["orientation"] = args.orientation
    if args.font_size:
        overrides["font_size"] = args.font_size
    if args.bars_per_row is not None:
        if args.bars_per_row < 1:
            raise ValueError("--bars-per-row must be at least 1")
        overrides["bars_per_row"] = args.bars_per_row
    if args.bar_numbers:
        overrides["bar_numbers"] = args.bar_numbers
    if args.align:
        overrides["align"] = args.align
    if args.keep_sections:
        overrides["keep_sections"] = True
    if args.section_style:
        overrides["section_style"] = args.section_style
    if args.info_line:
        overrides["info_line"] = True
    if args.rehearsal_letters:
        overrides["rehearsal_letters"] = True
    if args.note_reading:
        overrides["note_reading"] = args.note_reading
    if args.note_writing:
        overrides["note_writing"] = args.note_writing
    if args.spelling:
        overrides["spelling"] = args.spelling
    if args.maj7_style:
        overrides["maj7_style"] = args.maj7_style
    if args.minor_style:
        overrides["minor_style"] = args.minor_style
    if args.dim_style:
        overrides["dim_style"] = args.dim_style
    if args.hdim_style:
        overrides["hdim_style"] = args.hdim_style
    if args.color_chords:
        overrides["color_chords"] = True
    if args.chord_font:
        overrides["chord_font"] = args.chord_font
    if args.text_font:
        overrides["text_font"] = args.text_font
    if args.diagram_dict:
        overrides["diagram_dict"] = args.diagram_dict
        if args.diagram_dict == "none":
            overrides["show_diagrams"] = False
    if args.chord_legend:
        overrides["chord_legend"] = True
    if args.no_footer:
        overrides["footer"] = False
    if args.show_copyright:
        overrides["show_copyright"] = True
    if args.turn_cues:
        overrides["turn_cues"] = True
    if args.page_numbers:
        overrides["page_numbers"] = args.page_numbers
    return settings.merged(overrides) if overrides else settings


def _options_from_args(args) -> RenderOptions:
    """Explicit CLI options; ``None`` means the front matter wins."""
    return RenderOptions(
        transpose=args.transpose,
        key=args.key,
        source_key=args.source_key,
        nns=args.nns,
        title=args.title,
        artist=args.artist,
        kicker=args.kicker,
        url=args.url,
        date=args.date,
        show_diagrams=False if args.no_diagrams else None,
        one_page=args.one_page,
        toc=args.toc,
        fill_page=args.fill_page,
        capo_shapes=args.capo_shapes,
        pinned=tuple(k for k in LAYOUT_KEYS if getattr(args, k) is not None),
        simplify=args.simplify,
    ).validate()


def _read_input(path: str) -> str:
    if path == "-":
        return sys.stdin.read().removeprefix("\ufeff")
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return re.sub(r"\r+\n|\r", "\n", fh.read())


def _source_date(path: str, source: str) -> str:
    """Return a deterministic footer date for one input, or ``""``.

    A front-matter ``date:`` always wins (``compile_source`` reads it), so
    only files without one use their modification time.  Stdin and clock
    values are never used.
    """
    import datetime

    meta, *_rest = split_front_matter(source)
    if meta.get("date") or path == "-":
        return ""
    try:
        stamp = os.stat(path).st_mtime
    except OSError:
        return ""
    try:
        return datetime.date.fromtimestamp(stamp).isoformat()
    except (OverflowError, OSError, ValueError):
        return ""


def _default_output(path: str) -> str:
    if path == "-":
        return "out.pdf"
    base, _ext = os.path.splitext(path)
    return base + ".pdf"


def _build_lint_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="chordc lint",
        description="Check chart sources and report warnings.",
    )
    p.add_argument("files", nargs="+", metavar="FILE",
                   help="chart files to check ('-' for stdin)")
    p.add_argument("--config", default=None, metavar="FILE",
                   help="YAML configuration file")
    p.add_argument("--quiet", action="store_true",
                   help="print nothing; use only the exit status")
    p.add_argument("--warnings-json", action="store_true",
                   help="print warnings as a JSON array")
    return p


def _build_transpose_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="chordc transpose",
        description="Transpose a chart's source text and print or save it.",
    )
    p.add_argument("input", metavar="FILE", help="chart file ('-' for stdin)")
    p.add_argument("--by", type=int, default=None, metavar="N",
                   help="shift by N semitones")
    p.add_argument("--key", default=None, metavar="KEY",
                   help="transpose into this key")
    p.add_argument("--source-key", default=None, metavar="KEY",
                   help="key the chart is written in (default: front matter)")
    p.add_argument("-o", "--output", default=None,
                   help="output text file (default: stdout)")
    p.add_argument("--config", default=None, metavar="FILE",
                   help="YAML configuration file")
    return p


def _build_text_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="chordc text",
        description="Print a chart as aligned monospace text, for a chat "
                    "or a mail.",
    )
    p.add_argument("input", metavar="FILE", help="chart file ('-' for stdin)")
    p.add_argument("-t", "--transpose", type=int, default=0, metavar="N",
                   help="transpose all chords by N semitones")
    p.add_argument("-k", "--key", default=None, metavar="KEY",
                   help="transpose the chart into this key")
    p.add_argument("--source-key", default=None, metavar="KEY",
                   help="key the chart is written in (default: front matter)")
    p.add_argument("--nns", action="store_true",
                   help="write chords as Nashville numbers")
    p.add_argument("--capo-shapes", action="store_true",
                   help="write capo-relative shapes (front-matter capo)")
    p.add_argument("-o", "--output", default=None,
                   help="output text file (default: stdout)")
    p.add_argument("--config", default=None, metavar="FILE",
                   help="YAML configuration file")
    return p


def _build_watch_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="chordc watch",
        description="Recompile a chart whenever its source file changes.",
    )
    p.add_argument("input", metavar="FILE", help="chart file to watch")
    p.add_argument("-o", "--output", default=None,
                   help="output PDF file (default: input with .pdf)")
    p.add_argument("--config", default=None, metavar="FILE",
                   help="YAML configuration file")
    p.add_argument("--interval", type=float, default=0.5, metavar="SECONDS",
                   help="poll interval (default: 0.5)")
    p.add_argument("--once", action="store_true",
                   help="compile once and exit (useful in scripts)")
    return p


def _build_serve_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="chordc serve",
        description="Start the local chart editor and live preview.",
    )
    p.add_argument("--folder", default=".", metavar="DIR",
                   help="folder holding the .txt charts (default: .)")
    p.add_argument("--host", default="127.0.0.1",
                   help="interface to listen on (default: 127.0.0.1)")
    p.add_argument("--port", type=int, default=8080,
                   help="port to listen on (default: 8080)")
    p.add_argument("--config", default=None, metavar="FILE",
                   help="YAML configuration file")
    p.add_argument("--no-browser", action="store_true",
                   help="do not open a browser window on start")
    p.add_argument("--drive", action="store_true",
                   help="open the Google Drive library instead of --folder")
    return p


def _setlist(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="chordc setlist",
        description="Print a one-page stage set list of charts, in order.")
    p.add_argument("files", nargs="+", metavar="FILE",
                   help="chart files in playing order")
    p.add_argument("-o", "--output", default="setlist.pdf",
                   help="output PDF file (default: setlist.pdf)")
    p.add_argument("--title", default="Set list",
                   help="heading (default: Set list)")
    p.add_argument("--config", default=None, metavar="FILE",
                   help="YAML configuration file")
    args = p.parse_args(argv)
    from .setlist import setlist_pdf
    try:
        songs = [(os.path.basename(path), _read_input(path))
                 for path in args.files]
        data = setlist_pdf(songs, args.title, load_config(args.config))
        if args.output == "-":
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
            return 0
        with open(args.output, "wb") as fh:
            fh.write(data)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {args.output}")
    return 0


def _lint(argv: list[str]) -> int:
    args = _build_lint_parser().parse_args(argv)
    settings = load_config(args.config)
    findings = []
    failed = False
    for path in args.files:
        label = "<stdin>" if path == "-" else path
        try:
            source = _read_input(path)
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            failed = True
            continue
        _lay, result = compile_source(source, settings)
        for w in result.warnings:
            findings.append((label, w))
    if args.warnings_json:
        from .api import diagnostic_to_dict
        payload = [diagnostic_to_dict(w, file=label)
                   for label, w in findings]
        json.dump(payload, sys.stdout)
        sys.stdout.write("\n")
    elif not args.quiet:
        for label, w in findings:
            print(f"{label}:{w.line}:{w.col}: {w.message}", file=sys.stdout)
    return 1 if findings or failed else 0


def _transpose(argv: list[str]) -> int:
    args = _build_transpose_parser().parse_args(argv)
    if args.by is None and not args.key:
        print("error: give --by N or --key KEY", file=sys.stderr)
        return 2
    settings = load_config(args.config)
    try:
        source = _read_input(args.input)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    from .transpose import transpose_source
    text = transpose_source(
        source,
        semitones=args.by or 0,
        key=args.key,
        source_key=args.source_key,
        german=settings.german_read(),
    )
    if args.output in (None, "-"):
        sys.stdout.write(text)
        sys.stdout.flush()
        return 0
    try:
        with open(args.output, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {args.output}")
    return 0


def _text(argv: list[str]) -> int:
    args = _build_text_parser().parse_args(argv)
    from .text_export import chart_text
    try:
        text = chart_text(
            _read_input(args.input), load_config(args.config),
            RenderOptions(transpose=args.transpose, key=args.key,
                          source_key=args.source_key, nns=args.nns,
                          capo_shapes=args.capo_shapes).validate())
        if args.output in (None, "-"):
            # a redirected Windows console is not UTF-8 by itself
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8")
            sys.stdout.write(text)
        else:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(text)
            print(f"wrote {args.output}")
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def _watch(argv: list[str]) -> int:
    args = _build_watch_parser().parse_args(argv)
    if args.interval <= 0:
        print("error: --interval must be positive", file=sys.stderr)
        return 2
    settings = load_config(args.config)
    out = args.output or _default_output(args.input)
    last = None
    print(f"watching {args.input} -> {out}", file=sys.stderr)
    try:
        while True:
            try:
                stamp = os.stat(args.input).st_mtime_ns
            except OSError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
            if stamp != last:
                last = stamp
                try:
                    source = _read_input(args.input)
                    date = ("" if settings.resolve_date()
                            else _source_date(args.input, source))
                    opts = RenderOptions(date=date) if date else None
                    lay, result = compile_source(source, settings, opts)
                    _write_output(result, out, settings, lay)
                except OSError as exc:
                    print(f"error: {exc}", file=sys.stderr)
                else:
                    for w in result.warnings:
                        print(f"warning: {w}", file=sys.stderr)
                    print(f"wrote {out}")
            if args.once:
                return 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


def _serve(argv: list[str]) -> int:
    args = _build_serve_parser().parse_args(argv)
    try:
        from .web.app import run
    except ImportError as exc:  # pragma: no cover - broken installation
        print("error: could not start the editor:", exc, file=sys.stderr)
        print("       reinstall chordc from the project directory",
              file=sys.stderr)
        return 1
    try:
        run(folder=args.folder, host=args.host, port=args.port,
            config=args.config, show=not args.no_browser,
            app_data=config_dir(), use_drive=args.drive)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def _emit_warnings(args, result, *, pdf_on_stdout: bool = False) -> None:
    if args.warnings_json:
        stream = sys.stderr if pdf_on_stdout else sys.stdout
        json.dump(diagnostics(result), stream)
        stream.write("\n")
    elif not args.quiet:
        for w in result.warnings:
            if getattr(w, "file", ""):
                print(f"warning: {w.file}:{w.line}:{w.col}: {w.message}",
                      file=sys.stderr)
            else:
                print(f"warning: {w}", file=sys.stderr)


def _write_output(result, out: str, settings: Settings, lay) -> None:
    if out == "-":
        sys.stdout.buffer.write(
            render_pdf_bytes(result, settings, title=lay.title,
                             artist=lay.artist))
        sys.stdout.buffer.flush()
    else:
        render_pdf(result, out, settings, title=lay.title, artist=lay.artist)


def main(argv: Optional[list[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "lint":
        return _lint(argv[1:])
    if argv and argv[0] == "setlist":
        return _setlist(argv[1:])
    if argv and argv[0] == "watch":
        return _watch(argv[1:])
    if argv and argv[0] == "transpose":
        return _transpose(argv[1:])
    if argv and argv[0] == "text":
        return _text(argv[1:])
    if argv and argv[0] == "serve":
        return _serve(argv[1:])
    if argv and argv[0] == "app":
        from .desktop import main as desktop_main
        return desktop_main(argv[1:])
    args = _build_parser().parse_args(argv)
    try:
        settings = _settings_from_args(args)
        options = _options_from_args(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    inputs = list(args.input or ["-"])
    if "-" in inputs and len(inputs) > 1:
        print("error: stdin ('-') cannot be combined with other inputs",
              file=sys.stderr)
        return 2
    if args.midi is not None and len(inputs) > 1:
        print("error: --midi takes one chart", file=sys.stderr)
        return 2
    if args.click and args.midi is None:
        print("error: --click needs --midi", file=sys.stderr)
        return 2
    lyrics_file = getattr(args, "lyrics", None)
    if lyrics_file == "-" and inputs == ["-"]:
        print("error: stdin cannot provide both the chart and the lyrics",
              file=sys.stderr)
        return 2
    if lyrics_file:
        try:
            options = options.merged(lyrics=_read_input(lyrics_file))
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    sources = []
    for path in inputs:
        try:
            sources.append(_read_input(path))
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    if (options.toc and len(inputs) == 1
            and not (args.quiet or args.warnings_json)):
        print("warning: --toc needs two or more charts; no contents page",
              file=sys.stderr)
    if len(inputs) == 1:
        date = ("" if options.date or settings.resolve_date()
                else _source_date(inputs[0], sources[0]))
        lay, result = compile_source(
            sources[0], settings, options.merged(date=date) if date else options)
    else:
        dates = ([] if options.date or settings.resolve_date() else
                 [_source_date(p, s) for p, s in zip(inputs, sources)])
        lay, result = compile_sources(
            sources, settings, options,
            labels=["<stdin>" if p == "-" else p for p in inputs],
            source_dates=dates or None)

    if args.output:
        out = args.output
    elif len(inputs) == 1:
        out = _default_output(inputs[0])
    else:
        out = "book.pdf"
    try:
        _write_output(result, out, settings, lay)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    # the HTML preview is opt-in (``--html [FILE]``); it is no longer written
    # by default.
    html_out = None
    if args.html is not None:
        if args.html:
            html_out = args.html
        elif out == "-":
            if len(inputs) == 1 and inputs[0] != "-":
                html_out = os.path.splitext(inputs[0])[0] + ".html"
            else:
                html_out = "book.html" if len(inputs) > 1 else "out.html"
        else:
            html_out = os.path.splitext(out)[0] + ".html"
        try:
            render_html(result, html_out, settings, title=lay.title)
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    if args.midi is not None:
        from .midi import export_midi
        data, notes = export_midi(sources[0], settings, options, args.click)
        try:
            with open(args.midi, "wb") as fh:
                fh.write(data)
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        result.warnings.extend(Warning(message=note) for note in notes)

    _emit_warnings(args, result, pdf_on_stdout=(out == "-"))
    written = [name for name in (out, html_out, args.midi) if name]
    message = "wrote " + " and ".join(written)
    # keep stdout machine-readable when it carries JSON or the PDF itself
    message_stream = (sys.stderr if out == "-" or args.warnings_json
                      else sys.stdout)
    print(message, file=message_stream)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
