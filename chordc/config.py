"""User settings / preferences (YAML config file + built-in defaults)."""

from __future__ import annotations

import ctypes
import os
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Optional

try:  # pragma: no cover - PyYAML is an optional convenience
    import yaml
except Exception:  # pragma: no cover
    yaml = None

def known_folder(guid: str) -> Optional[Path]:
    """A Windows known folder, honouring redirection (never ``$HOME``)."""
    if sys.platform != "win32":
        return None
    import uuid

    ole32, shell32 = ctypes.windll.ole32, ctypes.windll.shell32
    ident = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(guid).bytes_le)
    out = ctypes.c_wchar_p()
    try:
        if shell32.SHGetKnownFolderPath(ident, 0, None, ctypes.byref(out)):
            return None
        return Path(out.value)
    finally:
        ole32.CoTaskMemFree(out)


def config_dir() -> Path:
    """Per-user app data; ``CHORDC_CONFIG_DIR`` overrides it for testing."""
    override = os.environ.get("CHORDC_CONFIG_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = (known_folder("F1B32785-6FBA-4FCF-9D55-7B8E7F157091")
                or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME")
                    or Path.home() / ".config")
    return base / "chordc"


#: paper sizes in points (portrait)
PAPER = {
    "a4": (595.276, 841.890),
    "letter": (612.0, 792.0),
    "legal": (612.0, 1008.0),
}

#: default colour palette (index -> hex)
PALETTE = {
    0: "#000000",
    1: "#bf0d0d",
    2: "#4f8d08",
    3: "#2b4d8d",
    4: "#ff5e00",
    5: "#5acb65",
    6: "#4169e1",
    7: "#fec405",
    8: "#c4ea70",
    9: "#82bfe0",
}

#: font sizes: "M", "S", "XS" measured from the reference output; "L" and
#: "XL" (large print) grow them by the same kind of step
FONT_SIZES = {
    "XL": dict(chord=46.0, text=21.0, section=21.0, headline=28.0, footer=12.0,
               annotation=19.0, nc=22.0),
    "L": dict(chord=40.0, text=18.0, section=18.0, headline=24.0, footer=11.0,
              annotation=16.5, nc=19.0),
    "M": dict(chord=34.0, text=15.0, section=15.0, headline=20.0, footer=10.0,
              annotation=14.0, nc=16.0),
    "S": dict(chord=29.0, text=13.0, section=13.0, headline=20.0, footer=10.0,
              annotation=12.0, nc=14.0),
    "XS": dict(chord=24.0, text=11.0, section=11.0, headline=20.0, footer=10.0,
               annotation=10.0, nc=12.0),
}


@dataclass
class Settings:
    # -- page ----------------------------------------------------------
    paper: str = "a4"
    orientation: str = "portrait"
    footer: bool = True
    footer_url: str = ""
    show_copyright: bool = False            # print copyright without a ccli
    page_numbers: str = "1/3"               # 1 | 1/3 | off
    turn_cues: bool = False                 # "turn: ..." and "(cont.)"
    canvas_color: str = "#ffffff"
    font_color: str = "#000000"
    date: str = ""                          # "YYYY-MM-DD"; never "today"

    # -- fonts ---------------------------------------------------------
    text_font: str = "PatrickHand"          # PatrickHand | BonaNova | Inter
    chord_font: str = "chordsheet-font"     # or any text_font value
    section_style: str = "regular"          # regular | bold | italic
    info_line: bool = False                 # key / time / feel / capo
    rehearsal_letters: bool = False         # boxed A, B, C before titles

    # -- layout --------------------------------------------------------
    font_size: str = "M"                    # XL | L | M | S | XS
    bars_per_row: int = 4
    bar_numbers: str = "off"                # off | row | section
    align: str = "left"                     # left | center | right
    offset_left: float = 0.0               # narrows the chord grid (pt)
    offset_right: float = 0.0
    keep_sections: bool = False             # do not split a section over pages

    # -- chords --------------------------------------------------------
    maj7_style: str = "maj"                 # maj | j | M | triangle
    minor_style: str = "m"                  # m | dash | mi | min
    dim_style: str = "dim"                  # dim | circle
    hdim_style: str = "m7b5"                # m7b5 | circle
    note_reading: str = "international"     # international | german
    note_writing: str = "international"
    spelling: str = "auto"                  # auto | sharps | flats
    color_palette: bool = True
    color_chords: bool = False              # one colour per distinct chord

    # -- nashville number system --------------------------------------
    nns_numerals: str = "arabic"            # arabic | roman
    nns_minor: str = "m"                    # dash | m | lower | lowercase

    # -- lyrics --------------------------------------------------------
    lyrics_font_size: float = 0.0           # 0 = auto

    # -- chord diagrams ------------------------------------------------
    diagram_dict: str = "guitar"            # guitar|ukulele|mandolin|dadgad|bass|bass5|none
    show_diagrams: bool = True
    chord_legend: bool = False             # "chords in this song" strip

    def size(self) -> dict:
        return FONT_SIZES.get(self.font_size, FONT_SIZES["M"])

    def german_read(self) -> bool:
        return self.note_reading == "german"

    def german_write(self) -> bool:
        return self.note_writing == "german"

    def resolve_date(self, value: str = "") -> str:
        """Return the pinned footer date, or ``""`` when none is known.

        Output must be deterministic, so the date never comes from the
        clock.  Callers that know a source file resolve its modification
        time before calling this (see the CLI and ``chordc.api``); the
        historical ``"today"`` value is treated as "unknown".
        """
        v = value or self.date
        if v == "today":
            return ""
        return v or ""

    def page_size(self):
        w, h = PAPER.get(self.paper, PAPER["a4"])
        if self.orientation == "landscape":
            return h, w
        return w, h

    # -- persistence ---------------------------------------------------
    def merged(self, other: dict) -> "Settings":
        known = {f for f in self.__dataclass_fields__}
        kwargs = {}
        for k, v in (other or {}).items():
            k = k.replace("-", "_")
            if k in known:
                kwargs[k] = v
        return replace(self, **kwargs) if kwargs else self

    def to_dict(self) -> dict:
        """Plain, YAML-friendly view of every setting."""
        from dataclasses import asdict
        return asdict(self)


def find_config(path: Optional[str] = None) -> Optional[str]:
    """Return an explicit or discoverable config file, if any."""
    if path:
        return path
    for cand in ("chordc.yaml", "chordc.yml", ".chordc.yaml",
                 os.path.expanduser("~/.config/chordc/config.yaml")):
        if os.path.exists(cand):
            return cand
    return None


def save_config(path: str, settings: Settings) -> str:
    """Write ``settings`` to ``path`` as YAML (atomically)."""
    if yaml is None:  # pragma: no cover - PyYAML is normally present
        raise RuntimeError("saving preferences requires PyYAML")
    path = os.path.abspath(os.path.expanduser(path))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        yaml.safe_dump(settings.to_dict(), fh, sort_keys=True,
                       allow_unicode=True)
    os.replace(tmp, path)
    return path


def load_config(path: Optional[str]) -> Settings:
    s = Settings()
    path = find_config(path)
    if path and os.path.exists(path) and yaml is not None:
        with open(path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        if isinstance(data, dict):
            s = s.merged(data)
    return s
