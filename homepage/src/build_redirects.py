#!/usr/bin/env python3
"""Writes a redirect stub for every page that lives on the old Wix site.

When universityofoptions.com is pointed at this site, every path other than
the new pages would 404. These stubs keep the old URLs working by sending
them to wherever the Wix site ends up (LEGACY below), with a canonical link
so search engines follow.

The path list is homepage/src/wix-pages.txt, taken from the Wix sitemap.
Run:  python3 -I homepage/src/build_redirects.py
Nothing here touches the new pages; `KEEP` lists the paths this site serves
itself, which are never given a stub.
"""
import pathlib, html

ROOT = pathlib.Path(__file__).resolve().parents[1] / "site"
LIST = pathlib.Path(__file__).resolve().parent / "wix-pages.txt"
LEGACY = "https://legacy.universityofoptions.com"
KEEP = {"/", "/checkout/triple-trader", "/checkout/triple-trader-pro",
        "/checkout/triple-trader-elite"}

STUB = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Moved — University of Options</title>
<link rel="canonical" href="{url}">
<meta http-equiv="refresh" content="0; url={url}">
<meta name="robots" content="noindex">
<style>body{{background:#0B0F0D; color:#E8EFEA; font-family:Arial,Helvetica,sans-serif;
 display:flex; align-items:center; justify-content:center; min-height:100vh; margin:0; text-align:center}}
a{{color:#2BE08B}}</style>
</head>
<body>
<p>This page has moved.<br><a href="{url}">Continue to {url}</a></p>
</body>
</html>
"""


def build():
    paths = []
    for line in LIST.read_text(encoding="utf8").splitlines():
        line = line.strip()
        if not line:
            continue
        p = line.split("universityofoptions.com", 1)[-1] or "/"
        p = "/" + p.strip("/")
        if p in KEEP or p == "/":
            continue
        paths.append(p)

    written = 0
    for p in sorted(set(paths)):
        out = ROOT / p.lstrip("/")
        out.mkdir(parents=True, exist_ok=True)
        url = html.escape(LEGACY + p, quote=True)
        (out / "index.html").write_text(STUB.format(url=url), encoding="utf8")
        written += 1
    print(f"wrote {written} redirect stubs under {ROOT}, pointing at {LEGACY}")


if __name__ == "__main__":
    build()
