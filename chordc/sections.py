"""Where each section title sits on the finished sheet (the viewer's jump chips)."""

from __future__ import annotations


def sections(pages: list) -> list[dict]:
    """``{page, title, top, bottom}`` per section title, in reading order.

    A title is a ``:`` / ``=`` / ``+`` heading or a boxed float (``<=``,
    ``>:`` ...); plain floats are mostly playing notes.
    """
    found = []
    for number, page in enumerate(pages):
        boxed = False
        for prim in page.prims:
            role = prim.meta.get("role")
            if role == "float_box":
                boxed = True
            elif prim.kind == "text" and (role == "section"
                                          or role == "float" and boxed):
                boxed = False
                if prim.text.strip():
                    found.append({"page": number, "title": prim.text.strip(),
                                  "top": round(prim.y - prim.size, 2),
                                  "bottom": round(prim.y + prim.size * 0.35, 2)})
    return found
