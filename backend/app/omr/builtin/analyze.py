"""Per-staff symbol analysis: header (clef/key/time), noteheads, stems, beams, dots, rests, barlines."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from .layout import Normalized, Staff
from .symbols import (
    CC, CLEF_BASE, KEY_POS, PageSymbols, cc_mask, classify_shape,
)

ACC_LABELS = ("sharp", "flat", "natural")
REST_LABELS = ("rest1", "rest2", "rest4", "rest8", "rest16")
DIGIT_LABELS = tuple(f"digit{d}" for d in range(10)) + ("timeC", "timeCut")


@dataclass
class Header:
    clef: str | None = None            # "G" | "F" | None (not recognised)
    clef_score: float = 0.0
    fifths: int = 0
    time: tuple[int, int] | None = None
    end_x: float = 0.0                  # x after which musical content starts
    notes: list[str] = field(default_factory=list)


@dataclass
class Head:
    cx: float
    cy: float
    x0: float
    y0: float
    x1: float
    y1: float
    hollow: bool
    pos: int = 0                        # steps above the bottom line
    pos_err: float = 0.0
    stem: tuple[float, float, float] | None = None   # (x, ytop, ybottom)
    acc: str | None = None
    dots: int = 0
    area: float = 0.0                   # opened-blob area in staff-space^2
    kind: str = ""                      # hollow heads: holeHalf | holeWhole
    outer_w: float = 0.0
    raw_stem: tuple[float, float, float] | None = None   # stem before the barline-lookalike check


@dataclass
class Chord:
    heads: list[Head]
    stem: tuple[float, float, float] | None
    up: bool = True
    beams: int = 0
    dots: int = 0
    x: float = 0.0
    duration: float = 1.0               # beats (quarter = 1)
    x0: float = 0.0
    x1: float = 0.0
    low_conf: bool = False


@dataclass
class RestEv:
    kind: str
    x: float
    x0: float
    x1: float
    y0: float
    y1: float
    dots: int = 0
    duration: float = 1.0


@dataclass
class StaffAnalysis:
    staff: Staff
    header: Header
    chords: list[Chord]
    rests: list[RestEv]
    barlines: list[float]
    warnings: list[str] = field(default_factory=list)
    # mid-staff (cue-size) clef changes: (x of the clef, "G" | "F"), sorted by x
    clef_changes: list[tuple[float, str]] = field(default_factory=list)
    # 8va/8vb/15ma brackets: (x0, x1, semitone shift)
    ottava: list[tuple[float, float, int]] = field(default_factory=list)
    # candidate beamed groups of exactly three eighth/16th chords (possible triplets)
    tgroups: list[list["Chord"]] = field(default_factory=list)


# ---------------------------------------------------------------------------
def _assign_ccs(ps: PageSymbols, staves: list[Staff]) -> dict[int, list[CC]]:
    """Assign each connected component to the nearest staff (by vertical centre)."""
    out: dict[int, list[CC]] = {s.index: [] for s in staves}
    centres = np.array([(s.top + s.bottom) / 2 for s in staves])
    for cc in ps.ccs:
        k = int(np.argmin(np.abs(centres - cc.cy)))
        s = staves[k]
        u = s.unit
        if abs(cc.cy - centres[k]) > 2 * u + 4.5 * u:
            continue
        if cc.x1 < s.x0 - 0.5 * u or cc.x0 > s.x1 + 0.5 * u:
            continue
        if cc.h > 14 * u:
            continue
        out[s.index].append(cc)
    return out


# ---------------------------------------------------------------------------
def _max_vertical_run(mask: np.ndarray) -> int:
    best = 0
    for col in mask.T:
        d = np.diff(np.concatenate(([0], col.astype(np.int8), [0])))
        st_, en_ = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        if len(st_):
            best = max(best, int((en_ - st_).max()))
    return best


def _has_notehead_hole(mask: np.ndarray, u: float) -> bool:
    """True if the shape encloses a hole as big as the inside of a hollow notehead (> 0.3 u^2).
    Sharps, flats and naturals only enclose tiny holes."""
    m = np.pad(mask.astype(np.uint8), 1)
    cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return False
    return any(hier[0][i][3] >= 0 and cv2.contourArea(c) >= 0.3 * u * u for i, c in enumerate(cnts))


def _has_straight_stem(ps: PageSymbols, cc: CC, u: float) -> bool:
    """A note (head + stem) contains a long, perfectly straight vertical line; a clef does not."""
    m = cc_mask(ps, cc)
    best = 0
    for col in m.T:
        d = np.diff(np.concatenate(([0], col.astype(np.int8), [0])))
        a, b = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        if len(a):
            best = max(best, int((b - a).max()))
    return best >= 2.6 * u and cc.w <= 1.9 * u        # narrow + tall straight line = stemmed note



def analyze_header(ps: PageSymbols, staff: Staff, items: list[CC], opened: np.ndarray | None = None) -> Header:
    u = staff.unit
    hd = Header(end_x=staff.x0)
    # components lying entirely outside the staff band (measure numbers, text) are not header symbols
    items = sorted([c for c in items if c.x0 >= staff.x0 - 0.3 * u
                    and min(c.y1, staff.bottom + 0.2 * u) - max(c.y0, staff.top - 0.2 * u) >= min(0.5 * u, c.h - 1)], key=lambda c: c.x0)
    i = 0
    # skip the left system barline(s)
    while i < len(items) and items[i].w < 0.7 * u and items[i].h >= 3.0 * u and items[i].x0 < staff.x0 + 1.5 * u:
        hd.end_x = max(hd.end_x, items[i].x1)
        i += 1
    if i >= len(items):
        return hd
    # clef: some fonts draw it from several components (bass clef ball/body, dots): merge the
    # components that overlap the first one horizontally, plus small dots right after it
    cc = items[i]
    group = [cc]
    gx1 = cc.x1
    for it in items[i + 1:]:
        if it.x0 < gx1 - 0.2 * u:
            group.append(it)
            gx1 = max(gx1, it.x1)
        elif max(it.w, it.h) <= 0.75 * u and it.x0 < gx1 + 1.4 * u:
            group.append(it)
        else:
            break
    dots = group[1:]
    ux0 = min(c.x0 for c in group); ux1 = max(c.x1 for c in group)
    uy0 = min(c.y0 for c in group); uy1 = max(c.y1 for c in group)
    um = np.zeros((uy1 - uy0, ux1 - ux0), bool)
    for c in group:
        um[c.y0 - uy0:c.y1 - uy0, c.x0 - ux0:c.x1 - ux0] |= cc_mask(ps, c)
    # clefs are usually staff-sized; some graphics draw them much larger (or smaller): try several scales
    lab, sc, sc_best = None, 0.0, 1.0
    for q in (1.0, 1.25, 1.55, 1.9, 2.4, 0.85):
        l_, s_ = classify_shape(um, u * q, allowed=("clefG", "clefF"))
        if l_ and s_ > sc:
            lab, sc, sc_best = l_, s_, q
    if lab and sc >= 0.3 and cc.x0 < staff.x0 + 5 * u and ((lab == "clefG") == ((uy1 - uy0) >= 4.8 * u * min(1.0, sc_best))):
        hd.clef = "G" if lab == "clefG" else "F"
        hd.clef_score = sc
        cc.used = True
        hd.end_x = ux1
        i += 1
        for c in dots:
            c.used = True
        while i < len(items) and items[i].used:
            i += 1
    else:
        hd.notes.append("clef not recognised")
        # A big symbol right at the start of the staff that is not a note (no clef template matched, e.g. an
        # unusual / oversized clef): never let its curls and bowls be read as noteheads.
        if cc.x0 < staff.x0 + 3.5 * u and (uy1 - uy0) >= 2.6 * u and 1.0 * u <= (ux1 - ux0) <= 5.5 * u and cc.area >= 1.5 * u * u \
                and not _has_straight_stem(ps, cc, u):
            for g in group:
                g.used = True
            hd.end_x = max(hd.end_x, ux1)
            i += 1
            while i < len(items) and items[i].used:
                i += 1
    clef = hd.clef or ("G" if staff.pos_in_system == 0 else "F")
    # key signature
    kind = None
    count = 0
    while i < len(items):
        c = items[i]
        if c.x0 - hd.end_x > 1.8 * u or c.h < 1.5 * u or c.h > 3.4 * u or c.w > 1.5 * u:
            break
        cmask = cc_mask(ps, c)
        if _has_notehead_hole(cmask, u):      # a whole-note ring (stack) is a note, not an accidental
            break
        lab, sc = classify_shape(cmask, u, allowed=ACC_LABELS)
        # real key-signature glyphs match at >= 0.6; half-cut note rings only reach ~0.4
        if not lab or sc < 0.5 or lab == "natural":
            break
        if kind is not None and lab != kind:
            break
        pos = (staff.bottom - c.cy) / (u / 2)
        if lab == "flat":
            pos -= 0.5
        exp = KEY_POS[clef][lab][count] if count < 7 else None
        if exp is None or abs(pos - exp) > 1.6:
            break
        kind = lab
        count += 1
        c.used = True
        hd.end_x = c.x1
        i += 1
    if count:
        hd.fifths = count if kind == "sharp" else -count
    # time signature
    digs: list[tuple[CC, str, float]] = []
    unread = 0
    j = i
    last_x = hd.end_x
    mid = (staff.top + staff.bottom) / 2
    while j < len(items):
        c = items[j]
        if c.x0 - last_x > 2.0 * u or c.h < 1.3 * u or c.h > 4.8 * u or c.w > 2.4 * u:
            break
        parts: list[tuple[CC, np.ndarray, float, float]] = []
        m = cc_mask(ps, c)
        if c.h > 3.2 * u:       # stacked digits that touch each other: split at the middle line
            cut = int(round(mid - c.y0))
            parts = [(c, m[:cut], c.y0, mid), (c, m[cut:], mid, c.y1)]
        else:
            parts = [(c, m, c.y0, c.y1)]
        res = []
        ok = True
        for cc_, mm, ya, yb in parts:
            if mm.size == 0:
                ok = False
                break
            rows = np.flatnonzero(mm.any(axis=1))
            cols = np.flatnonzero(mm.any(axis=0))
            if len(rows) == 0:
                ok = False
                break
            mm = mm[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
            lab, sc = classify_shape(mm, u, allowed=DIGIT_LABELS)
            if not lab or sc < 0.4:
                ok = False
                break
            res.append((cc_, lab, ya + rows[0] + mm.shape[0] / 2, sc, cols[0] + c.x0, mm.shape[1]))
        if not ok:
            # a tall, narrow symbol straddling the middle line right after the key signature is a
            # time signature we cannot read (unusual font): consume it so that its bowls are not
            # mistaken for hollow noteheads; the metre is then inferred from the measures
            if (c.h >= 3.0 * u and 1.0 * u <= c.w <= 2.6 * u and abs(c.cy - mid) < 1.2 * u
                    and _max_vertical_run(m) < 2.8 * u and not (opened is not None and opened[c.y0:c.y1, c.x0:c.x1].any())):
                c.used = True
                last_x = c.x1
                unread += 1
                j += 1
                continue
            break
        for cc_, lab, cyy, sc, xx, ww in res:
            digs.append((cc_, lab, cyy))
        c.used = True
        last_x = c.x1
        j += 1
    if unread and not digs:
        hd.end_x = last_x
        hd.notes.append("time signature not readable")
    if digs:
        hd.end_x = last_x
        i = j
        labs = [d[1] for d in digs]
        if "timeC" in labs and len(digs) == 1:
            hd.time = (4, 4)
        elif "timeCut" in labs and len(digs) == 1:
            hd.time = (2, 2)
        else:
            top = sorted([d for d in digs if d[2] < mid], key=lambda d: d[0].x0)
            bot = sorted([d for d in digs if d[2] >= mid], key=lambda d: d[0].x0)
            try:
                num = int("".join(d[1][5:] for d in top)) if top else None
                den = int("".join(d[1][5:] for d in bot)) if bot else None
            except ValueError:
                num = den = None
            if num and den and den in (1, 2, 4, 8, 16, 32) and 1 <= num <= 32:
                hd.time = (num, den)
            else:
                hd.notes.append("time signature digits not understood")
    hd.end_x += 0.2 * u
    return hd


# ---------------------------------------------------------------------------
def _fill_holes_info(nl: np.ndarray, x_from: int, y0: int, y1: int, x1: int):
    """Return list of (hole_cx, hole_cy, hole_w, hole_h, bbox) for holes inside the window."""
    win = nl[y0:y1, x_from:x1]
    cnts, hier = cv2.findContours(win, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    if hier is None:
        return out
    for k, c in enumerate(cnts):
        if hier[0][k][3] < 0:   # outer contour
            continue
        x, y, w, h = cv2.boundingRect(c)
        out.append((x_from + x + w / 2, y0 + y + h / 2, w, h, cv2.contourArea(c), c + np.array([[x_from, y0]])))
    return out


def _vertical_run(nl: np.ndarray, x: int, y_lo: int, y_hi: int, gap: int = 1) -> tuple[int, int] | None:
    """Longest vertical ink run in column x that intersects [y_lo, y_hi]; blank gaps of up to
    `gap` rows (JPEG / thin-stem dropouts) are bridged."""
    H = nl.shape[0]
    ys = np.flatnonzero(nl[:, x] > 0)
    if len(ys) == 0:
        return None
    y_lo = max(0, y_lo)
    y_hi = min(H - 1, y_hi)
    splits = np.flatnonzero(np.diff(ys) > gap + 1) + 1
    best = None
    for seg in np.split(ys, splits):
        a, b = int(seg[0]), int(seg[-1])
        if b < y_lo or a > y_hi:
            continue
        if best is None or (b - a) > (best[1] - best[0]):
            best = (a, b)
    return best


def _find_stem(nl: np.ndarray, cx: float, cy: float, u: float):
    """Search both sides of a head centre for a stem column; return (x, ytop, ybottom) or None."""
    best = None
    for sign in (1, -1):
        for off in np.arange(0.3, 0.95, 1.0 / u):
            x = int(round(cx + sign * off * u))
            if x < 0 or x >= nl.shape[1]:
                continue
            run = _vertical_run(nl, x, int(cy - 0.45 * u), int(cy + 0.45 * u), gap=max(1, int(0.25 * u)))
            if run and (run[1] - run[0]) >= 2.2 * u:
                length = run[1] - run[0]
                if best is None or length > best[3] + 1:
                    best = (x, run[0], run[1], length)
    if best is None:
        return None
    return (float(best[0]), float(best[1]), float(best[2]))


def _count_runs(col: np.ndarray, min_len: int) -> int:
    if len(col) == 0:
        return 0
    d = np.diff(np.concatenate(([0], col.astype(np.int8), [0])))
    starts = np.flatnonzero(d == 1)
    ends = np.flatnonzero(d == -1)
    return int(np.sum((ends - starts) >= min_len))


def _col_runs(col: np.ndarray, min_len: int) -> list[tuple[int, int]]:
    d = np.diff(np.concatenate(([0], col.astype(np.int8), [0])))
    starts = np.flatnonzero(d == 1)
    ends = np.flatnonzero(d == -1)
    return [(int(a), int(b)) for a, b in zip(starts, ends) if b - a >= min_len]


def _beam_count(nl: np.ndarray, stem: tuple[float, float, float], up: bool, u: float) -> int:
    """Number of beams/flags at the free end of a stem. Beams and flags START at the stem end and follow each
    other closely; a slur arc or a fingering digit that merely passes near the stem does not (it is ignored)."""
    xs, ya, yb = stem
    H, W = nl.shape
    if up:
        wy0, wy1 = int(ya) - 1, int(ya + 1.7 * u)
    else:
        wy0, wy1 = int(yb - 1.7 * u), int(yb) + 1
    wy0 = max(0, wy0)
    wy1 = min(H, wy1)
    min_len = max(3, int(0.2 * u))
    best = 0
    for side in (+1, -1):
        for off in (0.4, 0.55, 0.7, 0.85):
            x = int(round(xs + side * off * u))
            if not 0 <= x < W:
                continue
            runs = [(wy0 + a, wy0 + b) for a, b in _col_runs(nl[wy0:wy1, x] > 0, min_len)]
            if not runs:
                continue
            count = 0
            lead = 0.55 * u

            def ok_run(a_: int, b_: int, first: bool, limit: float) -> bool:
                if limit <= (0.55 if first else 0.8) * u + 1e-6:
                    return True
                # flag curls reach this column only with their upper/outer part: accept a run that is farther
                # from the stem end if it is SHORT and exists on the RIGHT side only (a slur crossing the stem
                # has ink on both sides; slur arcs and beams run on for several staff spaces)
                if side != +1 or not first:
                    return False
                mid = (a_ + b_) // 2
                row = nl[mid] > 0
                e = x
                while e + 1 < W and (row[e + 1] or (e + 2 < W and row[e + 2])):
                    e += 1
                short = (e - x) <= 1.5 * u         # flag curls are short; slur arcs and beams run on
                xl = int(round(xs - off * u))
                left_free = not (0 <= xl < W and nl[a_:b_ + 1, xl].any())
                thick = (b_ - a_ + 1) >= 0.32 * u    # flag strokes are heavy; slurs are hairlines (~0.2 u)
                return short and left_free and thick and limit <= 1.5 * u
            if up:
                runs.sort()
                edge = ya
                for a_, b_ in runs:
                    if ok_run(a_, b_, count == 0, a_ - edge) and a_ - edge <= 1.5 * u:
                        count += 1
                        edge = b_
                    else:
                        break
            else:
                runs.sort(key=lambda r: -r[1])
                edge = yb
                for a_, b_ in runs:
                    if ok_run(a_, b_, count == 0, edge - b_) and edge - b_ <= 1.5 * u:
                        count += 1
                        edge = a_
                    else:
                        break
            best = max(best, count)
    return min(best, 4)


# ---------------------------------------------------------------------------
def _holes(mask: np.ndarray, min_area: float) -> int:
    m = np.pad(mask.astype(np.uint8), 1)
    cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return 0
    return sum(1 for i, c in enumerate(cnts) if hier[0][i][3] >= 0 and cv2.contourArea(c) >= min_area)


def _find_ottava(ps: PageSymbols, staff: Staff, u: float, warn: list[str]) -> list[tuple[float, float, int]]:
    """8va / 8vb brackets: a label ('8', possibly '8va') followed by a dotted/dashed horizontal line (usually
    ending in a small vertical hook) above (sounds higher) or below (sounds lower) the staff.

    Returns (x_start, x_end, semitone shift). Only brackets whose label is understood are returned; the label
    glyph and the line are erased from the ink image so they cannot be read as notes or beams."""
    nl = ps.nl
    H, W = nl.shape
    out: list[tuple[float, float, int]] = []
    x_a, x_b = int(max(0, staff.x0)), int(min(W, staff.x1 + 2))
    for place in ("above", "below"):
        if place == "above":
            y0, y1 = int(max(0, staff.top - 8 * u)), int(max(0, staff.top - 0.4 * u))
        else:
            y0, y1 = int(min(H, staff.bottom + 0.4 * u)), int(min(H, staff.bottom + 8 * u))
        if y1 - y0 < 3 or x_b - x_a < 10:
            continue
        band = (nl[y0:y1, x_a:x_b] > 0).astype(np.uint8)
        # join the dashes, then keep only thin, long horizontal segments
        closed = cv2.morphologyEx(band, cv2.MORPH_CLOSE, np.ones((1, max(5, int(1.2 * u))), np.uint8))
        longs = cv2.morphologyEx(closed, cv2.MORPH_OPEN, np.ones((1, max(8, int(2.2 * u))), np.uint8))
        n, lab, stats, _ = cv2.connectedComponentsWithStats(longs, connectivity=8)
        for k in range(1, n):
            sx, sy, sw, sh, _a = stats[k]
            if sh > 0.3 * u or sw < 2.2 * u:
                continue
            seg = band[sy:sy + sh, sx:sx + sw]
            cover = float(seg.any(axis=0).mean())          # solid lines ~1.0, dashed/dotted 0.2-0.8
            if not 0.2 <= cover <= 0.9:
                continue
            seg_y = y0 + sy + sh / 2
            x_start, x_end = x_a + sx, x_a + sx + sw
            # label: glyphs just left of / at the start of the line
            glyphs = [c for c in ps.ccs if x_start - 3.2 * u <= c.x0 <= x_start + 0.6 * u
                      and 0.45 * u <= c.h <= 1.9 * u and c.w <= 4.0 * u and abs(c.cy - seg_y) <= 1.6 * u
                      and not (c.y0 > staff.top - 0.2 * u and c.y1 < staff.bottom + 0.2 * u)]
            glyphs.sort(key=lambda c: c.x0)
            if not glyphs:
                continue
            g0 = glyphs[0]
            holes = _holes(cc_mask(ps, g0), max(2.0, 0.012 * u * u))
            shift = 0
            if holes >= 2 and g0.w <= 2.2 * u:
                shift = 12                                   # "8" (possibly followed by "va"/"vb")
            if shift == 0:
                # 15ma/15mb (a hole-less label), 'cresc. - - -' lines etc.: NOT applied. Say so.
                warn.append("A dashed line with a label other than '8' was found near a staff and ignored "
                            "(15ma/15mb are not supported: notes under such a bracket may be 2 octaves too low).")
                continue
            if place == "below":
                shift = -shift
            # hook at the end of the line is part of the bracket: erase everything thin around it
            for g in glyphs:
                if g.x0 < x_start + 0.6 * u:
                    nl[g.y0:g.y1, g.x0:g.x1][cc_mask(ps, g)] = 0
                    g.used = True
            nl[y0 + sy - 1:y0 + sy + sh + 1, x_start:x_end] = 0
            hx0, hx1 = int(x_end - 0.5 * u), int(min(W, x_end + 0.8 * u))
            for c in ps.ccs:
                if hx0 <= c.x0 <= hx1 and c.w <= 0.5 * u and 0.4 * u <= c.h <= 2.2 * u and abs(c.cy - seg_y) <= 1.6 * u \
                        and not (c.y0 > staff.top - 0.2 * u and c.y1 < staff.bottom + 0.2 * u):
                    nl[c.y0:c.y1, c.x0:c.x1][cc_mask(ps, c)] = 0
                    c.used = True
            out.append((float(glyphs[0].x0), float(x_end + 0.8 * u), shift))
    # one bracket can be found as two overlapping line fragments: never apply a shift twice
    merged: list[tuple[float, float, int]] = []
    for x0, x1, sh in sorted(out):
        if merged and merged[-1][2] == sh and x0 <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], x1), sh)
        else:
            merged.append((x0, x1, sh))
    return merged


# ---------------------------------------------------------------------------
CUE_SCALES = (1.0, 0.85, 0.72, 0.6)


def _find_clef_changes(ps: PageSymbols, staff: Staff, content: list[CC], u: float) -> list[tuple[float, str, list[CC]]]:
    """Cue-size clefs in the middle of a staff (treble <-> bass). Classified against the clef templates at
    several scales; real cue clefs score 0.55-0.75, noteheads/stems/digits stay below ~0.35. C clefs are not
    supported (they would be reported as a clef that cannot be read)."""
    mid = (staff.top + staff.bottom) / 2
    out: list[tuple[float, str, list[CC]]] = []
    cands = [c for c in content if not c.used and 1.5 * u <= c.h <= 7.8 * u and 0.8 * u <= c.w <= 3.4 * u
             and c.area >= 0.5 * u * u and abs(c.cy - mid) <= 1.8 * u]
    for c in sorted(cands, key=lambda c: c.x0):
        if c.used:
            continue
        group = [c]
        for d in content:      # clef-F dots can be separate components
            if d is c or d.used or d in cands:
                continue
            if max(d.w, d.h) <= 0.75 * u and c.x1 - 0.4 * u <= d.x0 <= c.x1 + 1.2 * u and c.y0 - 0.3 * u <= d.cy <= c.y1 + 0.3 * u:
                group.append(d)
        best: tuple[str | None, float] = (None, 0.0)
        for grp in ([c] + [d for d in group[1:]], [c]) if len(group) > 1 else ([c],):
            ux0 = min(g.x0 for g in grp); ux1 = max(g.x1 for g in grp)
            uy0 = min(g.y0 for g in grp); uy1 = max(g.y1 for g in grp)
            um = np.zeros((uy1 - uy0, ux1 - ux0), bool)
            for g in grp:
                um[g.y0 - uy0:g.y1 - uy0, g.x0 - ux0:g.x1 - ux0] |= cc_mask(ps, g)
            for sc_ in CUE_SCALES:
                lab, sc = classify_shape(um, u * sc_, allowed=("clefG", "clefF"))
                if lab and sc > best[1]:
                    best = (lab, sc)
                    used = grp
        accept = False
        if best[0]:
            ux0 = min(g.x0 for g in used); ux1 = max(g.x1 for g in used)
            uy0 = min(g.y0 for g in used); uy1 = max(g.y1 for g in used)
            hh, ww = (uy1 - uy0) / u, (ux1 - ux0) / u
            if best[1] >= 0.5:
                accept = True
            elif best[1] >= 0.38:
                # older engravings draw clefs differently from the template fonts: accept a weaker match only if
                # the geometry is clef-like (G: tall with a closed loop; F: compact blob with its two dots)
                if best[0] == "clefG":
                    um2 = np.zeros((uy1 - uy0, ux1 - ux0), bool)
                    for g in used:
                        um2[g.y0 - uy0:g.y1 - uy0, g.x0 - ux0:g.x1 - ux0] |= cc_mask(ps, g)
                    accept = 4.2 <= hh <= 7.8 and 1.4 <= ww <= 3.2 and _holes(um2, 0.05 * u * u) >= 1
                else:
                    accept = 2.2 <= hh <= 3.7 and 1.7 <= ww <= 3.4
        if accept:
            for g in used:
                g.used = True
            out.append(((min(g.x0 for g in used) + max(g.x1 for g in used)) / 2, "G" if best[0] == "clefG" else "F", used))
    return out


# ---------------------------------------------------------------------------
def analyze_staff(
    nz: Normalized,
    ps: PageSymbols,
    staff: Staff,
    items: list[CC],
    opened: np.ndarray,
    skip_header_of: Header | None = None,
) -> StaffAnalysis:
    u = staff.unit
    nl = ps.nl
    H, W = nl.shape
    warn: list[str] = []
    header = analyze_header(ps, staff, items, opened)
    content = [c for c in items if not c.used and c.x0 >= header.end_x - 0.4 * u]
    hx = header.end_x

    # --- clef changes in the middle of the staff (cue-size clefs)
    clef_found = _find_clef_changes(ps, staff, content, u)
    clef_changes = sorted((x, cl) for x, cl, _ in clef_found)
    # a cue clef next to a note must not look like a flag/beam/stem to the rhythm code: erase its ink
    for _, _, grp in clef_found:
        for g in grp:
            nl[g.y0:g.y1, g.x0:g.x1][cc_mask(ps, g)] = 0

    # --- 8va / 8vb / 15ma brackets (label + dashed line)
    ottava = _find_ottava(ps, staff, u, warn)
    content = [c for c in content if not c.used]

    # --- classify symbol-like CCs: accidentals and rests
    accs: list[CC] = []
    rest_ccs: list[CC] = []
    for c in content:
        if c.w > 3.2 * u or c.h > 4.0 * u or c.w < 0.4 * u or c.h < 0.3 * u:
            continue
        lab, sc = classify_shape(cc_mask(ps, c), u, allowed=ACC_LABELS + REST_LABELS)
        if lab and sc >= 0.5:
            c.label, c.score = lab, sc
            if lab in ACC_LABELS:
                accs.append(c)
            else:
                rest_ccs.append(c)
            c.used = True

    # --- noteheads: filled = blobs of the opened image; hollow = ring-shaped holes
    y_lo = int(max(0, staff.top - 5 * u))
    y_hi = int(min(H, staff.bottom + 5 * u))
    x_from = int(max(0, hx))
    x_to = int(min(W, staff.x1 + 2))
    heads: list[Head] = []
    used_mask = np.zeros(nl.shape, dtype=bool)
    for c in accs + rest_ccs + [g for _, _, grp in clef_found for g in grp]:
        pad_ = int(0.3 * u)
        used_mask[max(0, c.y0 - pad_):c.y1 + pad_, max(0, c.x0 - pad_):c.x1 + pad_] = True

    sub = opened[y_lo:y_hi, x_from:x_to].copy()
    sub[used_mask[y_lo:y_hi, x_from:x_to]] = 0
    n, lab_img, stats, cents = cv2.connectedComponentsWithStats(sub, connectivity=8)
    head_area = 0.7 * 1.25 * u * u * 0.8
    for k in range(1, n):
        bx, by, bw_, bh_, area = stats[k]
        if area < 0.35 * head_area or bw_ > 4.2 * u or bh_ > 7 * u:
            continue
        mask = lab_img[by:by + bh_, bx:bx + bw_] == k
        pieces = _split_blob(mask, u)
        for (px, py, pw, ph, pcx, pcy) in pieces:
            cx = x_from + bx + pcx
            cy = y_lo + by + pcy
            if _horizontal_run(nl, cx, cy, u) > 2.7 * u:      # part of a beam, not a head
                continue
            if float(area) / (u * u) / max(1, len(pieces)) < 0.6:   # flag curl / fragment, not a head
                continue
            heads.append(Head(cx, cy, x_from + bx + px, y_lo + by + py, x_from + bx + px + pw, y_lo + by + py + ph, False,
                              area=float(area) / (u * u) / max(1, len(pieces))))

    # hollow heads (half/whole): ring around a small elliptical hole, detected on the ORIGINAL
    # binary image (staff-line removal opens rings that touch lines). A hole cut in two by a staff
    # line (head sitting on a line) is re-assembled from its two fragments.
    bwimg = (nz.binary > 0).astype(np.uint8)
    frags = []
    for (hcx, hcy, hw, hh, harea, ki) in _fill_holes_info(bwimg, x_from, y_lo, y_hi, x_to):
        if 0.3 * u <= hw <= 1.2 * u and 0.08 * u <= hh <= 1.15 * u and harea >= 0.04 * u * u:
            frags.append([hcx, hcy, hw, hh, harea, [ki]])
    frags.sort(key=lambda f: (f[0], f[1]))
    merged_f = []
    usedf = [False] * len(frags)
    t_ = nz.thickness
    for i, f in enumerate(frags):
        if usedf[i]:
            continue
        usedf[i] = True
        cur = f[:]
        for j in range(i + 1, len(frags)):
            g = frags[j]
            if usedf[j]:
                continue
            top, bot = (cur, g) if cur[1] < g[1] else (g, cur)
            gap = (bot[1] - bot[3] / 2) - (top[1] + top[3] / 2)
            gy = ((top[1] + top[3] / 2) + (bot[1] - bot[3] / 2)) / 2
            on_line = abs(((gy - staff.top) / staff.unit) - round((gy - staff.top) / staff.unit)) * staff.unit <= t_ + 1.5   # staff or ledger line grid
            if on_line and (bot[1] + bot[3] / 2) - (top[1] - top[3] / 2) <= 1.2 * u and abs(cur[0] - g[0]) < 0.5 * u and -3 <= gap <= t_ + 1 and abs(cur[2] - g[2]) < 0.35 * u:
                y0_ = top[1] - top[3] / 2
                y1_ = bot[1] + bot[3] / 2
                cur = [(cur[0] + g[0]) / 2, (y0_ + y1_) / 2, max(cur[2], g[2]), y1_ - y0_, cur[4] + g[4], cur[5] + g[5]]
                usedf[j] = True
        merged_f.append(cur)
    for (hcx, hcy, hw, hh, harea, cnts_) in merged_f:
        if not (0.5 * u <= hw <= 1.15 * u and 0.2 * u <= hh <= 1.15 * u) or not (0.16 * u * u <= harea <= 0.68 * u * u):
            continue
        icx, icy = int(hcx), int(hcy)
        if used_mask[min(H - 1, icy), min(W - 1, icx)]:
            continue
        if not _ring_ok(bwimg, cnts_, hcx, hcy, hw, hh, u, nz.thickness):
            if DEBUG_HOLES:
                print("hole rejected", round(hcx), round(hcy), round(hw), round(hh), round(harea), "code", LAST_REJECT, "frags", len(cnts_))
            continue
        heads.append(Head(hcx - 0.6 * u, hcy - 0.5 * u, hcx - 0.6 * u, hcy - 0.5 * u, hcx + 0.6 * u, hcy + 0.5 * u, True))
        heads[-1].cx, heads[-1].cy = hcx, hcy
        heads[-1].kind = LAST_LABEL
        heads[-1].outer_w = LAST_OUTER_W

    # drop filled-head candidates that are clearly smaller than the typical head on this staff
    # (thick beam fragments / flag curls that survived the opening)
    areas = [h.area for h in heads if not h.hollow]
    if len(areas) >= 3:
        med = float(np.median(areas))
        heads = [h for h in heads if h.hollow or h.area >= 0.85 * med]

    # remove duplicate detections (a hollow head's thick parts might also open into a blob)
    heads = _dedupe(heads, u)

    # pitch positions
    for h in heads:
        p = (staff.bottom - h.cy) / (u / 2)
        h.pos = int(round(p))
        h.pos_err = abs(p - h.pos)

    # --- reject text / logos: heads far from the staff need ledger lines, and must lie within
    # ~4 ledger lines of it
    heads = [h for h in heads if -8 <= h.pos <= 16]

    # --- stems
    bar_cols = _barline_columns(nl, staff, hx, u)
    for h in heads:
        h.stem = h.raw_stem = _find_stem(nl, h.cx, h.cy, u)
    # a "stem" that is really a barline (e.g. a lyric letter touching a barline) is not a stem - unless a
    # head INSIDE the staff has the same stem (a long chord stem also crosses the whole staff height)
    inside_stems = [h.stem[0] for h in heads if h.stem is not None and -1 <= h.pos <= 9]
    for h in heads:
        if h.stem is not None and (h.pos < -1 or h.pos > 9) and any(a - 1.5 <= h.stem[0] <= b + 1.5 for a, b in bar_cols):
            if not any(abs(h.stem[0] - x) <= 1.5 for x in inside_stems):
                h.stem = None
    # evidence for notes outside the staff: a ledger line (may vanish in low-res scans), or - only for
    # notes within two ledger lines of the staff - a stem
    heads = [h for h in heads if (h.stem is not None and -4 <= h.pos <= 12) or _ledger_ok(bwimg, h, staff, u, nz.thickness)]
    # a head that has real ledger-line evidence keeps its stem even if that stem runs through the whole staff
    for h in heads:
        if h.stem is None and h.raw_stem is not None and (h.pos < -1 or h.pos > 9):
            h.stem = h.raw_stem
    # hollow heads: a half note must have a stem; a whole note must be wide like a whole-note ring.
    # (letters such as O, D, B, Q have counters shaped like a notehead interior)
    heads = [h for h in heads if not h.hollow or (h.stem is not None if h.kind == "holeHalf" else h.stem is not None or h.outer_w >= 1.3 * u)]

    # --- group heads into chords
    chords = _group_chords(heads, u, nl)
    # a real stem sticks out of the head cluster by >= ~2 staff spaces; vertically stacked whole-note
    # rings can fake a "stem" by bridging into each other
    for ch in chords:
        if ch.stem is not None:
            top = min(h.y0 for h in ch.heads)
            bot = max(h.y1 for h in ch.heads)
            if all(h.hollow for h in ch.heads) and max(top - ch.stem[1], ch.stem[2] - bot) < 1.8 * u:
                ch.stem = None

    # --- accidentals -> heads
    for a in sorted(accs, key=lambda c: c.x0):
        cands = []
        for h in heads:
            dx = h.x0 - a.x1
            if -0.3 * u <= dx <= 3.8 * u:
                ay = a.cy + (0.3 * u if a.label == "flat" else 0.0)
                dy = abs(ay - h.cy)
                if dy <= 0.8 * u:
                    cands.append((dy + 0.15 * max(0.0, dx), h))
        if cands:
            cands.sort(key=lambda t: t[0])
            cands[0][1].acc = a.label

    # --- dots
    small = [c for c in content if 0.15 * u <= c.w <= 0.7 * u and 0.15 * u <= c.h <= 0.7 * u and c.area >= 0.04 * u * u
             and not c.used]
    for ch in chords:
        right = max(max(h.x1 for h in ch.heads), ch.stem[0] if ch.stem else 0)
        for h in ch.heads:
            cnt = 0
            lastx = right
            for _ in range(2):
                found = None
                for d in small:
                    if d.used:
                        continue
                    if -0.1 * u <= d.x0 - lastx <= 1.3 * u and (-0.8 * u <= d.cy - h.cy <= 0.35 * u):
                        if found is None or d.x0 < found.x0:
                            found = d
                if found is None:
                    break
                found.used = True
                cnt += 1
                lastx = found.x1
            h.dots = cnt
        ch.dots = max(h.dots for h in ch.heads)

    # --- durations
    for ch in chords:
        hollow = sum(h.hollow for h in ch.heads) > len(ch.heads) / 2
        if ch.stem is None:
            base = 4.0 if hollow else 1.0
            if not hollow:
                ch.low_conf = True   # filled head without stem: unusual
                base = 1.0
        else:
            xs, ya, yb = ch.stem
            mean_cy = float(np.mean([h.cy for h in ch.heads]))
            ch.up = mean_cy > (ya + yb) / 2
            if hollow:
                base = 2.0
            else:
                ch.beams = _beam_count(nl, ch.stem, ch.up, u)
                base = {0: 1.0, 1: 0.5, 2: 0.25, 3: 0.125, 4: 0.0625}[ch.beams]
        ch.duration = base * {0: 1.0, 1: 1.5, 2: 1.75}.get(ch.dots, 1.75)

    # --- rests
    rests: list[RestEv] = []
    for c in rest_ccs:
        # rests live inside the staff; "=" signs of tempo marks, text and footers lie outside it
        if not (staff.top - 0.2 * u <= c.cy <= staff.bottom + 0.2 * u):
            continue
        lab = c.label
        if lab in ("rest1", "rest2"):
            lab = "rest1" if (c.cy - staff.top) < 1.5 * u else "rest2"
        dur = {"rest1": 4.0, "rest2": 2.0, "rest4": 1.0, "rest8": 0.5, "rest16": 0.25}[lab]
        dots = 0
        lastx = c.x1
        for d in small:
            if d.used:
                continue
            if -0.1 * u <= d.x0 - lastx <= 1.0 * u and abs(d.cy - c.cy) <= 1.2 * u:
                d.used = True
                dots += 1
                lastx = d.x1
        dur *= {0: 1.0, 1: 1.5, 2: 1.75}.get(dots, 1.75)
        rests.append(RestEv(lab, (c.x0 + c.x1) / 2, c.x0, c.x1, c.y0, c.y1, dots, dur))

    # --- barlines
    barlines = _find_barlines(nl, staff, hx, heads, u)

    ana = StaffAnalysis(staff, header, sorted(chords, key=lambda c: c.x), rests, barlines, warn, clef_changes=clef_changes, ottava=ottava)
    ana.tgroups = _triplet_candidates(ana.chords, nl, u)
    # chord x / extents
    for ch in ana.chords:
        ch.x0 = min(h.x0 for h in ch.heads)
        ch.x1 = max(h.x1 for h in ch.heads)
    return ana


# ---------------------------------------------------------------------------
def _beam_connected(nl: np.ndarray, a: Chord, b: Chord, u: float) -> bool:
    """Is there one continuous beam bar between the stem ends of two chords?"""
    if a.stem is None or b.stem is None or a.up != b.up:
        return False
    xa, xb = a.stem[0], b.stem[0]
    if not 0.8 * u <= xb - xa <= 6.0 * u:
        return False
    ya = a.stem[1] if a.up else a.stem[2]
    yb = b.stem[1] if b.up else b.stem[2]
    off = 0.22 * u if a.up else -0.22 * u
    n = max(8, int(xb - xa))
    hit = 0
    tot = 0
    H, W = nl.shape
    for k in range(1, n):
        t = k / n
        x = int(round(xa + (xb - xa) * t))
        y = int(round(ya + (yb - ya) * t + off))
        if 1 <= y < H - 1 and 0 <= x < W:
            tot += 1
            hit += bool(nl[y - 1:y + 2, x].any())
    return tot > 0 and hit / tot >= 0.9


def _triplet_candidates(chords: list[Chord], nl: np.ndarray, u: float) -> list[list[Chord]]:
    """Beamed groups of EXACTLY three single-beam (eighth) chords with even spacing. Whether they really are
    triplets is decided later, per measure, by checking that the measure only adds up that way."""
    cs = [c for c in sorted(chords, key=lambda c: c.x)
          if c.stem is not None and c.beams == 1 and c.dots == 0 and not any(h.hollow for h in c.heads)]
    groups: list[list[Chord]] = []
    cur: list[Chord] = []
    for c in cs:
        if cur and _beam_connected(nl, cur[-1], c, u):
            cur.append(c)
        else:
            if cur:
                groups.append(cur)
            cur = [c]
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        if len(g) != 3:
            continue
        g1, g2 = g[1].x - g[0].x, g[2].x - g[1].x
        if g2 > 0 and 0.6 <= g1 / g2 <= 1.65:
            out.append(g)
    return out


# ---------------------------------------------------------------------------
def _ledger_ok(bw: np.ndarray, h: Head, staff: Staff, u: float, t: float) -> bool:
    """Notes above/below the staff must sit on or above a ledger line (a short thin horizontal
    line through/adjacent to the head). Coloured letter names, logos and footers have none."""
    if -1 <= h.pos <= 9:
        return True
    # ledger line closest to the staff (first one beyond the staff)
    y = staff.top - u if h.pos >= 10 else staff.bottom + u
    H, W = bw.shape
    yi = int(round(y))
    x0 = int(round(h.cx - 1.0 * u))
    x1 = int(round(h.cx + 1.0 * u))
    best = 0
    for dy in range(-2, 3):
        yy = yi + dy
        if 0 <= yy < H:
            row = bw[yy, max(0, x0):min(W, x1)] > 0
            best = max(best, int(row.sum()))
    return best >= 1.6 * u


def _horizontal_run(nl: np.ndarray, cx: float, cy: float, u: float) -> int:
    """Longest horizontal ink run through the rows around (cx, cy) that contains cx."""
    H, W = nl.shape
    best = 0
    for dy in (-2, 0, 2):
        y = int(round(cy)) + dy
        if not 0 <= y < H:
            continue
        row = nl[y] > 0
        x = int(round(cx))
        if not row[x]:
            continue
        a = x
        while a > 0 and row[a - 1]:
            a -= 1
        b = x
        while b < W - 1 and row[b + 1]:
            b += 1
        best = max(best, b - a + 1)
    return best


def _split_blob(mask: np.ndarray, u: float):
    """Split an opened-image blob into noteheads. Returns list of (x,y,w,h,cx,cy) in blob coords."""
    h, w = mask.shape

    def one(m, ox, oy):
        ys, xs = np.nonzero(m)
        if len(xs) == 0:
            return []
        return [(ox + xs.min(), oy + ys.min(), xs.max() - xs.min() + 1, ys.max() - ys.min() + 1,
                 ox + xs.mean() + 0.5, oy + ys.mean() + 0.5)]

    if w > 1.95 * u and h > 1.1 * u:
        # two heads side by side (a second, offset horizontally)
        res = []
        mid = w // 2
        for (x0, x1) in ((0, mid), (mid, w)):
            sub = mask[:, x0:x1]
            res += _split_vert(sub, x0, u)
        return res
    if w > 2.4 * u:   # a beam fragment or something stretched: not a notehead
        return []
    return _split_vert(mask, 0, u)


def _split_vert(mask: np.ndarray, ox: int, u: float):
    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return []
    if h <= 1.45 * u:
        return [(ox + xs.min(), ys.min(), xs.max() - xs.min() + 1, ys.max() - ys.min() + 1,
                 ox + xs.mean() + 0.5, ys.mean() + 0.5)]
    n = max(2, int(round(h / (0.95 * u))))
    out = []
    ys0 = ys.min()
    step = h / n
    for k in range(n):
        a = int(round(ys0 + k * step))
        b = int(round(ys0 + (k + 1) * step))
        m = mask[a:b]
        yy, xx = np.nonzero(m)
        if len(xx) == 0:
            continue
        out.append((ox + xx.min(), a + yy.min(), xx.max() - xx.min() + 1, yy.max() - yy.min() + 1,
                    ox + xx.mean() + 0.5, a + yy.mean() + 0.5))
    return out


LAST_REJECT = 0
LAST_LABEL = ""
LAST_OUTER_W = 0.0
DEBUG_HOLES = False


def _rej(code: int) -> bool:
    global LAST_REJECT
    LAST_REJECT = code
    return False


def _ring_ok(bw: np.ndarray, contours, hcx, hcy, hw, hh, u, t) -> bool:
    """True if ink surrounds the hole on (almost) all sides, like the ring of a hollow notehead."""
    H, W = bw.shape
    pad = int(0.5 * u)
    x0 = max(0, int(hcx - hw / 2) - pad)
    y0 = max(0, int(hcy - hh / 2) - pad)
    x1 = min(W, int(hcx + hw / 2) + pad + 1)
    y1 = min(H, int(hcy + hh / 2) + pad + 1)
    mask = np.zeros((y1 - y0, x1 - x0), np.uint8)
    cs = [(c - np.array([[x0, y0]])).astype(np.int32) for c in contours]
    cv2.fillPoly(mask, cs, 1)
    if len(cs) > 1:   # hole cut in two by a staff line: bridge the gap
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((int(t) + 4, 1), np.uint8))
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return _rej(1)
    merged = len(cs) > 1
    lab, sc = classify_shape(mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1] > 0, u, allowed=("holeHalf", "holeWhole"))
    global LAST_LABEL
    LAST_LABEL = lab or ""
    if lab is None or sc < (0.45 if merged else 0.5):
        return _rej(2)
    # the interior of a notehead is an ellipse; "holes" that are really a staff space enclosed
    # by a stem and a barline/rest are rectangles (ellipse-fit ratio ~0.75, solidity 1.0)
    cnt, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cnt:
        return _rej(3)
    c = max(cnt, key=cv2.contourArea)
    if len(c) < 5:
        return _rej(4)
    bx_, by_, bw_, bh_ = cv2.boundingRect(c)
    fill = cv2.contourArea(c) / float(max(1, bw_ * bh_))      # ellipses <= ~0.8, rectangles ~0.95+
    hull = cv2.contourArea(cv2.convexHull(c))
    sol = cv2.contourArea(c) / hull if hull > 0 else 0
    if fill > (0.98 if merged else 0.9) or sol < (0.8 if merged else 0.85):
        return _rej(5)
    # an elliptical interior touches its leftmost/rightmost column on only a few rows; the space
    # between a stem and an accidental/rest has a straight vertical wall
    rows_ = [np.flatnonzero(r) for r in mask[ys.min():ys.max() + 1] if r.any()]
    lefts = np.array([r[0] for r in rows_]); rights = np.array([r[-1] for r in rows_])
    if np.mean(lefts == lefts.min()) > 0.6 or np.mean(rights == rights.max()) > 0.6:
        return _rej(6)
    r = max(2, int(0.2 * u))
    dil = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    band = (dil > 0) & (mask == 0)
    if band.sum() == 0:
        return _rej(7)
    global LAST_OUTER_W
    ring = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.4 * u) + 1,) * 2))
    inkr = (ring > 0) & (bw[y0:y1, x0:x1] > 0)
    cols = np.flatnonzero(inkr.any(axis=0))
    LAST_OUTER_W = float(cols[-1] - cols[0] + 1) if len(cols) else 0.0
    return float(bw[y0:y1, x0:x1][band].mean()) >= 0.72


def _dedupe(heads: list[Head], u: float) -> list[Head]:
    heads = sorted(heads, key=lambda h: (not h.hollow, h.cx))
    out: list[Head] = []
    for h in heads:
        dup = False
        for o in out:
            if abs(o.cx - h.cx) < 0.7 * u and abs(o.cy - h.cy) < 0.6 * u:
                dup = True
                break
        if not dup:
            out.append(h)
    return out


def _group_chords(heads: list[Head], u: float, nl: np.ndarray) -> list[Chord]:
    chords: list[Chord] = []
    pending = sorted(heads, key=lambda h: h.cx)
    used = [False] * len(pending)
    for i, h in enumerate(pending):
        if used[i]:
            continue
        grp = [h]
        used[i] = True
        for j in range(i + 1, len(pending)):
            if used[j]:
                continue
            o = pending[j]
            if h.stem and o.stem:
                same = abs(h.stem[0] - o.stem[0]) < 0.45 * u and not (h.stem[2] < o.stem[1] or o.stem[2] < h.stem[1])
            elif not h.stem and not o.stem:
                same = abs(h.cx - o.cx) < 1.6 * u
            else:
                same = False
            if same:
                grp.append(o)
                used[j] = True
        stem = None
        if h.stem:
            stems = [g.stem for g in grp if g.stem]
            stem = (float(np.mean([s[0] for s in stems])), min(s[1] for s in stems), max(s[2] for s in stems))
        chords.append(Chord(sorted(grp, key=lambda g: g.cy), stem, x=float(np.mean([g.cx for g in grp]))))
    return chords


def _barline_columns(nl: np.ndarray, staff: Staff, hx: float, u: float) -> list[tuple[int, int]]:
    """Runs of columns that are inked over the whole staff height (barline candidates)."""
    y0 = int(round(staff.top))
    y1 = int(round(staff.bottom)) + 1
    band = nl[y0:y1, :] > 0
    cov = band.mean(axis=0)
    cols = cov >= 0.96
    cols[: int(max(0, hx - 0.3 * u))] = False
    cols[int(staff.x1 + 3):] = False
    xs = np.flatnonzero(cols)
    runs: list[tuple[int, int]] = []
    if len(xs):
        start = prev = xs[0]
        for x in xs[1:]:
            if x - prev > 1:
                runs.append((int(start), int(prev)))
                start = x
            prev = x
        runs.append((int(start), int(prev)))
    return [(a, b) for a, b in runs if (b - a + 1) <= 1.4 * u]


def _find_barlines(nl: np.ndarray, staff: Staff, hx: float, heads: list[Head], u: float) -> list[float]:
    runs = _barline_columns(nl, staff, hx, u)
    out = []
    for a, b in runs:
        if (b - a + 1) > 1.4 * u:
            continue
        bad = False
        for h in heads:
            if h.x0 - 0.35 * u < b and h.x1 + 0.35 * u > a:
                bad = True
                break
        if bad:
            continue
        out.append(((a + b) / 2.0, a, b))
    # merge double / final barlines (thin+thick) into one boundary
    merged: list[float] = []
    last_b = None
    for x, a, b in out:
        if last_b is not None and a - last_b < 0.9 * u:
            merged[-1] = (merged[-1] + x) / 2
        else:
            merged.append(x)
        last_b = b
    return merged
