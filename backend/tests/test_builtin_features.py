"""Real-world notation features of the built-in recognizer, each checked against independent ground truth
(Verovio-rendered MusicXML, read by app.omr.musicxml). See tests/feature_fixtures.py.

Supported and measured here: mid-staff clef changes, eighth-note triplets (validated by bar arithmetic),
8va brackets, and robustness against fingerings / slurs / staccato / dynamics / tempo text.
NOT supported (and tested as such): quarter-note triplets, 15ma/15mb, 8vb drawing check, ties (re-attacked).
"""
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import feature_fixtures as FF  # noqa: E402
from app.documents import SourceDocument  # noqa: E402
from app.omr.builtin.engine import BuiltinOpenCvEngine  # noqa: E402

ENGINE = BuiltinOpenCvEngine()
_REPORT: list[str] = []


def run(img_bytes: bytes, tmp_path: Path, ext=".png"):
    p = tmp_path / f"in{ext}"
    p.write_bytes(img_bytes)
    return ENGINE.recognize(SourceDocument.open(p), lambda *_: None)


@pytest.fixture(scope="module", autouse=True)
def _print_report():
    yield
    print("\n==== built-in OMR feature fixtures (pitch+onset / +duration, measure-relative) ====")
    for line in _REPORT:
        print(line)


@pytest.mark.parametrize("name,floor", [
    ("clefs", 0.98),        # clef changes in both hands, both directions
    ("ottava", 0.97),       # 8va brackets
    ("decorated", 0.97),    # fingerings, slurs, staccato, accents, dynamics, tempo text
    ("triplets", 0.90),     # eighth triplets (numbered and unnumbered); quarter triplets are NOT supported
    ("czerny", 0.90),       # everything together, like the vintage arpeggio exercise
])
def test_feature_fixture_accuracy(name, floor, tmp_path):
    res = run(FF.render(name), tmp_path)
    po, full, nt, ng = FF.accuracy(name, res)
    _REPORT.append(f"{name:10s} truth {nt:3d} got {ng:3d}  pitch+onset {po:6.1%}  +duration {full:6.1%}")
    assert po >= floor and full >= floor - 0.03, (name, po, full)


def test_triplets_are_only_assumed_when_the_bar_adds_up(tmp_path):
    res = run(FF.render("triplets"), tmp_path)
    assert any("read as triplets" in w for w in res.warnings)       # the engine says what it assumed
    # beamed groups of three eighths in plain 4/4 music (no triplets) must keep their normal length
    from app.omr.builtin.engine import BuiltinOpenCvEngine as E  # noqa: F401
    plain = FF.score([(FF.note("C", 4, 6, beam="begin") + FF.note("D", 4, 6, beam="continue") + FF.note("E", 4, 6, beam="continue")
                       + FF.note("F", 4, 6, beam="end") + FF.note("G", 4, 24), FF.lh_chords(2, ("C", "E", "G"))),
                      (FF.note("C", 5, 48), FF.note("C", 3, 48, staff=2))] * 2)
    png = FF.F.render_musicxml_to_png(plain, scale=100, width=1700)
    res2 = run(png, tmp_path)
    assert not any("read as triplets" in w for w in res2.warnings)
    assert all(abs(n.duration_beats - round(n.duration_beats * 2) / 2) < 1e-6 for n in res2.notes)   # no 1/3 beats


def test_fifteen_ma_is_reported_not_silently_wrong(tmp_path):
    res = run(FF.render("ottava15"), tmp_path)
    assert any("label other than '8'" in w for w in res.warnings)


@pytest.mark.parametrize("variant", ["rot+1deg", "rot-1deg", "jpeg-q70"])
def test_czerny_survives_degradation(variant, tmp_path):
    img = cv2.imdecode(np.frombuffer(FF.render("czerny"), np.uint8), cv2.IMREAD_GRAYSCALE)
    if variant.startswith("rot"):
        a = 1.0 if "+" in variant else -1.0
        h, w = img.shape
        M = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0)
        img = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)
        data, ext = cv2.imencode(".png", img)[1].tobytes(), ".png"
    else:
        data, ext = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes(), ".jpg"
    res = run(data, tmp_path, ext)
    po, full, nt, ng = FF.accuracy("czerny", res)
    _REPORT.append(f"czerny/{variant:9s} pitch+onset {po:6.1%}  +duration {full:6.1%}")
    assert po >= 0.85, (variant, po, full)
