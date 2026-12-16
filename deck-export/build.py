#!/usr/bin/env python3
"""Turns the rendered slide PNGs into the PDF and PowerPoint deck.

Full run, from the artifact:
  1. read project/deck.json, project/deck.css and project/slides/*.html out of
     artifact 86d4a958-30ac-4fcf-9ce7-702163e42b21 into <work>/project/
  2. read its six uploaded images into <work>/blobs/<opaque_id>
  3. python3 -I make_pages.py        wraps each slide in a 1920x1080 page
  4. node render.js                  screenshots each at 2x, natural height
  5. python3 -I build.py <work>      scales to 16:9 and writes the two files

Nine slides are taller than 1080 at this zoom; step 5 scales each of those down
to fit rather than cropping, so nothing is lost. The deck's own viewer fits
them by relaying out the text, which a plain browser render does not do.
"""
import json, pathlib, re
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

WORK = pathlib.Path(__file__).resolve().parent
OUT = pathlib.Path("/mnt/project-files/uoo-sales-deck")
W, H = 3840, 2160
TITLE = "University of Options — Sales Deck 2027"


def main(work=WORK):
    OUT.mkdir(parents=True, exist_ok=True)
    meta = json.loads((work / "meta.json").read_text())
    fitted = work / "slides1080"
    fitted.mkdir(exist_ok=True)
    for m in meta:
        im = Image.open(work / "png" / m["name"]).convert("RGB")
        bg = tuple(int(x) for x in m["bg"].strip("rgb()").split(","))
        canvas = Image.new("RGB", (W, H), bg)
        s = min(W / im.width, H / im.height)
        nw, nh = int(round(im.width * s)), int(round(im.height * s))
        canvas.paste(im.resize((nw, nh), Image.LANCZOS), ((W - nw) // 2, (H - nh) // 2))
        canvas.save(fitted / m["name"], "PNG", optimize=True)

    src = sorted(fitted.glob("*.png"))
    notes = {}
    for f in (work / "project" / "slides").glob("*.html"):
        m = re.search(r"<aside>(.*?)</aside>", f.read_text(encoding="utf8"), re.S)
        if m:
            notes[f.stem] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1))).strip()

    pages = []
    for p in src:
        im = Image.open(p).convert("RGB")
        im.thumbnail((2560, 1440), Image.LANCZOS)
        pages.append(im)
    pdf = OUT / "University-of-Options-Sales-Deck.pdf"
    pages[0].save(pdf, "PDF", save_all=True, append_images=pages[1:],
                  resolution=192.0, title=TITLE)

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for p in src:
        s = prs.slides.add_slide(prs.slide_layouts[6])
        s.shapes.add_picture(str(p), 0, 0, width=prs.slide_width, height=prs.slide_height)
        key = p.stem.split("-", 1)[1]
        if key in notes:
            s.notes_slide.notes_text_frame.text = notes[key]
    prs.save(OUT / "University-of-Options-Sales-Deck.pptx")
    print("wrote", pdf, "and the .pptx:", len(src), "slides")


if __name__ == "__main__":
    import sys
    main(pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else WORK)
