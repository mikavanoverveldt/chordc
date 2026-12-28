"""MIDI backing track, read back from the bytes."""

from __future__ import annotations

import struct

import pytest

from chordc.cli import main
from chordc.compile import RenderOptions
from chordc.config import Settings
from chordc.midi import export_midi
from chordc.web.service import EditorService

BEAT = 480
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def read(data: bytes) -> dict:
    """``{track name: [(tick, status, payload)]}``; checks the framing."""
    assert data[:8] == b"MThd\x00\x00\x00\x06"
    _, count, division = struct.unpack(">HHH", data[8:14])
    assert division == BEAT
    tracks, at = {}, 14
    for _ in range(count):
        assert data[at:at + 4] == b"MTrk"
        end = at + 8 + struct.unpack(">I", data[at + 4:at + 8])[0]
        at += 8
        tick, events = 0, []

        def vlq():
            nonlocal at
            value = 0
            while True:
                byte = data[at]
                at += 1
                value = value << 7 | byte & 0x7F
                if byte < 0x80:
                    return value

        while at < end:
            tick += vlq()
            status = data[at]
            at += 1
            if status == 0xFF:
                kind = data[at]
                at += 1
                size = vlq()
                events.append((tick, 0xFF00 | kind, data[at:at + size]))
            else:
                size = 1 if status >> 4 == 0xC else 2
                events.append((tick, status, data[at:at + size]))
            at += size
        assert at == end and events[-1][1] == 0xFF2F
        tracks[events[0][2].decode()] = events
    assert at == len(data)
    return tracks


def notes(events: list) -> list[tuple]:
    """``(start beat, length in beats, pitches)``, chords grouped."""
    open_, found = {}, {}
    for tick, status, payload in events:
        if status >> 4 == 9:
            assert payload[0] not in open_
            open_[payload[0]] = tick
        elif status >> 4 == 8:
            start = open_.pop(payload[0])
            found.setdefault((start / BEAT, (tick - start) / BEAT),
                             []).append(payload[0])
    assert not open_, "stuck notes"
    return [(*key, tuple(sorted(v))) for key, v in sorted(found.items())]


def render(source: str, click: bool = False, **options):
    data, messages = export_midi(source, Settings(),
                                 RenderOptions(**options), click)
    return read(data), messages


def bass_line(tracks) -> list[tuple]:
    return [(at, length, NAMES[p[0] % 12])
            for at, length, p in notes(tracks["Bass"])]


def meta(events, kind) -> list[tuple]:
    return [(tick / BEAT, payload)
            for tick, status, payload in events if status == 0xFF00 | kind]


def test_form_tempo_metre_and_markers():
    tracks, messages = render(
        "---\ntitle: Tune\ntempo: 90\n---\n"
        ": A\n( C 1. F ) 2. G\n: B\n3:4 Am fine D.C. al fine")
    assert messages == []
    conductor = tracks["Tune"]
    assert meta(conductor, 0x51) == [(0, (666667).to_bytes(3, "big"))]
    assert meta(conductor, 0x58) == [(0, bytes((4, 2, 24, 8))),
                                     (16, bytes((3, 2, 24, 8))),
                                     (19, bytes((4, 2, 24, 8))),
                                     (27, bytes((3, 2, 24, 8)))]
    assert meta(conductor, 0x06) == [(0, b"A"), (8, b"A"), (16, b"B"),
                                     (19, b"A"), (27, b"B")]
    assert [name for _, _, name in bass_line(tracks)] == [
        "C", "F", "C", "G", "A",        # repeat with its two endings
        "C", "G", "A"]                  # D.C.: last ending only, then fine


def test_split_bars_pushes_rests_slashes_and_ties():
    tracks, _ = render("C_F_G C,,_F r2._D N.C. C <F , F/A")
    assert bass_line(tracks) == [
        (0, 2, "C"), (2, 1, "F"), (3, 1, "G"),      # 2 + 1 + 1
        (4, 1, "C"), (5, 1, "C"), (6, 1, "C"), (7, 1, "F"),
        (11, 1, "D"),                               # after a dotted half rest
        (16, 3.5, "C"),                             # cut short by the push
        (19.5, 4.5, "F"),                           # an eighth early
        (24, 4, "F"),                               # a bar of slashes
        (28, 4, "A")]


def test_tie_holds_the_same_chord():
    tracks, _ = render("G^ G C^ D")
    assert bass_line(tracks) == [(0, 8, "G"), (8, 4, "C"), (12, 4, "D")]
    # with strokes the tie leaves from the last one, which is still struck
    tracks, _ = render("C,^ C D")
    assert bass_line(tracks) == [(0, 2, "C"), (2, 6, "C"), (8, 4, "D")]


def test_section_marker_brackets_are_transposed():
    tracks, _ = render("= Verse in [D]m\nC", transpose=2)
    assert meta(tracks["chordc"], 0x06) == [(0, b"Verse in Em")]


@pytest.mark.parametrize("chord, tones", [
    ("C", "C E G"), ("Am", "A C E"), ("Cmaj7", "C E G B"),
    ("C7", "C E G Bb"), ("C9", "C E G Bb D"), ("C6/9", "C E G A D"),
    ("Cadd9", "C E G D"), ("Cm7b5", "C Eb F# Bb"), ("Cdim7", "C Eb F# A"),
    ("C+7", "C E Ab Bb"), ("Csus4", "C F G"), ("C2", "C D G"),
    ("C5", "C G"), ("C7b9", "C E G Bb C#"), ("C11", "C G Bb D F"),
    ("C13", "C E G Bb D A"), ("Cm(maj7)", "C Eb G B"),
    ("C7alt", "C E Bb C# Eb Ab"),
])
def test_chord_tones(chord, tones):
    tracks, _ = render(chord)
    (_, _, pitches), = notes(tracks["Chords"])
    assert {NAMES[p % 12] for p in pitches} == set(tones.split())
    assert all(53 <= p < 77 for p in pitches)


def test_transpose_and_key_but_not_capo():
    source = "---\nkey: C\ncapo: 3\n---\nC/E */G"
    for options, low, high in ((dict(), "E", "G"),
                               (dict(transpose=2), "F#", "A"),
                               (dict(key="Eb"), "G", "Bb")):
        tracks, _ = render(source, **options)
        assert [n for _, _, n in bass_line(tracks)] == [low, high]


def test_click_counts_in_one_bar():
    tracks, messages = render("C G", click=True)
    assert messages == ["MIDI: no tempo number in the chart; using 120"]
    assert [at for at, _, _ in notes(tracks["Click"])] == list(range(12))
    assert bass_line(tracks)[0][0] == 4
    tracks, _ = render("6:8 C", click=True)         # two dotted beats
    assert [at for at, _, _ in notes(tracks["Click"])] == [0, 1.5, 3, 4.5]
    assert "Click" not in render("C")[0]


def test_cli(tmp_path, capsys):
    chart = tmp_path / "song.txt"
    chart.write_text("---\ntempo: 100\n---\nC G", encoding="utf-8")
    mid = tmp_path / "song.mid"
    assert main([str(chart), "--midi", str(mid), "--click"]) == 0
    assert set(read(mid.read_bytes())) == {"chordc", "Chords", "Bass", "Click"}
    assert str(mid) in capsys.readouterr().out
    assert (tmp_path / "song.pdf").exists()
    assert main([str(chart), "--click"]) == 2
    assert main([str(chart), str(chart), "--midi", str(mid)]) == 2


def test_editor_export(tmp_path):
    service = EditorService(tmp_path, Settings())
    for fmt, clicked in (("midi", False), ("midi-click", True)):
        data, kind, name = service.export_bytes("C G", {"transpose": 2}, fmt,
                                                "My song.txt")
        assert (kind, name) == ("audio/midi", "My song.mid")
        tracks = read(data)
        assert ("Click" in tracks) is clicked
        assert bass_line(tracks)[0][2] == "D"
