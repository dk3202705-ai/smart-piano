"""Regression for a real-world false positive: a stock 'staff paper' graphic (uniform ruled lines with no
gaps between the staves, ONE oversized treble clef at the left, rows of identical quarter notes, no barlines,
no time signature) used to come back as 56 'notes' (the clef's curls included) in 3 inconsistent measures.

The original image is a watermarked stock photo and is not stored; this is a synthetic look-alike.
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

ENGINE = BuiltinOpenCvEngine()
SP = 21  # line spacing in px


def treble_clef_glyph() -> np.ndarray:
    """The Leipzig treble-clef glyph (SMuFL E050) drawn alone: take its outline from a Verovio SVG and
    rasterise it with cairosvg. Returns a tight crop, 0 = ink, 255 = paper."""
    import re

    import cairosvg
    import verovio

    xml = ("<?xml version='1.0'?><score-partwise version='3.1'><part-list><score-part id='P1'/></part-list><part id='P1'>"
           "<measure number='1'><attributes><divisions>1</divisions><clef><sign>G</sign><line>2</line></clef></attributes>"
           "<note><pitch><step>G</step><octave>4</octave></pitch><duration>4</duration><type>whole</type></note></measure>"
           "</part></score-partwise>")
    tk = verovio.toolkit()
    tk.loadData(xml)
    svg = tk.renderToSVG(1)
    m = re.search(r'<g id="E050-[^"]+">\s*<path[^>]*?d="([^"]+)"', svg)
    assert m, "clef outline not found in the Verovio SVG"
    glyph_svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-300 -1200 1400 2600" width="700" height="1300">'
                 f'<rect x="-300" y="-1200" width="1400" height="2600" fill="white"/>'
                 f'<path transform="scale(1,-1)" d="{m.group(1)}" fill="black"/></svg>')
    png = cairosvg.svg2png(bytestring=glyph_svg.encode())
    g = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    ys, xs = np.nonzero(g < 128)
    return g[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def staff_paper(proper_gaps=False, clef_scale=2.7, barlines=False) -> np.ndarray:
    """744x412 look-alike of the stock staff-paper graphic: ruled lines at a constant 21 px pitch in two blocks
    (8 + 7 lines, so the 'staves' are separated by NOTHING but one line spacing), a black footer bar, one
    oversized treble clef, three rows of 12 identical quarter notes, no barlines, no time signature.
    proper_gaps=True draws a normal single 5-line staff instead (used for the clef-glyph test)."""
    W, H = 744, 412
    img = np.full((H, W), 255, np.uint8)
    if proper_gaps:
        top = 100
        for k in range(5):
            cv2.line(img, (0, top + SP * k), (W, top + SP * k), 0, 3)
        rows = [top + 3 * SP]
        clef_y = top - int(0.45 * 4 * SP)
    else:
        for k in range(8):
            cv2.line(img, (0, 1 + SP * k), (W, 1 + SP * k), 0, 3)
        for k in range(7):
            cv2.line(img, (0, 212 + SP * k), (W, 212 + SP * k), 0, 3)
        img[358:, :] = 0
        rows = [85, 207, 333]
        clef_y = 78
    glyph = treble_clef_glyph()
    hh = int(4 * SP * clef_scale)
    ww = int(glyph.shape[1] * hh / glyph.shape[0])
    big = cv2.resize(glyph, (ww, hh), interpolation=cv2.INTER_AREA)
    roi = img[clef_y:clef_y + hh, 18:18 + ww]
    roi[:] = np.minimum(roi, big[:roi.shape[0], :roi.shape[1]])
    for y in rows:
        for i in range(12):
            x = 125 + i * 54
            cv2.ellipse(img, (x, y), (13, 9), -20, 0, 360, 0, -1)
            cv2.line(img, (x + 12, y - 2), (x + 12, y - 3 * SP - 8), 0, 3)
            if barlines and i % 4 == 3:
                cv2.line(img, (x + 27, y - 3 * SP), (x + 27, y + SP), 0, 3)
    return img


def run(img: np.ndarray, tmp_path: Path):
    p = tmp_path / "paper.png"
    cv2.imwrite(str(p), img)
    return ENGINE.recognize(SourceDocument.open(p), lambda *_: None)


def test_ruled_staff_paper_with_one_giant_clef_is_refused(tmp_path):
    with pytest.raises(OmrError) as e:
        run(staff_paper(), tmp_path)
    assert e.value.code in ("unsupported_sheet", "recognition_failed")


def test_staves_without_a_gap_are_refused_even_with_barlines(tmp_path):
    with pytest.raises(OmrError):
        run(staff_paper(barlines=True), tmp_path)


def test_oversized_clef_never_becomes_notes(tmp_path):
    """A proper single-staff line with the same oversized clef: either refused, or exactly the 12 drawn notes -
    never extra 'notes' made of the clef's curls and bowl."""
    img = staff_paper(proper_gaps=True, barlines=True)
    try:
        res = run(img, tmp_path)
    except OmrError:
        return
    assert len(res.notes) == 12, [n.midi for n in res.notes]
    W = img.shape[1]
    assert all(n.bbox.x * W > 100 for n in res.notes), "a note was found inside the clef area"
    assert {n.midi for n in res.notes} == {67}      # G4 on the second line (treble clef)


def _custom_xml(bars: list[str], beats=4) -> str:
    out = ["<?xml version='1.0'?><score-partwise version='3.1'><part-list><score-part id='P1'/></part-list><part id='P1'>"]
    for i, b in enumerate(bars, 1):
        out.append(f"<measure number='{i}'>")
        if i == 1:
            out.append(f"<attributes><divisions>1</divisions><time><beats>{beats}</beats><beat-type>4</beat-type></time>"
                       "<clef><sign>G</sign><line>2</line></clef></attributes>")
        out.append(b + "</measure>")
    return "".join(out) + "</part></score-partwise>"


def _q(step, octv, dur=1, typ="quarter"):
    return f"<note><pitch><step>{step}</step><octave>{octv}</octave></pitch><duration>{dur}</duration><type>{typ}</type></note>"


def test_two_or_three_inconsistent_measures_are_refused(tmp_path):
    """Printed 4/4 but every bar holds 6 beats: with only 3 measures the old gate (>= 4 measures) let it through."""
    bar = "".join(_q(s, 4) for s in "CDEFGA")
    png = F.render_musicxml_to_png(_custom_xml([bar, bar, bar]), scale=100, width=1700)
    with pytest.raises(OmrError) as e:
        run(cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE), tmp_path)
    assert e.value.code == "recognition_failed" and "not reliable" in e.value.message


def test_a_consistent_two_measure_score_is_still_accepted(tmp_path):
    bar = "".join(_q(s, 4) for s in "CDEF")
    png = F.render_musicxml_to_png(_custom_xml([bar, bar]), scale=100, width=1700)
    res = run(cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE), tmp_path)
    assert len(res.notes) == 8


def test_touching_staves_with_a_clef_each_are_refused(tmp_path):
    """Three proper-looking 5-line staves stacked with only ONE line spacing between them."""
    W, H = 744, 420
    img = np.full((H, W), 255, np.uint8)
    glyph = treble_clef_glyph()
    hh = int(4 * SP * 1.45)
    big = cv2.resize(glyph, (int(glyph.shape[1] * hh / glyph.shape[0]), hh), interpolation=cv2.INTER_AREA)
    for r in range(3):
        top = 30 + r * (4 * SP + SP)
        for k in range(5):
            cv2.line(img, (0, top + SP * k), (W, top + SP * k), 0, 3)
        roi = img[top - 20:top - 20 + hh, 20:20 + big.shape[1]]
        roi[:] = np.minimum(roi, big[:roi.shape[0], :roi.shape[1]])
        for i in range(10):
            x = 130 + i * 56
            cv2.ellipse(img, (x, top + 3 * SP), (13, 9), -20, 0, 360, 0, -1)
            cv2.line(img, (x + 12, top + 3 * SP - 2), (x + 12, top - 6), 0, 3)
    with pytest.raises(OmrError):
        run(img, tmp_path)
