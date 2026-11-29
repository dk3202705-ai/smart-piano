"""Accuracy + robustness tests for the built-in OpenCV recognizer.

Ground truth comes from hand-written MusicXML rendered by Verovio (real engraving), see
fixtures_gen.py. Run with `pytest -s tests/test_builtin_omr.py` to see the accuracy table.
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import fixtures_gen as F  # noqa: E402
from app.documents import SourceDocument  # noqa: E402
from app.omr.base import RecognitionFailedError, UnsupportedSheetError  # noqa: E402
from app.omr.builtin.engine import BuiltinOpenCvEngine  # noqa: E402

PIECES = F.pieces()
ENGINE = BuiltinOpenCvEngine()
_REPORT: list[str] = []


def run_engine(data: bytes, tmp_path: Path, suffix: str = ".png"):
    path = tmp_path / f"in{suffix}"
    path.write_bytes(data)
    return ENGINE.recognize(SourceDocument.open(path), lambda *_: None)


def score(piece: str, res):
    nt, ng, po, fo = F.match_notes(PIECES[piece].truth, res.notes)
    return nt, ng, po / nt, fo / nt


def png_to_gray(png: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)


def encode(img: np.ndarray, ext=".png", q=95) -> bytes:
    params = [cv2.IMWRITE_JPEG_QUALITY, q] if ext == ".jpg" else []
    ok, buf = cv2.imencode(ext, img, params)
    assert ok
    return buf.tobytes()


@pytest.fixture(scope="module", autouse=True)
def _print_report():
    yield
    print("\n==== built-in OMR accuracy (pitch+onset / pitch+onset+duration) ====")
    for line in _REPORT:
        print(line)


# ---------------------------------------------------------------------------
# Accuracy per fixture (Leipzig engraving at the default scale)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", list(PIECES))
def test_leipzig_fixture_accuracy(name, tmp_path):
    png = F.render_musicxml_to_png(PIECES[name].xml)
    res = run_engine(png, tmp_path)
    nt, ng, pitch, full = score(name, res)
    _REPORT.append(f"leipzig  {name:12s} truth={nt:3d} got={ng:3d} pitch={pitch:6.1%} full={full:6.1%} "
                   f"ts={res.time_signatures[0][1:]}/{res.time_signature_source} key={res.key_fifths}")
    assert res.supports_highlight and all(n.bbox for n in res.notes)
    assert pitch >= 0.97 and full >= 0.97, (name, pitch, full)
    # time signature must be read (not guessed) on all these fixtures
    p = PIECES[name]
    assert res.time_signature_source == "detected"
    assert res.time_signatures[0][1:] == (p.beats, p.beat_type)
    assert res.key_fifths == p.fifths


@pytest.mark.parametrize("font", ["Bravura", "Leland", "Gootville", "Petaluma"])
def test_other_fonts_aggregate_accuracy(font, tmp_path):
    """NOTE: the glyph-template bank was built from all five Verovio fonts (Leipzig, Bravura,
    Leland, Gootville, Petaluma), so this is NOT a held-out-font test."""
    tot = tot_p = tot_f = 0
    for name, p in PIECES.items():
        png = F.render_musicxml_to_png(p.xml, font=font)
        res = run_engine(png, tmp_path)
        nt, ng, pitch, full = score(name, res)
        tot += nt
        tot_p += pitch * nt
        tot_f += full * nt
        _REPORT.append(f"{font.lower():8s} {name:12s} truth={nt:3d} got={ng:3d} pitch={pitch:6.1%} full={full:6.1%}")
    _REPORT.append(f"{font.lower():8s} AGGREGATE    pitch={tot_p / tot:6.1%} full={tot_f / tot:6.1%}")
    assert tot_p / tot >= 0.88 and tot_f / tot >= 0.88


# ---------------------------------------------------------------------------
# Robustness: skew, JPEG, resolution, noise
# ---------------------------------------------------------------------------
def _rotate(gray: np.ndarray, deg: float) -> np.ndarray:
    h, w = gray.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0)
    return cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)


def _noise(gray: np.ndarray, sigma=10) -> np.ndarray:
    rng = np.random.default_rng(0)
    return np.clip(gray.astype(np.float32) + rng.normal(0, sigma, gray.shape), 0, 255).astype(np.uint8)


VARIANTS = {
    "rot+1deg": lambda g: encode(_rotate(g, 1.0)),
    "rot-1deg": lambda g: encode(_rotate(g, -1.0)),
    "jpeg-q60": lambda g: encode(g, ".jpg", 60),
    "scale-0.6": lambda g: encode(cv2.resize(g, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA)),
    "scale-0.45+jpeg": lambda g: encode(cv2.resize(g, None, fx=0.45, fy=0.45, interpolation=cv2.INTER_AREA), ".jpg", 75),
    "noise": lambda g: encode(_noise(g)),
}
MIN_ACC = {"rot+1deg": 0.95, "rot-1deg": 0.95, "jpeg-q60": 0.95, "scale-0.6": 0.9, "scale-0.45+jpeg": 0.85, "noise": 0.95}


@pytest.mark.parametrize("variant", list(VARIANTS))
@pytest.mark.parametrize("name", ["melody", "grand", "rhythm"])
def test_degraded_inputs(name, variant, tmp_path):
    g = png_to_gray(F.render_musicxml_to_png(PIECES[name].xml))
    data = VARIANTS[variant](g)
    res = run_engine(data, tmp_path, ".jpg" if "jpeg" in variant else ".png")
    nt, ng, pitch, full = score(name, res)
    _REPORT.append(f"{variant:16s} {name:8s} truth={nt:3d} got={ng:3d} pitch={pitch:6.1%} full={full:6.1%}")
    floor = MIN_ACC[variant]
    if name == "rhythm" and variant.startswith("scale"):
        # beam-stub / dotted-16th rhythms are the first thing to break when staff space < ~9px
        floor = {"scale-0.6": 0.80, "scale-0.45+jpeg": 0.55}[variant]
    assert pitch >= floor and full >= floor - 0.03, (name, variant, pitch, full)


def test_pdf_input_multi_page(tmp_path):
    p = PIECES["long"]
    pngs = F.render_musicxml_pages(p.xml, width=2100, height=700, adjust_height=False)
    assert len(pngs) >= 2
    pdf = F.pngs_to_pdf(pngs)
    res = run_engine(pdf, tmp_path, ".pdf")
    nt, ng, pitch, full = score("long", res)
    _REPORT.append(f"pdf x{len(pngs)} pages  long     truth={nt:3d} got={ng:3d} pitch={pitch:6.1%} full={full:6.1%}")
    assert res.page_count == len(pngs)
    assert {n.page for n in res.notes} == set(range(len(pngs)))
    assert [m.index for m in res.measures] == list(range(1, len(res.measures) + 1))
    assert pitch >= 0.95 and full >= 0.95


def test_bbox_highlight_geometry(tmp_path):
    """Note boxes must be normalised, and lie inside their measure's box on the same page."""
    res = run_engine(F.render_musicxml_to_png(PIECES["grand"].xml), tmp_path)
    by_idx = {m.index: m for m in res.measures}
    for n in res.notes:
        b = n.bbox
        assert 0 <= b.x <= 1 and 0 <= b.y <= 1 and b.w > 0 and b.h > 0
        m = by_idx[n.measure]
        assert m.page == n.page
        cx, cy = b.x + b.w / 2, b.y + b.h / 2
        assert m.bbox.x - 0.01 <= cx <= m.bbox.x + m.bbox.w + 0.01
        assert m.bbox.y - 0.01 <= cy <= m.bbox.y + m.bbox.h + 0.01


def test_bbox_survives_rotation(tmp_path):
    """After deskew the boxes must still be expressed in the ORIGINAL (rotated) page frame."""
    g = png_to_gray(F.render_musicxml_to_png(PIECES["melody"].xml))
    rot = _rotate(g, 1.5)
    res = run_engine(encode(rot), tmp_path)
    assert abs(res.stats["max_skew_deg"]) > 0.5
    h, w = rot.shape
    dark = 0
    for n in res.notes:
        x0, x1 = int(n.bbox.x * w), int((n.bbox.x + n.bbox.w) * w)
        y0, y1 = int(n.bbox.y * h), int((n.bbox.y + n.bbox.h) * h)
        patch = rot[y0:y1, x0:x1]
        if patch.size and (patch < 100).mean() > 0.2:   # the box really sits on ink
            dark += 1
    assert dark >= 0.9 * len(res.notes)


# ---------------------------------------------------------------------------
# Failure handling: never invent music
# ---------------------------------------------------------------------------
def _text_page() -> np.ndarray:
    img = np.full((1600, 1200), 255, np.uint8)
    for i in range(30):
        cv2.putText(img, "The quick brown fox jumps over the lazy dog 0123456789", (60, 80 + 45 * i),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, 0, 2, cv2.LINE_AA)
    return img


def _photo_like() -> np.ndarray:
    rng = np.random.default_rng(1)
    base = cv2.GaussianBlur(rng.integers(0, 255, (1000, 1400), dtype=np.uint8), (0, 0), 6)
    return np.clip(base.astype(np.float32) * 0.6 + 80, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("make", [
    lambda: np.full((1200, 900), 255, np.uint8),
    _text_page,
    _photo_like,
    lambda: np.random.default_rng(2).integers(0, 255, (900, 900), dtype=np.uint8),
], ids=["blank", "text", "photo", "noise"])
def test_non_music_is_rejected(make, tmp_path):
    with pytest.raises((UnsupportedSheetError, RecognitionFailedError)):
        run_engine(encode(make()), tmp_path)


def test_staves_without_notes_is_failure(tmp_path):
    img = np.full((600, 1800), 255, np.uint8)
    for k in range(5):
        cv2.line(img, (100, 200 + 16 * k), (1700, 200 + 16 * k), 0, 2)
    with pytest.raises(RecognitionFailedError):
        run_engine(encode(img), tmp_path)


# ---------------------------------------------------------------------------
# Real-world regression: beginner scale with coloured letter names under each note
# ---------------------------------------------------------------------------
def test_user_scale_with_letter_names():
    """447x447 JPEG, two staves (treble C4..C6, bass C2..C4), big coloured letters + logo.

    Letters/logo must not be read as notes; all 30 pitches must come out right."""
    path = HERE / "fixtures" / "user_scale_with_letters.jpeg"
    if not path.exists():  # third-party image: kept out of the git repository
        pytest.skip("user_scale_with_letters.jpeg not present")
    res = ENGINE.recognize(SourceDocument.open(path), lambda *_: None)
    pitches = [n.midi for n in sorted(res.notes, key=lambda n: n.start_beat)]
    treble = [60, 62, 64, 65, 67, 69, 71, 72, 74, 76, 77, 79, 81, 83, 84]
    bass = [36, 38, 40, 41, 43, 45, 47, 48, 50, 52, 53, 55, 57, 59, 60]
    _REPORT.append(f"user JPEG letters: {len(pitches)} notes (expected 30)")
    assert pitches == treble + bass
    assert all(n.duration_beats == 1.0 for n in res.notes)


def test_text_labels_and_logo_are_not_notes(tmp_path):
    """Coloured letter names under the staff, a round logo and footer text must not become notes."""
    p = PIECES["melody"]
    g = png_to_gray(F.render_musicxml_to_png(p.xml))
    g = np.vstack([g, np.full((140, g.shape[1]), 255, np.uint8)])                  # white footer margin
    rgb = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
    res0 = run_engine(encode(g), tmp_path)
    m_bottom = {m.index: int((m.bbox.y + m.bbox.h) * g.shape[0]) for m in res0.measures}
    for n in res0.notes:
        x = int((n.bbox.x + n.bbox.w / 2) * g.shape[1])
        y = m_bottom[n.measure] + 38
        cv2.putText(rgb, "BDOQ"[int(n.start_beat) % 4], (x - 14, y), cv2.FONT_HERSHEY_DUPLEX, 1.4, (0, 0, 255), 4, cv2.LINE_AA)
    cv2.circle(rgb, (80, g.shape[0] - 60), 22, (0, 0, 0), -1)                       # filled "logo" blob
    cv2.putText(rgb, "www.example.com  (c) 2024", (200, g.shape[0] - 40), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (60, 60, 60), 1)
    ok, buf = cv2.imencode(".jpg", rgb, [cv2.IMWRITE_JPEG_QUALITY, 80])
    res = run_engine(buf.tobytes(), tmp_path, ".jpg")
    nt, ng, pitch, full = score("melody", res)
    _REPORT.append(f"letters+logo overlay melody truth={nt} got={ng} pitch={pitch:.1%} full={full:.1%}")
    assert ng == nt and pitch >= 0.97


def test_very_low_resolution_gets_a_clear_error():
    """Staff space of ~3 px (a ~57 dpi web image) cannot be read: say so explicitly instead of guessing."""
    import cv2

    from app.omr.base import UnsupportedSheetError

    img = cv2.imdecode(np.frombuffer(F.render_musicxml_to_png(PIECES["melody"].xml), np.uint8), cv2.IMREAD_GRAYSCALE)
    tiny = cv2.resize(img, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)  # staff space ~3 px
    path = Path(__import__("tempfile").mkdtemp()) / "tiny.png"
    cv2.imwrite(str(path), tiny)
    with pytest.raises(UnsupportedSheetError, match="resolution is too low"):
        ENGINE.recognize(SourceDocument.open(path), lambda *_: None)
