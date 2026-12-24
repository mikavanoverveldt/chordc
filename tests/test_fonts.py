"""C6: bundled font families, overrides and glyph-safety fallbacks."""

from __future__ import annotations

import pytest

from chordc import Settings, check_layout, layout, parse
from chordc import fonts
from chordc.compile import compile_source
from chordc.render_pdf import render_pdf_bytes

FAMILIES = list(fonts.CHORD_FONTS)


def test_schema_offers_two_font_choices():
    from chordc import api

    entries = {e["name"]: e for e in api.schema()["options"]}
    assert entries["chord_font"]["enum"] == list(fonts.CHORD_FONTS)
    assert entries["text_font"]["enum"] == list(fonts.TEXT_FONTS)


def test_chord_and_text_fonts_are_independent():
    roles = ("chord", "headline", "body", "footer", "lyrics")
    assert [fonts.resolve(r, Settings()) for r in roles] == [
        "chordsheet-font", "PatrickHand", "PatrickHand", "PatrickHand",
        "PatrickHand"]
    settings = Settings(chord_font="BonaNova", text_font="Inter")
    assert [fonts.resolve(r, settings) for r in roles] == [
        "BonaNova", "Inter", "Inter", "Inter", "Inter"]
    assert fonts.synthetic_italic("lyrics_italic", settings)
    assert fonts.synthetic_italic("lyrics_italic", Settings())
    assert fonts.synthetic_bold("lyrics_bold", Settings())
    serif = Settings(text_font="BonaNova")
    assert fonts.resolve("headline", serif) == "BonaNova-Bold"
    assert not fonts.synthetic_italic("lyrics_italic", serif)
    assert not fonts.synthetic_bold("lyrics_bold", serif)


def test_unknown_font_values_fall_back_to_the_default():
    settings = Settings(chord_font="Caveat", text_font="chordsheet-font")
    assert fonts.resolve("chord", settings) == "chordsheet-font"
    assert fonts.resolve("body", settings) == "PatrickHand"


def test_one_page_fitting_preserves_the_font_choice():
    lay, _result = compile_source("C G Am F\n" * 21,
                                  Settings(text_font="Inter"), one_page=True)
    assert lay.s.font_size != "M"
    assert lay.s.text_font == "Inter"


@pytest.mark.parametrize("family", FAMILIES)
def test_family_renders_and_falls_back_for_missing_glyphs(family):
    settings = Settings(chord_font=family, dim_style="circle")
    source = ("---\ntitle: Family Test\nartist: The Band\ntempo: 120\n"
              "---\nGdim C♭7 D♯ E♮ FΔ7\n: Chorus\nC G\n")
    lay, result = compile_source(source, settings)
    assert lay.s.chord_font == family
    check_layout(result, settings=settings)
    chords = [p.text for p in result.pages[0].prims
              if p.meta.get("role") == "chord"]
    assert "Cb7" in chords or "C\u266d7" in chords
    assert "G\u00b0" in chords
    assert all("?" not in text for text in chords)
    assert render_pdf_bytes(result, settings, title=lay.title,
                            artist=lay.artist).startswith(b"%PDF")


def test_glyph_safety_covers_the_musical_set_per_family():
    for family in FAMILIES:
        settings = Settings(chord_font=family)
        clean, dropped = fonts.sanitize_text(
            "\u266d \u266f \u266e \u0394 \u266a \u00b0", "chord", settings)
        assert "?" not in clean or dropped == ["\u266a"]
        if family in ("chordsheet-font", "BonaNova"):
            assert dropped == []
            assert "\u266d" in clean and "\u266a" in clean
        else:
            assert "b" in clean and "#" in clean
            assert "M" in clean or "\u0394" in clean
            assert "\u00b0" in clean


def test_bundled_bona_nova_uses_lining_figures():
    """Digits map to the lnum glyphs, not old-style ones."""
    from reportlab.pdfbase import pdfmetrics
    fonts._ensure_bundled()
    face = pdfmetrics.getFont("BonaNova-Bold").face
    assert face.charToGlyph[ord("1")] == 1458


def test_missing_text_glyphs_fall_back_to_another_bundled_face():
    text = "ab \u03b1\u044f\u20ac\u266f\u2022 cd"
    assert fonts.sanitize_text(text, "lyrics") == (text, [])
    runs = fonts.split_faces(text, "lyrics")
    assert "".join(run for run, _ in runs) == text
    assert [face for _, face in runs] == [
        "PatrickHand", "BonaNova", "PatrickHand"]
    assert fonts.split_faces("\u03b1", "headline")[0][1] == "BonaNova-Bold"
    assert fonts.text_width(text, "lyrics", 10) == pytest.approx(sum(
        fonts.text_width(ch, "lyrics", 10) for ch in text))
    assert fonts.sanitize_text("\U0001f600", "lyrics")[0] == "?"
    # titles are drawn from parts (small caps): those split too
    runs, _ = fonts.place_runs("", [("\u03a9x", 1.0, 0.0, 0.0, None)],
                              "headline", 10)
    assert [run[1] for run in runs] == ["BonaNova-Bold", "PatrickHand"]


def test_annotation_punctuation_and_measuring_what_is_drawn():
    text = "don\u2019t \u2013 \u2192"
    assert fonts.sanitize_text(text, "chord") == (text, [])
    assert {face for _, face in fonts.split_faces(text, "chord")} == {
        "chordsheet-font", "BonaNova"}
    # replaced characters are measured as their replacement
    assert fonts.text_width("\U0001f600", "section", 10) == fonts.text_width(
        "?", "section", 10)
