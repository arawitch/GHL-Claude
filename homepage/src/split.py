#!/usr/bin/env python3
"""Builds homepage/site/ - the editable version of the page that Replit serves.

Takes src/template.html and src/images.json and writes:
    site/index.html          the page, with no inlined blobs
    site/assets/styles.css   the stylesheet lifted out of the template
    site/assets/<name>.<ext> each image as a real file

Run it after any edit to template.html:   python3 homepage/src/split.py
(build.py separately rewrites the single self-contained homepage/index.html.)
"""
import base64, json, pathlib, re

SRC = pathlib.Path(__file__).resolve().parent
SITE = SRC.parent / "site"
ASSETS = SITE / "assets"

EXT = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
       "image/webp": "webp", "image/svg+xml": "svg"}


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    html = (SRC / "template.html").read_text(encoding="utf8")
    images = json.loads((SRC / "images.json").read_text(encoding="utf8"))

    for name, data_url in images.items():
        mime, b64 = re.match(r"data:([^;]+);base64,(.*)$", data_url, re.S).groups()
        ext = EXT.get(mime, "bin")
        (ASSETS / f"{name}.{ext}").write_bytes(base64.b64decode(b64))
        html = html.replace("{{IMG_%s}}" % name.upper(), f"/assets/{name}.{ext}")

    left = re.findall(r"\{\{IMG_[A-Z0-9_]+\}\}", html)
    if left:
        raise SystemExit(f"no image for these placeholders: {sorted(set(left))}")

    m = re.search(r"<style>(.*?)</style>", html, re.S)
    if not m:
        raise SystemExit("no <style> block found in template.html")
    (ASSETS / "styles.css").write_text(m.group(1).strip() + "\n", encoding="utf8")
    html = html[:m.start()] + '<link rel="stylesheet" href="/assets/styles.css">' + html[m.end():]

    (SITE / "index.html").write_text(html, encoding="utf8")
    print("wrote", SITE / "index.html", len(html), "bytes")


if __name__ == "__main__":
    main()
