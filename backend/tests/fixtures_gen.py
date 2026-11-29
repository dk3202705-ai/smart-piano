"""Test-fixture generation: tiny score DSL -> MusicXML + ground truth -> Verovio -> PNG.

Used by the built-in OMR tests and reusable for end-to-end browser tests.

DSL (one string per measure, tokens separated by spaces):
    C4/q        quarter note C4          D#5/e.   dotted eighth D#5
    Bb3/h       half note B-flat 3       C4+E4+G4/q   chord
    r/q         quarter rest             (durations: w h q e s ; '.' = dotted)
Each staff is a list of measures; a piece is a list of staves (top first).
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

DIV = 8  # MusicXML divisions per quarter (16th = 2, dotted 16th = 3)
_DUR = {"w": 32, "h": 16, "q": 8, "e": 4, "s": 2}
_TYPE = {"w": "whole", "h": "half", "q": "quarter", "e": "eighth", "s": "16th"}
_STEP_SEMI = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_SHARP_ORDER = "FCGDAEB"
_FLAT_ORDER = "BEADGCF"


@dataclass
class GTNote:
    midi: int
    start: float      # quarter beats
    dur: float        # quarter beats
    staff: int
    measure: int      # 1-based


@dataclass
class Piece:
    name: str
    staves: list[list[str]]
    fifths: int = 0
    beats: int = 4
    beat_type: int = 4
    clefs: list[str] = field(default_factory=lambda: ["G"])
    title: str = ""
    # filled by build
    xml: str = ""
    truth: list[GTNote] = field(default_factory=list)


def _key_alters(fifths: int) -> dict[str, int]:
    alt: dict[str, int] = {}
    if fifths > 0:
        for s in _SHARP_ORDER[:fifths]:
            alt[s] = 1
    elif fifths < 0:
        for s in _FLAT_ORDER[:-fifths]:
            alt[s] = -1
    return alt


def _parse_pitch(tok: str) -> tuple[str, int, int]:
    m = re.fullmatch(r"([A-G])(#|b|n)?(-?\d)", tok)
    if not m:
        raise ValueError(f"bad pitch {tok}")
    step, acc, octave = m.group(1), m.group(2), int(m.group(3))
    return step, {"#": 1, "b": -1, "n": 0, None: None}[acc], octave


def build(piece: Piece) -> Piece:
    """Generate MusicXML + ground truth for a Piece."""
    nstaves = len(piece.staves)
    nmeas = len(piece.staves[0])
    key_alt = _key_alters(piece.fifths)
    meas_beats = piece.beats * 4 / piece.beat_type
    truth: list[GTNote] = []
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<score-partwise version="3.1">',
        "<work><work-title>%s</work-title></work>" % (piece.title or ""),
        '<part-list><score-part id="P1"><part-name>%s</part-name></score-part></part-list>'
        % ("Piano" if nstaves > 1 else ""),
        '<part id="P1">',
    ]
    for mi in range(nmeas):
        out.append(f'<measure number="{mi + 1}">')
        if mi == 0:
            out.append(
                f"<attributes><divisions>{DIV}</divisions><key><fifths>{piece.fifths}</fifths></key>"
                f"<time><beats>{piece.beats}</beats><beat-type>{piece.beat_type}</beat-type></time>"
                f"<staves>{nstaves}</staves>"
            )
            for si in range(nstaves):
                clef = piece.clefs[si] if si < len(piece.clefs) else "F"
                line = {"G": 2, "F": 4}[clef]
                out.append(f'<clef number="{si + 1}"><sign>{clef}</sign><line>{line}</line></clef>')
            out.append("</attributes>")
        for si in range(nstaves):
            if si > 0:
                out.append(f"<backup><duration>{int(meas_beats * DIV)}</duration></backup>")
            pos = 0
            in_force: dict[tuple[str, int], int] = {}
            toks = piece.staves[si][mi].split()
            # beam groups: eighth/16th inside one beat
            beam_state: dict[int, str] = {}
            parsed = []
            for tok in toks:
                body, d = tok.split("/")
                dotted = d.endswith(".")
                dl = d.rstrip(".")
                dur = _DUR[dl]
                dur = dur + dur // 2 if dotted else dur
                parsed.append((body, dl, dotted, dur))
            # compute beam roles
            roles = []
            p = 0
            for body, dl, dotted, dur in parsed:
                roles.append((p, dl, body == "r"))
                p += dur
            beams: list[str | None] = [None] * len(parsed)
            i = 0
            while i < len(parsed):
                body, dl, dotted, dur = parsed[i]
                if dl in ("e", "s") and body != "r":
                    # collect run within same beat
                    j = i
                    beat = roles[i][0] // DIV
                    while (
                        j + 1 < len(parsed)
                        and parsed[j + 1][1] in ("e", "s")
                        and parsed[j + 1][0] != "r"
                        and roles[j + 1][0] // DIV == beat
                    ):
                        j += 1
                    if j > i:
                        beams[i] = "begin"
                        for k in range(i + 1, j):
                            beams[k] = "continue"
                        beams[j] = "end"
                    i = j + 1
                else:
                    i += 1
            for idx, (body, dl, dotted, dur) in enumerate(parsed):
                start_beat = mi * meas_beats + pos / DIV
                if body == "r":
                    out.append(
                        f"<note><rest/><duration>{dur}</duration><voice>1</voice><type>{_TYPE[dl]}</type>"
                        + ("<dot/>" if dotted else "")
                        + (f"<staff>{si + 1}</staff>" if nstaves > 1 else "")
                        + "</note>"
                    )
                else:
                    for ci, ptok in enumerate(body.split("+")):
                        step, acc, octave = _parse_pitch(ptok)
                        if acc is None:
                            alter = in_force.get((step, octave), key_alt.get(step, 0))
                            shown = None
                        else:
                            alter = acc
                            cur = in_force.get((step, octave), key_alt.get(step, 0))
                            shown = acc if acc != cur else None
                            in_force[(step, octave)] = acc
                        midi = 12 * (octave + 1) + _STEP_SEMI[step] + alter
                        truth.append(GTNote(midi, start_beat, dur / DIV, si, mi + 1))
                        x = "<note>" + ("<chord/>" if ci else "")
                        x += f"<pitch><step>{step}</step>"
                        if alter:
                            x += f"<alter>{alter}</alter>"
                        x += f"<octave>{octave}</octave></pitch><duration>{dur}</duration><voice>1</voice>"
                        x += f"<type>{_TYPE[dl]}</type>" + ("<dot/>" if dotted else "")
                        if shown is not None:
                            x += "<accidental>%s</accidental>" % {1: "sharp", -1: "flat", 0: "natural"}[shown]
                        if nstaves > 1:
                            x += f"<staff>{si + 1}</staff>"
                        if beams[idx] and ci == 0:
                            x += f'<beam number="1">{beams[idx]}</beam>'
                            if dl == "s":
                                x += f'<beam number="2">{beams[idx]}</beam>'
                        x += "</note>"
                        out.append(x)
                pos += dur
            assert pos == int(meas_beats * DIV), (piece.name, mi, si, pos, meas_beats * DIV)
        out.append("</measure>")
    out += ["</part>", "</score-partwise>"]
    piece.xml = "\n".join(out)
    piece.truth = truth
    return piece


# ----------------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------------
def render_musicxml_pages(xml: str, scale: int = 100, width: int = 2100, height: int = 2970,
                          font: str = "Leipzig", adjust_height: bool = True) -> list[bytes]:
    """Render MusicXML to one PNG (bytes) per page via Verovio + cairosvg."""
    import cairosvg
    import verovio

    tk = verovio.toolkit()
    tk.setOptions({
        "scale": scale, "pageWidth": width, "pageHeight": height,
        "adjustPageHeight": adjust_height, "font": font,
        "header": "none", "footer": "none",
    })
    if not tk.loadData(xml):
        raise RuntimeError("verovio failed to load MusicXML")
    pngs = []
    for p in range(1, tk.getPageCount() + 1):
        svg = tk.renderToSVG(p)
        pngs.append(cairosvg.svg2png(bytestring=svg.encode(), background_color="white"))
    return pngs


def render_musicxml_to_png(xml: str, scale: int = 100, width: int = 2100, font: str = "Leipzig") -> bytes:
    """First page only (adjusted height)."""
    return render_musicxml_pages(xml, scale=scale, width=width, font=font)[0]


def pngs_to_pdf(pngs: list[bytes]) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    for png in pngs:
        img = pymupdf.open(stream=png, filetype="png")
        rect = img[0].rect
        pdfbytes = img.convert_to_pdf()
        img.close()
        ipdf = pymupdf.open("pdf", pdfbytes)
        doc.insert_pdf(ipdf)
    return doc.tobytes()


# ----------------------------------------------------------------------------
# Reusable pieces
# ----------------------------------------------------------------------------
def _p(name, staves, **kw):
    return build(Piece(name=name, staves=staves, **kw))


def pieces() -> dict[str, Piece]:
    P: dict[str, Piece] = {}
    P["melody"] = _p("melody", [[
        "C5/q D5/q E5/q F5/q", "G5/h E5/h", "A5/q G5/q F5/q E5/q", "D5/h C5/h",
        "E5/q E5/q F5/q G5/q", "G5/q F5/q E5/q D5/q", "C5/q C5/q D5/q E5/q", "E5/q. D5/e D5/h",
    ]], title="Melody")
    P["grand"] = _p("grand", [
        ["C5/q E5/q G5/q E5/q", "D5/q F5/q A5/q F5/q", "E5/h G5/h", "C5/w",
         "G4/q B4/q D5/q B4/q", "C5/q E5/q G5/h", "F5/q D5/q B4/q G4/q", "C5/w"],
        ["C3+E3+G3/h C3+E3+G3/h", "D3+F3+A3/h D3+F3+A3/h", "C3+G3/q E3+G3/q C3+G3/h", "C3+G3/w",
         "G2+D3/h G2+D3/h", "C3+G3/h C3+E3/h", "F2+C3/h G2+D3/h", "C2+G2+C3/w"],
    ], clefs=["G", "F"], title="Grand staff")
    P["keys"] = _p("keys", [
        ["G4/q A4/q B4/q C5/q", "D5/q C5/q B4/q A4/q", "G4/h G4/h", "F#4/q G4/q A4/q B4/q",
         "C5/q B4/q A4/q G4/q", "F#4/h G4/h"],
        ["G2+D3/h G2+D3/h", "G2+B2/h D3+G3/h", "G2/w", "D3+F#3/h D3+A3/h", "C3+E3/h G2+D3/h", "D3+A3/h G2+B2/h"],
    ], fifths=1, clefs=["G", "F"], title="G major")
    P["flats"] = _p("flats", [
        ["Bb4/q C5/q D5/q Eb5/q", "F5/q Eb5/q D5/q C5/q", "Bb4/h Bb4/h", "A4/q Bb4/q C5/q D5/q",
         "Eb5/h D5/h", "C5/q Bb4/q A4/q Bb4/q"],
        ["Bb2+F3/h Bb2+F3/h", "Eb3+G3/h F3+A3/h", "Bb2/w", "F3+A3/h Bb2+D3/h", "Eb3/h Bb2/h", "F3+A3/h Bb2+F3/h"],
    ], fifths=-2, clefs=["G", "F"], title="B-flat major")
    P["accidentals"] = _p("accidentals", [
        ["C5/q C#5/q D5/q Eb5/q", "E5/q En5/q F5/q F#5/q", "G5/q G#5/q A5/q Bb5/q", "B5/q Bn5/q C6/q B5/q",
         "A5/q Ab5/q G5/q Gb5/q"],
    ], title="Accidentals")
    P["rhythm"] = _p("rhythm", [[
        "C5/q. D5/e E5/q F5/q", "G5/h. r/q", "A5/e G5/e F5/e E5/e D5/q C5/q", "C5/s D5/s E5/s F5/s G5/e F5/e E5/q D5/q",
        "r/q C5/q r/q E5/q", "r/h G5/h", "C5/e. D5/s E5/e F5/e G5/q E5/q", "C5/w",
    ]], title="Rhythm")
    P["rests"] = _p("rests", [[
        "r/w", "C5/q r/q E5/q r/q", "G5/h r/h", "r/e C5/e r/e D5/e r/e E5/e r/e F5/e", "r/q C5/e D5/e E5/h",
        "r/s C5/s D5/s E5/s F5/q G5/h",
    ]], title="Rests")
    P["waltz"] = _p("waltz", [
        ["E5/q G5/q E5/q", "D5/q F5/q D5/q", "C5/h r/q", "E5/q. D5/e C5/q", "G4/h. "],
        ["C3+G3/q E3+G3/q E3+G3/q", "G2+B2/q D3+G3/q D3+G3/q", "C3+G3/h r/q", "C3/q G3/q E3/q", "C3+G3/h."],
    ], beats=3, clefs=["G", "F"], title="Waltz")
    P["sixeight"] = _p("sixeight", [[
        "C5/e D5/e E5/e F5/e G5/e A5/e", "G5/q. E5/q.", "F5/e E5/e D5/e C5/e D5/e E5/e", "C5/q. r/q.",
        "E5/e G5/e C6/e G5/e E5/e C5/e", "D5/q. G5/q.", "C5/h.",
    ]], beats=6, beat_type=8, title="Six eight")
    # long multi-system piece (forces several systems/pages when rendered narrow)
    long_staves_top, long_staves_bot = [], []
    seq = ["C5/q D5/q E5/q C5/q", "E5/q F5/q G5/h", "G5/e A5/e G5/e F5/e E5/q C5/q", "D5/q G4/q C5/h"]
    bas = ["C3+G3/h C3+E3/h", "C3+G3/h E3+G3/h", "C3+G3/h G2+E3/h", "G2+D3/h C3+G3/h"]
    for i in range(24):
        long_staves_top.append(seq[i % 4])
        long_staves_bot.append(bas[i % 4])
    P["long"] = _p("long", [long_staves_top, long_staves_bot], clefs=["G", "F"], title="Long")
    return P


def match_notes(truth: list[GTNote], got, tol_beat: float = 0.02):
    """Greedy match recognised notes (objects with midi,start_beat,duration_beats) to truth.

    Returns (n_truth, n_got, n_pitch_pos_ok, n_full_ok). A truth note counts as
    'pitch_pos_ok' if a recognised note with same midi and start (+-tol) exists, and
    'full_ok' if additionally the duration matches.
    """
    used = set()
    pitch_ok = full_ok = 0
    for t in truth:
        best = None
        for gi, g in enumerate(got):
            if gi in used or g.midi != t.midi or abs(g.start_beat - t.start) > tol_beat:
                continue
            best = gi
            if abs(g.duration_beats - t.dur) <= tol_beat:
                break
        if best is not None:
            used.add(best)
            pitch_ok += 1
            if abs(got[best].duration_beats - t.dur) <= tol_beat:
                full_ok += 1
    return len(truth), len(got), pitch_ok, full_ok
