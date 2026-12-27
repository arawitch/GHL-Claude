"""Orchestration: upload -> analyse -> approve -> render -> draft -> schedule.

This is where the pieces meet. Nothing here talks to Flask; main.py is a thin
layer over these functions so the whole pipeline stays testable and can also
be driven from a cron job.
"""
from __future__ import annotations

import os
from typing import Any

from . import brain, db, ghl, media, submagic, trends

ALL_PLATFORMS = ["youtube", "facebook", "instagram", "tiktok", "linkedin"]


class PipelineError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# Assets
# --------------------------------------------------------------------------

def create_asset_from_url(title: str, video_url: str, language: str = "en",
                          note: str | None = None) -> dict:
    project = submagic.create_from_url(title, video_url, language, magic_clips=True)
    asset_id = db.insert(
        "assets",
        title=title,
        source="url",
        source_url=video_url,
        submagic_project_id=project.get("id"),
        submagic_status=project.get("status") or "processing",
        note=note,
    )
    return db.one("SELECT * FROM assets WHERE id = ?", (asset_id,)) or {}


def create_asset_from_file(title: str, file_path: str, language: str = "en",
                           note: str | None = None) -> dict:
    project = submagic.create_from_file(title, file_path, language, magic_clips=True)
    asset_id = db.insert(
        "assets",
        title=title,
        source="upload",
        local_path=file_path,
        submagic_project_id=project.get("id"),
        submagic_status=project.get("status") or "processing",
        duration_s=media.duration_of(file_path),
        note=note,
    )
    return db.one("SELECT * FROM assets WHERE id = ?", (asset_id,)) or {}


def _clip_seconds(value: Any) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num / 1000.0 if num > 10000 else num


def sync_asset(asset_id: int) -> dict:
    """Pull the latest from Submagic: status, transcript, scored clips."""
    asset = db.one("SELECT * FROM assets WHERE id = ?", (asset_id,))
    if not asset:
        raise PipelineError(f"asset {asset_id} not found")
    if not asset.get("submagic_project_id"):
        return asset
    project = submagic.get_project(asset["submagic_project_id"])
    meta = project.get("videoMetaData") or {}
    fields: dict[str, Any] = {"submagic_status": project.get("status")}
    text = submagic.transcript_with_times(project)
    if text:
        fields["transcript"] = text
        fields["words_json"] = db.jdumps(project.get("words") or [])
    duration = meta.get("duration") or meta.get("durationInSeconds")
    if duration and not asset.get("duration_s"):
        try:
            fields["duration_s"] = float(duration)
        except (TypeError, ValueError):
            pass
    db.update("assets", asset_id, **fields)

    for clip in project.get("magicClips") or []:
        cid = str(clip.get("id") or clip.get("clipId") or clip.get("title") or "")
        existing = db.one(
            "SELECT id FROM clips WHERE asset_id = ? AND title = ? AND source = 'magic_clips'",
            (asset_id, clip.get("title")),
        )
        scores = clip.get("viralityScores") or {}
        total = scores.get("total") if isinstance(scores, dict) else None
        payload = dict(
            asset_id=asset_id,
            source="magic_clips",
            title=clip.get("title") or cid,
            start_s=_clip_seconds(clip.get("startTime")),
            end_s=_clip_seconds(clip.get("endTime")),
            score=total,
            scores_json=db.jdumps(scores),
            analysis=clip.get("viralAnalysis"),
            preview_url=clip.get("previewUrl"),
            download_url=clip.get("downloadUrl") or clip.get("directUrl"),
        )
        if existing:
            db.update("clips", existing["id"], **{k: v for k, v in payload.items()
                                                  if k != "asset_id"})
        else:
            db.insert("clips", **payload)
    return db.one("SELECT * FROM assets WHERE id = ?", (asset_id,)) or {}


def asset_detail(asset_id: int) -> dict | None:
    asset = db.one("SELECT * FROM assets WHERE id = ?", (asset_id,))
    if not asset:
        return None
    asset["clips"] = db.many(
        "SELECT * FROM clips WHERE asset_id = ? ORDER BY COALESCE(score,0) DESC", (asset_id,)
    )
    asset["suggestions"] = db.many(
        "SELECT * FROM suggestions WHERE asset_id = ? ORDER BY id", (asset_id,)
    )
    asset["posts"] = db.many(
        "SELECT * FROM posts WHERE asset_id = ? ORDER BY id", (asset_id,)
    )
    return asset


# --------------------------------------------------------------------------
# Analysis -> suggestions
# --------------------------------------------------------------------------

def analyse_asset(asset_id: int, use_trends: bool = True) -> list[dict]:
    asset = db.one("SELECT * FROM assets WHERE id = ?", (asset_id,))
    if not asset:
        raise PipelineError(f"asset {asset_id} not found")
    clips = db.many("SELECT * FROM clips WHERE asset_id = ? ORDER BY id", (asset_id,))
    note = trends.as_note() if use_trends else ""
    raw = brain.suggest_for_asset(asset, clips, asset.get("transcript") or "", note)

    made: list[dict] = []
    for item in raw:
        clip_id = None
        idx = item.get("clip_index")
        if isinstance(idx, int) and 0 <= idx < len(clips):
            clip_id = clips[idx]["id"]
        edits = dict(item.get("edits") or {})
        if item.get("hook_rewrite"):
            edits.setdefault("hook_rewrite", item["hook_rewrite"])
        edits["start"] = item.get("start")
        edits["end"] = item.get("end")
        sid = db.insert(
            "suggestions",
            asset_id=asset_id,
            clip_id=clip_id,
            headline=(item.get("headline") or "untitled")[:200],
            rationale=item.get("rationale"),
            platforms_json=db.jdumps(item.get("platforms") or ["tiktok", "instagram", "youtube"]),
            edits_json=db.jdumps(edits),
            status="pending",
        )
        made.append(db.one("SELECT * FROM suggestions WHERE id = ?", (sid,)) or {})
    db.update("assets", asset_id, analysed_at=db.now())
    return made


# --------------------------------------------------------------------------
# Approval -> a real Submagic render
# --------------------------------------------------------------------------

def _render_settings(edits: dict) -> dict:
    """Translate a suggestion's edits into Submagic create-project settings."""
    out: dict[str, Any] = {}
    if edits.get("hookTitle"):
        out["hookTitle"] = str(edits["hookTitle"])[:120]
    if edits.get("magicZooms"):
        out["magicZooms"] = True
    if edits.get("magicBrolls"):
        out["magicBrolls"] = True
        pct = edits.get("magicBrollsPercentage")
        if isinstance(pct, (int, float)):
            out["magicBrollsPercentage"] = int(max(0, min(100, pct)))
    if edits.get("removeSilencePace"):
        out["removeSilencePace"] = str(edits["removeSilencePace"])
    if edits.get("removeBadTakes"):
        out["removeBadTakes"] = True
    if edits.get("cleanAudio"):
        out["cleanAudio"] = True
    if edits.get("eyeContact"):
        out["eyeContact"] = True
    broll = edits.get("broll") or []
    items = []
    for entry in broll:
        if not isinstance(entry, dict) or not entry.get("prompt"):
            continue
        try:
            start = float(entry.get("start", 0))
            end = float(entry.get("end", start + 5))
        except (TypeError, ValueError):
            continue
        end = min(end, start + 12)          # Submagic caps an AI b-roll at 12s
        if end <= start:
            continue
        items.append({"type": "ai-broll", "startTime": round(start, 2),
                      "endTime": round(end, 2), "prompt": str(entry["prompt"])[:2500]})
    items.sort(key=lambda i: i["startTime"])
    deduped: list[dict] = []
    for item in items:                      # items may not overlap in time
        if deduped and item["startTime"] < deduped[-1]["endTime"]:
            continue
        deduped.append(item)
    if deduped:
        out["items"] = deduped
    template = db.get_setting("submagic_template")
    if template:
        out["templateName"] = template
    return out


def _source_for_suggestion(suggestion: dict, asset: dict) -> tuple[str, str]:
    """Where the footage for this render comes from: ('url', ...) or ('file', ...).

    A Magic Clip is already its own rendered file, so its downloadUrl goes
    straight to Submagic. A window Claude proposed that no clip covers is cut
    locally with ffmpeg first.
    """
    edits = db.jloads(suggestion.get("edits_json"), {}) or {}
    start, end = edits.get("start"), edits.get("end")
    clip = None
    if suggestion.get("clip_id"):
        clip = db.one("SELECT * FROM clips WHERE id = ?", (suggestion["clip_id"],))

    if clip and clip.get("download_url"):
        same_window = (
            start is None
            or clip.get("start_s") is None
            or abs(float(start) - float(clip["start_s"])) < 1.5
        )
        if same_window:
            return "url", clip["download_url"]

    if start is not None and end is not None:
        src = asset.get("local_path")
        if not src or not os.path.exists(src):
            if asset.get("source_url"):
                src = media.download(asset["source_url"])
                db.update("assets", asset["id"], local_path=src)
            elif clip and clip.get("download_url"):
                return "url", clip["download_url"]
            else:
                raise PipelineError(
                    "no local copy of the source video to cut from - re-upload the file"
                )
        return "file", media.trim(src, float(start), float(end))

    if asset.get("source_url"):
        return "url", asset["source_url"]
    if asset.get("local_path"):
        return "file", asset["local_path"]
    raise PipelineError("nothing to render from")


def approve_suggestion(suggestion_id: int, overrides: dict | None = None) -> dict:
    """Approve = apply. Builds the render in Submagic with these exact edits."""
    sugg = db.one("SELECT * FROM suggestions WHERE id = ?", (suggestion_id,))
    if not sugg:
        raise PipelineError(f"suggestion {suggestion_id} not found")
    asset = db.one("SELECT * FROM assets WHERE id = ?", (sugg["asset_id"],))
    if not asset:
        raise PipelineError("asset is gone")

    edits = db.jloads(sugg.get("edits_json"), {}) or {}
    if overrides:
        edits.update(overrides)
        db.update("suggestions", suggestion_id, edits_json=db.jdumps(edits))
    settings = _render_settings(edits)

    kind, source = _source_for_suggestion(sugg, asset)
    title = f"{asset.get('title') or 'clip'} - {sugg['headline']}"[:100]
    try:
        if kind == "url":
            project = submagic.create_from_url(title, source, magic_clips=False, **settings)
        else:
            project = submagic.create_from_file(title, source, magic_clips=False, **settings)
    except submagic.SubmagicError as exc:
        db.update("suggestions", suggestion_id, status="failed", error=str(exc),
                  decided_at=db.now())
        raise

    clip_id = sugg.get("clip_id")
    if not clip_id:
        clip_id = db.insert(
            "clips",
            asset_id=asset["id"],
            source="claude",
            title=sugg["headline"],
            start_s=edits.get("start"),
            end_s=edits.get("end"),
            analysis=sugg.get("rationale"),
        )
    render_id = db.insert(
        "renders",
        suggestion_id=suggestion_id,
        clip_id=clip_id,
        submagic_project_id=project.get("id"),
        settings_json=db.jdumps(settings),
        status=project.get("status") or "processing",
    )
    db.update("suggestions", suggestion_id, status="applied", render_id=render_id,
              clip_id=clip_id, decided_at=db.now(), error=None)
    return db.one("SELECT * FROM renders WHERE id = ?", (render_id,)) or {}


def skip_suggestion(suggestion_id: int) -> None:
    db.update("suggestions", suggestion_id, status="skipped", decided_at=db.now())


def sync_render(render_id: int) -> dict:
    render = db.one("SELECT * FROM renders WHERE id = ?", (render_id,))
    if not render:
        raise PipelineError(f"render {render_id} not found")
    if not render.get("submagic_project_id"):
        return render
    project = submagic.get_project(render["submagic_project_id"])
    status = project.get("status") or render["status"]
    fields = {
        "status": "completed" if status == "completed" else status,
        "download_url": project.get("downloadUrl") or project.get("directUrl"),
        "preview_url": project.get("previewUrl"),
        "updated_at": db.now(),
    }
    if status == "failed":
        fields["error"] = project.get("failureReason") or "Submagic render failed"
    db.update("renders", render_id, **{k: v for k, v in fields.items() if v is not None})
    if fields.get("download_url") and render.get("clip_id"):
        db.update("clips", render["clip_id"], download_url=fields["download_url"],
                  preview_url=fields.get("preview_url"))
    return db.one("SELECT * FROM renders WHERE id = ?", (render_id,)) or {}


def sync_pending_renders() -> int:
    rows = db.many("SELECT id FROM renders WHERE status NOT IN ('completed','failed')")
    done = 0
    for row in rows:
        try:
            result = sync_render(row["id"])
            if result.get("status") == "completed":
                done += 1
        except Exception:  # one bad render must not stop the sweep
            continue
    return done


# --------------------------------------------------------------------------
# Drafts -> GHL
# --------------------------------------------------------------------------

# The main/EMAIL GHL location also holds a second business's pages (Speed to
# Lead), so "the first account on this platform" is the wrong default. Match
# the brand's own handles first.
DEFAULT_HANDLE_HINTS = "university of opt,universityofoptions,dan rawitch"


def _account_for(platform: str, accounts: list[dict]) -> dict | None:
    preferred = db.get_setting(f"account_{platform}")
    if preferred:
        for acc in accounts:
            if acc["id"] == preferred:
                return acc
    hints = [
        h.strip().lower()
        for h in (db.get_setting("handle_hints", DEFAULT_HANDLE_HINTS) or "").split(",")
        if h.strip()
    ]
    live = [a for a in accounts if a["platform"] == platform and not a["expired"]]
    for hint in hints:
        for acc in live:
            if hint in (acc.get("name") or "").lower():
                return acc
    return live[0] if live else None


def make_drafts(render_id: int, platforms: list[str] | None = None) -> list[dict]:
    render = db.one("SELECT * FROM renders WHERE id = ?", (render_id,))
    if not render:
        raise PipelineError(f"render {render_id} not found")
    if render["status"] != "completed" or not render.get("download_url"):
        raise PipelineError("that render is not finished yet")
    sugg = db.one("SELECT * FROM suggestions WHERE id = ?", (render.get("suggestion_id"),)) or {}
    clip = db.one("SELECT * FROM clips WHERE id = ?", (render.get("clip_id"),)) or {}
    asset_id = clip.get("asset_id") or sugg.get("asset_id")

    wanted = platforms or db.jloads(sugg.get("platforms_json"), None) or ["tiktok", "instagram", "youtube"]
    wanted = [p for p in wanted if p in ALL_PLATFORMS]

    info = {
        "headline": sugg.get("headline") or clip.get("title"),
        "rationale": sugg.get("rationale") or clip.get("analysis"),
        "transcript": clip.get("transcript") or clip.get("analysis") or "",
    }
    if not info["transcript"] and asset_id:
        asset = db.one("SELECT transcript FROM assets WHERE id = ?", (asset_id,)) or {}
        info["transcript"] = (asset.get("transcript") or "")[:6000]

    copy = brain.copy_for_platforms(info, wanted) or {}
    accounts = ghl.accounts() if ghl.configured() else []

    made: list[dict] = []
    for platform in wanted:
        block = copy.get(platform) or {}
        tags = block.get("hashtags") or []
        account = _account_for(platform, accounts)
        post_type = "short" if platform == "youtube" else "reel"
        pid = db.insert(
            "posts",
            asset_id=asset_id,
            clip_id=render.get("clip_id"),
            render_id=render_id,
            platform=platform,
            account_id=account["id"] if account else None,
            account_name=account["name"] if account else None,
            post_type=post_type,
            title=block.get("title"),
            caption=block.get("caption") or "",
            hashtags=" ".join(tags) if isinstance(tags, list) else str(tags or ""),
            media_url=render["download_url"],
            thumbnail_url=render.get("preview_url"),
            status="draft",
            updated_at=db.now(),
        )
        made.append(db.one("SELECT * FROM posts WHERE id = ?", (pid,)) or {})
    return made


def full_caption(post: dict) -> str:
    caption = (post.get("caption") or "").strip()
    tags = (post.get("hashtags") or "").strip()
    if not tags:
        return caption
    return f"{caption}\n\n{tags}".strip()


def schedule_post(post_id: int, schedule_iso: str | None = None,
                  as_draft: bool = False) -> dict:
    post = db.one("SELECT * FROM posts WHERE id = ?", (post_id,))
    if not post:
        raise PipelineError(f"post {post_id} not found")
    if not post.get("account_id"):
        raise PipelineError(f"no connected {post['platform']} account chosen for this post")
    if not post.get("media_url"):
        raise PipelineError("this post has no video attached yet")

    body = ghl.build_post_body(
        platform=post["platform"],
        account_id=post["account_id"],
        caption=full_caption(post),
        media_url=post["media_url"],
        post_type=post.get("post_type") or "reel",
        title=post.get("title"),
        thumbnail_url=post.get("thumbnail_url"),
        schedule_iso=None if as_draft else (schedule_iso or post.get("scheduled_at")),
        status="draft" if as_draft else None,
    )
    try:
        created = ghl.create_post(body)
    except ghl.GHLError as exc:
        db.update("posts", post_id, status="failed", error=str(exc), updated_at=db.now())
        raise
    db.update(
        "posts",
        post_id,
        status="draft" if as_draft else "scheduled",
        scheduled_at=None if as_draft else (schedule_iso or post.get("scheduled_at")),
        ghl_post_id=created.get("_id") or created.get("id"),
        error=None,
        updated_at=db.now(),
    )
    return db.one("SELECT * FROM posts WHERE id = ?", (post_id,)) or {}
