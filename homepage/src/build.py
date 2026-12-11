#!/usr/bin/env python3
"""Build the University of Options home page into one self-contained index.html."""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
IMGS = json.load(open(HERE / "images.json"))
TEMPLATE = (HERE / "template.html").read_text()

html = TEMPLATE
for key, data_url in IMGS.items():
    html = html.replace("{{IMG_%s}}" % key.upper(), data_url)

if "{{IMG_" in html:
    sys.exit("a placeholder was left unfilled: " + html[html.index("{{IMG_"):][:40])

out = HERE.parent / "index.html"
out.write_text(html)
print(f"wrote {out} ({out.stat().st_size // 1024} KB)")
