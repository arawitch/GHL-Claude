"""The Claude calls: analysis, suggestions, per-platform copy, film ideas.

Everything here returns parsed JSON. Each call asks for a single JSON object
and is parsed defensively, because a model that wraps JSON in prose should not
break the app.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

from . import brand, db

ANALYSIS_MODEL = os.environ.get("CONTENT_ENGINE_ANALYSIS_MODEL", "claude-opus-5-6")
COPY_MODEL = os.environ.get("CONTENT_ENGINE_COPY_MODEL", "claude-sonnet-5-6")


class BrainError(RuntimeError):
    pass


def configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _client():
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover
        raise BrainError("the anthropic package is not installed") from exc
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise BrainError("ANTHROPIC_API_KEY is not set")
    return anthropic.Anthropic(api_key=key)


def brand_text() -> str:
    return db.get_setting("brand", brand.DEFAULT_BRAND) or brand.DEFAULT_BRAND


def _extract_json(text: str) -> Any:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except ValueError:
                continue
    raise BrainError(f"could not parse JSON from the model's reply: {text[:300]}")


def ask(prompt: str, *, model: str | None = None, max_tokens: int = 8000,
        system: str | None = None) -> Any:
    client = _client()
    msg = client.messages.create(
        model=model or COPY_MODEL,
        max_tokens=max_tokens,
        system=system or "You reply with one JSON value and nothing else. No preamble, no code fence.",
        messages=[{"role": "user", "content": prompt}],
    )
    parts = [b.text for b in msg.content if getattr(b, "type", "") == "text"]
    return _extract_json("\n".join(parts))


# --------------------------------------------------------------------------
# 1. Analyse an uploaded asset and suggest what to do with it
# --------------------------------------------------------------------------

SUGGEST_PROMPT = """\
{brand}

---

Audry uploaded a video to the content engine. You decide what to do with it.

TITLE: {title}
LENGTH: {duration}

CLIPS SUBMAGIC ALREADY FOUND (its own virality scores, 0-100):
{clips}

TRANSCRIPT, timestamped:
{transcript}

{trends}

Produce between 3 and 7 suggestions. A suggestion is one piece of content we
would actually publish, not a vague idea. Prefer the moments that teach one
concrete thing or make one counter-intuitive claim. Reject the moments that
only make sense with context the viewer will not have.

For each suggestion, decide the edits that should be applied. These map to
real Submagic render settings, so only ask for what the clip needs:
- hookTitle: a 3-7 word on-screen title burned at the top. Use it when the
  clip's own opening words do not state the payoff.
- magicZooms: punch-ins on emphasis. Good for talking head, bad for charts.
- magicBrolls: automatic B-roll. Use magicBrollsPercentage 20-60.
- broll: a list of specific B-roll you want at a given second, each
  {{"start": seconds, "end": seconds, "prompt": "what to show"}}. Max 12
  seconds per item, they must not overlap. Use this when a specific visual
  would land better than whatever the automatic pass picks.
- removeSilencePace: "fast" | "balanced" - cuts dead air. Almost always worth it.
- removeBadTakes: drops restarts and stumbles.
- cleanAudio: background noise removal. Only when the audio is rough.
- eyeContact: corrects gaze to camera. Only when she is clearly reading.

Reply with JSON exactly like this:

{{"suggestions": [
  {{
    "headline": "short name for this piece, under 60 chars",
    "rationale": "two sentences: why this moment, and what makes it work",
    "clip_index": 0,
    "start": 12.4,
    "end": 44.0,
    "platforms": ["tiktok", "instagram", "youtube"],
    "hook_rewrite": "the exact first line she should have said, or null",
    "edits": {{
      "hookTitle": "Your spread is too wide",
      "magicZooms": true,
      "magicBrolls": true,
      "magicBrollsPercentage": 40,
      "removeSilencePace": "balanced",
      "removeBadTakes": true,
      "cleanAudio": false,
      "eyeContact": false,
      "broll": [{{"start": 8, "end": 14, "prompt": "SPX option chain with the 30 delta strike highlighted"}}]
    }}
  }}
]}}

clip_index is the index into the Submagic clip list above, or null if you are
proposing a different window than any of them. start and end are seconds into
the ORIGINAL video. Leave out any edit key you do not want set."""


def suggest_for_asset(asset: dict, clips: list[dict], transcript: str,
                      trend_note: str = "") -> list[dict]:
    clip_lines = []
    for i, clip in enumerate(clips):
        scores = db.jloads(clip.get("scores_json"), {}) or {}
        clip_lines.append(
            f"[{i}] {clip.get('title') or 'untitled'} | {clip.get('start_s')}s-{clip.get('end_s')}s "
            f"| score {clip.get('score')} {json.dumps(scores) if scores else ''}\n"
            f"    {(clip.get('analysis') or '')[:400]}"
        )
    prompt = SUGGEST_PROMPT.format(
        brand=brand_text(),
        title=asset.get("title") or "untitled",
        duration=f"{asset.get('duration_s') or '?'}s",
        clips="\n".join(clip_lines) or "(none - Submagic found no clip candidates)",
        transcript=(transcript or "(no transcript available)")[:60000],
        trends=("WHAT IS TRENDING RIGHT NOW:\n" + trend_note) if trend_note else "",
    )
    data = ask(prompt, model=ANALYSIS_MODEL, max_tokens=12000)
    if isinstance(data, list):
        return data
    return data.get("suggestions") or []


# --------------------------------------------------------------------------
# 2. Turn one approved clip into a post per platform
# --------------------------------------------------------------------------

COPY_PROMPT = """\
{brand}

---

This clip is approved and rendered. Write the post for each platform below.
Do not write one caption and reuse it - each platform gets copy written for
that platform's reader, as described in its rules.

CLIP: {headline}
WHY IT WORKS: {rationale}
WHAT IS SAID IN IT:
{transcript}

PLATFORM RULES:
{rules}

Reply with JSON:

{{"posts": {{
  "tiktok":    {{"caption": "...", "hashtags": ["#x"], "title": null}},
  "instagram": {{"caption": "...", "hashtags": ["#x"], "title": null}},
  "youtube":   {{"caption": "description text", "hashtags": ["#x"], "title": "under 60 chars"}},
  "facebook":  {{"caption": "...", "hashtags": [], "title": null}}
}}}}

Only include the platforms listed in the rules. Put hashtags in the hashtags
array, not inside the caption - the app appends them. The YouTube title is
required; for the others title is null."""


def copy_for_platforms(clip_info: dict, platforms: list[str]) -> dict:
    rules = "\n\n".join(
        f"{p.upper()}:\n{brand.PLATFORM_RULES[p]}" for p in platforms if p in brand.PLATFORM_RULES
    )
    prompt = COPY_PROMPT.format(
        brand=brand_text(),
        headline=clip_info.get("headline") or clip_info.get("title") or "clip",
        rationale=clip_info.get("rationale") or "",
        transcript=(clip_info.get("transcript") or "")[:8000],
        rules=rules,
    )
    data = ask(prompt, model=COPY_MODEL, max_tokens=4000)
    return data.get("posts") if isinstance(data, dict) and "posts" in data else data


# --------------------------------------------------------------------------
# 3. The weekly "film this" brief
# --------------------------------------------------------------------------

IDEAS_PROMPT = """\
{brand}

---

Write this week's shot list for Audry: the specific things she should film.

WHAT IS TRENDING RIGHT NOW:
{trends}

WHAT WE HAVE ALREADY POSTED OR QUEUED (do not repeat these):
{recent}

WHAT UOO IS PUSHING THIS WEEK:
{focus}

Give {count} ideas. Each one must be something she could set a camera up and
record in under ten minutes, without a guest and without a chart she does not
already have. Be specific: not "talk about risk management" but "show the two
spreads side by side and say which one you would close first".

Where an idea rides a trend above, say which one and how - a trending sound
only helps if the format fits a talking-head trading video, so do not force it.

Reply with JSON:

{{"ideas": [
  {{
    "title": "short name",
    "hook": "the exact first sentence she should say to camera",
    "body": "what to cover, as 3-5 beats she can glance at while filming",
    "why": "why this one, now - cite the trend or the gap it fills",
    "format": "talking head | screen share | duet/stitch | b-roll over voice",
    "platforms": ["tiktok", "instagram"]
  }}
]}}"""


def film_ideas(trends_note: str, recent: list[str], focus: str, count: int = 7) -> list[dict]:
    prompt = IDEAS_PROMPT.format(
        brand=brand_text(),
        trends=trends_note or "(no trend data captured yet)",
        recent="\n".join(f"- {r}" for r in recent[:60]) or "(nothing posted yet)",
        focus=focus or "the free Credit Spreads Made Simple course as the call to action",
        count=count,
    )
    data = ask(prompt, model=ANALYSIS_MODEL, max_tokens=8000)
    if isinstance(data, list):
        return data
    return data.get("ideas") or []
