#!/usr/bin/env python3
"""Per-chart compile options for the example corpus.

A chart may start with an ordinary comment line::

    # chordc: {"note_reading": "german", "note_writing": "german"}

The parser ignores comments, so this line never affects layout; the example
sweep and the golden tests read it to compile the chart with the options it
documents.  Keeping the options next to the chart avoids a second file that
could drift out of sync.
"""

from __future__ import annotations

import json
import re

_OPTION_RE = re.compile(r"^\s*#\s*chordc:\s*(\{.*\})\s*$", re.IGNORECASE)


def options_for(text: str) -> dict:
    """Return the options declared in the chart's ``# chordc:`` comment."""
    for line in text.splitlines():
        match = _OPTION_RE.match(line)
        if match:
            try:
                data = json.loads(match.group(1))
            except ValueError:
                return {}
            return data if isinstance(data, dict) else {}
    return {}


def split_options(options: dict) -> tuple[dict, dict]:
    """Split an options dict into ``Settings`` and ``RenderOptions`` kwargs."""
    from chordc import Settings
    from chordc.compile import RenderOptions

    settings = {k: v for k, v in options.items()
                if k in Settings.__dataclass_fields__}
    render = {k: v for k, v in options.items()
              if k in RenderOptions.__dataclass_fields__}
    return settings, render
