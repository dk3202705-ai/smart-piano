"""Symbol-level analysis: line removal, connected components, template classification."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

import cv2
import numpy as np

from .layout import Normalized, Staff

_TEMPLATES = None


def _load_templates():
    global _TEMPLATES
    if _TEMPLATES is None:
        path = os.path.join(os.path.dirname(__file__), "templates.npz")
        d = np.load(path)
        _TEMPLATES = {
            "labels": [str(x) for x in d["labels"]],
            "sizes": d["sizes"],
            "bitmaps": d["bitmaps"].astype(bool),
        }
    return _TEMPLATES


def classify_shape(mask: np.ndarray, u: float, allowed: tuple[str, ...] | None = None) -> tuple[str | None, float]:
    """Classify a boolean crop (tight bbox) against the glyph template bank.

    Score = IoU of 24x24 resampled bitmaps x size-plausibility (staff-space units)."""
    T = _load_templates()
    h, w = mask.shape
    if h < 2 or w < 2:
        return None, 0.0
    bm = cv2.resize(mask.astype(np.uint8) * 255, (24, 24), interpolation=cv2.INTER_AREA) > 100
    wu, hu = w / u, h / u
    best: dict[str, float] = {}
    for i, label in enumerate(T["labels"]):
        if allowed is not None and label not in allowed:
            continue
        tw, th = T["sizes"][i]
        tb = T["bitmaps"][i]
        inter = np.logical_and(bm, tb).sum()
        union = np.logical_or(bm, tb).sum()
        if union == 0:
            continue
        iou = inter / union
        pen = math.exp(-0.5 * ((math.log(wu / tw) / 0.28) ** 2 + (math.log(hu / th) / 0.28) ** 2))
        s = float(iou * pen)
        if s > best.get(label, 0.0):
            best[label] = s
    if not best:
        return None, 0.0
    lab = max(best, key=best.get)
    return lab, best[lab]


# ---------------------------------------------------------------------------
@dataclass
class CC:
    id: int
    x0: int
    y0: int
    x1: int     # exclusive
    y1: int
    area: int
    cx: float
    cy: float
    label: str | None = None
    score: float = 0.0
    used: bool = False

    @property
    def w(self) -> int:
        return self.x1 - self.x0

    @property
    def h(self) -> int:
        return self.y1 - self.y0


@dataclass
class PageSymbols:
    nl: np.ndarray                # staff-line-free ink (uint8 0/1)
    labels: np.ndarray            # CC label image of nl
    ccs: list[CC]


def remove_staff_lines(nz: Normalized, staves: list[Staff]) -> np.ndarray:
    bw = (nz.binary > 0).astype(np.uint8)
    t = nz.thickness
    thick = cv2.morphologyEx(bw, cv2.MORPH_OPEN, np.ones((int(t) + 3, 1), np.uint8))
    nl = bw.copy()
    h = bw.shape[0]
    for s in staves:
        xs = slice(max(0, s.x0 - 2), s.x1 + 3)
        for y in s.lines:
            ya = max(0, int(math.floor(y - t / 2 - 1)))
            yb = min(h - 1, int(math.ceil(y + t / 2 + 1)))
            nl[ya:yb + 1, xs] &= thick[ya:yb + 1, xs]
    return nl


def label_components(nl: np.ndarray, thickness: float = 2.0) -> PageSymbols:
    # staff-line removal leaves small cuts in thin strokes (flat/sharp bars, rests): re-join them
    closed = cv2.morphologyEx(nl, cv2.MORPH_CLOSE, np.ones((int(thickness) + 3, 3), np.uint8))
    n, lab, stats, cents = cv2.connectedComponentsWithStats(closed, connectivity=8)
    ccs = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        ccs.append(CC(i, int(x), int(y), int(x + w), int(y + h), int(a), float(cents[i][0]), float(cents[i][1])))
    return PageSymbols(nl, lab, ccs)


def cc_mask(ps: PageSymbols, cc: CC) -> np.ndarray:
    return ps.labels[cc.y0:cc.y1, cc.x0:cc.x1] == cc.id


# ---------------------------------------------------------------------------
# Pitch helpers
# ---------------------------------------------------------------------------
SEMI = [0, 2, 4, 5, 7, 9, 11]
LETTERS = "CDEFGAB"
CLEF_BASE = {"G": 4 * 7 + 2, "F": 2 * 7 + 4}       # diatonic number of the bottom line (E4 / G2)
SHARP_ORDER = [3, 0, 4, 1, 5, 2, 6]                # F C G D A E B (step indices)
FLAT_ORDER = [6, 2, 5, 1, 4, 0, 3]                 # B E A D G C F

# standard key-signature positions (steps above the bottom line), by clef
KEY_POS = {
    "G": {"sharp": [8, 5, 9, 6, 3, 7, 4], "flat": [4, 7, 3, 6, 2, 5, 1]},
    "F": {"sharp": [6, 3, 7, 4, 1, 5, 2], "flat": [2, 5, 1, 4, 0, 3, -1]},
}


def diatonic_to_midi(d: int, alter: int = 0) -> int:
    return 12 * (d // 7 + 1) + SEMI[d % 7] + alter


def key_alters(fifths: int) -> dict[int, int]:
    """step index (0=C..6=B) -> alter"""
    out: dict[int, int] = {}
    if fifths > 0:
        for s in SHARP_ORDER[:fifths]:
            out[s] = 1
    elif fifths < 0:
        for s in FLAT_ORDER[:-fifths]:
            out[s] = -1
    return out
