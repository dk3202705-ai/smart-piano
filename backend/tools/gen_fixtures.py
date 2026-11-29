"""Write demo fixtures (PNG + MusicXML ground truth, plus a multi-page PDF) to tests/fixtures/."""
import json, os, sys
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "tests"))
import fixtures_gen as F

out = os.path.join(HERE, "..", "tests", "fixtures")
os.makedirs(out, exist_ok=True)
for name, p in F.pieces().items():
    open(os.path.join(out, f"{name}.musicxml"), "w").write(p.xml)
    open(os.path.join(out, f"{name}.png"), "wb").write(F.render_musicxml_to_png(p.xml))
    json.dump([t.__dict__ for t in p.truth], open(os.path.join(out, f"{name}.truth.json"), "w"))
pngs = F.render_musicxml_pages(F.pieces()["long"].xml, width=2100, height=700, adjust_height=False)
open(os.path.join(out, "long_multipage.pdf"), "wb").write(F.pngs_to_pdf(pngs))
print("wrote fixtures to", os.path.abspath(out), f"({len(pngs)} PDF pages)")
