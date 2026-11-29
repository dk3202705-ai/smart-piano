"""Dev tool: rasterise SMuFL glyphs from Verovio's bundled fonts into a small template bank.

Output: app/omr/builtin/templates.npz (committed; the runtime does NOT need verovio).
Usage:  python tools/build_templates.py [Font1 Font2 ...]
Default fonts: Leipzig Bravura Leland Gootville Petaluma
"""
from __future__ import annotations

import os
import re
import sys

import cairosvg
import cv2
import numpy as np
import verovio

DATA = os.path.join(os.path.dirname(verovio.__file__), "data")
OUT = os.path.join(os.path.dirname(__file__), "..", "app", "omr", "builtin", "templates.npz")
GLYPHS = {
    "clefG": "E050", "clefF": "E062",
    "flat": "E260", "natural": "E261", "sharp": "E262",
    "rest1": "E4E3", "rest2": "E4E4", "rest4": "E4E5", "rest8": "E4E6", "rest16": "E4E7",
    **{f"digit{d}": f"E08{d}" for d in range(10)},
    "timeC": "E08A", "timeCut": "E08B",
}
PX_PER_SPACE = 20.0
SIZE = 24


def glyph_bitmap(font: str, code: str):
    path = os.path.join(DATA, font, f"{code}.xml")
    if not os.path.exists(path):
        return None
    xml = open(path).read()
    m = re.search(r'<path[^>]*d="([^"]+)"', xml)
    if not m:
        return None
    d = m.group(1)
    ppu = PX_PER_SPACE / 250.0
    W, H = 3000, 4000
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * ppu:.1f}" height="{H * ppu:.1f}" '
           f'viewBox="-500 -2000 {W} {H}"><path transform="scale(1,-1)" fill="black" d="{d}"/></svg>')
    png = cairosvg.svg2png(bytestring=svg.encode(), background_color="white")
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    ink = img < 128
    ys, xs = np.nonzero(ink)
    if len(xs) == 0:
        return None
    crop = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.uint8) * 255
    h, w = crop.shape
    bm = cv2.resize(crop, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
    return (bm > 100).astype(np.uint8), w / PX_PER_SPACE, h / PX_PER_SPACE


HOLE_GLYPHS = {"holeHalf": "E0A3", "holeWhole": "E0A2"}


def glyph_hole_bitmap(font: str, code: str):
    """Bitmap of the interior (hole) of a hollow notehead glyph."""
    path = os.path.join(DATA, font, f"{code}.xml")
    if not os.path.exists(path):
        return None
    xml = open(path).read()
    m = re.search(r'<path[^>]*d="([^"]+)"', xml)
    if not m:
        return None
    ppu = PX_PER_SPACE / 250.0
    W, H = 3000, 4000
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * ppu:.1f}" height="{H * ppu:.1f}" '
           f'viewBox="-500 -2000 {W} {H}"><path transform="scale(1,-1)" fill="black" d="{m.group(1)}"/></svg>')
    img = cv2.imdecode(np.frombuffer(cairosvg.svg2png(bytestring=svg.encode(), background_color="white"), np.uint8),
                       cv2.IMREAD_GRAYSCALE)
    ink = (img < 128).astype(np.uint8)
    cnts, hier = cv2.findContours(ink, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    for k, c in enumerate(cnts):
        if hier[0][k][3] >= 0 and (best is None or cv2.contourArea(c) > cv2.contourArea(best)):
            best = c
    if best is None:
        return None
    mask = np.zeros_like(ink)
    cv2.fillPoly(mask, [best], 255)
    ys, xs = np.nonzero(mask)
    crop = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = crop.shape
    bm = cv2.resize(crop, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
    return (bm > 100).astype(np.uint8), w / PX_PER_SPACE, h / PX_PER_SPACE


def main():
    fonts = sys.argv[1:] or ["Leipzig", "Bravura", "Leland", "Gootville", "Petaluma"]
    labels, fnames, sizes, bms = [], [], [], []
    for font in fonts:
        for label, code in GLYPHS.items():
            r = glyph_bitmap(font, code)
            if r is None:
                print("missing", font, label)
                continue
            bm, wu, hu = r
            labels.append(label); fnames.append(font); sizes.append((wu, hu)); bms.append(bm)
    for font in fonts:
        for label, code in HOLE_GLYPHS.items():
            r = glyph_hole_bitmap(font, code)
            if r is None:
                print("missing", font, label)
                continue
            bm, wu, hu = r
            labels.append(label); fnames.append(font); sizes.append((wu, hu)); bms.append(bm)
    np.savez_compressed(OUT, labels=np.array(labels), fonts=np.array(fnames),
                        sizes=np.array(sizes, dtype=np.float32), bitmaps=np.array(bms, dtype=np.uint8))
    print("wrote", OUT, len(labels), "templates")


if __name__ == "__main__":
    main()
