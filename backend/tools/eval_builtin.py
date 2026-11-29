"""Dev tool: run the built-in engine on generated fixtures and print accuracy.

python tools/eval_builtin.py [piece ...] [--font Leipzig] [--scale 100] [--width 2100]
"""
import argparse, sys, os, time, tempfile
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))
import fixtures_gen as F
from app.documents import SourceDocument
from app.omr.builtin.engine import BuiltinOpenCvEngine

ap = argparse.ArgumentParser()
ap.add_argument("pieces", nargs="*")
ap.add_argument("--font", default="Leipzig")
ap.add_argument("--scale", type=int, default=100)
ap.add_argument("--width", type=int, default=2100)
ap.add_argument("-v", action="store_true")
a = ap.parse_args()
P = F.pieces()
names = a.pieces or list(P)
eng = BuiltinOpenCvEngine()
for n in names:
    pc = P[n]
    pngs = F.render_musicxml_pages(pc.xml, scale=a.scale, width=a.width, font=a.font)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        f.write(pngs[0]); path = f.name
    t = time.time()
    try:
        res = eng.recognize(SourceDocument.open(__import__("pathlib").Path(path)), lambda *_: None)
    except Exception as e:
        print(f"{n:12s} ERROR {type(e).__name__}: {e}")
        continue
    nt, ng, po, fo = F.match_notes(pc.truth if len(pngs) == 1 else pc.truth, res.notes)
    print(f"{n:12s} truth={nt:3d} got={ng:3d} pitch+pos={po/nt:5.1%} full={fo/nt:5.1%} "
          f"ts={res.time_signatures[0][1:]}({res.time_signature_source}) key={res.key_fifths} t={time.time()-t:.1f}s")
    if a.v:
        used=set(); miss=[]
        for t in pc.truth:
            hit=None
            for gi,g in enumerate(res.notes):
                if gi not in used and g.midi==t.midi and abs(g.start_beat-t.start)<0.02 and abs(g.duration_beats-t.dur)<0.02:
                    hit=gi;break
            if hit is None: miss.append(t)
            else: used.add(hit)
        print("   missing truth:", [(m.measure,m.staff,m.midi,m.start,m.dur) for m in miss][:30])
        print("   extra got:", [(g.measure,g.staff,g.midi,g.start_beat,g.duration_beats) for i,g in enumerate(res.notes) if i not in used][:30])
        for w in res.warnings[:8]: print("   !", w)
