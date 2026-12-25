#!/usr/bin/env python3
"""Regenerate ``examples/*.pdf`` from the example charts.

Run from the project root::

    python scripts/rebuild_examples.py

Every chart in ``examples/``, ``examples/corpus/`` and ``examples/demo/`` is
compiled at M/S/XS and must pass ``check_layout``. The M-size PDFs are written next to the
sources; they are not committed. A chart may declare compile options in a
``# chordc: {...}`` comment (see ``corpus_options.py``).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chordc import Settings, check_layout  # noqa: E402
from chordc.compile import RenderOptions, compile_source  # noqa: E402
from chordc.render_pdf import render_pdf_bytes  # noqa: E402

from corpus_options import options_for, split_options  # noqa: E402

EXAMPLES = ROOT / "examples"
CORPUS = EXAMPLES / "corpus"
DEMO = EXAMPLES / "demo"


def sources() -> list[Path]:
    return [p for folder in (EXAMPLES, CORPUS, DEMO)
            for p in sorted(folder.glob("*.txt"))]


def main() -> int:
    failures = 0
    for src in sources():
        text = src.read_text("utf-8")
        extra_settings, extra_render = split_options(options_for(text))
        options = RenderOptions(**extra_render) if extra_render else None
        for size in ("M", "S", "XS"):
            settings = Settings(font_size=size, **extra_settings)
            try:
                lay, result = compile_source(text, settings, options)
                check_layout(result, settings=settings)
            except AssertionError as exc:
                failures += 1
                print(f"INVARIANT FAIL {src.name} [{size}]: {exc}")
                continue
            if size == "M":
                src.with_suffix(".pdf").write_bytes(
                    render_pdf_bytes(result, settings, title=lay.title,
                                     artist=lay.artist))
    if failures:
        print(f"{failures} invariant failure(s)")
        return 1
    print(f"ok: {len(sources())} charts, M/S/XS invariants green (PDFs written)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
