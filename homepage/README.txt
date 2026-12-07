University of Options home page
===============================

index.html is the whole page: one self-contained file, no build step, no
dependencies at runtime. Images are inlined as data URLs, fonts come from
Google Fonts, the Meta pixel (dataset 577320660979506) fires on load, and the
booking section embeds the GoHighLevel calendar
"University of Options Strategy Call" (OGFUxfScXT8qm7pBJwA7).

To put it on Replit: create a static site / plain HTML Repl and drop
index.html in as the entry file. Nothing else is needed.

Editing
-------
Edit src/template.html, not index.html. The template has {{IMG_NAME}}
placeholders where the inlined images go. Then:

    cd homepage/src && python3 -I build.py

which rewrites ../index.html. src/images.json holds the base64 image data:
logo, mark (the crest alone, used in the nav), dan, gex, a1, a2, a3.

Still to confirm before this goes live
--------------------------------------
- The Kitchen Sink price is marked "price to confirm" on the page, because it
  is currently level with Triple Trader Supercharged at $7,800.
- Two places read "[period to confirm]" in the results section: replace them
  with the real date range of that trade log.
- The free guide, cheat sheet and bootcamp replay cards have no links yet.
- The domain is not decided. A universityofoptions.com subdomain is the
  recommendation: it is the Meta-verified domain, the pixel already fires
  there, and links to it deliver in SMS where signalpilot.bot is blocked.
