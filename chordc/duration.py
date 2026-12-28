"""Song length: front-matter ``duration:``, else estimated (SPEC 5.1)."""

from __future__ import annotations

import re
from typing import Optional


def parse_duration(text: str) -> Optional[int]:
    """Seconds in ``m:ss`` or ``h:mm:ss``; None for anything else."""
    match = re.fullmatch(r"(?:(\d{1,2}):(?=[0-5]\d:))?(\d{1,3}):([0-5]\d)",
                         (text or "").strip().strip("\"'"))
    if not match:
        return None
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds or None


def song_length(doc) -> tuple[Optional[int], bool]:
    """``(seconds, estimated)``; seconds is None for an untimed song."""
    from .playorder import duration_seconds  # it imports the parser

    written = parse_duration(doc.duration)
    if written:
        return written, False
    # No bars (words only) is unknown, not zero.
    seconds = duration_seconds(doc) or 0
    # A typo like a near-zero tempo must not take the whole library down.
    seconds = round(seconds) if seconds < 360_000 else 0
    return seconds or None, bool(seconds)
