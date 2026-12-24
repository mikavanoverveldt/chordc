"""Front-matter ``keys: Sam G, Anna Bb``: the key each singer takes a song in."""

from __future__ import annotations

import re

_ENTRY = re.compile(r"(.*[^\s:])[\s:]+([A-H][#b\u266f\u266d]?)\s*(m|min|minor|maj|major)?")
_MINOR = re.compile(r"(?:m|min|minor|-)\s*$")


def parse_singers(value: str, song_key: str | None):
    """``([(name, key), ...], [bad entry, ...])``.

    A bare tonic on a minor song means the minor key: transposing never
    changes the mode.
    """
    singers, bad = [], []
    minor = bool(_MINOR.search(song_key or ""))
    for entry in filter(None, (part.strip() for part in value.split(","))):
        match = _ENTRY.fullmatch(entry)
        if match:
            name, tonic, mode = match.groups()
            singers.append((name, tonic + (mode or ("m" if minor else ""))))
        else:
            bad.append(entry)
    return singers, bad
