"""Tests for the shared compile pipeline and pure render helpers."""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

import pytest

import chordc
from chordc import Settings, check_layout
from chordc.chord import parse_chord
from chordc.cli import (_build_parser, _options_from_args, _settings_from_args,
                        main)
from chordc.compile import (RenderOptions, compile_document,
                            compile_source, compile_sources, diagnostics)
from chordc.diagrams import get_diagram
from chordc.lyrics import parse_inline, parse_markdown
from chordc.parser import parse
from chordc.render_html import render_html_fragment, render_html_string
from chordc.render_pdf import render_pdf, render_pdf_bytes


def _texts(result):
    return [p.text for page in result.pages for p in page.prims
            if p.kind == "text"]


def test_compile_source_is_pure_and_carries_diagnostics():
    source = "C G\nxyz\n"
    lay1, result1 = compile_source(source, Settings())
    lay2, result2 = compile_source(source, Settings())
    assert lay1.title == lay2.title
    assert _texts(result1) == _texts(result2)
    assert diagnostics(result1) == diagnostics(result2)
    warning = diagnostics(result1)[0]
    assert warning["line"] == 2
    assert warning["column"] == 1
    assert warning["message"] == "dropped unknown token 'xyz'"
    assert warning["severity"] == "warning"
    assert warning["code"] == "unknown_token"
    assert warning["range"] == {"line": 2, "col": 1, "end_line": 2,
                                "end_col": 4}


def test_compile_source_applies_options_like_the_cli():
    lay, result = compile_source(
        "---\ntitle: From file\n---\nC G",
        Settings(),
        RenderOptions(transpose=2, title="Override"),
    )
    assert lay.title == "Override"
    assert "D" in _texts(result)
    assert "A" in _texts(result)
    check_layout(result)


def test_compile_source_accepts_keyword_overrides_for_compatibility():
    _lay, result = compile_source("C", Settings(), transpose=-2)
    assert "Bb" in _texts(result)


def test_compile_document_matches_compile_source():
    source = "---\ntitle: Same\nkey: C\n---\n: Verse\nC Am F G"
    lay_a, result_a = compile_source(source, Settings(), transpose=1)
    lay_b, result_b = compile_document(parse(source), Settings(), transpose=1)
    assert lay_a.title == lay_b.title
    assert _texts(result_a) == _texts(result_b)


@pytest.mark.parametrize("value", [None, "", "Override"])
@pytest.mark.parametrize("one_page", [False, True])
def test_compile_entry_points_share_metadata_overrides(value, one_page):
    source = ("---\ntitle: Original\nartist: Artist\nkicker: Kicker\nurl: URL\n---\n"
              + "C G Am F\n" * 18)
    doc = parse(source)
    options = RenderOptions(title=value, artist=value, kicker=value, url=value,
                            one_page=one_page)
    lay_a, result_a = compile_source(source, Settings(), options)
    lay_b, result_b = compile_document(doc, Settings(), options)
    assert result_a.metadata == result_b.metadata
    assert _texts(result_a) == _texts(result_b)
    assert diagnostics(result_a) == diagnostics(result_b)
    assert len(result_a.pages) == len(result_b.pages)
    assert lay_a.title == lay_b.title == ("Original" if value is None else value)
    assert result_b.metadata["artist"] == ("Artist" if value is None else value)
    assert result_b.metadata["kicker"] == ("Kicker" if value is None else value)
    assert result_b.metadata["url"] == ("URL" if value is None else value)
    assert (doc.title, doc.artist, doc.url) == ("Original", "Artist", "URL")
    assert doc.kicker == "Kicker"


def test_render_helpers_are_file_system_free():
    _lay, result = compile_source("C G Am F", Settings())
    fragment = render_html_fragment(result, Settings())
    document = render_html_string(result, Settings(), title="Test")
    assert fragment.startswith('<div class="chordc-doc"')
    assert "<svg" in fragment
    assert document.startswith("<!DOCTYPE html>")
    assert "<svg" in document
    assert render_pdf_bytes(result, Settings()).startswith(b"%PDF")


def test_pdf_metadata_uses_forscore_key_and_no_other_tags():
    source = ("---\ntitle: Song\nartist: Me\nkey: G\ncapo: 2\n"
              "tempo: 120\ntime: 4/4\n---\nC")
    for options, expected in (
            (RenderOptions(), "keysf:1, keymi:0"),
            (RenderOptions(transpose=2), "keysf:3, keymi:0"),
            (RenderOptions(capo_shapes=True), "keysf:1, keymi:0")):
        _lay, result = compile_source(source, Settings(), options)
        pdf = render_pdf_bytes(result, Settings(),
                               title=result.metadata["title"],
                               artist=result.metadata["artist"])
        assert f"/Keywords ({expected})".encode() in pdf
        assert b"/Subject" not in pdf
    minor = compile_source("---\nkey: Bb minor\n---\nBbm\n",
                           Settings())[1]
    assert b"/Keywords (keysf:-5, keymi:1)" in render_pdf_bytes(
        minor, Settings())
    shapes = compile_source("---\nkey: Bb minor\ncapo: 2\n---\nBbm\n",
                            Settings(), RenderOptions(capo_shapes=True))[1]
    assert b"/Keywords (keysf:-5, keymi:1)" in render_pdf_bytes(
        shapes, Settings())
    plain = compile_source("C G\n", Settings())[1]
    assert b"/Keywords" not in render_pdf_bytes(plain, Settings())


def test_render_pdf_still_writes_files(tmp_path: Path):
    result = compile_source("C G", Settings())[1]
    out = tmp_path / "out.pdf"
    assert render_pdf(result, str(out), Settings()) == str(out.resolve())
    assert out.read_bytes().startswith(b"%PDF")


# --------------------------------------------------------------------------
# 3.1 RenderOptions, CLI flags and front-matter precedence
# --------------------------------------------------------------------------


def test_render_options_is_exported_from_the_package():
    assert chordc.RenderOptions is RenderOptions


def test_render_options_validation_rejects_bad_values():
    with pytest.raises(ValueError, match="transpose"):
        compile_source("C", Settings(), RenderOptions(transpose=1.5))
    with pytest.raises(ValueError, match="invalid key"):
        compile_source("C", Settings(), RenderOptions(key="Q"))
    with pytest.raises(ValueError, match="invalid source key"):
        compile_source("C", Settings(), RenderOptions(source_key="NotAKey"))


def test_front_matter_fills_unset_options_and_explicit_options_win():
    source = ("---\ntitle: From file\nartist: File artist\nkey: C\n"
              "url: https://example.test\n---\nC")
    lay, result = compile_source(source, Settings())
    assert (lay.title, lay.artist, lay.url) == (
        "From file", "File artist", "https://example.test")
    assert result.metadata["key"] == "C"

    lay2, result2 = compile_source(
        source, Settings(), RenderOptions(title="CLI title", url="CLI url"))
    assert lay2.title == "CLI title"
    assert lay2.artist == "File artist"
    assert lay2.url == "CLI url"
    assert result2.metadata["key"] == "C"


def test_cli_settings_precedence(tmp_path: Path):
    pytest.importorskip("yaml")
    config = tmp_path / "chordc.yaml"
    config.write_text("paper: letter\nfont_size: S\nfooter: false\n", "utf-8")
    parser = _build_parser()

    args = parser.parse_args(["--config", str(config), "song.txt"])
    settings = _settings_from_args(args)
    assert (settings.paper, settings.font_size, settings.footer) == (
        "letter", "S", False)

    args = parser.parse_args(
        ["--config", str(config), "--paper", "a4", "--font-size", "M",
         "--no-footer", "song.txt"])
    settings = _settings_from_args(args)
    assert (settings.paper, settings.font_size, settings.footer) == (
        "a4", "M", False)


def test_cli_render_flags_override_config():
    parser = _build_parser()
    args = parser.parse_args([
        "--align", "center", "--section-style", "bold",
        "--note-reading", "german", "--note-writing", "german",
        "--diagram-dict", "none", "song.txt"])
    settings = _settings_from_args(args)
    assert settings.align == "center"
    assert settings.section_style == "bold"
    assert settings.note_reading == "german"
    assert settings.note_writing == "german"
    assert settings.diagram_dict == "none"


def test_cli_options_map_to_render_options():
    parser = _build_parser()
    args = parser.parse_args([
        "--transpose", "2", "--key", "D", "--source-key", "C",
        "--title", "T", "--artist", "A", "--one-page", "song.txt"])
    options = _options_from_args(args)
    assert options.transpose == 2
    assert options.key == "D"
    assert options.source_key == "C"
    assert options.title == "T"
    assert options.artist == "A"
    assert options.one_page is True
    assert options.show_diagrams is None


def test_cli_invalid_values_exit_with_code_2(tmp_path: Path, capsys):
    src = tmp_path / "song.txt"
    src.write_text("C", "utf-8")
    out = tmp_path / "song.pdf"

    assert main([str(src), "-o", str(out), "--bars-per-row", "0"]) == 2
    assert "--bars-per-row" in capsys.readouterr().err

    assert main([str(src), "-o", str(out), "--key", "Q"]) == 2
    assert "invalid key" in capsys.readouterr().err


# --------------------------------------------------------------------------
# 3.2 Front matter fields and unknown-key warnings
# --------------------------------------------------------------------------


def test_front_matter_fields_are_parsed_and_exposed_as_metadata():
    source = ("---\ntitle: Song\nartist: Artist\nkicker: New Single\n"
              "key: G\ncapo: 2\ntempo: 96\ntime: 3/4\n---\nC")
    lay, result = compile_source(source, Settings())
    assert (lay.title, lay.artist, lay.kicker, lay.capo) == (
        "Song", "Artist", "New Single", 2)
    assert result.metadata["kicker"] == "New Single"
    assert result.metadata["key"] == "G"
    assert result.metadata["tempo"] == "96"
    assert result.metadata["time_signature"] == "3/4"
    assert result.metadata["capo"] == 2
    overridden, _ = compile_source(
        source, Settings(), RenderOptions(kicker="Override"))
    assert overridden.kicker == "Override"


def test_unknown_front_matter_field_warns_with_location():
    source = "---\ntitle: Song\n  bogus: value\n---\nC"
    _lay, result = compile_source(source, Settings())
    warning = next(w for w in result.warnings
                   if "unknown front matter field" in w.message)
    assert (warning.line, warning.col) == (3, 3)
    assert "bogus" in warning.message


def test_bad_capo_warns_and_is_ignored():
    for value, message in (("two", "invalid capo"), ("-1", "negative")):
        source = f"---\ncapo: {value}\n---\nC"
        lay, result = compile_source(source, Settings())
        warning = next(w for w in result.warnings if message in w.message)
        assert (warning.line, warning.col) == (2, 1)
        assert lay.capo is None


def test_malformed_front_matter_line_warns():
    source = "---\ntitle: Song\nnot a field\n---\nC"
    _lay, result = compile_source(source, Settings())
    warning = next(w for w in result.warnings
                   if "malformed front matter" in w.message)
    assert (warning.line, warning.col) == (3, 1)


# --------------------------------------------------------------------------
# 3.3 CLI basics: default output, stdin/stdout, JSON warnings, exit codes
# --------------------------------------------------------------------------


def test_cli_default_output_is_next_to_the_input(tmp_path: Path):
    src = tmp_path / "song.txt"
    src.write_text("C G", "utf-8")
    assert main([str(src)]) == 0
    assert (tmp_path / "song.pdf").read_bytes().startswith(b"%PDF")


def test_cli_reads_stdin_and_defaults_to_out_pdf(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "stdin", io.StringIO("C G"))
    assert main(["-"]) == 0
    assert (tmp_path / "out.pdf").read_bytes().startswith(b"%PDF")


def test_cli_dash_output_writes_a_clean_pdf_to_stdout(
        tmp_path: Path, capsysbinary):
    src = tmp_path / "song.txt"
    src.write_text("C G\nxyz\n", "utf-8")
    assert main([str(src), "-o", "-"]) == 0
    captured = capsysbinary.readouterr()
    assert captured.out.startswith(b"%PDF")
    assert b"warning:" in captured.err
    assert b"wrote -" in captured.err


def test_cli_version_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "chordc " in capsys.readouterr().out


def test_cli_quiet_suppresses_warnings(tmp_path: Path, capsys):
    src = tmp_path / "song.txt"
    src.write_text("C G\nxyz\n", "utf-8")
    assert main([str(src), "-o", str(tmp_path / "x.pdf"), "--quiet"]) == 0
    assert capsys.readouterr().err == ""


def test_cli_warnings_json_goes_to_stdout(tmp_path: Path, capsys):
    src = tmp_path / "song.txt"
    src.write_text("C G\nxyz\n", "utf-8")
    assert main([str(src), "-o", str(tmp_path / "x.pdf"),
                 "--warnings-json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data and data[0]["line"] == 2
    assert data[0]["severity"] == "warning"
    assert "xyz" in data[0]["message"]


def test_cli_warnings_json_moves_to_stderr_when_pdf_is_on_stdout(
        tmp_path: Path, capsysbinary):
    src = tmp_path / "song.txt"
    src.write_text("C G\nxyz\n", "utf-8")
    assert main([str(src), "-o", "-", "--warnings-json"]) == 0
    captured = capsysbinary.readouterr()
    assert captured.out.startswith(b"%PDF")
    data = json.loads(captured.err.decode("utf-8").splitlines()[0])
    assert data[0]["line"] == 2


def test_cli_missing_input_exits_one(tmp_path: Path, capsys):
    assert main([str(tmp_path / "missing.txt")]) == 1
    assert "error:" in capsys.readouterr().err


# --------------------------------------------------------------------------
# 3.4 chordc lint
# --------------------------------------------------------------------------


def test_lint_clean_file_is_silent_and_succeeds(tmp_path: Path, capsys):
    src = tmp_path / "clean.txt"
    src.write_text(": Verse\nC G Am F\n", "utf-8")
    assert main(["lint", str(src)]) == 0
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


def test_lint_reports_file_line_and_column(tmp_path: Path, capsys):
    src = tmp_path / "dirty.txt"
    src.write_text("C G\nxyz\n", "utf-8")
    assert main(["lint", str(src)]) == 1
    out = capsys.readouterr().out
    assert f"{src}:2:1: dropped unknown token 'xyz'" in out


def test_lint_quiet_only_sets_the_exit_status(tmp_path: Path, capsys):
    src = tmp_path / "dirty.txt"
    src.write_text("C G\nxyz\n", "utf-8")
    assert main(["lint", str(src), "--quiet"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


def test_lint_warnings_json_includes_the_file(tmp_path: Path, capsys):
    src = tmp_path / "dirty.txt"
    src.write_text("C G\nxyz\n", "utf-8")
    assert main(["lint", str(src), "--warnings-json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data[0]["file"] == str(src)
    assert (data[0]["line"], data[0]["column"]) == (2, 1)
    assert data[0]["severity"] == "warning"


def test_lint_reads_stdin_and_checks_every_file(tmp_path: Path, capsys,
                                                monkeypatch):
    clean = tmp_path / "clean.txt"
    clean.write_text("C G\n", "utf-8")
    dirty = tmp_path / "dirty.txt"
    dirty.write_text("xyz\n", "utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO("C\nnope\n"))
    assert main(["lint", str(clean), "-", str(dirty)]) == 1
    out = capsys.readouterr().out
    assert "<stdin>:2:1:" in out
    assert f"{dirty}:1:1:" in out
    assert str(clean) not in out


def test_lint_missing_file_exits_one(tmp_path: Path, capsys):
    assert main(["lint", str(tmp_path / "missing.txt")]) == 1
    assert "error:" in capsys.readouterr().err


# --------------------------------------------------------------------------
# 3.5 chordc watch
# --------------------------------------------------------------------------


def test_watch_once_compiles_the_file(tmp_path: Path, capsys):
    src = tmp_path / "song.txt"
    src.write_text("C G", "utf-8")
    out = tmp_path / "song.pdf"
    assert main(["watch", str(src), "--once"]) == 0
    assert out.read_bytes().startswith(b"%PDF")
    assert "wrote" in capsys.readouterr().out


def test_watch_recompiles_when_the_file_changes(tmp_path: Path, capsys,
                                                monkeypatch):
    src = tmp_path / "song.txt"
    src.write_text("C", "utf-8")
    out = tmp_path / "song.pdf"
    sleeps = []

    def fake_sleep(_seconds):
        if not sleeps:
            sleeps.append(1)
            src.write_text("D E", "utf-8")
            stamp = os.stat(src).st_mtime_ns + 1_000_000_000
            os.utime(src, ns=(stamp, stamp))
        else:
            raise KeyboardInterrupt

    monkeypatch.setattr("chordc.cli.time.sleep", fake_sleep)
    assert main(["watch", str(src), "-o", str(out)]) == 0
    assert capsys.readouterr().out.count("wrote") == 2
    assert out.read_bytes().startswith(b"%PDF")


def test_watch_rejects_bad_interval_and_missing_files(tmp_path: Path, capsys):
    src = tmp_path / "song.txt"
    src.write_text("C", "utf-8")
    assert main(["watch", str(src), "--interval", "0"]) == 2
    assert "interval" in capsys.readouterr().err
    assert main(["watch", str(tmp_path / "missing.txt"), "--once"]) == 1
    assert "error:" in capsys.readouterr().err


# --------------------------------------------------------------------------
# 3.6 Source transposition and chordc transpose
# --------------------------------------------------------------------------


def test_transpose_source_shifts_chords_and_front_matter_key():
    from chordc.transpose import transpose_source

    source = "---\ntitle: Song\nkey: C\n---\nC G Am F\n"
    assert transpose_source(source, 2) == (
        "---\ntitle: Song\nkey: D\n---\nD A Bm G\n")


def test_transpose_source_leaves_comments_quotes_and_navigation():
    from chordc.transpose import transpose_source

    source = ('C G  # keep C\nD.C. al coda\n"C G" C\n'
              '- lyric A and [D] marker\n')
    assert transpose_source(source, 2) == (
        'D A  # keep C\nD.C. al coda\n"C G" D\n'
        '- lyric A and [E] marker\n')


def test_transpose_source_round_trips_every_example(tmp_path: Path):
    from chordc.transpose import transpose_source

    for src in sorted(Path("examples").glob("*.txt")):
        source = src.read_text("utf-8")
        shifted = transpose_source(source, 2)
        assert transpose_source(shifted, -2) == source, src.name


def test_transpose_source_preserves_line_endings():
    from chordc.transpose import transpose_source

    assert transpose_source("C\r\nG\r\n", 2) == "D\r\nA\r\n"


@pytest.mark.parametrize(("source", "expected"), [
    ("<C G", "<D A"),
    ("<<C_G", "<<D_A"),
    ("[C]", "[D]"),
    ("C # [C]", "D # [C]"),
    ('"[C]" C # [G]', '"[C]" D # [G]'),
    ("<- label [C] # [G]", "<- label [D] # [G]"),
    ("< C G", "< C G"),
])
def test_transpose_preserves_pushes_floats_and_comments(source, expected):
    from chordc.transpose import transpose_source
    assert transpose_source(source, 2) == expected


def test_transpose_key_and_shift_match_pdf_and_preview():
    from chordc import api
    from chordc.transpose import transpose_source
    source = "---\nkey: C\n---\nC G\n"
    shifted = transpose_source(source, 2, key="D")
    assert shifted.endswith("E B\n")
    _, pdf_result = compile_source(source, Settings(), transpose=2, key="D")
    _, text_result = compile_source(shifted, Settings())
    chords = lambda result: [p.text for page in result.pages for p in page.prims
                             if p.kind == "text" and p.font == "chord"]
    assert chords(pdf_result) == chords(text_result) == ["E", "B"]
    preview = api.transpose_preview(source, by=2, key="D")
    assert preview["text"] == shifted
    assert [chord["to"] for chord in preview["chords"]] == ["E", "B"]


def test_cli_transpose_prints_to_stdout_and_writes_files(tmp_path: Path,
                                                        capsys):
    src = tmp_path / "song.txt"
    src.write_text("---\nkey: C\n---\nC G Am F\n", "utf-8")
    assert main(["transpose", str(src), "--by", "2"]) == 0
    assert capsys.readouterr().out == "---\nkey: D\n---\nD A Bm G\n"

    out = tmp_path / "up.txt"
    assert main(["transpose", str(src), "--key", "D", "-o", str(out)]) == 0
    assert out.read_text("utf-8") == "---\nkey: D\n---\nD A Bm G\n"
    assert "wrote" in capsys.readouterr().out


def test_cli_transpose_requires_a_shift_and_handles_errors(tmp_path: Path,
                                                           capsys):
    src = tmp_path / "song.txt"
    src.write_text("C", "utf-8")
    assert main(["transpose", str(src)]) == 2
    assert "--by" in capsys.readouterr().err
    assert main(["transpose", str(tmp_path / "missing.txt"), "--by", "2"]) == 1
    assert "error:" in capsys.readouterr().err


# --------------------------------------------------------------------------
# 3.7 Output spelling and chord-style options
# --------------------------------------------------------------------------


def _chord_texts(result):
    return [p.text for page in result.pages for p in page.prims
            if p.kind == "text" and p.font == "chord"]


def test_spelling_option_forces_sharps_or_flats():
    sharps = compile_source("F", Settings(),
                            RenderOptions(transpose=1, spelling="sharps"))[1]
    flats = compile_source("F", Settings(),
                           RenderOptions(transpose=1, spelling="flats"))[1]
    assert _chord_texts(sharps) == ["F#"]
    assert _chord_texts(flats) == ["Gb"]

    # without a transpose, explicit spelling still respells the source
    flat_chart = compile_source(
        "F# Bb", Settings(), RenderOptions(spelling="flats"))[1]
    sharp_chart = compile_source(
        "F# Bb", Settings(), RenderOptions(spelling="sharps"))[1]
    assert _chord_texts(flat_chart) == ["Gb", "Bb"]
    assert _chord_texts(sharp_chart) == ["F#", "A#"]


def test_settings_spelling_is_used_unless_render_options_override_it():
    auto = compile_source("F", Settings(spelling="flats"),
                          RenderOptions(transpose=1))[1]
    forced = compile_source("F", Settings(spelling="flats"),
                            RenderOptions(transpose=1, spelling="sharps"))[1]
    assert _chord_texts(auto) == ["Gb"]
    assert _chord_texts(forced) == ["F#"]


def test_invalid_spelling_is_rejected():
    with pytest.raises(ValueError, match="spelling"):
        compile_source("C", Settings(), RenderOptions(spelling="sideways"))


def test_chord_style_options_change_the_written_suffix():
    settings = Settings(maj7_style="triangle", minor_style="dash",
                        dim_style="circle")
    _lay, result = compile_source("Cmaj7 Cm Cdim", settings)
    # the text stays readable; the parts carry the composed glyph
    assert _chord_texts(result) == ["C\u25b3", "C-", "C\u00b0"]

    _lay, result = compile_source("Cm7b5", Settings(hdim_style="circle"))
    assert _chord_texts(result) == ["C\u00f87"]        # keeps the 7 (7.5)


def test_key_line_rebases_nashville_numbers_and_prints_a_margin_label():
    src = "[E]\nA B7\n[A]\nE7 A\n"
    _lay, result = compile_source(src, Settings(), nns=True)
    assert _chord_texts(result) == ["4", "57", "57", "1"]
    labels = [p.text for pg in result.pages for p in pg.prims
              if p.kind == "text" and p.text in ("[E]", "[A]")]
    assert labels == ["[E]", "[A]"]
    assert not any("key" in w.message for w in result.warnings)
    _lay, result = compile_source("A B7", Settings(), nns=True)
    assert any("need a key" in w.message for w in result.warnings)


def test_nashville_quality_is_a_spaced_superscript():
    _lay, result = compile_source("---\nkey: C\n---\nG7 Dm7", Settings(), nns=True)
    parts = [p.parts for pg in result.pages for p in pg.prims
             if p.meta.get("role") == "chord"]
    assert [p[0] for p in parts[0]] == ["5", " ", "\ue197"]
    assert [p[0] for p in parts[1]] == ["2", "m", " ", "\ue197"]
    assert {p[1:3] for p in parts[0] + parts[1]} == {(1.0, 0.0)}


def test_cli_spelling_and_style_flags():
    parser = _build_parser()
    args = parser.parse_args([
        "--flats", "--maj7-style", "triangle", "--minor-style", "dash",
        "--dim-style", "circle", "--hdim-style", "circle", "song.txt"])
    settings = _settings_from_args(args)
    assert settings.spelling == "flats"
    assert settings.maj7_style == "triangle"
    assert settings.minor_style == "dash"
    assert settings.dim_style == "circle"
    assert settings.hdim_style == "circle"


# --------------------------------------------------------------------------
# 3.8 Capo
# --------------------------------------------------------------------------

CAPO_SRC = "---\ntitle: Capo Song\nkey: D\ncapo: 2\n---\nD A Bm G\n"


def test_capo_is_reported_in_the_footer_and_metadata():
    _lay, result = compile_source(CAPO_SRC, Settings())
    check_layout(result)
    assert result.metadata["capo"] == 2
    footers = [p.text for page in result.pages for p in page.prims
               if p.meta.get("role") == "footer_url"]
    assert "Capo 2" in footers
    assert _chord_texts(result) == ["D", "A", "Bm", "G"]


def test_capo_shapes_transpose_the_written_chords_down():
    _lay, result = compile_source(
        CAPO_SRC, Settings(), RenderOptions(capo_shapes=True))
    check_layout(result)
    assert result.metadata["key"] == "D"
    assert result.metadata["capo"] == 2
    assert _chord_texts(result) == ["C", "G", "Am", "F"]


def test_cli_capo_shapes_flag():
    parser = _build_parser()
    args = parser.parse_args(["--capo-shapes", "song.txt"])
    assert _options_from_args(args).capo_shapes is True
    assert _options_from_args(parser.parse_args(["song.txt"])).capo_shapes is False


# --------------------------------------------------------------------------
# 4.1 Colours
# --------------------------------------------------------------------------


def _chord_colors(result):
    return [p.color for page in result.pages for p in page.prims
            if p.kind == "text" and p.meta.get("role") == "chord"]


def test_palette_colours_one_shot_and_permanent():
    from chordc.config import PALETTE

    _lay, result = compile_source("p1 C G\nP2 A B\nP0 C", Settings())
    default = Settings().font_color
    assert _chord_colors(result) == [
        PALETTE[1], default, PALETTE[2], PALETTE[2], default]


def test_hex_and_named_colours():
    _lay, result = compile_source(
        "P1 #f53497 C\np2 red D\nP3 yellowgreen E", Settings())
    assert _chord_colors(result) == ["#f53497", "red", "yellowgreen"]
    assert not any("out of scope" in w.message for w in result.warnings)
    assert not any("yellowgreen" in w.message for w in result.warnings)


def test_colour_palette_can_be_disabled():
    _lay, result = compile_source("P1 C", Settings(color_palette=False))
    assert _chord_colors(result) == [Settings().font_color]


# --------------------------------------------------------------------------
# 4.2 Nashville numbers
# --------------------------------------------------------------------------


def _chord_texts(result):
    return [p.text for page in result.pages for p in page.prims
            if p.kind == "text" and p.meta.get("role") == "chord"]


def test_nashville_numbers_are_relative_to_the_declared_key():
    source = "---\nkey: C\n---\nC Dm Em F G Am\n"
    _lay, result = compile_source(source, Settings(), nns=True)
    assert _chord_texts(result) == ["1", "2m", "3m", "4", "5", "6m"]
    assert not result.warnings
    assert check_layout(result)


def test_nashville_roman_numerals_and_minor_styles():
    source = "---\nkey: C\n---\nC Dm Em F G Am Bdim\n"
    _lay, roman = compile_source(
        source, Settings(nns_numerals="roman", nns_minor="lower"), nns=True)
    assert _chord_texts(roman) == [
        "I", "ii", "iii", "IV", "V", "vi", "vii\u00b0"]
    _lay, upper = compile_source(
        source, Settings(nns_numerals="roman", nns_minor="m"), nns=True)
    assert _chord_texts(upper) == [
        "I", "IIm", "IIIm", "IV", "V", "VIm", "vii\u00b0"]
    _lay, dash = compile_source(
        "---\nkey: C\n---\nCm Cm7 C", Settings(nns_minor="dash"), nns=True)
    assert _chord_texts(dash) == ["1-", "1-7", "1"]


def test_nashville_accidentals_follow_the_chord_spelling():
    _lay, result = compile_source(
        "---\nkey: C\n---\nDb Eb F# Bb C#", Settings(), nns=True)
    assert _chord_texts(result) == ["b2", "b3", "#4", "b7", "#1"]


def test_nashville_slash_basses_and_quality_markers():
    _lay, result = compile_source(
        "---\nkey: C\n---\nC/G Am/E C/Bb Bdim Bdim7 Bm7b5",
        Settings(), nns=True)
    assert _chord_texts(result) == [
        "1/5", "6m/3", "1/b7", "7\u00b0", "7\u00b07", "7\u00f87"]


def test_nashville_blank_optional_and_nc_chords():
    _lay, result = compile_source(
        "---\nkey: C\n---\nNC C? */E", Settings(), nns=True)
    assert _chord_texts(result) == ["N.C.", "(1)", "/3"]


def test_nashville_is_relative_to_key_option_not_source_key():
    source = "---\nkey: C\n---\nC G\n"
    _lay, transposed = compile_source(
        source, Settings(), nns=True, key="D")
    assert _chord_texts(transposed) == ["1", "5"]
    _lay, target = compile_source("C G", Settings(), nns=True, key="G")
    assert _chord_texts(target) == ["4", "1"]


def test_nashville_without_a_key_assumes_c():
    _lay, result = compile_source("C G", Settings(), nns=True)
    assert _chord_texts(result) == ["1", "5"]


def test_cli_nns_flag_is_quiet_and_writes_a_pdf(tmp_path, capsys):
    src = tmp_path / "song.txt"
    src.write_text("---\nkey: G\n---\nG C D\n", encoding="utf-8")
    out = tmp_path / "song.pdf"
    assert main([str(src), "-o", str(out), "--nns"]) == 0
    assert out.exists()
    assert capsys.readouterr().err == ""


# --------------------------------------------------------------------------
# 4.3 Multi-file compilation
# --------------------------------------------------------------------------


def test_compile_sources_combines_pages_and_renumbers_footers():
    first = "---\ntitle: Alpha\nkey: C\n---\nC G Am F\n"
    second = "---\ntitle: Beta\nkey: G\n---\nG D Em C\n"
    _lay, result = compile_sources([first, second], Settings())
    assert len(result.pages) == 2
    assert [p.text for page in result.pages for p in page.prims
            if p.meta.get("role") == "title"] == ["Alpha", "Beta"]
    assert [p.text for page in result.pages for p in page.prims
            if p.meta.get("role") == "footer_page"] == [
        "page 1 of 2", "page 2 of 2"]
    assert sorted({row.page for row in result.rows}) == [0, 1]
    assert check_layout(result)


def test_compile_sources_tags_warnings_with_the_source_file():
    first = "C G\n"
    second = "G D\nxyz\n"
    _lay, result = compile_sources(
        [first, second], Settings(), labels=["a.txt", "b.txt"])
    assert [(w.file, w.line, w.col) for w in result.warnings] == [
        ("b.txt", 2, 1)]
    assert diagnostics(result)[0]["file"] == "b.txt"


def test_cli_compiles_multiple_inputs_into_one_book(tmp_path, capsys):
    first = tmp_path / "a.txt"
    first.write_text("---\ntitle: Alpha\nkey: C\n---\nC G\n", "utf-8")
    second = tmp_path / "b.txt"
    second.write_text("---\ntitle: Beta\nkey: G\n---\nG D\n", "utf-8")
    out = tmp_path / "book.pdf"
    assert main([str(first), str(second), "-o", str(out)]) == 0
    assert out.read_bytes().startswith(b"%PDF")
    assert "wrote" in capsys.readouterr().out


def test_cli_multiple_inputs_default_to_book_pdf(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first = tmp_path / "a.txt"
    first.write_text("C G\n", "utf-8")
    second = tmp_path / "b.txt"
    second.write_text("G D\n", "utf-8")
    assert main([str(first), str(second)]) == 0
    assert (tmp_path / "book.pdf").read_bytes().startswith(b"%PDF")


def test_cli_multi_file_warnings_identify_the_file(tmp_path, capsys):
    first = tmp_path / "a.txt"
    first.write_text("C G\n", "utf-8")
    second = tmp_path / "b.txt"
    second.write_text("G D\nxyz\n", "utf-8")
    out = tmp_path / "book.pdf"
    assert main([str(first), str(second), "-o", str(out),
                 "--warnings-json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["file"] == str(second)
    assert data[0]["line"] == 2


def test_cli_multi_file_text_warnings_include_file_and_position(
        tmp_path, capsys):
    first = tmp_path / "a.txt"
    first.write_text("C G\n", "utf-8")
    second = tmp_path / "b.txt"
    second.write_text("G D\nxyz\n", "utf-8")
    assert main([str(first), str(second), "-o",
                 str(tmp_path / "book.pdf")]) == 0
    assert f"{second}:2:1" in capsys.readouterr().err


def test_cli_rejects_stdin_mixed_with_files(tmp_path, capsys):
    src = tmp_path / "a.txt"
    src.write_text("C G\n", "utf-8")
    assert main(["-", str(src)]) == 2
    assert "stdin" in capsys.readouterr().err


def test_cli_multi_file_missing_input_writes_nothing(tmp_path, capsys):
    first = tmp_path / "a.txt"
    first.write_text("C G\n", "utf-8")
    out = tmp_path / "book.pdf"
    assert main([str(first), str(tmp_path / "missing.txt"),
                 "-o", str(out)]) == 1
    assert not out.exists()
    assert "error:" in capsys.readouterr().err


# --------------------------------------------------------------------------
# 4.4 Lyrics page
# --------------------------------------------------------------------------


def test_lyrics_markdown_parser_recognises_the_subset():
    blocks = parse_markdown(
        "# One\n\n**bold** and *italic* ***both***\n\n---\n\n"
        "> quote\n\n+\n\n#### Four")
    assert [(b.kind, b.level) for b in blocks] == [
        ("heading", 1), ("blank", 0), ("para", 0), ("blank", 0),
        ("rule", 0), ("blank", 0), ("quote", 0), ("blank", 0),
        ("break", 0), ("blank", 0), ("heading", 4)]
    assert parse_inline("a **b** c *d* ***e***") == [
        ("a ", "regular"), ("b", "bold"), (" c ", "regular"),
        ("d", "italic"), (" ", "regular"), ("e", "bolditalic")]


def test_lyrics_page_is_appended_with_inline_styles():
    source = "---\ntitle: Demo\nkey: C\n---\nC G Am F\n"
    _lay, result = compile_source(
        source, Settings(),
        lyrics="# Chorus\n\nSing **loud** and *soft*.")
    assert len(result.pages) == 2
    footers = [p.text for page in result.pages for p in page.prims
               if p.meta.get("role") == "footer_page"]
    assert footers == ["page 1 of 2", "page 2 of 2"]
    spans = [(p.text, p.font) for page in result.pages for p in page.prims
             if p.meta.get("role") == "lyrics"]
    assert ("Chorus", "lyrics_bold") in spans
    assert ("loud", "lyrics_bold") in spans
    assert ("soft", "lyrics_italic") in spans
    assert check_layout(result)


def test_page_numbers_modes_and_footer_switch():
    source = "---\ntitle: Demo\nkey: C\n---\nC G Am F\n"
    expected = {"1": "1", "1/3": "page 1 of 1", "off": None}
    for mode, label in expected.items():
        _lay, result = compile_source(source, Settings(page_numbers=mode))
        found = [p.text for page in result.pages for p in page.prims
                 if p.meta.get("role") == "footer_page"]
        assert found == ([] if label is None else [label]), mode
    _lay, no_footer = compile_source(source, Settings(footer=False))
    roles = {p.meta.get("role") for page in no_footer.pages
             for p in page.prims}
    assert not ({"footer_page", "footer_url", "footer_date"} & roles)


def test_page_numbers_count_lyrics_and_book_pages():
    source = "---\ntitle: Demo\nkey: C\n---\nC G Am F\n"
    _lay, lyrics = compile_source(
        source, Settings(page_numbers="1/3"), lyrics="# Chorus")
    assert [p.text for page in lyrics.pages for p in page.prims
            if p.meta.get("role") == "footer_page"] == ["page 1 of 2", "page 2 of 2"]
    _lay, book = compile_sources(
        [source, source], Settings(page_numbers="1/3"))
    assert [p.text for page in book.pages for p in page.prims
            if p.meta.get("role") == "footer_page"] == ["page 1 of 2", "page 2 of 2"]


def test_lyrics_page_break_rule_and_blockquote():
    _lay, result = compile_source(
        "C", Settings(),
        lyrics="First\n\n---\n\n> Quote\n\n+\n\nSecond")
    assert len(result.pages) == 3
    roles = [p.meta.get("role") for page in result.pages for p in page.prims]
    assert "lyrics_rule" in roles
    assert "lyrics_quote" in roles
    page_two = [p.text for p in result.pages[1].prims
                if p.meta.get("role") == "lyrics"]
    page_three = [p.text for p in result.pages[2].prims
                  if p.meta.get("role") == "lyrics"]
    assert page_two == ["First", "Quote"]
    assert page_three == ["Second"]
    assert check_layout(result)


def test_lyrics_font_is_auto_scaled_and_fixed_size_is_honoured():
    _lay, short = compile_source("C", Settings(), lyrics="Short line.")
    short_sizes = {p.size for page in short.pages for p in page.prims
                   if p.meta.get("role") == "lyrics"}
    long_text = "\n\n".join(
        f"Paragraph {i} with enough words to wrap across the page."
        for i in range(120))
    _lay, long_result = compile_source("C", Settings(), lyrics=long_text)
    long_sizes = {p.size for page in long_result.pages for p in page.prims
                  if p.meta.get("role") == "lyrics"}
    assert len(long_result.pages) > 1
    assert max(short_sizes) > max(long_sizes)
    _lay, fixed = compile_source(
        "C", Settings(lyrics_font_size=13.5), lyrics="Fixed size.")
    assert {p.size for page in fixed.pages for p in page.prims
            if p.meta.get("role") == "lyrics"} == {13.5}


def test_lyrics_from_front_matter_and_unsupported_glyph_warning():
    source = "---\ntitle: Soft\nlyrics: *la la*\n---\nC\n"
    _lay, result = compile_source(source, Settings())
    assert len(result.pages) == 2
    spans = [p.text for page in result.pages for p in page.prims
             if p.meta.get("role") == "lyrics"]
    assert spans == ["la la"]
    _lay, bad = compile_source("C", Settings(), lyrics="# T\n\n\U0001F600")
    assert [(w.line, w.col) for w in bad.warnings] == [(3, 1)]
    assert "unsupported character" in bad.warnings[0].message


def test_multi_file_book_appends_lyrics_only_once():
    first = "---\ntitle: Alpha\n---\nC G\n"
    second = "---\ntitle: Beta\n---\nG D\n"
    _lay, result = compile_sources(
        [first, second], Settings(), lyrics="# Solo\n\nShared lyrics.")
    texts = [p.text for page in result.pages for p in page.prims
             if p.meta.get("role") == "lyrics"]
    assert texts.count("Solo") == 1
    assert texts.count("Shared lyrics.") == 1
    assert len(result.pages) == 3
    assert check_layout(result)


def test_cli_lyrics_flag_and_stdin_conflict(tmp_path, capsys):
    chart = tmp_path / "a.txt"
    chart.write_text("C G\n", "utf-8")
    lyrics = tmp_path / "words.md"
    lyrics.write_text("# Words\n\nLa la.\n", "utf-8")
    out = tmp_path / "out.pdf"
    assert main([str(chart), "--lyrics", str(lyrics),
                 "-o", str(out)]) == 0
    assert out.read_bytes().startswith(b"%PDF")
    assert main(["-", "--lyrics", "-"]) == 2
    assert "stdin" in capsys.readouterr().err
    assert main([str(chart), "--lyrics", str(tmp_path / "missing.md"),
                 "-o", str(out)]) == 1
    assert "error:" in capsys.readouterr().err


def _diagram_prims(result):
    return [p for page in result.pages for p in page.prims
            if p.meta.get("role") == "diagram"]


def _nut_lines(result):
    return [p for p in _diagram_prims(result)
            if p.kind == "line" and p.line_width > 1.0]


def test_inline_diagrams_are_drawn_and_reserve_vertical_space():
    _lay, plain = compile_source("C G\n", Settings())
    _lay, diagrams = compile_source(".. C G\n", Settings())
    assert _diagram_prims(plain) == []
    assert _diagram_prims(diagrams)
    plain_h = plain.rows[0].bottom - plain.rows[0].top
    diagram_h = diagrams.rows[0].bottom - diagrams.rows[0].top
    assert diagram_h > plain_h + 20.0
    assert check_layout(diagrams)


def test_trailing_dot_shows_only_that_chords_diagram():
    _lay, result = compile_source("C. G\n", Settings())
    prims = _diagram_prims(result)
    assert prims
    assert max(p.x for p in prims) < 200.0
    assert check_layout(result)


def test_split_bar_parts_each_get_a_diagram():
    _lay, result = compile_source(".. C_G\n", Settings())
    nuts = _nut_lines(result)
    assert len(nuts) == 2
    assert len({round(p.x) for p in nuts}) == 2
    assert check_layout(result)


def test_diagram_definitions_win_and_dictionaries_set_string_count():
    custom = parse("// C 8x8898\n")
    builtin = parse("")
    assert get_diagram(custom, Settings(), parse_chord("C")).frets == "8x8898"
    assert get_diagram(builtin, Settings(), parse_chord("C")).frets == "x32010"
    for dictionary in ("ukulele", "mandolin"):
        _lay, result = compile_source(
            ".. C G\n", Settings(diagram_dict=dictionary))
        assert {p.meta["diagram_strings"]
                for p in _diagram_prims(result)} == {4}
    _lay, uuid = compile_source(".. C G\n", Settings(show_diagrams=False))
    assert _diagram_prims(uuid) == []
    assert check_layout(uuid)


def _diagram_texts(result, role="diagram"):
    return [p.text for page in result.pages for p in page.prims
            if p.kind == "text" and p.meta.get("role") == role]


def test_diagram_lines_draw_rows_and_triple_slash_only_defines():
    from chordc.parser import DiagramLine

    doc = parse("/// C x32010\n// G C' x35553x12341\n")
    rows = [b for b in doc.blocks if isinstance(b, DiagramLine)]
    assert [name for name, _d in rows[0].entries] == ["G", "C'"]
    _lay, defined = compile_source("/// C x32010\nC G\n", Settings())
    assert _diagram_prims(defined) == []
    source = "// C G D A E Am\n// C' x35553x12341 Zz\n"
    _lay, result = compile_source(source, Settings())
    titles = _diagram_texts(result, "diagram_title")
    assert titles == ["C", "G", "D", "A", "E", "Am", "C'"]   # Zz: unknown
    title_ys = sorted({round(p.y) for p in result.pages[0].prims
                       if p.meta.get("role") == "diagram_title"})
    assert len(title_ys) == 3                  # 5 per row, then wrap
    assert check_layout(result)


def test_diagram_definitions_apply_from_their_line():
    doc = parse("C\n//// C 8x8898\nC\n///// C x3555x\nC\n")
    c = parse_chord("C")
    assert get_diagram(doc, Settings(), c, 1).frets == "x32010"
    assert get_diagram(doc, Settings(), c, 3).frets == "8x8898"
    assert get_diagram(doc, Settings(), c, 5).frets == "x3555x"
    chart = parse("C\n/// C 8x8898\n")
    assert get_diagram(chart, Settings(), c, 1).frets == "8x8898"


def test_diagram_shapes_accept_hex_uppercase_and_fingering_marks():
    doc = parse("/// A9 ACCxxx G7 35343xt4132x B 355XXX\n")
    assert doc.diagrams["A9"][0].frets == "ACCxxx"
    assert doc.diagrams["G7"][0].fingering == "t4132x"
    assert doc.diagrams["B"][0].frets == "355XXX"
    _lay, result = compile_source("// G7 35343xt4132x\n", Settings())
    texts = _diagram_texts(result)
    assert "T" in texts and "X" in texts and "III" in texts
    assert "t" not in texts


def test_unknown_chords_have_no_diagram():
    for name in ("F#7/C#", "E7#9", "D7sus4"):
        assert get_diagram(parse(""), Settings(), parse_chord(name)) is None


def test_voicing_marks_select_the_marked_definition():
    doc = parse("// D' x57775x12341\nD'._F#7/C#. D_B7.\n")
    items = [it for b in doc.blocks for bar in getattr(b, "bars", [])
             for it in bar.items]
    assert [(it.chord.text(), it.chord.marks, it.show_diagram)
            for it in items] == [("D", 1, True), ("F#7/C#", 0, True),
                                 ("D", 0, False), ("B7", 0, True)]
    assert get_diagram(doc, Settings(), items[0].chord).frets == "x57775"
    assert not doc.warnings


def test_diagram_window_label_and_barres():
    from chordc.diagrams import Diagram, _plot, diagram_prims, parse_frets

    assert _plot(parse_frets("020100")) == (1, 3)          # E7: 3 rows
    assert _plot(parse_frets("7756xx")) == (5, 3)
    prims = []
    diagram_prims(prims, Diagram("E6", "7756xx", "341200"), 0, 0, 10)
    label = [p for p in prims if p.text == "VII"]
    assert label and label[0].y > 30            # beside row 3, not row 1
    assert not [p for p in prims if p.kind == "line" and p.line_width > 2]
    prims = []
    diagram_prims(prims, Diagram("F", "133211", "134211"), 0, 0, 10)
    assert [p for p in prims if p.kind == "rect"]          # barre
    assert [p for p in prims if p.kind == "line" and p.line_width > 1]


def test_four_string_dictionaries_use_reference_voicings():
    from chordc.diagrams import lookup

    assert [lookup("ukulele", n) for n in ("E", "D7", "F7")] == \
        ["1402", "2223", "2313"]
    assert [lookup("mandolin", n)
            for n in ("Am", "F", "D", "A", "E", "F#m", "C#m")] == \
        ["2235", "x335", "x002", "2245", "x224", "x445", "6674"]
    assert lookup("dadgad", "D") is not None


def test_diagrams_follow_transposed_chords():
    _lay, original = compile_source(".. C\n", Settings())
    _lay, shifted = compile_source(".. C\n", Settings(), transpose=2)
    assert _diagram_texts(original).count("x") == 1        # C: x32010
    assert _diagram_texts(shifted).count("x") == 2         # D: xx0232


def test_narrow_split_parts_keep_full_size_diagrams():
    split = "C_G_A_F C_G_A_F C_G_A_F C_G_A_F\n"
    _lay, narrow = compile_source(".. " + split, Settings())
    assert len(_nut_lines(narrow)) == 16
    assert check_layout(narrow)


def test_diagram_rows_flow_across_pages():
    source = "\n".join(".. C G Am F" for _ in range(30)) + "\n"
    _lay, result = compile_source(source, Settings())
    assert len(result.pages) > 1
    assert _diagram_prims(result)
    assert check_layout(result)


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_chord_alignment_keeps_chords_inside_their_bar(align):
    _lay, result = compile_source("C G Am F\n", Settings(align=align))
    check_layout(result)
    xs = [p.x for pg in result.pages for p in pg.prims
          if p.kind == "text" and p.meta.get("role") == "chord"]
    _lay, left = compile_source("C G Am F\n", Settings(align="left"))
    left_xs = [p.x for pg in left.pages for p in pg.prims
               if p.kind == "text" and p.meta.get("role") == "chord"]
    if align == "left":
        assert xs == left_xs
    else:
        assert all(x > lx for x, lx in zip(xs, left_xs))


@pytest.mark.parametrize("source", ["< intro\nTAB2 C G\nC G\n",
                                    "> outro\nD.C.\nC G\n"])
def test_floating_title_waits_for_the_next_chord_row(source):
    _lay, result = compile_source(source, Settings())
    check_layout(result)
    doc = parse(source)
    rows = [b for b in doc.blocks if getattr(b, "bars", None)]
    assert [r for r in rows if r.float_left or r.float_right]


def test_diagram_row_geometry():
    _lay, result = compile_source("// C x32010 G 320003 D xx0232 A x02220"
                                  " E 022100 F 133211\n", Settings())
    prims = result.pages[0].prims
    titles = [p for p in prims if p.meta.get("role") == "diagram_title"]
    frets = [p for p in _diagram_prims(result)
             if p.kind == "line" and p.y == p.y2]
    left = result.rows[0].left if result.rows else 28.84
    assert titles[0].x == pytest.approx(left + 17.16 + 17.5, abs=0.2)
    assert titles[4].x - titles[0].x == pytest.approx(4 * 114.0)
    assert titles[5].y - titles[0].y == pytest.approx(85.0)
    assert titles[0].size == 15.0
    top_fret = min(p.y for p in frets if p.line_width < 1)
    assert top_fret - titles[0].y == pytest.approx(9.6)
    assert check_layout(result)


def test_inline_diagrams_share_one_top_and_clear_voltas():
    def grid(source):
        _lay, result = compile_source(source, Settings())
        chords = [p for p in result.pages[0].prims
                  if p.meta.get("role") == "chord"]
        lines = [p for p in _diagram_prims(result) if p.kind == "line"]
        return (chords[0].y - min(p.y for p in lines if p.x != p.x2
                                  and p.line_width < 1),
                chords[0].y - max(p.y2 for p in lines),
                min(p.x for p in lines if p.x == p.x2), result)

    above, _below, x0, _r = grid(".. C G\n")
    assert above == pytest.approx(65.25)
    assert x0 == 43.0
    _above, below, _x, result = grid(".. 1. C G\n")
    volta = min(p.y for p in result.pages[0].prims
                if p.meta.get("role") == "volta")
    assert max(p.y2 for p in _diagram_prims(result) if p.kind == "line") < volta
    assert check_layout(result)



def test_header_is_small_caps_and_keeps_the_text_as_written():
    source = "---\ntitle: Straße Été\nartist: Me\ntempo: 96\n---\nC G\n"
    _lay, result = compile_source(source, Settings(font_size="XS"))
    roles = {p.meta.get("role"): p for p in result.pages[0].prims}
    title = roles["title"]
    assert title.text == "Straße Été"
    assert title.size == 20.0 and title.y == pytest.approx(39.8)
    assert [(t, f) for t, f, *_ in title.parts] == [
        ("S", 1.0), ("TRASSE", 0.72), (" É", 1.0), ("TÉ", 0.72)]
    assert (roles["tempo_note"].text, roles["tempo"].text) == ("\ue1d5", "=96")


@pytest.mark.parametrize("size", ["M", "S", "XS"])
@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
def test_long_header_shrinks_truncates_and_never_overlaps(size, orientation):
    settings = Settings(font_size=size, orientation=orientation)
    for title, artist in (("Long Title " * 4, "Somebody Else " * 2),
                          ("Long Title " * 20, "Somebody Else " * 20),
                          ("Long Title " * 20, "Me")):
        source = (f"---\ntitle: {title}\nartist: {artist}\nkicker: "
                  f"{'News ' * 40}\ntempo: medium swing\n---\nC G\n")
        lay, result = compile_source(source, settings)
        assert check_layout(result, settings=settings)
        head = {p.meta.get("role"): p for p in result.pages[0].prims}
        assert head["title"].size == head["artist"].size >= 12.0
        assert head["tempo"].text == "medium swing"
        assert "tempo_note" not in head
        assert lay.content_right == lay.page_w - 23.16


def test_unclosed_quote_warns_at_the_quote():
    doc = parse('---\ntitle: T\n---\n  C "slow G Am F\n')
    assert [(w.line, w.col) for w in doc.warnings
            if "closing quote" in w.message] == [(4, 5)]
    assert not parse('C "slow" G\n').warnings


def test_long_footer_url_stops_before_the_page_number():
    _, result = compile_source(
        "---\nurl: https://example.com/" + "a" * 90 + "\ncapo: 2\n---\nC G\n", Settings())
    check_layout(result)
    footer = [p for p in result.pages[0].prims
              if p.meta.get("role") == "footer_url"]
    assert footer[0].text.endswith("\u2026 \u00b7 Capo 2")
