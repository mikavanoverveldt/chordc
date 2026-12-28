"""The small copyright / CCLI line above the footer on a chart's first page."""
from __future__ import annotations

import re

#: points the first page gives up at the bottom to make room for the line
HEIGHT = 10.0


def _value(text: str) -> str:
    text = text.strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'":
        quote = text[0]
        # undo the escapes the editor writes inside a quoted value
        escaped = '\\"' if quote == '"' else "''"
        text = text[1:-1].replace(escaped, quote).strip()
    return text


def credits_text(copyright: str, ccli: str, always: bool) -> str:
    """``""`` when there is no line to print.

    A ``copyright`` alone is kept as a note in the file unless ``always``.
    """
    holder, number = _value(copyright), _value(ccli)
    if not (number or always):
        return ""
    holder = re.sub(r"^\(c\)\s*", "\u00a9 ", holder, flags=re.I)
    if re.match(r"\d{4}\b", holder):     # "2024 Name" -> "(c) 2024 Name"
        holder = "\u00a9 " + holder
    if number.isdigit():
        number = "CCLI Song # " + number
    elif number and not number.lower().startswith("ccli"):
        number = "CCLI " + number
    return " \u00b7 ".join(part for part in (holder, number) if part)
