"""Dev tool: draw detections of the built-in engine onto the page. python tools/debug_builtin.py piece out.png [--font F] [--scale S] [--width W]"""
import argparse, sys, os
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..")); sys.path.insert(0, os.path.join(HERE, "..", "tests"))
import cv2, numpy as np
import fixtures_gen as F
from app.omr.builtin import analyze as A
from app.omr.builtin.layout import *
from app.omr.builtin.symbols import *
ap = argparse.ArgumentParser(); ap.add_argument("piece"); ap.add_argument("out")
ap.add_argument("--font", default="Leipzig"); ap.add_argument("--scale", type=int, default=100); ap.add_argument("--width", type=int, default=2100)
ap.add_argument("--crop", default=None, help="x0,y0,x1,y1 in normalised px")
a = ap.parse_args()
pc = F.pieces()[a.piece]
png = F.render_musicxml_pages(pc.xml, scale=a.scale, width=a.width, font=a.font)[0]
g = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
nz = normalize_page(g); staves = detect_staves(nz); systems = group_systems(nz, staves)
nl = remove_staff_lines(nz, staves); ps = label_components(nl, nz.thickness)
u = float(np.median([s.unit for s in staves])); d = max(3, int(round(0.7*u))|1)
opened = cv2.morphologyEx(nl, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(d,d)))
assigned = A._assign_ccs(ps, staves)
vis = cv2.cvtColor(nz.gray, cv2.COLOR_GRAY2BGR)
vis[opened>0] = (200,200,255)
for s in staves:
    an = A.analyze_staff(nz, ps, s, assigned[s.index], opened)
    h = an.header
    print(f"staff {s.index}: clef={h.clef}({h.clef_score:.2f}) fifths={h.fifths} time={h.time} end={h.end_x:.0f} notes={h.notes} chords={len(an.chords)} rests={len(an.rests)} bars={[round(b) for b in an.barlines]}")
    cv2.line(vis,(int(h.end_x),int(s.top-20)),(int(h.end_x),int(s.bottom+20)),(255,0,0),1)
    for b in an.barlines: cv2.line(vis,(int(b),int(s.top)),(int(b),int(s.bottom)),(0,160,0),2)
    for ch in an.chords:
        for hd in ch.heads:
            col=(0,0,255) if not hd.hollow else (255,0,255)
            cv2.rectangle(vis,(int(hd.x0),int(hd.y0)),(int(hd.x1),int(hd.y1)),col,1)
            cv2.putText(vis,f"{hd.pos}{hd.acc[0] if hd.acc else ''}",(int(hd.x0),int(hd.y0)-2),cv2.FONT_HERSHEY_SIMPLEX,0.4,(0,0,0),1)
        cv2.putText(vis,f"{ch.duration:g}",(int(ch.x),int(s.top-6)),cv2.FONT_HERSHEY_SIMPLEX,0.45,(200,0,0),1)
        if ch.stem: cv2.line(vis,(int(ch.stem[0]),int(ch.stem[1])),(int(ch.stem[0]),int(ch.stem[2])),(0,200,200),1)
    for r in an.rests:
        cv2.rectangle(vis,(int(r.x0),int(r.y0)),(int(r.x1),int(r.y1)),(0,128,255),1)
        cv2.putText(vis,r.kind+f"{r.duration:g}",(int(r.x0),int(r.y0)-3),cv2.FONT_HERSHEY_SIMPLEX,0.4,(0,100,200),1)
if a.crop:
    x0,y0,x1,y1=map(int,a.crop.split(",")); vis=vis[y0:y1,x0:x1]
cv2.imwrite(a.out, vis); print(vis.shape)
