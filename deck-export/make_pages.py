#!/usr/bin/env python3
"""Wraps each slide fragment in a 1920x1080 page so it can be screenshotted."""
import json, pathlib, re

ROOT = pathlib.Path("/home/user/work/export")
PROJ = ROOT / "project"
OUT = ROOT / "render"
OUT.mkdir(exist_ok=True)

deck = json.loads((PROJ / "deck.json").read_text(encoding="utf8"))
css = (PROJ / "deck.css").read_text(encoding="utf8")
href = deck["faces"]["space-grotesk"]["href"]

TPL = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<link rel="stylesheet" href="{href}">
<style>
html,body{{margin:0;padding:0;background:#0B0F0D}}
body>section{{width:1920px;min-height:1080px;height:auto;box-sizing:border-box;overflow:visible;position:relative}}
aside{{display:none !important}}
{css}
</style></head><body>
{slide}
</body></html>"""

for i, name in enumerate(deck["order"], 1):
    frag = (PROJ / "slides" / f"{name}.html").read_text(encoding="utf8")
    frag = frag.replace('src="/_blob/', 'src="../blobs/')
    (OUT / f"{i:02d}-{name}.html").write_text(
        TPL.format(href=href, css=css, slide=frag), encoding="utf8")
    print(f"{i:02d}", name)
