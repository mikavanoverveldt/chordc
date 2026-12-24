"""Music symbols as filled outlines for the ``path`` primitive.

A shape is a list of closed contours (lists of points), filled non-zero.
Segno, coda, notes and the dot come from the bundled chord font; the rest are
drawn here.  :func:`fit` scales a shape so its ink fills the box asked for.
"""

from __future__ import annotations

import functools
import struct

from .fonts import _ensure_bundled

_STEPS = 24                 # line segments per curve


def _curve(pts: list) -> list:
    """Sample a quadratic or cubic Bezier, without its start point."""
    out = []
    for i in range(1, _STEPS + 1):
        t, level = i / _STEPS, pts
        while len(level) > 1:
            level = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                     for a, b in zip(level, level[1:])]
        out.append(level[0])
    return out


@functools.lru_cache(maxsize=None)
def outline(path: str) -> list:
    """Contours of ``M L C Z`` path data; ``H`` starts a hole (like ``M``)."""
    contours, holes, cmd, nums = [], [], "", []
    for tok in path.split():
        if tok.isalpha():
            cmd = tok
            continue
        nums.append(float(tok))
        need = 6 if cmd == "C" else 2
        if len(nums) < need:
            continue
        pts = list(zip(nums[::2], nums[1::2]))
        nums = []
        if cmd in "MH":
            contours.append(pts)
            holes.append(cmd == "H")
            cmd = "L"
        elif cmd == "L":
            contours[-1].append(pts[0])
        else:
            contours[-1] += _curve([contours[-1][-1]] + pts)
    for c, hole in zip(contours, holes):
        area = sum(a[0] * b[1] - b[0] * a[1]
                   for a, b in zip(c, c[1:] + c[:1]))
        if (area < 0) != hole:
            c.reverse()
    return contours


def bounds(contours: list) -> tuple:
    xs = [p[0] for c in contours for p in c]
    ys = [p[1] for c in contours for p in c]
    return min(xs), min(ys), max(xs), max(ys)


def fit(contours: list, x: float, y: float, w: float, h: float) -> list:
    """Scale ``contours`` so their ink box is ``(x, y, w, h)``."""
    x0, y0, x1, y1 = bounds(contours)
    sx, sy = w / (x1 - x0), h / (y1 - y0)
    return [[(x + (px - x0) * sx, y + (py - y0) * sy) for px, py in c]
            for c in contours]


# -- glyphs of the bundled chord font ---------------------------------------

SEGNO, CODA, NOTE8, NOTE16, DOT = 0xE047, 0xE048, 0xE1D7, 0xE1D9, 0xE1E7


@functools.lru_cache(maxsize=None)
def glyph(code: int) -> list:
    """Contours (y down) of a ``chordsheet-font.ttf`` glyph."""
    from reportlab.pdfbase import pdfmetrics
    _ensure_bundled()
    face = pdfmetrics.getFont("chordsheet-font").face
    return _glyph(face, face.charToGlyph[code])


def _glyph(face, gid: int) -> list:
    """Read one TrueType ``glyf`` record."""
    loca = face.get_table("loca")
    if struct.unpack_from(">h", face.get_table("head"), 50)[0]:
        a, b = struct.unpack_from(">2I", loca, 4 * gid)
    else:
        a, b = (2 * v for v in struct.unpack_from(">2H", loca, 2 * gid))
    data = face.get_table("glyf")[a:b]
    if not data:
        return []
    n = struct.unpack_from(">h", data)[0]
    pos = 10
    if n < 0:                                           # composite glyph
        out, flags = [], 0x20
        while flags & 0x20:
            flags, part = struct.unpack_from(">2H", data, pos)
            fmt = (">2h" if flags & 1 else ">2b")
            dx, dy = struct.unpack_from(fmt, data, pos + 4)
            pos += 4 + struct.calcsize(fmt)
            scale = [1.0, 0.0, 0.0, 1.0]
            count = 1 if flags & 8 else 2 if flags & 64 else \
                4 if flags & 128 else 0
            if count:
                v = [s / 16384.0 for s in
                     struct.unpack_from(f">{count}h", data, pos)]
                pos += 2 * count
                scale = ([v[0], 0, 0, v[0]] if count == 1 else
                         [v[0], 0, 0, v[1]] if count == 2 else v)
            xx, xy, yx, yy = scale
            out += [[(x * xx - y * yx + dx, y * yy - x * xy - dy)
                     for x, y in c] for c in _glyph(face, part)]
        return out
    ends = struct.unpack_from(f">{n}H", data, pos)
    pos += 2 * n
    pos += 2 + struct.unpack_from(">H", data, pos)[0]
    flags = []
    while len(flags) <= ends[-1]:
        f = data[pos]
        pos += 1
        repeat = 0
        if f & 8:
            repeat = data[pos]
            pos += 1
        flags += [f] * (repeat + 1)
    axes = []
    for short, same in ((2, 16), (4, 32)):
        value, values = 0, []
        for f in flags:
            if f & short:
                value += data[pos] if f & same else -data[pos]
                pos += 1
            elif not f & same:
                value += struct.unpack_from(">h", data, pos)[0]
                pos += 2
            values.append(value)
        axes.append(values)
    out, start = [], 0
    for end in ends:
        pts = [(axes[0][i], -axes[1][i], flags[i] & 1)
               for i in range(start, end + 1)]
        start = end + 1
        # make the implied on-curve points between two off-curve ones real
        full = []
        for p, q in zip(pts, pts[1:] + pts[:1]):
            full.append(p)
            if not p[2] and not q[2]:
                full.append(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, 1))
        k = next(i for i, p in enumerate(full) if p[2])
        full = full[k:] + full[:k + 1]
        contour, ctrl = [full[0][:2]], None
        for x, y, on in full[1:]:
            if not on:
                ctrl = (x, y)
            elif ctrl:
                contour += _curve([contour[-1], ctrl, (x, y)])
                ctrl = None
            else:
                contour.append((x, y))
        out.append(contour)
    return out


# -- own shapes (units of 0.1 pt at chord size 34) --------------------------


def _oval(cx: float, cy: float, rx: float, ry: float, cmd: str = "M") -> str:
    kx, ky = rx * 0.5523, ry * 0.5523
    return (f"{cmd} {cx - rx} {cy} "
            f"C {cx - rx} {cy - ky} {cx - kx} {cy - ry} {cx} {cy - ry} "
            f"C {cx + kx} {cy - ry} {cx + rx} {cy - ky} {cx + rx} {cy} "
            f"C {cx + rx} {cy + ky} {cx + kx} {cy + ry} {cx} {cy + ry} "
            f"C {cx - kx} {cy + ry} {cx - rx} {cy + ky} {cx - rx} {cy} Z ")


def _bar(x: float, y: float, w: float, h: float, r: float) -> str:
    """A rectangle with rounded corners."""
    x1, y1, c = x + w, y + h, r * 0.45
    return (f"M {x + r} {y} L {x1 - r} {y} C {x1 - c} {y} {x1} {y + c} "
            f"{x1} {y + r} L {x1} {y1 - r} C {x1} {y1 - c} {x1 - c} {y1} "
            f"{x1 - r} {y1} L {x + r} {y1} C {x + c} {y1} {x} {y1 - c} "
            f"{x} {y1 - r} L {x} {y + r} C {x} {y + c} {x + c} {y} "
            f"{x + r} {y} Z ")


DIAMOND = ("M 85 0 L 170 85 L 85 170 L 0 85 Z "
           "H 85 29.7 L 140.3 85 L 85 140.3 L 29.7 85 Z")
STROKE = "M 0 171 L 34 171 L 180 0 L 146 0 Z"
SLASH = ("M 0 212 L 170 2 L 176 0 L 213 0 L 217 5 L 47 215 L 41 217 "
         "L 4 217 Z")
TIE = ("M 0 70 C 30 -23 153 -23 183 70 L 180 72 "
       "C 150 13 33 13 3 72 Z")
FERMATA = ("M 0 104 C 10 46 46 0 102 0 C 159 0 195 46 205 104 "
           "C 207 116 194 118 190 108 C 175 60 144 36 102 36 "
           "C 60 36 30 60 15 108 C 11 118 -2 116 0 104 Z "
           + _oval(102.5, 96, 18.5, 18.5))
WHOLE_REST = _bar(0, 0, 175, 12, 6) + _bar(39.5, 8, 95, 44, 8)
HALF_REST = _bar(39.5, 0, 95, 44, 9) + _bar(0, 41, 175, 12, 6)
QUARTER_REST = (
    "M 17 2 C 20 -1 25 -1 29 3 L 80 63 C 84 68 84 74 80 79 "
    "C 68 97 56 115 55 135 C 55 160 70 177 85 193 C 92 202 93 207 86 206 "
    "C 72 201 58 197 48 200 C 39 203 36 213 38 225 C 40 235 45 241 52 243 "
    "C 58 247 57 254 52 255 C 47 256 42 254 36 249 C 17 234 0 217 0 199 "
    "C 0 180 14 165 31 167 C 38 168 46 172 44 164 C 34 146 20 130 8 115 "
    "C 5 110 6 105 11 100 C 24 86 32 70 31 55 C 30 38 23 24 15 14 "
    "C 12 9 13 4 17 2 Z")
EIGHTH_REST = (
    _oval(22, 22, 22, 22)
    + "M 20 30 C 42 37 58 24 72 8 C 76 2 85 4 84 12 L 48 140 "
      "C 45 147 28 146 30 138 C 40 108 52 74 63 42 C 50 47 36 50 20 43 Z")
SIXTEENTH_REST = (
    _oval(46, 22, 22, 22) + _oval(22, 108, 22, 22)
    + "M 44 30 C 66 37 82 24 96 8 C 100 2 110 4 108 12 L 46 224 "
      "C 43 233 21 232 23 224 L 57 122 C 46 130 34 134 20 129 L 20 116 "
      "C 42 122 60 114 64 100 L 85 39 C 73 46 60 50 44 43 Z")

#: heavy engraved time-signature digits, 112 high
DIGITS = {
    "0": _oval(47.5, 56, 47.5, 56) + _oval(47.5, 56, 17, 46, "H"),
    "1": ("M 20 0 L 48 0 L 48 94 C 48 101 53 101 59 101 C 66 101 66 112 59 "
          "112 L 8 112 C 1 112 1 101 8 101 C 15 101 20 101 20 94 L 20 38 "
          "L 5 63 C 2 67 -2 65 0 60 Z"),
    "2": ("M 2 31 C 2 12 22 0 48 0 C 76 0 93 12 93 31 C 93 52 72 59 54 66 "
          "C 42 71 31 76 24 83 C 40 79 56 85 68 90 C 80 95 87 92 89 79 "
          "C 90 74 96 75 95 81 C 92 102 83 112 66 112 C 47 112 39 99 24 99 "
          "C 17 99 11 105 7 111 C 3 115 -1 112 0 107 C 5 85 20 73 36 62 "
          "C 51 52 61 44 61 27 C 61 14 54 7 43 7 C 35 7 27 10 24 16 "
          "C 33 17 38 24 38 33 C 38 45 30 51 21 51 C 10 51 2 43 2 31 Z"),
    "3": ("M 3 24 C 5 8 24 0 47 0 C 72 0 90 10 90 28 C 90 42 80 49 66 53 "
          "C 84 56 95 66 95 82 C 95 101 75 112 47 112 C 20 112 0 102 0 86 "
          "C 0 76 7 69 18 69 C 28 69 35 75 35 85 C 35 93 28 96 28 100 "
          "C 30 105 37 106 44 106 C 56 106 62 96 62 82 C 62 66 52 58 30 58 "
          "C 25 58 25 51 31 51 C 52 49 59 42 59 28 C 59 15 54 7 44 7 "
          "C 37 7 30 9 28 13 C 31 17 36 19 36 27 C 36 36 29 41 21 41 "
          "C 10 41 3 34 3 24 Z"),
    "4": ("M 33 0 L 70 0 C 73 0 74 2 72 5 C 58 27 40 52 22 74 L 46 74 "
          "L 46 57 L 71 27 C 74 23 76 25 76 29 L 76 74 L 90 74 C 96 74 96 "
          "87 90 87 L 76 87 L 76 93 C 76 101 80 101 85 101 C 91 101 91 112 "
          "85 112 L 36 112 C 30 112 30 101 36 101 C 42 101 46 101 46 93 "
          "L 46 87 L 4 87 C -1 87 -1 81 2 78 C 19 55 33 26 33 0 Z"),
    "5": ("M 10 2 C 36 5 58 5 84 2 C 88 2 87 9 83 17 C 79 26 66 28 46 28 "
          "C 34 28 25 26 20 25 L 18 49 C 27 42 38 39 50 39 C 78 39 95 54 95 "
          "74 C 95 98 75 112 46 112 C 19 112 0 100 0 83 C 0 72 8 65 18 65 "
          "C 29 65 36 72 36 82 C 36 92 28 94 28 99 C 30 104 36 106 42 106 "
          "C 55 106 61 93 61 76 C 61 59 53 47 40 47 C 30 47 21 52 16 59 "
          "C 13 62 6 61 6 57 Z"),
    "6": ("M 56 0 C 77 0 92 9 92 23 C 92 32 84 38 74 38 C 64 38 57 32 57 "
          "24 C 57 16 66 13 65 9 C 63 7 59 6 54 6 C 39 6 32 24 32 52 "
          "C 39 46 48 43 59 43 C 81 43 95 56 95 76 C 95 98 76 112 50 112 "
          "C 19 112 0 90 0 60 C 0 24 24 0 56 0 Z "
          "H 48 50 C 38 50 32 60 32 76 C 32 93 38 105 48 105 C 58 105 63 93 "
          "63 77 C 63 60 58 50 48 50 Z"),
    "7": ("M 0 7 C 0 2 6 1 7 6 C 8 10 11 9 14 6 C 19 1 25 0 32 0 C 48 0 60 "
          "14 72 18 C 80 20 84 12 87 4 C 89 0 95 1 95 6 C 95 30 83 46 75 62 "
          "C 66 80 65 92 65 105 C 65 113 58 112 46 112 C 30 112 23 113 23 "
          "104 C 23 84 42 66 57 52 C 65 44 70 40 70 36 C 65 36 61 42 52 42 "
          "C 39 42 31 26 20 26 C 13 26 10 33 8 40 C 6 45 0 44 0 39 Z"),
    "8": ("M 47 0 C 74 0 91 11 91 27 C 91 39 83 46 73 51 C 87 58 95 67 95 "
          "81 C 95 100 76 112 47 112 C 19 112 0 101 0 82 C 0 68 8 59 22 53 "
          "C 10 47 4 38 4 27 C 4 11 21 0 47 0 Z "
          "H 45 6 C 34 6 27 11 27 19 C 27 30 45 35 67 43 C 70 38 70 33 70 "
          "28 C 70 15 60 6 45 6 Z "
          "H 29 60 C 19 66 16 73 16 82 C 16 96 30 105 48 105 C 62 105 71 98 "
          "71 89 C 71 76 51 70 29 60 Z"),
}
def digit(ch: str) -> list:
    """Contours of one digit (``9`` is the turned ``6``)."""
    if ch == "9":
        return [[(-x, -y) for x, y in c] for c in outline(DIGITS["6"])]
    return outline(DIGITS[ch])
