"""Lines for one player: ``&drums half-time feel`` (SPEC 1.4a)."""

from __future__ import annotations

import re
from typing import Optional

_NAME = r"[^\W\d_][\w-]*"
_NAMES = r"%s(?:,%s)*" % (_NAME, _NAME)
#: ``&name`` or ``&name,name``, an optional colon, then the text
PART_RE = re.compile(r"^&(%s):?(?=\s|$)" % _NAMES)


def valid_part(part: str) -> bool:
    return re.fullmatch(_NAMES, part.strip()) is not None


def _label(names: list) -> str:
    return ", ".join(n[:1].upper() + n[1:] for n in names)


def part_header(part: Optional[str]) -> str:
    """What the sheet says above the title for the chosen ``part``."""
    part = (part or "").strip()
    if part.lower() == "all":
        return "All parts"
    return _label(part.split(",")) if part else ""


def part_text(match: re.Match, part: Optional[str]) -> Optional[str]:
    """The text-line body of a :data:`PART_RE` line, ``None`` when hidden."""
    chosen = set((part or "").strip().lower().split(",")) - {""}
    names = match.group(1).split(",")
    body = match.string[match.end():]
    if not body.strip() or not chosen:
        return None
    if "all" in chosen:
        text = body.lstrip()        # label inside the line's own column
        return body[:len(body) - len(text)] + _label(names) + ": " + text
    wanted = {n.lower() for n in names}
    return body if "all" in wanted or chosen & wanted else None
