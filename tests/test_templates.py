"""Ready forms for New chart, and charts marked ``template: yes``."""

import json
from pathlib import Path

import pytest

from chordc.compile import compile_source
from chordc.config import Settings
from chordc.transpose import transpose_source
from chordc.web.service import EditorService

FORMS = json.loads((Path(__file__).parents[1] / "web/src/lib/chartForms.json")
                   .read_text(encoding="utf-8"))
ROOTS = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


@pytest.mark.parametrize("form", FORMS, ids=lambda form: form["name"])
def test_form_compiles_cleanly_in_every_key(form):
    minor = form["key"].endswith("m")
    home = "Am" if minor else "C"
    source = f"---\nkey: {home}\n---\n\n" + "\n".join(form["body"]) + "\n"
    for german in (False, True):
        settings = Settings(note_reading="german" if german else "international")
        for root in ROOTS:
            if german and root == "B":
                root = "H"
            key = root + ("m" if minor else "")
            out = transpose_source(source, key=key, german=german)
            assert f"key: {key}\n" in out
            _, result = compile_source(out, settings)
            assert not result.warnings, (key, result.warnings)
            assert len(result.pages) == 1, key


def test_rhythm_changes_lands_in_b_flat():
    form = next(f for f in FORMS if f["name"] == "Rhythm changes")
    out = transpose_source("---\nkey: C\n---\n" + "\n".join(form["body"]),
                           key=form["key"])
    assert "Bb6_Gm7 Cm7_F7 Dm7_G7 Cm7_F7" in out
    assert "Fm7_Bb7 Eb6_Ebm6" in out


def test_library_flags_templates_without_changing_the_sheet(tmp_path):
    plain = "---\ntitle: Set\nkey: G\ndate: 2026-01-01\n---\nG C D G\n"
    marked = plain.replace("key: G\n", "key: G\ntemplate: yes\n")
    (tmp_path / "plain.txt").write_text(plain, encoding="utf-8")
    (tmp_path / "marked.txt").write_text(marked, encoding="utf-8")
    (tmp_path / "hand.txt").write_text(
        marked.replace("template: yes", 'template: "Yes"  # starter'),
        encoding="utf-8")
    charts = {c["path"]: c for c in EditorService(tmp_path).library()["charts"]}
    assert charts["hand.txt"]["template"]
    assert charts["marked.txt"]["template"] and not charts["plain.txt"]["template"]
    assert charts["marked.txt"]["warnings"] == 0
    _, a = compile_source(plain, Settings())
    _, b = compile_source(marked, Settings())
    drawn = [[(p.kind, p.x, p.y, p.text) for page in r.pages for p in page.prims]
             for r in (a, b)]
    assert drawn[0] == drawn[1]
