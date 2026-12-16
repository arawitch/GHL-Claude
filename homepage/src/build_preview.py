#!/usr/bin/env python3
"""Builds homepage/preview.html, the copy published as the preview Artifact.

It is the self-contained homepage/index.html with two changes, because the
artifact viewer's CSP blocks third-party scripts and iframes:
  - the GHL booking iframe becomes a button that opens the booking page
  - the form_embed.js script tag is dropped
Run build.py first, then:  python3 -I homepage/src/build_preview.py
"""
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
src = (ROOT / "index.html").read_text(encoding="utf8")

BUTTON = """    <div class="booking-stub center">
      <p class="lede" style="margin-bottom:22px">The live booking calendar sits here on the real site. It cannot load in this preview, so here is the same link.</p>
      <a class="btn btn-primary" href="https://api.leadconnectorhq.com/widget/booking/OGFUxfScXT8qm7pBJwA7" target="_blank" rel="noopener">Open the booking calendar</a>
    </div>
"""

out, n = re.subn(
    r'    <div class="booking">.*?</div>\n', BUTTON, src, flags=re.S)
if n != 1:
    sys.exit(f"booking block matched {n} times, expected 1")

out, n2 = re.subn(r'\s*<script src="https://link\.msgsndr\.com/js/form_embed\.js"[^>]*>\s*</script>', "", out)

out = out.replace("</head>", """<style>
.booking-stub{background:var(--panel); border:1px solid var(--line); border-radius:20px; padding:56px 28px}
</style>
</head>""", 1)

(ROOT / "preview.html").write_text(out, encoding="utf8")
print("wrote", ROOT / "preview.html", f"({len(out)//1024} KB, script tags removed: {n2})")
