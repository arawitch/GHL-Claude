#!/usr/bin/env python3
"""Builds the three package checkout pages under homepage/site/checkout/.

Each page is the home page's look, a summary of what the buyer is getting,
and GHL's own payment form embedded underneath. Edit the TIERS table or the
PAGE template below and re-run:  python3 homepage/src/build_checkout.py
"""
import pathlib, re, html

ROOT = pathlib.Path(__file__).resolve().parents[1] / "site"
PIXEL = "577320660979506"

TIERS = [
    dict(
        slug="triple-trader", name="Triple Trader", badge="Entry", blanket=True,
        who="Your foundation for automated trading",
        price="$4,800", m12="$445", m24="$244",
        link="6b1ae692a7530328f0835727",
        items=[
            "Access to all three engines — Spreads bot, Futures bot, Signal Pilot",
            "Circle community access",
            "Weekly calls with Jimmy",
            "Trading indicators",
        ],
    ),
    dict(
        slug="triple-trader-pro", name="Triple Trader Pro", badge="Most popular",
        who="Automation, education, and live trading",
        price="$6,800", m12="$630", m24="$346",
        link="6b1ae6dba7530328f083572a",
        items=[
            "Everything in Triple Trader, with full access to all three bots",
            "Live trading with Dan",
            "Options Navigator course",
            "Weekly calls and indicators",
        ],
    ),
    dict(
        slug="triple-trader-elite", name="Triple Trader Elite", badge="Complete",
        who="The complete UOO trading experience",
        price="$7,800", m12="$723", m24="$397",
        link="6b1ae71aa7530328f083572b",
        items=[
            "Both the options and futures bots at full depth",
            "Everything in Triple Trader Pro",
            "Joe’s spreads trade",
            "Richard’s Signal Pilot channel, if we run it",
        ],
    ),
]

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name} — Checkout | University of Options</title>
<meta name="description" content="Checkout for {name}, {price} one time. Monthly payment plans available through Klarna and PayPal Pay Monthly.">
<meta name="robots" content="noindex">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=Inter:wght@400;500;600&display=swap">

<!-- Meta pixel: "University of Options Pixel", dataset {pixel} -->
<script>
!function(f,b,e,v,n,t,s){{if(f.fbq)return;n=f.fbq=function(){{n.callMethod?
n.callMethod.apply(n,arguments):n.queue.push(arguments)}};if(!f._fbq)f._fbq=n;
n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;
t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}}(window,
document,'script','https://connect.facebook.net/en_US/fbevents.js');
fbq('init','{pixel}');fbq('track','PageView');
fbq('track','InitiateCheckout',{{content_name:'{name}',value:{value},currency:'USD'}});
</script>
<noscript><img height="1" width="1" style="display:none" alt=""
src="https://www.facebook.com/tr?id={pixel}&ev=PageView&noscript=1"></noscript>

<link rel="stylesheet" href="/assets/styles.css">
<link rel="stylesheet" href="/assets/checkout.css">
</head>
<body id="top">

<header>
  <div class="wrap nav">
    <a class="brand" href="/"><img src="/assets/logo.png" alt="University of Options"></a>
    <nav class="links"><a href="/#packages">All packages</a><a href="/#paying">Paying for it</a><a href="/#book">Book a call first</a></nav>
    <a class="btn btn-ghost btn-sm" href="/#packages">Back to packages</a>
  </div>
</header>

<section class="checkout">
  <div class="wrap">
    <p class="eyebrow">Checkout</p>
    <h1>{name}</h1>
    <p class="lede" style="margin-top:14px">{who}</p>

    <div class="co-grid">
      <div class="co-summary">
        <div class="pkg{feature}">
          {tag}
          <h3>{name}</h3>
          <p class="who"{whostyle}>What you are getting</p>
          <ul>
{items}
          </ul>
          <div class="spacer"></div>
          <p class="amount"{amountstyle}>{price}</p>
          <p class="note"{notestyle}>One time · member pricing available on request</p>
        </div>

        <div class="card" style="margin-top:20px">
          <p class="kicker">Rather pay monthly?</p>
          <p>Klarna is offered right in the checkout below. On this package that works out around <strong style="color:var(--green)">{m12} a month over 12</strong>, or <strong style="color:var(--green)">{m24} a month over 24</strong>.</p>
          <p class="small" style="margin-top:12px">Illustrative only, at a 19.99% representative APR. Klarna is an independent lender: it decides approval and your actual rate, and it is not part of University of Options.</p>
        </div>

{refund_card}

        <div class="card" style="margin-top:16px">
          <p class="kicker">What happens next</p>
          <p>You will get a receipt by email straight away, and someone from the team will be in touch the same business day to get your logins set up and book your onboarding call.</p>
          <p style="margin-top:12px">Questions before you pay? <a href="/#book" style="color:var(--green)">Book a strategy call</a> instead and talk it through first.</p>
        </div>
      </div>

      <div class="co-pay">
        <div class="co-payhead">
          <p class="kicker">Secure checkout</p>
          <p class="small">Card details are handled by our payment processor. We never see or store your card number.</p>
          {refund_agree}
        </div>
        <div class="payframe">
          <iframe src="https://link.fastpaydirect.com/payment-link/{link}"
            title="Checkout for {name}" allow="payment" loading="lazy"></iframe>
        </div>
        <p class="small co-fallback">Trouble with the form? <a href="https://link.fastpaydirect.com/payment-link/{link}" rel="noopener">Open the checkout in its own window</a>.</p>
      </div>
    </div>
  </div>
</section>

<footer>
  <div class="wrap">
    <div class="cols">
      <div>
        <img src="/assets/logo.png" alt="University of Options">
        <p class="small" style="max-width:40ch">Helping traders trade with a plan since 2018.</p>
      </div>
      <div>
        <p style="font-family:'Space Grotesk',Arial,sans-serif; font-weight:600; margin-bottom:14px">Products</p>
        <a href="/#packages">Packages</a>
        <a href="/#signal-pilot">Signal Pilot</a>
        <a href="/#system">How it works</a>
        <a href="/#funded">Funded trading</a>
        <a href="/#paying">Payment plans</a>
      </div>
      <div>
        <p style="font-family:'Space Grotesk',Arial,sans-serif; font-weight:600; margin-bottom:14px">Company</p>
        <a href="/#book">Book a strategy call</a>
        <a href="https://www.universityofoptions.com/about-1" rel="noopener">About us</a>
        <a href="https://www.universityofoptions.com/contact-7" rel="noopener">Contact</a>
        <a href="https://www.universityofoptions.com" rel="noopener">universityofoptions.com</a>
      </div>
      <div>
        <p style="font-family:'Space Grotesk',Arial,sans-serif; font-weight:600; margin-bottom:14px">Legal</p>
        <a href="https://www.universityofoptions.com/terms" rel="noopener">Terms &amp; conditions</a>
        <a href="https://www.universityofoptions.com/privacy" rel="noopener">Privacy policy</a>
        <a href="https://www.universityofoptions.com/disclaimer" rel="noopener">Disclaimers</a>
      </div>
      <div>
        <p style="font-family:'Space Grotesk',Arial,sans-serif; font-weight:600; margin-bottom:14px">Follow</p>
        <a href="https://www.youtube.com/@universityofoptions" rel="noopener">YouTube</a>
        <a href="https://www.facebook.com/danrawitch" rel="noopener">Facebook</a>
        <a href="https://www.instagram.com/universityofoptions1/" rel="noopener">Instagram</a>
        <a href="https://www.tiktok.com/@universityofoptionss" rel="noopener">TikTok</a>
      </div>
    </div>
    <div class="risk">
      <p><strong style="color:#8A9A92">Risk disclosure.</strong> University of Options provides education, trading tools and signals. Nothing we publish is personalised investment advice, and we are not acting as your broker, adviser or fiduciary.</p>
      <p>Options and futures trading involves substantial risk and is not suitable for every investor. You can lose more than your initial investment. Automated strategies do not remove that risk and can lose money in any market condition.</p>
      <p>Signals, indicators and picks are not guaranteed to be accurate or profitable. Signal Pilot does not auto-trade: you confirm every order, and fills are not guaranteed. An options-approved brokerage account is required.</p>
      {refund_footer}
      <p style="margin-top:16px">© 2026 University of Options. All rights reserved.</p>
    </div>
  </div>
</footer>

<script>
(function(){{
  var h = document.querySelector('header');
  if (!h) return;
  var set = function(){{ h.classList.toggle('compact', window.scrollY > 40); }};
  set();
  window.addEventListener('scroll', set, {{passive:true}});
}})();
</script>

</body>
</html>
"""

CSS = """/* Checkout pages. Built by homepage/src/build_checkout.py - the colours and
   fonts all come from styles.css, so change them there, not here. */
.checkout{padding:56px 0 90px}
.checkout h1{font-family:'Space Grotesk',Arial,sans-serif; font-size:clamp(34px,5vw,56px);
  font-weight:700; line-height:1.05; margin-top:10px}
.co-grid{display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);
  gap:30px; margin-top:40px; align-items:start}
.co-summary .pkg{height:auto}
.co-pay{background:var(--panel); border:1px solid var(--line); border-radius:20px;
  padding:26px; display:block}
.co-payhead{margin-bottom:18px}
.co-payhead .small{color:var(--muted)}
.co-agree{margin-top:12px; border-top:1px solid var(--line); padding-top:12px}
.co-agree a{color:var(--green)}
.co-agree strong{color:var(--amber)}
.refundcard{border-color:#6A5A2A; background:#1A1710}
.refundcard .kicker{color:var(--amber)}
.refundcard strong{color:var(--light)}
.refundcard a{color:var(--green)}
/* The checkout form is a page of GHL's own, so it cannot tell us its height.
   These are fixed floors, set tall enough that the whole form fits without a
   scrollbar inside the frame. If GHL ever adds fields, raise them. */
.payframe{background:#fff; border-radius:14px; overflow:hidden; min-height:1220px}
.payframe iframe{width:100%; min-height:1220px; border:0; display:block; background:#fff}
.co-fallback{margin-top:14px; color:var(--muted)}
.co-fallback a{color:var(--green)}
@media(max-width:980px){
  .co-grid{grid-template-columns:1fr}
  .payframe,.payframe iframe{min-height:1340px}
}
"""

LEGAL_LINKS = ('<p class="small" style="margin-top:14px">'
               '<a href="https://www.universityofoptions.com/terms" rel="noopener">Terms &amp; conditions</a>'
               ' &nbsp;&middot;&nbsp; '
               '<a href="https://go.universityofoptions.com/cancellation-632317" rel="noopener">120 day money back guarantee</a></p>')

# The entry package is $4,800 and the software in it is valued at $4,800, so
# there is no education portion left to refund: it is sold as a final sale.
# The two larger packages carry an education portion that the guarantee covers.
BLANKET_CARD = f"""        <div class="card refundcard" style="margin-top:16px">
          <p class="kicker">Refunds &mdash; please read before you pay</p>
          <p><strong>This package is non-refundable.</strong> Triple Trader is $4,800, and that is the value of the trading software it gives you: the Spreads bot, the Futures bot and Signal Pilot. Once your access has been issued the purchase is final, and the money back guarantee does not apply to it.</p>
          <p style="margin-top:12px">If you would rather buy on a guarantee, the <a href="/checkout/triple-trader-pro/" style="color:var(--green)">Triple Trader Pro</a> and <a href="/checkout/triple-trader-elite/" style="color:var(--green)">Triple Trader Elite</a> packages include the education program, and the guarantee covers that part of them.</p>
          <p class="small" style="margin-top:14px"><a href="https://www.universityofoptions.com/terms" rel="noopener">Terms &amp; conditions</a></p>
        </div>
"""

SPLIT_CARD = f"""        <div class="card refundcard" style="margin-top:16px">
          <p class="kicker">Refunds &mdash; please read before you pay</p>
          <p><strong>The software is non-refundable.</strong> This package includes $4,800 of trading software: the Spreads bot, the Futures bot and Signal Pilot. That $4,800 of value is non-refundable once your access has been issued.</p>
          <p style="margin-top:12px">The money back guarantee covers the <strong>education portion</strong> of the program only, and only where the conditions in the guarantee are met.</p>
          {LEGAL_LINKS}
        </div>
"""

BLANKET_AGREE = ('<p class="small co-agree">By completing this purchase you agree to the '
                 '<a href="https://www.universityofoptions.com/terms" rel="noopener">terms and conditions</a>. '
                 'This package is <strong>non-refundable</strong>: it is $4,800 of trading software, '
                 'the purchase is final once access is issued, and the money back guarantee does not apply to it.</p>')

SPLIT_AGREE = ('<p class="small co-agree">By completing this purchase you agree to the '
               '<a href="https://www.universityofoptions.com/terms" rel="noopener">terms and conditions</a> and the '
               '<a href="https://go.universityofoptions.com/cancellation-632317" rel="noopener">money back guarantee</a>. '
               'The $4,800 software portion of this package is <strong>non-refundable</strong>; '
               'the money back guarantee applies to the education portion only.</p>')

BLANKET_FOOTER = ('<p>By completing this purchase you agree to the terms and conditions, refund policy and '
                  'disclaimers published at universityofoptions.com. Triple Trader is $4,800 of trading software '
                  'and is non-refundable once access has been issued; the money back guarantee does not apply to '
                  'this package.</p>')

SPLIT_FOOTER = ('<p>By completing this purchase you agree to the terms and conditions, the money back guarantee '
                'and refund policy, and the disclaimers published at universityofoptions.com. The $4,800 software '
                'portion included in every package is non-refundable; the money back guarantee applies to the '
                'education portion of the program only.</p>')


def build():
    (ROOT / "assets" / "checkout.css").write_text(CSS, encoding="utf8")
    for t in TIERS:
        feature = " feature" if t["badge"] == "Most popular" else ""
        tag = f'<span class="tag">{t["badge"]}</span>' if feature else ""
        items = "\n".join(f"            <li>{html.escape(i)}</li>" for i in t["items"])
        value = int(re.sub(r"[^0-9]", "", t["price"]))
        blanket = t.get("blanket", False)
        out = ROOT / "checkout" / t["slug"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(PAGE.format(
            pixel=PIXEL, value=value, items=items, tag=tag, feature=feature,
            whostyle=' style="color:#BFE6D1"' if feature else "",
            amountstyle=' style="color:#fff"' if feature else "",
            notestyle=' style="color:#A9D8BF"' if feature else "",
            refund_card=BLANKET_CARD if blanket else SPLIT_CARD,
            refund_agree=BLANKET_AGREE if blanket else SPLIT_AGREE,
            refund_footer=BLANKET_FOOTER if blanket else SPLIT_FOOTER,
            **{k: v for k, v in t.items() if k not in ("items", "blanket")}), encoding="utf8")
        print("wrote", out / "index.html")


if __name__ == "__main__":
    build()
