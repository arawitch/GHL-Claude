"""University of Options - organic content engine.

    python3 main.py          # http://localhost:8080

Screens: Library, Suggestions, Drafts, Calendar, Trends, Film this, Plan.
Everything the UI does goes through engine/pipeline.py.
"""
from __future__ import annotations

import os
import traceback
from datetime import date, datetime, timedelta, timezone

from flask import Flask, jsonify, request, send_from_directory

from engine import brain, db, descript, ghl, media, pipeline, plan, submagic, trends

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024 * 1024  # 3 GB uploads

db.init()
media.ensure_dir()


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def fail(exc: Exception, code: int = 400):
    app.logger.warning("%s: %s", type(exc).__name__, exc)
    return jsonify({"ok": False, "error": str(exc)}), code


def body() -> dict:
    return request.get_json(silent=True) or {}


def base_url() -> str:
    configured = os.environ.get("PUBLIC_BASE_URL")
    if configured:
        return configured.rstrip("/")
    return request.url_root.rstrip("/").replace("http://", "https://", 1)


@app.errorhandler(Exception)
def on_error(exc: Exception):
    app.logger.error("unhandled: %s", traceback.format_exc())
    return jsonify({"ok": False, "error": f"{type(exc).__name__}: {exc}"}), 500


# --------------------------------------------------------------------------
# pages and media
# --------------------------------------------------------------------------

@app.get("/")
def index():
    return send_from_directory("templates", "index.html")


@app.get("/media/<path:name>")
def serve_media(name: str):
    return send_from_directory(media.MEDIA_DIR, name, conditional=True)


@app.get("/healthz")
def healthz():
    return jsonify({"ok": True, "time": db.now()})


# --------------------------------------------------------------------------
# config
# --------------------------------------------------------------------------

@app.get("/api/config")
def api_config():
    accounts, acc_error = [], None
    if ghl.configured():
        try:
            accounts = ghl.accounts()
        except ghl.GHLError as exc:
            acc_error = str(exc)
    return jsonify(
        {
            "ok": True,
            "keys": {
                "submagic": submagic.configured(),
                "anthropic": brain.configured(),
                "ghl": ghl.configured(),
                "youtube": bool(trends.youtube_key()),
                "descript": descript.configured(),
            },
            "ffmpeg": media.have_ffmpeg(),
            "accounts": accounts,
            "accounts_error": acc_error,
            "chosen_accounts": {
                p: db.get_setting(f"account_{p}") for p in pipeline.ALL_PLATFORMS
            },
            "brand": brain.brand_text(),
            "submagic_template": db.get_setting("submagic_template", "Sara"),
            "focus": db.get_setting("focus", ""),
            "handle_hints": db.get_setting("handle_hints", pipeline.DEFAULT_HANDLE_HINTS),
            "plan": plan.config(),
            "base_url": base_url(),
        }
    )


@app.post("/api/config")
def api_config_save():
    data = body()
    if "brand" in data:
        db.set_setting("brand", str(data["brand"]))
    if "submagic_template" in data:
        db.set_setting("submagic_template", str(data["submagic_template"]))
    if "focus" in data:
        db.set_setting("focus", str(data["focus"]))
    if "handle_hints" in data:
        db.set_setting("handle_hints", str(data["handle_hints"]))
    for platform, acc_id in (data.get("accounts") or {}).items():
        if platform in pipeline.ALL_PLATFORMS:
            db.set_setting(f"account_{platform}", str(acc_id or ""))
    if data.get("plan"):
        plan.set_config(data["plan"])
    return api_config()


# --------------------------------------------------------------------------
# assets
# --------------------------------------------------------------------------

@app.get("/api/assets")
def api_assets():
    rows = db.many("SELECT * FROM assets ORDER BY id DESC LIMIT 100")
    for row in rows:
        counts = db.one(
            "SELECT (SELECT COUNT(*) FROM clips WHERE asset_id = a.id) AS clips, "
            "(SELECT COUNT(*) FROM suggestions WHERE asset_id = a.id AND status = 'pending') AS pending, "
            "(SELECT COUNT(*) FROM posts WHERE asset_id = a.id) AS posts "
            "FROM assets a WHERE a.id = ?",
            (row["id"],),
        ) or {}
        row.update(counts)
        row.pop("words_json", None)
    return jsonify({"ok": True, "assets": rows})


@app.get("/api/assets/<int:asset_id>")
def api_asset(asset_id: int):
    asset = pipeline.asset_detail(asset_id)
    if not asset:
        return jsonify({"ok": False, "error": "not found"}), 404
    asset.pop("words_json", None)
    return jsonify({"ok": True, "asset": asset})


@app.post("/api/assets")
def api_asset_create():
    try:
        if request.files.get("file"):
            upload = request.files["file"]
            title = request.form.get("title") or (upload.filename or "Untitled")
            suffix = os.path.splitext(upload.filename or "")[1].lower() or ".mp4"
            if suffix not in (".mp4", ".mov"):
                raise pipeline.PipelineError("Submagic takes MP4 or MOV files")
            path = media.save_upload(upload, suffix)
            asset = pipeline.create_asset_from_file(
                title, path, request.form.get("language", "en"), request.form.get("note")
            )
        else:
            data = body()
            url = (data.get("video_url") or "").strip()
            if not url.startswith("http"):
                raise pipeline.PipelineError("give a public https video URL or upload a file")
            asset = pipeline.create_asset_from_url(
                data.get("title") or "Untitled", url,
                data.get("language", "en"), data.get("note")
            )
        return jsonify({"ok": True, "asset": asset})
    except Exception as exc:
        return fail(exc)


@app.post("/api/assets/<int:asset_id>/sync")
def api_asset_sync(asset_id: int):
    try:
        asset = pipeline.sync_asset(asset_id)
        asset.pop("words_json", None)
        return jsonify({"ok": True, "asset": asset})
    except Exception as exc:
        return fail(exc)


@app.post("/api/assets/<int:asset_id>/analyse")
def api_asset_analyse(asset_id: int):
    try:
        made = pipeline.analyse_asset(asset_id, use_trends=body().get("use_trends", True))
        return jsonify({"ok": True, "suggestions": made})
    except Exception as exc:
        return fail(exc)


@app.delete("/api/assets/<int:asset_id>")
def api_asset_delete(asset_id: int):
    db.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
    return jsonify({"ok": True})


# --------------------------------------------------------------------------
# suggestions and renders
# --------------------------------------------------------------------------

@app.get("/api/suggestions")
def api_suggestions():
    status = request.args.get("status", "pending")
    rows = db.many(
        "SELECT s.*, a.title AS asset_title FROM suggestions s "
        "JOIN assets a ON a.id = s.asset_id "
        + ("WHERE s.status = ? " if status != "all" else "")
        + "ORDER BY s.id DESC LIMIT 200",
        () if status == "all" else (status,),
    )
    for row in rows:
        edits = db.jloads(row.get("edits_json"), {}) or {}
        row["edits"] = edits
        row["platforms"] = db.jloads(row.get("platforms_json"), []) or []
        row["credit_cost"] = submagic.cost_of(pipeline._render_settings(edits))
    return jsonify({"ok": True, "suggestions": rows})


@app.post("/api/suggestions/<int:sid>/approve")
def api_suggestion_approve(sid: int):
    try:
        render = pipeline.approve_suggestion(sid, body().get("edits"))
        return jsonify({"ok": True, "render": render})
    except Exception as exc:
        return fail(exc)


@app.post("/api/suggestions/<int:sid>/skip")
def api_suggestion_skip(sid: int):
    pipeline.skip_suggestion(sid)
    return jsonify({"ok": True})


@app.put("/api/suggestions/<int:sid>")
def api_suggestion_edit(sid: int):
    data = body()
    fields = {}
    if "headline" in data:
        fields["headline"] = str(data["headline"])[:200]
    if "edits" in data:
        fields["edits_json"] = db.jdumps(data["edits"])
    if "platforms" in data:
        fields["platforms_json"] = db.jdumps(data["platforms"])
    db.update("suggestions", sid, **fields)
    return jsonify({"ok": True, "suggestion": db.one("SELECT * FROM suggestions WHERE id = ?", (sid,))})


@app.get("/api/renders")
def api_renders():
    rows = db.many(
        "SELECT r.*, s.headline AS headline FROM renders r "
        "LEFT JOIN suggestions s ON s.id = r.suggestion_id ORDER BY r.id DESC LIMIT 100"
    )
    return jsonify({"ok": True, "renders": rows})


@app.post("/api/renders/sync")
def api_renders_sync():
    try:
        done = pipeline.sync_pending_renders()
        return jsonify({"ok": True, "completed": done,
                        "renders": db.many("SELECT * FROM renders ORDER BY id DESC LIMIT 100")})
    except Exception as exc:
        return fail(exc)


@app.post("/api/renders/<int:render_id>/drafts")
def api_render_drafts(render_id: int):
    try:
        posts = pipeline.make_drafts(render_id, body().get("platforms"))
        return jsonify({"ok": True, "posts": posts})
    except Exception as exc:
        return fail(exc)


# --------------------------------------------------------------------------
# posts
# --------------------------------------------------------------------------

@app.get("/api/posts")
def api_posts():
    status = request.args.get("status")
    sql = "SELECT * FROM posts"
    params: tuple = ()
    if status:
        sql += " WHERE status = ?"
        params = (status,)
    sql += " ORDER BY COALESCE(scheduled_at, created_at) DESC, id DESC LIMIT 300"
    return jsonify({"ok": True, "posts": db.many(sql, params)})


@app.put("/api/posts/<int:post_id>")
def api_post_edit(post_id: int):
    data = body()
    fields = {
        k: data[k]
        for k in ("title", "caption", "hashtags", "scheduled_at", "account_id",
                  "account_name", "post_type", "status", "media_url")
        if k in data
    }
    fields["updated_at"] = db.now()
    db.update("posts", post_id, **fields)
    return jsonify({"ok": True, "post": db.one("SELECT * FROM posts WHERE id = ?", (post_id,))})


@app.post("/api/posts/<int:post_id>/schedule")
def api_post_schedule(post_id: int):
    data = body()
    try:
        post = pipeline.schedule_post(post_id, data.get("scheduled_at"),
                                      as_draft=bool(data.get("as_draft")))
        return jsonify({"ok": True, "post": post})
    except Exception as exc:
        return fail(exc)


@app.delete("/api/posts/<int:post_id>")
def api_post_delete(post_id: int):
    post = db.one("SELECT * FROM posts WHERE id = ?", (post_id,))
    if post and post.get("ghl_post_id"):
        try:
            ghl.delete_post(post["ghl_post_id"])
        except ghl.GHLError as exc:
            app.logger.warning("GHL delete failed: %s", exc)
    db.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    return jsonify({"ok": True})


@app.get("/api/calendar")
def api_calendar():
    days = int(request.args.get("days", 28))
    start = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    end = (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    scheduled = db.many(
        "SELECT * FROM posts WHERE scheduled_at BETWEEN ? AND ? ORDER BY scheduled_at",
        (start, end),
    )
    return jsonify(
        {
            "ok": True,
            "from": start,
            "to": end,
            "posts": scheduled,
            "unscheduled": db.many(
                "SELECT * FROM posts WHERE scheduled_at IS NULL AND status = 'draft' ORDER BY id DESC"
            ),
            "slots": plan.posting_slots(),
            "batches": plan.upcoming(3),
        }
    )


# --------------------------------------------------------------------------
# trends
# --------------------------------------------------------------------------

@app.get("/api/trends")
def api_trends():
    return jsonify(
        {
            "ok": True,
            "status": trends.status(),
            "latest": trends.latest(limit=200),
        }
    )


@app.post("/api/trends/refresh")
def api_trends_refresh():
    try:
        counted = {}
        if trends.youtube_key():
            counted["overall"] = trends.refresh_youtube_overall()
            counted["finance"] = trends.refresh_youtube_finance()
            watch = [c for c in (db.get_setting("watchlist", "") or "").split() if c]
            if watch:
                counted["watchlist"] = trends.refresh_watchlist(watch)
        else:
            return jsonify({"ok": False, "error": "YOUTUBE_API_KEY is not set"}), 400
        return jsonify({"ok": True, "captured": counted})
    except Exception as exc:
        return fail(exc)


@app.post("/api/trends/import")
def api_trends_import():
    """Where a browser pull or an Apify run drops TikTok sounds and hashtags."""
    data = body()
    rows = data.get("rows") or []
    if not isinstance(rows, list) or not rows:
        return jsonify({"ok": False, "error": "send {\"rows\": [...]}"}), 400
    try:
        n = trends.import_rows(
            data.get("source", "tiktok"),
            data.get("category", "overall"),
            data.get("kind", "audio"),
            rows,
        )
        return jsonify({"ok": True, "imported": n})
    except Exception as exc:
        return fail(exc)


# --------------------------------------------------------------------------
# film-this ideas
# --------------------------------------------------------------------------

@app.get("/api/ideas")
def api_ideas():
    return jsonify({"ok": True, "ideas": db.many("SELECT * FROM ideas ORDER BY id DESC LIMIT 100")})


@app.post("/api/ideas/generate")
def api_ideas_generate():
    data = body()
    try:
        recent = [
            r["title"] or r["caption"] or ""
            for r in db.many("SELECT title, caption FROM posts ORDER BY id DESC LIMIT 40")
        ]
        recent += [r["title"] for r in db.many("SELECT title FROM ideas ORDER BY id DESC LIMIT 40")]
        ideas = brain.film_ideas(
            trends.as_note(),
            [r for r in recent if r],
            data.get("focus") or db.get_setting("focus", "") or "",
            int(data.get("count", 7)),
        )
        week = date.today().isoformat()
        made = []
        for idea in ideas:
            iid = db.insert(
                "ideas",
                week=week,
                title=(idea.get("title") or "untitled")[:200],
                hook=idea.get("hook"),
                body=idea.get("body"),
                why=idea.get("why"),
                format=idea.get("format"),
                platforms_json=db.jdumps(idea.get("platforms") or []),
                status="new",
            )
            made.append(db.one("SELECT * FROM ideas WHERE id = ?", (iid,)))
        return jsonify({"ok": True, "ideas": made})
    except Exception as exc:
        return fail(exc)


@app.put("/api/ideas/<int:idea_id>")
def api_idea_edit(idea_id: int):
    data = body()
    fields = {k: data[k] for k in ("title", "hook", "body", "why", "format", "status")
              if k in data}
    db.update("ideas", idea_id, **fields)
    return jsonify({"ok": True, "idea": db.one("SELECT * FROM ideas WHERE id = ?", (idea_id,))})


# --------------------------------------------------------------------------
# the filming plan
# --------------------------------------------------------------------------

@app.get("/api/plan")
def api_plan():
    return jsonify(
        {
            "ok": True,
            "config": plan.config(),
            "batches": plan.upcoming(int(request.args.get("count", 4))),
            "mix": plan.mix_report(),
            "blocks": {k: {"block": v[0], "label": v[1]} for k, v in plan.BLOCKS.items()},
        }
    )


@app.put("/api/slots/<int:slot_id>")
def api_slot_edit(slot_id: int):
    slot = plan.fill_slot(slot_id, **body())
    return jsonify({"ok": True, "slot": slot})


@app.post("/api/plan/fill")
def api_plan_fill():
    """Drop the newest unassigned ideas into the empty slots of a batch day."""
    data = body()
    batch_id = data.get("batch_id")
    batch = plan.batch_detail(int(batch_id)) if batch_id else (plan.upcoming(1) or [None])[0]
    if not batch:
        return jsonify({"ok": False, "error": "no batch day to fill"}), 400
    ideas = db.many(
        "SELECT * FROM ideas WHERE status = 'new' AND id NOT IN "
        "(SELECT idea_id FROM slots WHERE idea_id IS NOT NULL) ORDER BY id DESC LIMIT 60"
    )
    filled = 0
    for slot in batch["slots"]:
        if slot["status"] != "empty" or not ideas:
            continue
        idea = ideas.pop(0)
        plan.fill_slot(slot["id"], title=idea["title"], hook=idea.get("hook"),
                       notes=idea.get("body"), idea_id=idea["id"], status="planned")
        filled += 1
    return jsonify({"ok": True, "filled": filled, "batch": plan.batch_detail(batch["id"])})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=bool(os.environ.get("CONTENT_ENGINE_DEBUG")))
