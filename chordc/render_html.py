"""HTML preview renderer: the same primitives as the PDF, as inline SVG."""

from __future__ import annotations

import base64
import html
import math
import os
from typing import Optional

from .config import Settings
from .fonts import (bundled_path, place_runs, synthetic_bold,
                    synthetic_italic)

#: CSS font stacks standing in for the PDF base-14 fonts
_CSS_FONT = {
    "chordsheet-font": "'chordsheet-font'",
    "PatrickHand": "'PatrickHand'",
    "BonaNova": "'BonaNova'",
    "BonaNova-Bold": "'BonaNova-Bold'",
    "BonaNova-Italic": "'BonaNova-Italic'",
    "Inter": "'Inter'",
    "Helvetica": "Helvetica, Arial, sans-serif",
    "Helvetica-Bold": "Helvetica, Arial, sans-serif",
    "Helvetica-Oblique": "Helvetica, Arial, sans-serif",
    "Helvetica-BoldOblique": "Helvetica, Arial, sans-serif",
    "Times-Roman": "'Times New Roman', Times, serif",
    "Times-Bold": "'Times New Roman', Times, serif",
    "Times-Italic": "'Times New Roman', Times, serif",
    "Times-BoldItalic": "'Times New Roman', Times, serif",
    "Courier": "'Courier New', Courier, monospace",
    "Courier-Bold": "'Courier New', Courier, monospace",
}

_WEIGHT = {"Helvetica": "normal", "Helvetica-Bold": "bold",
           "Helvetica-Oblique": "normal", "Helvetica-BoldOblique": "bold",
           "Times-Roman": "normal", "Times-Bold": "bold",
           "Times-Italic": "normal", "Times-BoldItalic": "bold"}

_STYLE = {"Helvetica-Oblique": "italic", "Helvetica-BoldOblique": "italic",
          "Times-Italic": "italic", "Times-BoldItalic": "italic"}


def _font_css(name: str) -> str:
    family = _CSS_FONT.get(name, "Helvetica, Arial, sans-serif")
    weight = _WEIGHT.get(name, "normal")
    style = _STYLE.get(name, "normal")
    return f"font-family:{family};font-weight:{weight};font-style:{style}"


def _pages_html(result, s: Settings) -> list[str]:
    out: list[str] = []
    used = {run[1] for page in result.pages for p in page.prims
            if p.kind == "text"
            for run in place_runs(p.text, p.parts, p.font, p.size,
                                  page.settings or s)[0]}
    # widths are measured with the bundled fonts, so embed the ones in use
    for name in sorted(n for n in used if _CSS_FONT.get(n) == f"'{n}'"):
        with open(bundled_path(name), "rb") as fh:
            data = base64.b64encode(fh.read()).decode("ascii")
        out.append(f"<style>@font-face{{font-family:'{name}';"
                   f"src:url(data:font/ttf;base64,{data})}}</style>")
    linked = {p.meta["page"] for page in result.pages for p in page.prims
              if p.kind == "link"}
    for number, page in enumerate(result.pages):
        anchor = f'id="page-{number + 1}" ' if number in linked else ""
        out.append(f'<div {anchor}class="page" style="width:{page.width:.2f}px;'
                   f'height:{page.height:.2f}px">')
        out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{page.width:.2f}"'
                   f' height="{page.height:.2f}" viewBox="0 0 {page.width:.2f} '
                   f'{page.height:.2f}">')
        for p in page.prims:
            svg = _prim_svg(p, page.settings or s)
            if svg:
                out.append(svg)
        out.append("</svg>")
        out.append("</div>")
    return out


def render_html_fragment(result, settings: Optional[Settings] = None) -> str:
    """The page markup only (no ``<html>`` wrapper).

    Used by the editor, which injects this into the preview pane.  The
    markup is self-contained: page backgrounds/shadows are inline, so it
    looks right inside any host document.
    """
    s = settings or Settings()
    pages = "\n".join(_pages_html(result, s))
    return f'<div class="chordc-doc" style="background:#e9e9e9;' \
           f'padding:12px 0;min-height:100%">{pages}</div>'


def render_html_string(result, settings: Optional[Settings] = None,
                       title: str = "") -> str:
    """The full standalone HTML document (used by ``--html`` and exports)."""
    s = settings or Settings()
    out = ["<!DOCTYPE html>", '<html lang="en">', "<head>",
           '<meta charset="utf-8">',
           f"<title>{html.escape(title or 'Chord Sheet')}</title>",
           "<style>",
           "  body { margin: 0; background: #e9e9e9; }",
           "  .page { background: #fff; margin: 12px auto; position: relative; "
           "box-shadow: 0 1px 6px rgba(0,0,0,.25); }",
           "  svg { display: block; }",
           "</style>", "</head>", "<body>"]
    out += _pages_html(result, s)
    out += ["</body>", "</html>", ""]
    return "\n".join(out)


def render_html(result, path: str, settings: Optional[Settings] = None,
                title: str = "") -> str:
    text = render_html_string(result, settings, title)
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def _prim_svg(p, s: Settings) -> str:
    color = p.color or "#000000"
    if p.kind == "text":
        if not p.text:
            return ""
        x = p.x
        runs, w = place_runs(p.text, p.parts, p.font, p.size, s)
        if p.align in ("center", "right"):
            x -= w / 2.0 if p.align == "center" else w
        out = []
        for text, face, px, dy, size in runs:
            css = _font_css(face)
            # the browser synthesizes the styles the face does not bundle
            if synthetic_bold(p.font, s) and face != "BonaNova-Bold":
                css += ";font-weight:bold"
            if synthetic_italic(p.font, s) and face != "BonaNova-Italic":
                css += ";font-style:italic"
            out.append(
                f'<text x="{x + px:.2f}" y="{p.y + dy:.2f}" fill="{color}" '
                f'font-size="{size:.2f}" style="{css}" '
                f'xml:space="preserve">{html.escape(text)}</text>')
        return "".join(out)
    if p.kind == "link":
        return (f'<a href="#page-{p.meta["page"] + 1}"><rect x="{p.x:.2f}" '
                f'y="{p.y:.2f}" width="{p.width:.2f}" '
                f'height="{p.height:.2f}" fill="transparent"/></a>')
    if p.kind == "line":
        dash = (f' stroke-dasharray="{",".join(str(d) for d in p.dash)}"'
                if p.dash else "")
        if p.dash and not p.dash[0]:            # zero-length dash: round dot
            dash += ' stroke-linecap="round"'
        return (f'<line x1="{p.x:.2f}" y1="{p.y:.2f}" x2="{p.x2:.2f}" '
                f'y2="{p.y2:.2f}" stroke="{color}" '
                f'stroke-width="{max(0.01, p.line_width):.2f}"{dash}/>')
    if p.kind == "rect":
        if p.fill:
            return (f'<rect x="{p.x:.2f}" y="{p.y:.2f}" '
                    f'width="{p.width:.2f}" height="{p.height:.2f}" '
                    f'fill="{color}"/>')
        return (f'<rect x="{p.x:.2f}" y="{p.y:.2f}" width="{p.width:.2f}" '
                f'height="{p.height:.2f}" fill="none" stroke="{color}" '
                f'stroke-width="{max(0.01, p.line_width):.2f}"/>')
    if p.kind == "poly":
        pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in (p.points or []))
        return (f'<polygon points="{pts}" fill="{color if p.fill else "none"}" '
                f'stroke="{color}" stroke-width="{max(0.01, p.line_width):.2f}"/>')
    if p.kind == "path":
        d = "".join("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in c) + "Z"
                    for c in p.points)
        return f'<path d="{d}" fill="{color}" fill-rule="nonzero"/>'
    if p.kind == "polyline":
        pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in (p.points or []))
        return (f'<polyline points="{pts}" fill="none" stroke="{color}" '
                f'stroke-width="{max(0.01, p.line_width):.2f}" '
                f'stroke-linecap="round" stroke-linejoin="round"/>')
    if p.kind == "circle":
        return (f'<circle cx="{p.x:.2f}" cy="{p.y:.2f}" r="{p.width:.2f}" '
                f'fill="{color if p.fill else "none"}" stroke="{color}" '
                f'stroke-width="{max(0.01, p.line_width):.2f}"/>')
    if p.kind == "arc":
        rx, ry = p.width / 2.0, p.height / 2.0
        return (f'<path d="M {p.x - rx:.2f} {p.y:.2f} A {rx:.2f} {ry:.2f} 0 0 1 '
                f'{p.x + rx:.2f} {p.y:.2f}" fill="none" stroke="{color}" '
                f'stroke-width="{max(0.01, p.line_width):.2f}"/>')
    return ""
