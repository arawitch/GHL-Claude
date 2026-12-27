"""Fill the engine with realistic fake data, with no API keys and no spend.

    python3 devtools/seed_demo.py

Stubs Submagic and Claude so the whole pipeline - upload, clip detection,
suggestions, approve-and-render, per-platform drafts - runs end to end
against the real database and the real code paths. Use it to see the UI with
something in it, and as the smoke test for the pipeline.
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine import brain, db, media, pipeline, submagic, trends  # noqa: E402

CLIPS = [
    {
        "id": "c1",
        "title": "The 30-delta rule",
        "startTime": 12.0,
        "endTime": 44.0,
        "viralityScores": {"total": 82, "hook": 88, "clarity": 80, "payoff": 79, "pacing": 81},
        "viralAnalysis": "Opens on a number and contradicts the obvious choice. Clean payoff inside 30 seconds.",
        "previewUrl": "https://example.invalid/preview/c1.mp4",
        "downloadUrl": "https://example.invalid/dl/c1.mp4",
    },
    {
        "id": "c2",
        "title": "Why your spread is too wide",
        "startTime": 61.5,
        "endTime": 94.0,
        "viralityScores": {"total": 71, "hook": 65, "clarity": 84, "payoff": 70, "pacing": 66},
        "viralAnalysis": "Strong teaching moment, weak first line - needs an on-screen hook.",
        "previewUrl": "https://example.invalid/preview/c2.mp4",
        "downloadUrl": "https://example.invalid/dl/c2.mp4",
    },
]

WORDS = []
_t = 0.0
for sentence in [
    "Most people pick the strike that pays the most premium.",
    "That is backwards. Start at thirty delta and work out, not in.",
    "Here is the chain. Watch what happens to the probability of touch.",
    "Your spread is too wide. You are paying for a tail you will never see.",
    "Narrow it, take less credit, and your loss is capped where you can survive it.",
]:
    for word in sentence.split():
        WORDS.append({"text": word, "start": _t})
        _t += 0.42


def fake_get_project(project_id: str) -> dict:
    out = {
        "id": project_id,
        "status": "completed",
        "transcriptionStatus": "completed",
        "downloadUrl": f"https://example.invalid/render/{project_id}.mp4",
        "directUrl": f"https://example.invalid/render/{project_id}.mp4",
        "previewUrl": f"https://example.invalid/render/{project_id}.jpg",
        "words": WORDS,
        "videoMetaData": {"duration": 180.0},
    }
    if project_id.startswith("proj-source"):
        out["magicClips"] = CLIPS
    return out


def fake_create(title, *args, **kwargs):
    n = len(db.many("SELECT id FROM renders")) + 1
    pid = "proj-source-1" if kwargs.get("magic_clips") else f"proj-render-{n}"
    return {"id": pid, "status": "processing", "title": title}


FAKE_SUGGESTIONS = [
    {
        "headline": "The 30-delta rule, stated as a rule",
        "rationale": "She states a number and then contradicts what most traders do with it. "
                     "That is the whole video - no setup needed.",
        "clip_index": 0,
        "start": 12.0,
        "end": 44.0,
        "platforms": ["tiktok", "instagram", "youtube"],
        "hook_rewrite": "Start at thirty delta. Not wherever the premium looks best.",
        "edits": {
            "hookTitle": "Start at 30 delta",
            "magicZooms": True,
            "removeSilencePace": "balanced",
            "removeBadTakes": True,
        },
    },
    {
        "headline": "Your spread is too wide",
        "rationale": "The strongest teaching beat in the whole recording, but the opening line "
                     "buries it. An on-screen hook fixes that without a re-shoot.",
        "clip_index": 1,
        "start": 61.5,
        "end": 94.0,
        "platforms": ["tiktok", "instagram", "youtube", "facebook"],
        "hook_rewrite": "Your spread is too wide and it is costing you nothing but money.",
        "edits": {
            "hookTitle": "Your spread is too wide",
            "magicZooms": True,
            "magicBrolls": True,
            "magicBrollsPercentage": 35,
            "removeSilencePace": "fast",
            "broll": [{"start": 6, "end": 14, "prompt": "SPX option chain, 30 delta strike highlighted"}],
        },
    },
    {
        "headline": "Probability of touch, in one screen",
        "rationale": "A screen-share moment that explains a term people nod along to without "
                     "understanding. Good search traffic on YouTube.",
        "clip_index": None,
        "start": 95.0,
        "end": 128.0,
        "platforms": ["youtube", "facebook"],
        "hook_rewrite": None,
        "edits": {"removeSilencePace": "balanced", "magicZooms": False},
    },
]

FAKE_COPY = {
    "tiktok": {
        "caption": "Stop picking strikes by premium. Start at 30 delta and work outward.",
        "hashtags": ["#options", "#creditspreads", "#thetagang"],
        "title": None,
    },
    "instagram": {
        "caption": "Your spread is too wide.\n\nMost traders widen it for the credit, then "
                   "wonder why one bad week erases a month.\n\nNarrower spread, less credit, "
                   "a loss you can actually survive.\n\nComment SPREADS and I'll send you the free course.",
        "hashtags": ["#options", "#optionstrading", "#creditspreads", "#thetagang", "#riskmanagement"],
        "title": None,
    },
    "youtube": {
        "caption": "The 30-delta rule for credit spreads, and why picking strikes by premium "
                   "gets it backwards. Free course: course.signalpilot.bot/credit-spreads",
        "hashtags": ["#options", "#creditspreads", "#optionstrading"],
        "title": "The 30-delta rule for credit spreads",
    },
    "facebook": {
        "caption": "Here is the part that took me longest to accept: the strike that pays the "
                   "most premium is almost never the strike you want.\n\nStart at 30 delta and "
                   "work outward. You will collect less and keep more of it.",
        "hashtags": [],
        "title": None,
    },
}


def main() -> None:
    db.init()
    media.ensure_dir()

    # Stub the two paid services.
    submagic.get_project = fake_get_project
    submagic.create_from_url = lambda title, url, *a, **k: fake_create(title, **k)
    submagic.create_from_file = lambda title, path, *a, **k: fake_create(title, **k)
    brain.suggest_for_asset = lambda *a, **k: FAKE_SUGGESTIONS
    brain.copy_for_platforms = lambda info, platforms: {
        p: FAKE_COPY[p] for p in platforms if p in FAKE_COPY
    }

    src = os.path.join(media.MEDIA_DIR, "demo-source.mp4")
    if not os.path.exists(src):
        subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=24",
             "-f", "lavfi", "-i", "sine=frequency=330", "-t", "180", "-c:v", "libx264",
             "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", src],
            capture_output=True, check=True,
        )

    asset = pipeline.create_asset_from_file("Dec 26 batch - credit spreads", src)
    print("asset", asset["id"], asset["submagic_project_id"])

    pipeline.sync_asset(asset["id"])
    clips = db.many("SELECT * FROM clips WHERE asset_id = ?", (asset["id"],))
    print("clips", [(c["title"], c["score"]) for c in clips])

    made = pipeline.analyse_asset(asset["id"])
    print("suggestions", [s["headline"] for s in made])

    for sugg in made[:2]:
        render = pipeline.approve_suggestion(sugg["id"])
        pipeline.sync_render(render["id"])
        posts = pipeline.make_drafts(render["id"])
        print("  approved", sugg["headline"], "->", [p["platform"] for p in posts])

    trends.import_rows("tiktok", "overall", "audio", [
        {"title": "original sound - mellow piano loop", "author": "@soundsbyjo", "metric": "412k posts"},
        {"title": "Pop Pop (sped up)", "author": "Nevada", "metric": "208k posts"},
        {"title": "corporate motivational beat", "author": "@beatshop", "metric": "97k posts"},
    ])
    trends.import_rows("tiktok", "finance", "hashtag", [
        {"title": "#optionstrading", "metric": "3.1B views"},
        {"title": "#creditspreads", "metric": "41M views"},
        {"title": "#0dte", "metric": "188M views"},
    ])
    trends.import_rows("youtube", "finance", "video", [
        {"title": "I sold 100 credit spreads - here is what happened", "author": "TastyBites",
         "metric": "412,000 views  ·  3,100/hr"},
        {"title": "The options greek nobody explains properly", "author": "Chartwell",
         "metric": "88,000 views  ·  1,400/hr"},
    ])

    week = db.now()[:10]
    for idea in [
        ("Read the chain out loud", "Most people have never actually read an option chain left to right.",
         "1. Pull up SPX\n2. Point at delta, then probability of touch\n3. Say which one you trade off and why",
         "Rides #optionstrading, and nothing in the library covers reading the chain itself.",
         "screen share", ["youtube", "instagram"]),
        ("Things traders say in week one", "Week one you say all five of these. By year two you say none of them.",
         "1. Film five quick cuts, one per line\n2. Deadpan, no music under the dialogue\n3. Trending sound over the top",
         "The entertainment block is empty and this format is cheap to shoot.",
         "talking head", ["tiktok", "instagram"]),
    ]:
        db.insert("ideas", week=week, title=idea[0], hook=idea[1], body=idea[2], why=idea[3],
                  format=idea[4], platforms_json=db.jdumps(idea[5]), status="new")

    print("\nposts", len(db.many("SELECT id FROM posts")))
    print("done - run `python3 main.py` and open http://localhost:8080")


if __name__ == "__main__":
    main()
