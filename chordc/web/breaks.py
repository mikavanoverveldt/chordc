"""Named dividers ("Set 2", "Break", "Encore") between the songs of a compilation.

Stored as ``book["breaks"] = [{"at": n, "name": ...}]``: the divider sits before
the ``n``-th entry of ``book["charts"]`` and is not itself a song. Outside the
file it is ``{"name", "before": path}``, with ``None`` for "after the last song".
"""

from __future__ import annotations

import unicodedata
from typing import Any, Container, Optional


def tidy_breaks(book: dict) -> None:
    """Drop entries of a loaded file that are not dividers."""
    stored = book.get("breaks")
    breaks = sorted(
        ({"at": max(item["at"], 0), "name": item["name"]}
         for item in (stored if isinstance(stored, list) else [])
         if isinstance(item, dict) and type(item.get("at")) is int
         and isinstance(item.get("name"), str)),
        key=lambda item: item["at"])
    if breaks:
        book["breaks"] = breaks
    else:
        book.pop("breaks", None)


def shift_breaks(book: dict, survived: list[bool]) -> None:
    """Call when songs leave ``book``: one flag per entry it had, in order."""
    for item in book.get("breaks", []):
        item["at"] = sum(survived[:item["at"]])


def valid_name(name: Any) -> bool:
    return (isinstance(name, str) and 0 < len(name.strip()) <= 60
            and not any(unicodedata.category(c) in ("Cc", "Cs") for c in name))


def place_breaks(book: dict, breaks: Any) -> None:
    """Replace the dividers of ``book``; ValueError if ``breaks`` is not a list
    of them. An unknown ``before`` puts the divider after the last song."""
    if not isinstance(breaks, list):
        raise ValueError("breaks must be a list")
    positions = {chart["path"]: at for at, chart in enumerate(book["charts"])}
    placed = []
    for item in breaks:
        name = item.get("name") if isinstance(item, dict) else None
        before = item.get("before") if isinstance(item, dict) else None
        if not (valid_name(name)
                and (before is None or isinstance(before, str))):
            raise ValueError("each break needs a name of up to 60 characters")
        placed.append({"at": positions.get(before, len(positions)),
                       "name": name.strip()})
    book["breaks"] = sorted(placed, key=lambda item: item["at"])
    if not placed:
        del book["breaks"]


def listed_breaks(book: dict, present: Optional[Container[str]] = None) -> dict:
    """``{"breaks": [...]}`` for a response, or ``{}`` if there are none.
    ``present`` limits ``before`` to the songs the response lists."""
    breaks = [{"name": item["name"], "before": next(
        (c["path"] for c in book["charts"][item["at"]:]
         if present is None or c["path"] in present), None)}
        for item in book.get("breaks", [])]
    return {"breaks": breaks} if breaks else {}
