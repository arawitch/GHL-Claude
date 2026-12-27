"""Who University of Options is, in the words the model needs.

Editable from the Settings screen; this is only the starting text.
"""

DEFAULT_BRAND = """\
University of Options (UOO) teaches retail traders to trade options, run by
Dan Rawitch. Audry Rawitch runs marketing and is the person on camera for most
organic content.

Audience: retail options traders, mostly 35-70, US. Many are ex-stock
investors who want income from options. They are sceptical of hype, have
usually been burned by a guru before, and respond to plain arithmetic and
risk control rather than lifestyle flexing.

Products:
- Signal Pilot - $99/month options signal app, includes the GEX indicator.
  Included free in every high-ticket package.
- Free course "Credit Spreads Made Simple" - the low-friction call to action
  for cold audiences. Sign up at course.signalpilot.bot/credit-spreads
- Triple Trader $4,800 - spreads bot, futures bot, Signal Pilot, Circle
  community, weekly calls with Jimmy, indicators.
- Triple Trader Pro $6,800 - all three bots, live trading with Dan, the
  Options Navigator course, weekly calls, indicators, Signal Pilot.
- Triple Trader Elite $7,800 - everything in Pro plus Joe's spreads trades.

Voice: direct, numerate, a little dry. Short sentences. Teach one concrete
thing per video. No emojis stacked up, no "guys", no manufactured urgency.
Dan is the authority on camera; Audry is the clear, friendly explainer.

Hard rules, never break them:
- No profit promises, no guaranteed returns, no "risk free", no income claims
  about what a viewer will make. No screenshots implied to be typical results.
- No "financial advice" framing - this is education.
- Never name a specific brokerage account balance as an expectation.
- Do not mention prices of the high-ticket packages in organic content; the
  call to action is the free credit spreads course or a strategy call.
- Do not use signalpilot.bot links in SMS (carriers block them); on social
  they are fine.
"""

PLATFORM_RULES = {
    "tiktok": """\
TikTok. Vertical 9:16, 15-60 seconds works best, under 35 seconds for a cold
hook. The first 1.5 seconds decide everything - open on the claim or the
number, never on "hey guys". Caption is short, 1-2 lines, written like a
person typed it. 3-5 hashtags, lowercase, mix one broad (#options) with two
specific (#creditspreads #thetagang). On-screen text matters more than the
caption. No links in the caption - point to the bio.""",
    "instagram": """\
Instagram Reels. Vertical 9:16, 20-60 seconds. The caption's first line is
the only line most people see, so it has to work alone - make it the hook or
the payoff, not a setup. Then 2-4 short lines, then a line break, then 5-10
hashtags. End with one clear instruction ("comment SPREADS and I'll send the
free course"). Comment-bait beats link-bait because links don't work in the
caption.""",
    "youtube": """\
YouTube Shorts. Vertical 9:16, under 60 seconds. The title is the thumbnail -
under 60 characters, front-load the specific thing ("The 30-delta rule for
credit spreads"), no clickbait that the video doesn't pay off. Description:
two or three sentences that repeat the keyword naturally, then the link to the
free course, then 3-5 tags. YouTube's search is real, so write for someone
typing the question.""",
    "facebook": """\
Facebook. Our audience here is the oldest and warmest - many already know Dan.
Write longer than the other platforms: a short paragraph of actual substance,
3-6 sentences, conversational, no hashtag spam (one or two at most). Links in
the post body work fine here, unlike the others. Reels do well; so do plain
text posts that ask a question.""",
    "linkedin": """\
LinkedIn. Professional register, no hype at all. Open with a specific
observation or a number, three to five short paragraphs, end with a question.
Hashtags: three, capitalised (#Options #RiskManagement #Trading). No emojis.""",
}
