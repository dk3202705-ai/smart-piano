"""Page normalisation + staff / system detection for the built-in recognizer.

Everything downstream works in a *normalised* frame: the page is rescaled so
that one staff space is ~`TARGET_UNIT` pixels and deskewed. `Normalized.to_orig_bbox`
maps boxes back to the original page frame.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ..base import UnsupportedSheetError

TARGET_UNIT = 14.0
MIN_UNIT_PX = 3.5  # below this the symbols are too small to classify (4 px still works, but is fragile)


@dataclass
class Staff:
    lines: list[float]            # y of the 5 lines, top to bottom (normalised px)
    x0: int
    x1: int
    unit: float                   # staff space (px)
    index: int = 0                # global index on the page
    system: int = 0
    pos_in_system: int = 0

    @property
    def top(self) -> float:
        return self.lines[0]

    @property
    def bottom(self) -> float:
        return self.lines[-1]


@dataclass
class Normalized:
    gray: np.ndarray
    binary: np.ndarray            # uint8 0/255, ink = 255
    unit: float
    thickness: float
    M: np.ndarray                 # 2x3 affine original -> normalised
    orig_shape: tuple[int, int]
    angle: float = 0.0
    scale: float = 1.0

    def to_orig_bbox(self, x0: float, y0: float, x1: float, y1: float):
        inv = cv2.invertAffineTransform(self.M)
        pts = np.array([[x0, y0, 1], [x1, y0, 1], [x1, y1, 1], [x0, y1, 1]], dtype=np.float64)
        out = pts @ inv.T
        h, w = self.orig_shape
        xs = np.clip(out[:, 0] / w, 0, 1)
        ys = np.clip(out[:, 1] / h, 0, 1)
        return float(xs.min()), float(ys.min()), float(xs.max() - xs.min()), float(ys.max() - ys.min())


# ---------------------------------------------------------------------------
def _runs(col_bool: np.ndarray):
    """Return start indices and lengths of True runs and False runs for a 1-D bool array."""
    d = np.diff(col_bool.astype(np.int8))
    edges = np.flatnonzero(d) + 1
    bounds = np.concatenate(([0], edges, [len(col_bool)]))
    lens = np.diff(bounds)
    vals = col_bool[bounds[:-1]]
    return vals, lens


def estimate_unit(binary: np.ndarray) -> tuple[float, float]:
    """Estimate (staff_space, line_thickness) from vertical run lengths.

    Returns (0, 0) if the image does not look like it contains staves."""
    b = binary > 0
    h, w = b.shape
    black_hist = np.zeros(200)
    pitch_hist = np.zeros(400)
    step = max(1, w // 600)
    for x in range(0, w, step):
        vals, lens = _runs(b[:, x])
        if len(lens) < 3:
            continue
        for i in range(len(lens) - 1):
            if vals[i]:
                if lens[i] < 200:
                    black_hist[lens[i]] += 1
                s = lens[i] + lens[i + 1]
                if s < 400 and not vals[i + 1]:
                    pitch_hist[s] += 1
    if pitch_hist.sum() == 0:
        return 0.0, 0.0
    # smooth pitch histogram a little (+-1) and take the mode
    k = np.array([0.5, 1.0, 0.5])
    ph = np.convolve(pitch_hist, k, mode="same")
    ph[:4] = 0
    pitch = int(np.argmax(ph))
    bh = black_hist.copy()
    bh[0] = 0
    bh[int(pitch * 0.5):] = 0
    t = float(np.argmax(bh)) if bh.sum() else 1.0
    t = max(1.0, t)
    return float(pitch - t), t


def estimate_skew(binary: np.ndarray, max_angle: float = 3.0) -> float:
    small = cv2.resize(binary, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    h, w = small.shape
    c = (w / 2, h / 2)

    def score(a: float) -> float:
        M = cv2.getRotationMatrix2D(c, a, 1.0)
        r = cv2.warpAffine(small, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
        rs = r.sum(axis=1, dtype=np.float64)
        return float(np.var(np.diff(rs)))

    best_a, best_s = 0.0, score(0.0)
    for a in np.arange(-max_angle, max_angle + 1e-6, 0.25):
        s = score(a)
        if s > best_s:
            best_a, best_s = float(a), s
    for a in np.arange(best_a - 0.25, best_a + 0.2501, 0.05):
        s = score(a)
        if s > best_s:
            best_a, best_s = float(a), s
    return best_a


def _otsu(gray: np.ndarray) -> np.ndarray:
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, bw = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    return bw


def normalize_page(gray: np.ndarray) -> Normalized:
    h, w = gray.shape
    bw0 = _otsu(gray)
    if bw0.mean() > 255 * 0.5:      # inverted scan (white ink on black)
        gray = 255 - gray
        bw0 = _otsu(gray)
    u0, t0 = estimate_unit(bw0)
    if u0 < 3 or u0 > 120:
        raise UnsupportedSheetError(
            "No staff lines were found on this page. The built-in recognizer needs clean, printed sheet music.",
            f"estimated staff space {u0:.1f}px",
        )
    if u0 < MIN_UNIT_PX:
        raise UnsupportedSheetError(
            f"The image resolution is too low to read the notes: the staff lines are only about {u0:.0f} px apart "
            "(roughly 57 dpi). The recognizer needs at least ~4 px and works reliably from ~8 px (about 150 dpi). "
            "Upload a larger version of the score, or export the PDF / image at a higher resolution.",
            f"estimated staff space {u0:.1f}px",
        )
    scale = TARGET_UNIT / u0
    if abs(scale - 1.0) < 0.04:
        scale = 1.0
    if scale != 1.0:
        interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        g = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=interp)
    else:
        g = gray
    S = np.array([[scale, 0, 0], [0, scale, 0]], dtype=np.float64)
    bw = _otsu(g)
    angle = estimate_skew(bw)
    M = S
    if abs(angle) >= 0.05:
        gh, gw = g.shape
        R = cv2.getRotationMatrix2D((gw / 2, gh / 2), angle, 1.0)
        g = cv2.warpAffine(g, R, (gw, gh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=255)
        M = (np.vstack([R, [0, 0, 1]]) @ np.vstack([S, [0, 0, 1]]))[:2]
        bw = _otsu(g)
    u, t = estimate_unit(bw)
    if u < 3:
        u, t = TARGET_UNIT, 1.5
    return Normalized(gray=g, binary=bw, unit=u, thickness=t, M=M, orig_shape=(h, w), angle=angle, scale=scale)


# ---------------------------------------------------------------------------
def detect_staves(nz: Normalized) -> list[Staff]:
    bw = nz.binary
    u, t = nz.unit, nz.thickness
    h, w = bw.shape
    klen = int(max(8, 6 * u))
    lines = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (klen, 1)))
    rows = (lines > 0).sum(axis=1).astype(np.float64)
    min_len = max(8 * u, 0.2 * rows.max() if rows.max() else 0)
    cand = rows >= min_len
    # group consecutive rows into line centres
    centres: list[float] = []
    y = 0
    while y < h:
        if cand[y]:
            y2 = y
            while y2 + 1 < h and cand[y2 + 1]:
                y2 += 1
            wts = rows[y:y2 + 1]
            if (y2 - y + 1) <= max(4, 3 * t):
                centres.append(float((np.arange(y, y2 + 1) * wts).sum() / wts.sum()))
            y = y2 + 1
        else:
            y += 1
    # find groups of 5 with equal spacing ~u+t
    pitch = u + t
    staves: list[Staff] = []
    i = 0
    n = len(centres)
    while i <= n - 5:
        grp = centres[i:i + 5]
        gaps = np.diff(grp)
        if np.all(np.abs(gaps - np.median(gaps)) < 0.2 * pitch) and 0.7 * pitch < np.median(gaps) < 1.3 * pitch:
            # horizontal extent: columns with >=3 of the 5 line rows set
            band = lines[int(grp[0] - 1):int(grp[-1] + 2)]
            colsum = np.zeros(w)
            for yy in grp:
                yi = int(round(yy))
                colsum += (lines[max(0, yi - 1):yi + 2].max(axis=0) > 0)
            xs = np.flatnonzero(colsum >= 4)
            if len(xs) > 8 * u:
                staves.append(Staff([float(v) for v in grp], int(xs.min()), int(xs.max()), float(np.median(gaps))))
                i += 5
                continue
        i += 1
    if not staves:
        raise UnsupportedSheetError(
            "No staff lines were found on this page. The built-in recognizer needs clean, printed sheet music.",
        )
    for k, s in enumerate(staves):
        s.index = k
    return staves


def group_systems(nz: Normalized, staves: list[Staff]) -> list[list[Staff]]:
    """Group staves joined by a left-edge system barline / brace into systems."""
    bw = nz.binary > 0
    u = nz.unit
    systems: list[list[Staff]] = []
    for s in staves:
        if systems:
            prev = systems[-1][-1]
            y0, y1 = int(prev.bottom + 0.5 * u), int(s.top - 0.5 * u)
            joined = False
            if y1 > y0:
                xa = int(min(prev.x0, s.x0))
                band = bw[y0:y1, max(0, xa - 2):xa + 3]
                cov = band.any(axis=1).mean() if band.size else 0
                # the barline column must be (almost) fully inked between the two staves
                joined = cov > 0.9
                # a larger gap than 2.5 staff heights is never a grand staff
                if s.top - prev.bottom > 9 * u:
                    joined = False
            if joined:
                systems[-1].append(s)
                continue
        systems.append([s])
    for si, sysm in enumerate(systems):
        for pi, s in enumerate(sysm):
            s.system = si
            s.pos_in_system = pi
    return systems


def leftover_staff_line_runs(nz: Normalized, staves: list[Staff]) -> int:
    """Number of long horizontal line bands outside every detected staff. > 0 means some staves of the
    page were not found (typically blurred / very small scans)."""
    h, w = nz.binary.shape
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(15, int(0.12 * w)), 1))
    lines = cv2.morphologyEx(nz.binary, cv2.MORPH_OPEN, k) > 0
    for s in staves:
        lines[max(0, int(s.top - 1.5 * s.unit)):int(s.bottom + 1.5 * s.unit) + 1, :] = False
    rows = lines.sum(axis=1) >= 0.12 * w
    return int(np.sum(np.diff(np.concatenate(([0], rows.astype(int)))) == 1))
