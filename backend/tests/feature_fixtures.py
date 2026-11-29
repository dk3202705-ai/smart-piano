"""Verovio-rendered fixtures for 'real-world' notation features.

Ground truth = the MusicXML we write, read by the independent parser app.omr.musicxml
(time modifications are written as already-scaled <duration> values, ottava notes carry their
SOUNDING pitch, clefs only change how the notes are DRAWN).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fixtures_gen as F  # noqa: E402
from app.omr.musicxml import parse_musicxml  # noqa: E402

DIV = 12  # divisions per quarter: eighth 6, 16th 3, eighth-triplet 4, quarter-triplet 8
TYPE = {48: "whole", 24: "half", 12: "quarter", 6: "eighth", 3: "16th"}


def note(step, octv, dur, typ=None, *, alter=0, staff=1, tm=None, tuplet=None, chord=False,
         fing=None, stac=False, slur=None, dyn=None, accent=False, beam=None):
    """tm: True -> 3:2 time modification; tuplet: 'start'|'stop' (draws bracket/number)."""
    typ = typ or TYPE.get(dur) or {4: "eighth", 8: "quarter"}[dur]
    s = "<note>" + ("<chord/>" if chord else "")
    s += f"<pitch><step>{step}</step>" + (f"<alter>{alter}</alter>" if alter else "") + f"<octave>{octv}</octave></pitch>"
    s += f"<duration>{dur}</duration><voice>{staff}</voice><type>{typ}</type>"
    if tm:
        s += "<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>"
    s += f"<staff>{staff}</staff>"
    if beam:
        s += f'<beam number="1">{beam}</beam>'
    nots = ""
    if tuplet:
        nots += f'<tuplet type="{tuplet}" bracket="no" show-number="actual"/>'
    if slur:
        nots += f'<slur type="{slur}" number="1"/>'
    art = ("<staccato/>" if stac else "") + ("<accent/>" if accent else "")
    if art:
        nots += f"<articulations>{art}</articulations>"
    if fing:
        nots += f"<technical><fingering>{fing}</fingering></technical>"
    if dyn:
        nots += f"<dynamics><{dyn}/></dynamics>"
    if nots:
        s += f"<notations>{nots}</notations>"
    return s + "</note>"


def rest(dur, typ=None, staff=1):
    typ = typ or TYPE[dur]
    return f"<note><rest/><duration>{dur}</duration><voice>{staff}</voice><type>{typ}</type><staff>{staff}</staff></note>"


def clef(sign, line, number=1):
    return f"<attributes><clef number='{number}'><sign>{sign}</sign><line>{line}</line></clef></attributes>"


def words(text, placement="above", metronome=None):
    s = f"<direction placement='{placement}'><direction-type><words>{text}</words></direction-type>"
    if metronome:
        s += (f"<direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>{metronome}</per-minute>"
              "</metronome></direction-type>")
    return s + "</direction>"


def dynamic(d):
    return f"<direction placement='below'><direction-type><dynamics><{d}/></dynamics></direction-type></direction>"


def octave_shift(kind, size=8, placement="above"):
    # MusicXML: type="down" is an 8va/15ma (drawn lower, sounds higher); type="up" is an 8vb
    attrs = {"up": 'type="down"', "down": 'type="up"', "stop": 'type="stop"'}[kind]
    sz = f' size="{size}"'
    return f"<direction placement='{placement}'><direction-type><octave-shift {attrs}{sz} number='1'/></direction-type></direction>"


def score(measures: list[tuple[str, str]], *, beats=4, beat_type=4, rh_clef=("G", 2), lh_clef=("F", 4)) -> str:
    """measures: [(rh_xml, lh_xml)]; each part string already sums to one bar of DIV units."""
    bar = DIV * 4 * beats // beat_type
    out = ["<?xml version='1.0'?><score-partwise version='3.1'><part-list><score-part id='P1'><part-name>Piano</part-name></score-part></part-list><part id='P1'>"]
    for i, (rh, lh) in enumerate(measures, 1):
        out.append(f"<measure number='{i}'>")
        if i == 1:
            out.append(f"<attributes><divisions>{DIV}</divisions><key><fifths>0</fifths></key><time><beats>{beats}</beats>"
                       f"<beat-type>{beat_type}</beat-type></time><staves>2</staves>"
                       f"<clef number='1'><sign>{rh_clef[0]}</sign><line>{rh_clef[1]}</line></clef>"
                       f"<clef number='2'><sign>{lh_clef[0]}</sign><line>{lh_clef[1]}</line></clef></attributes>")
        out.append(rh)
        out.append(f"<backup><duration>{bar}</duration></backup>")
        out.append(lh)
        out.append("</measure>")
    out.append("</part></score-partwise>")
    return "".join(out)


def lh_chords(root_oct=2, steps=("C", "E", "G"), dur=12, n=4, stac=False):
    """n chords of ascending notes (octave bumps when the letter wraps: F2 A2 C3)."""
    order = "CDEFGAB"
    octs, o, prev = [], root_oct, -1
    for st in steps:
        i = order.index(st)
        if prev > i:
            o += 1
        octs.append(o)
        prev = i
    out = []
    for _ in range(n):
        for k, (st, oc) in enumerate(zip(steps, octs)):
            out.append(note(st, oc, dur, staff=2, chord=k > 0, stac=stac and k == 0))
    return "".join(out)


# ---------------------------------------------------------------------------
def piece_clefs() -> str:
    """Clef changes inside the staff, both directions, in both hands."""
    m1_rh = clef("F", 4) .replace("<attributes>", "<attributes>") if False else ""
    rh1 = (note("C", 3, 12) + note("E", 3, 12) + clef("G", 2) + note("C", 5, 12) + note("E", 5, 12))
    rh2 = (note("G", 5, 12) + note("E", 5, 12) + clef("F", 4) + note("G", 3, 12) + note("B", 3, 12))
    rh3 = (note("D", 3, 12) + note("F", 3, 12) + clef("G", 2) + note("A", 4, 12) + note("C", 5, 12))
    rh4 = (clef("F", 4) + note("E", 3, 24) + note("C", 3, 24))
    lh1 = lh_chords(2, ("C", "E", "G"))
    lh2 = note("C", 3, 12, staff=2) + note("G", 2, 12, staff=2) + clef("G", 2, 2) + note("E", 4, 12, staff=2) + note("C", 4, 12, staff=2)
    lh3 = clef("F", 4, 2) + lh_chords(2, ("G", "B", "D"))
    lh4 = note("C", 2, 48, staff=2)
    # The first RH clef is F (set via score()); the clef element between notes is the change.
    return score([(rh1, lh1), (rh2, lh2), (rh3, lh3), (rh4, lh4)], rh_clef=("F", 4))


def trip_group(a, b, c, octv=4, number=True, **kw):
    """three eighth-triplet notes (4 divisions each); number=False draws no '3' (time-modification only)."""
    (s1, o1), (s2, o2), (s3, o3) = a, b, c
    t1, t3 = ("start", "stop") if number else (None, None)
    return (note(s1, o1, 4, "eighth", tm=True, tuplet=t1, beam="begin", **kw) + note(s2, o2, 4, "eighth", tm=True, beam="continue")
            + note(s3, o3, 4, "eighth", tm=True, tuplet=t3, beam="end"))


def piece_triplets() -> str:
    g = [(("C", 4), ("E", 4), ("G", 4)), (("D", 4), ("F", 4), ("A", 4)), (("E", 4), ("G", 4), ("B", 4)), (("C", 5), ("G", 4), ("E", 4))]
    rh1 = "".join(trip_group(*x, number=True) for x in g)                        # every group numbered
    rh2 = trip_group(*g[0], number=True) + "".join(trip_group(*x, number=False) for x in g[1:])   # only the first
    rh3 = (note("C", 4, 8, "quarter", tm=True, tuplet="start") + note("E", 4, 8, "quarter", tm=True)
           + note("G", 4, 8, "quarter", tm=True, tuplet="stop") + note("E", 4, 24))
    rh4 = (trip_group(("G", 4), ("A", 4), ("B", 4), number=True) + note("C", 5, 12) + note("B", 4, 12) + note("A", 4, 12))
    lh = lh_chords(2, ("C", "E", "G"))
    lh_h = note("C", 2, 24, staff=2) + note("G", 2, 24, staff=2)
    return score([(rh1, lh), (rh2, lh_h), (rh3, lh), (rh4, lh_h)])


def piece_ottava() -> str:
    """8va (notes sound an octave above what is drawn); pitches are SOUNDING pitches.
    (8vb is implemented by symmetry but Verovio's drawing of it is ambiguous, so it is not in the fixture.)"""
    rh1 = (note("C", 5, 12) + octave_shift("up", 8) + note("C", 7, 12) + note("E", 7, 12) + note("G", 7, 12)
           + octave_shift("stop", 8))
    rh2 = (note("A", 5, 12) + note("G", 5, 12) + note("E", 5, 12) + note("C", 5, 12))
    rh3 = (note("C", 5, 12) + octave_shift("up", 8) + note("A", 6, 6) + note("C", 7, 6) + note("E", 7, 12) + note("D", 7, 12)
           + octave_shift("stop", 8))
    rh4 = note("G", 4, 12) + note("E", 4, 12) + note("C", 4, 24)
    return score([(rh1, lh_chords(2, ("C", "E", "G"))), (rh2, lh_chords(2, ("F", "A", "C"))),
                  (rh3, lh_chords(2, ("G", "B", "D"))), (rh4, note("C", 2, 24, staff=2) + note("G", 2, 24, staff=2))])


def piece_ottava15() -> str:
    """15ma is NOT supported: the engine must say so (warning), not stay silent."""
    rh1 = (note("C", 5, 12) + octave_shift("up", 15) + note("C", 8, 12) + note("D", 8, 12) + note("E", 8, 12)
           + octave_shift("stop", 15))
    return score([(rh1, lh_chords(2, ("C", "E", "G"))), (note("C", 5, 48), note("C", 2, 48, staff=2))])


def piece_decorated() -> str:
    """Fingerings, long slurs, staccato, dynamics, tempo text - none of it may become notes."""
    rh1 = (words("Allegro", metronome=100) + dynamic("f")
           + note("C", 4, 12, fing=1, slur="start") + note("E", 4, 12, fing=2) + note("G", 4, 12, fing=3, stac=True)
           + note("C", 5, 12, fing=5, slur="stop"))
    rh2 = (note("D", 4, 6, fing=2, slur="start", beam="begin") + note("F", 4, 6, fing=3, beam="continue") + note("A", 4, 6, fing=4, beam="continue") + note("B", 4, 6, fing=5, beam="end")
           + note("A", 4, 12, stac=True) + note("F", 4, 12, accent=True, slur="stop"))
    rh3 = dynamic("p") + note("E", 4, 24, fing=3) + note("C", 5, 12, fing=1) + note("G", 4, 12, fing=5)
    rh4 = note("C", 4, 48)
    lh1 = lh_chords(2, ("C", "E", "G"), stac=True)
    return score([(rh1, lh1), (rh2, lh_chords(2, ("F", "A", "C"), stac=True)), (rh3, lh_chords(2, ("G", "B", "D"), n=4)), (rh4, note("C", 2, 48, staff=2))])


def piece_czerny() -> str:
    """Everything of the user's real page together: bass-clef RH with small treble clef changes,
    numbered/unnumbered eighth triplets, 8va, fingerings, slurs, 'f', tempo mark, staccato LH chords."""
    def grp(root_octs, steps=("C", "E", "G"), number=True, fingers=(1, 2, 3)):
        (a, b, c) = [(s, o) for s, o in zip(steps, root_octs)]
        return (note(a[0], a[1], 4, "eighth", tm=True, tuplet="start" if number else None, fing=fingers[0], beam="begin")
                + note(b[0], b[1], 4, "eighth", tm=True, fing=fingers[1], beam="continue")
                + note(c[0], c[1], 4, "eighth", tm=True, tuplet="stop" if number else None, fing=fingers[2], beam="end"))
    rh1 = (words("M.M.", metronome=100) + dynamic("f") + grp((3, 3, 3), number=True)
           + clef("G", 2) + grp((4, 4, 4), number=True) + grp((4, 4, 4), ("C", "E", "G"), number=False) + grp((5, 5, 5), number=False, fingers=(1, 2, 3)))
    rh2 = (clef("F", 4) + grp((3, 3, 3), ("D", "F", "A"), number=False) + clef("G", 2)
           + grp((4, 4, 4), ("D", "F", "A"), number=False) + grp((4, 4, 4), ("D", "F", "A")) + grp((5, 5, 5), ("D", "F", "A"), number=False))
    rh3 = (clef("F", 4) + grp((3, 3, 3), ("E", "G", "B"), number=False) + clef("G", 2) + grp((4, 4, 4), ("E", "G", "B"), number=False)
           + grp((4, 4, 4), ("E", "G", "B"), number=False) + octave_shift("up", 8) + grp((6, 6, 6), ("E", "G", "B"), number=False))
    rh4 = (octave_shift("stop", 8) + clef("F", 4) + grp((3, 3, 3), ("F", "A", "C"), number=False) + clef("G", 2)
           + grp((4, 4, 4), ("F", "A", "C"), number=False) + grp((4, 4, 4), ("F", "A", "C"), number=False) + grp((5, 5, 5), ("F", "A", "C"), number=False))
    lh = lambda steps: lh_chords(2, steps, stac=True)
    return score([(rh1, lh(("C", "E", "G"))), (rh2, lh(("D", "F", "A"))), (rh3, lh(("E", "G", "B"))), (rh4, lh(("F", "A", "C")))],
                 rh_clef=("F", 4))


PIECES = {
    "clefs": piece_clefs,
    "triplets": piece_triplets,
    "ottava": piece_ottava,
    "ottava15": piece_ottava15,
    "decorated": piece_decorated,
    "czerny": piece_czerny,
}


def build_xml(name: str) -> str:
    return PIECES[name]()


def truth(name: str):
    """(measure, midi, onset-in-measure, duration) from the independent MusicXML parser."""
    p = parse_musicxml(build_xml(name).encode())
    starts = {m.index: m.start_beat for m in p.measures}
    return sorted((n.measure, n.midi, round(n.start_beat - starts[n.measure], 3), round(n.duration_beats, 3)) for n in p.notes)


def accuracy(name: str, res) -> tuple[float, float, int, int]:
    starts = {m.index: m.start_beat for m in res.measures}
    got = [(n.measure, n.midi, round(n.start_beat - starts[n.measure], 3), round(n.duration_beats, 3)) for n in res.notes]
    left = list(got)
    po = full = 0
    tr = truth(name)
    for meas, midi, on, dur in tr:
        for g in left:
            if g[0] == meas and g[1] == midi and abs(g[2] - on) < 0.03:
                po += 1
                full += abs(g[3] - dur) < 0.03
                left.remove(g)
                break
    return po / len(tr), full / len(tr), len(tr), len(got)


def render(name: str, scale=100, width=1700) -> bytes:
    return F.render_musicxml_to_png(build_xml(name), scale=scale, width=width)
