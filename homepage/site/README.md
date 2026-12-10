# University of Options — home page

A plain static site. No build step, no framework, nothing to install.
Press Run to preview it, press Publish to put changes live.

## The files

- `index.html` — all the page content and the section order.
- `assets/styles.css` — every colour, font and spacing rule.
- `assets/*.jpg|png` — the images: the crest, the nav mark, Dan's photo,
  the GEX chart and the three press screenshots.

## Making a change

**Wording, prices, links, a whole section:** `index.html`. Each section is
marked with a comment like `<!-- PACKAGES -->` so it is easy to find.

**Colours and type:** the top of `assets/styles.css`:

    --ink      the page background
    --panel    cards
    --green    the accent and every call to action
    --light    body text
    --muted    quiet text
    --amber    warnings and "hypothetical" labels

**Swapping an image:** drop the new file into `assets/` and point the
matching `<img src="...">` in `index.html` at it.

## Things not to break

- The booking calendar is a GoHighLevel embed near `<!-- BOOK -->`. It needs
  BOTH the iframe and the `link.msgsndr.com/js/form_embed.js` script at the
  bottom of the page. The script sizes the frame to its content; the
  `min-height` rules on `.booking` in the CSS are the fallback that stops it
  collapsing if the script fails to load.
- The Meta pixel is in the `<head>`, dataset 577320660979506. Leave it there
  or ad tracking stops.
- Every performance figure on the page sits beside a disclosure. If you
  change a number, change the disclosure with it.

## Publishing

Edits in the Replit editor do NOT reach the live domain until you press
**Publish**.
