"""Realistic song-sheet test: title, tempo mark, chord symbols, lyrics and block chords in the left hand.

Ground truth comes from the MusicXML via our independent MusicXML parser (not from the OMR).
The key property tested at every resolution: the recognizer must either be accurate or fail loudly;
it must never return confident-looking garbage.
"""
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import fixtures_gen as F  # noqa: E402
from app.documents import SourceDocument  # noqa: E402
from app.omr.base import OmrError  # noqa: E402
from app.omr.builtin.engine import BuiltinOpenCvEngine  # noqa: E402
from app.omr.musicxml import parse_musicxml  # noqa: E402

ENGINE = BuiltinOpenCvEngine()

# (rh notes [(step, octave, divisions, lyric)], lh chord steps+octaves, chord symbol root, kind)
BARS = [
    ([("E", 5, 2, "Run,"), ("E", 5, 2, "run,"), ("E", 5, 2, "run,"), ("E", 5, 2, "run!")], [("C", 3), ("E", 3), ("G", 3)], "C"),
    ([("A", 4, 2, "World"), ("A", 4, 2, "Har-"), ("A", 4, 4, "mo-ny")], [("F", 2), ("A", 2), ("C", 3)], "F"),
    ([("B", 4, 4, "Run"), ("G", 4, 2, "we"), ("A", 4, 1, "are"), ("G", 4, 1, "one")], [("G", 2), ("B", 2), ("D", 3)], "G"),
    ([("F", 4, 2, "ness"), ("G", 4, 1, "and"), ("A", 4, 1, "ful-"), ("B", 4, 2, "ness"), ("C", 5, 2, "of")], [("G", 2), ("B", 2), ("D", 3), ("F", 3)], "G"),
    ([("C", 5, 8, "sun")], [("C", 3), ("E", 3), ("G", 3)], "C"),
    ([("D", 5, 2, "To-"), ("C", 5, 2, "mor-"), ("B", 4, 2, "row's"), ("A", 4, 2, "sun")], [("F", 2), ("A", 2), ("C", 3)], "F"),
    ([("G", 4, 4, "Sing"), ("C", 5, 2, "it"), ("E", 5, 2, "all")], [("C", 3), ("E", 3), ("G", 3)], "C"),
    ([("D", 5, 4, "now"), ("B", 4, 4, "yes")], [("G", 2), ("B", 2), ("D", 3)], "G"),
]
TYPE = {1: "eighth", 2: "quarter", 4: "half", 8: "whole"}


def note_xml(step, octv, dur, staff, chord=False, lyric=None):
    ly = f"<lyric number='1'><syllabic>single</syllabic><text>{lyric}</text></lyric>" if lyric else ""
    return (f"<note>{'<chord/>' if chord else ''}<pitch><step>{step}</step><octave>{octv}</octave></pitch>"
            f"<duration>{dur}</duration><voice>{staff}</voice><type>{TYPE[dur]}</type><staff>{staff}</staff>{ly}</note>")


def song_xml() -> str:
    out = ["<?xml version='1.0'?><score-partwise version='3.1'><work><work-title>World Harmony Run</work-title></work>",
           "<part-list><score-part id='P1'><part-name>Piano</part-name></score-part></part-list><part id='P1'>"]
    for i, (rh, lh, root) in enumerate(BARS, 1):
        out.append(f"<measure number='{i}'>")
        if i == 1:
            out.append("<attributes><divisions>2</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time>"
                       "<staves>2</staves><clef number='1'><sign>G</sign><line>2</line></clef><clef number='2'><sign>F</sign><line>4</line></clef></attributes>")
            out.append("<direction placement='above'><direction-type><words>Fast</words></direction-type>"
                       "<direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>112</per-minute></metronome></direction-type>"
                       "<sound tempo='112'/></direction>")
        out.append(f"<harmony><root><root-step>{root}</root-step></root><kind>major</kind></harmony>")
        for step, octv, dur, ly in rh:
            out.append(note_xml(step, octv, dur, 1, lyric=ly))
        out.append("<backup><duration>8</duration></backup>")
        for k, (step, octv) in enumerate(lh):
            out.append(note_xml(step, octv, 8, 2, chord=k > 0))
        out.append("</measure>")
    out.append("</part></score-partwise>")
    return "".join(out)


def _key(measure, start, beat0, midi, dur):
    return (measure, midi, round(start - beat0, 2), round(dur, 2))


def truth():
    """(measure, midi, onset inside the measure, duration) from the MusicXML, via our independent parser."""
    parsed = parse_musicxml(song_xml().encode())
    starts = {m.index: m.start_beat for m in parsed.measures}
    return sorted(_key(n.measure, n.start_beat, starts[n.measure], n.midi, n.duration_beats) for n in parsed.notes)


def accuracy(res) -> tuple[float, float]:
    """Measure-relative matching: one wrong measure length must not penalise every later note."""
    starts = {m.index: m.start_beat for m in res.measures}
    got = [_key(n.measure, n.start_beat, starts[n.measure], n.midi, n.duration_beats) for n in res.notes]
    left = list(got)
    pitch_onset = full = 0
    for meas, midi, on, dur in truth():
        for g in left:
            if g[0] == meas and g[1] == midi and abs(g[2] - on) < 0.03:
                pitch_onset += 1
                full += abs(g[3] - dur) < 0.03
                left.remove(g)
                break
    n = len(truth())
    return pitch_onset / n, full / n


def run(img: np.ndarray, tmp_path: Path):
    p = tmp_path / "in.png"
    cv2.imwrite(str(p), img)
    return ENGINE.recognize(SourceDocument.open(p), lambda *_: None)


@pytest.fixture(scope="module")
def sheet() -> np.ndarray:
    png = F.render_musicxml_to_png(song_xml(), scale=100, width=1700)
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)


def test_song_sheet_with_lyrics_and_chord_symbols(sheet, tmp_path):
    res = run(sheet, tmp_path)
    po, full = accuracy(res)
    print(f"\nsong sheet: {len(res.notes)} notes (truth {len(truth())}), pitch+onset {po:.0%}, +duration {full:.0%}")
    assert len(res.notes) == len(truth()), "lyrics / chord symbols / title must not become notes"
    assert po >= 0.95 and full >= 0.95


@pytest.mark.parametrize("factor", [1.0, 0.7, 0.5, 0.4, 0.33, 0.28, 0.25])
def test_never_returns_garbage_at_any_resolution(sheet, tmp_path, factor):
    """Either accurate (>=80% pitch+onset) or an explicit OmrError; never a silent mess."""
    img = cv2.resize(sheet, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)
    try:
        res = run(img, tmp_path)
    except OmrError as e:
        print(f"\nfactor {factor}: refused ({e.code})")
        return
    po, full = accuracy(res)
    print(f"\nfactor {factor}: {len(res.notes)} notes, pitch+onset {po:.0%}, +duration {full:.0%}")
    assert po >= 0.8, f"garbage returned at scale {factor}: pitch+onset {po:.0%}"
