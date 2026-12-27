"""Trend capture.

Two honest tiers:

* YouTube (reliable, free, automatic) - the Data API's own most-popular chart
  for the overall read, plus a finance/trading read built from a keyword
  search over the last week and a watchlist of competitor channels sorted by
  views per hour. Needs YOUTUBE_API_KEY (free, console.cloud.google.com).

* TikTok sounds and hashtags (not reliable automatically) - TikTok has no
  free public trends API. Creative Center's internal endpoints refuse
  datacenter IPs and change shape without notice. So this module takes TikTok
  trends by IMPORT: Claude pulls them through Audry's own browser weekly and
  posts them to /api/trends/import, or an Apify actor fills the same table if
  APIFY_TOKEN and APIFY_TIKTOK_ACTOR are set.

Everything lands in one `trends` table so the rest of the app does not care
where a row came from.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from . import db

YT_BASE = "https://www.googleapis.com/youtube/v3"
TIMEOUT = 45

FINANCE_QUERIES = [
    "credit spreads options",
    "options trading strategy",
    "0dte options",
    "selling puts income",
    "stock market today explained",
    "options greeks explained",
]

# Channels worth watching - edited from the Settings screen.
DEFAULT_WATCHLIST: list[str] = []


class TrendError(RuntimeError):
    pass


def youtube_key() -> str | None:
    return os.environ.get("YOUTUBE_API_KEY") or None


def _yt(path: str, **params: Any) -> dict:
    key = youtube_key()
    if not key:
        raise TrendError("YOUTUBE_API_KEY is not set")
    params["key"] = key
    try:
        resp = requests.get(f"{YT_BASE}/{path}", params=params, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise TrendError(f"YouTube request failed: {exc}") from exc
    if resp.status_code >= 400:
        raise TrendError(f"YouTube {path} -> {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def _store(rows: list[dict], source: str, category: str, kind: str) -> int:
    stamp = db.now()
    for i, row in enumerate(rows):
        db.insert(
            "trends",
            source=source,
            category=category,
            kind=kind,
            title=(row.get("title") or "")[:300],
            author=row.get("author"),
            url=row.get("url"),
            metric=row.get("metric"),
            rank=row.get("rank", i + 1),
            raw_json=db.jdumps(row.get("raw") or {}),
            captured_at=stamp,
        )
    return len(rows)


def _views_per_hour(item: dict) -> float:
    stats = item.get("statistics") or {}
    snippet = item.get("snippet") or {}
    try:
        views = int(stats.get("viewCount") or 0)
    except ValueError:
        views = 0
    published = snippet.get("publishedAt")
    if not published:
        return float(views)
    try:
        when = datetime.fromisoformat(published.replace("Z", "+00:00"))
    except ValueError:
        return float(views)
    hours = max((datetime.now(timezone.utc) - when).total_seconds() / 3600.0, 1.0)
    return views / hours


def _as_row(item: dict) -> dict:
    snippet = item.get("snippet") or {}
    stats = item.get("statistics") or {}
    vid = item.get("id")
    if isinstance(vid, dict):
        vid = vid.get("videoId")
    vph = _views_per_hour(item)
    return {
        "title": snippet.get("title"),
        "author": snippet.get("channelTitle"),
        "url": f"https://www.youtube.com/watch?v={vid}" if vid else None,
        "metric": f"{int(float(stats.get('viewCount') or 0)):,} views  ·  {vph:,.0f}/hr",
        "raw": {
            "videoId": vid,
            "publishedAt": snippet.get("publishedAt"),
            "views": stats.get("viewCount"),
            "likes": stats.get("likeCount"),
            "comments": stats.get("commentCount"),
            "viewsPerHour": round(vph, 1),
            "description": (snippet.get("description") or "")[:500],
        },
    }


def refresh_youtube_overall(limit: int = 25) -> int:
    data = _yt("videos", part="snippet,statistics", chart="mostPopular",
               regionCode="US", maxResults=min(limit, 50))
    rows = [_as_row(i) for i in data.get("items", [])]
    return _store(rows, "youtube", "overall", "video")


def refresh_youtube_finance(queries: list[str] | None = None, days: int = 7,
                            limit: int = 30) -> int:
    """Best-performing finance/trading videos of the last week, by views/hour."""
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids: list[str] = []
    for query in (queries or FINANCE_QUERIES):
        data = _yt("search", part="snippet", q=query, type="video",
                   order="viewCount", publishedAfter=after, maxResults=15,
                   regionCode="US", relevanceLanguage="en")
        for item in data.get("items", []):
            vid = (item.get("id") or {}).get("videoId")
            if vid and vid not in ids:
                ids.append(vid)
        time.sleep(0.2)
    rows: list[dict] = []
    for chunk in [ids[i : i + 50] for i in range(0, len(ids), 50)]:
        data = _yt("videos", part="snippet,statistics,contentDetails", id=",".join(chunk))
        rows.extend(_as_row(i) for i in data.get("items", []))
    rows.sort(key=lambda r: r["raw"].get("viewsPerHour") or 0, reverse=True)
    rows = rows[:limit]
    for i, row in enumerate(rows):
        row["rank"] = i + 1
    return _store(rows, "youtube", "finance", "video")


def refresh_watchlist(channel_ids: list[str], per_channel: int = 5) -> int:
    """Recent uploads from the channels we keep an eye on."""
    rows: list[dict] = []
    for cid in channel_ids:
        try:
            data = _yt("search", part="snippet", channelId=cid, type="video",
                       order="date", maxResults=per_channel)
        except TrendError:
            continue
        ids = [(i.get("id") or {}).get("videoId") for i in data.get("items", [])]
        ids = [i for i in ids if i]
        if not ids:
            continue
        full = _yt("videos", part="snippet,statistics", id=",".join(ids))
        rows.extend(_as_row(i) for i in full.get("items", []))
        time.sleep(0.2)
    rows.sort(key=lambda r: r["raw"].get("viewsPerHour") or 0, reverse=True)
    for i, row in enumerate(rows):
        row["rank"] = i + 1
    return _store(rows, "youtube", "watchlist", "video")


def import_rows(source: str, category: str, kind: str, rows: list[dict]) -> int:
    """Take trends captured elsewhere (a browser pull, an Apify run, by hand)."""
    clean = []
    for row in rows:
        if not row.get("title"):
            continue
        clean.append(
            {
                "title": row.get("title"),
                "author": row.get("author") or row.get("artist"),
                "url": row.get("url") or row.get("link"),
                "metric": row.get("metric") or row.get("posts") or row.get("plays"),
                "raw": row,
            }
        )
    return _store(clean, source, category, kind)


def latest(category: str | None = None, kind: str | None = None,
           source: str | None = None, limit: int = 40) -> list[dict]:
    """Only the newest capture per (source, category, kind) - not the history."""
    where, params = [], []
    if category:
        where.append("category = ?")
        params.append(category)
    if kind:
        where.append("kind = ?")
        params.append(kind)
    if source:
        where.append("source = ?")
        params.append(source)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    sql = (
        f"SELECT * FROM trends{clause} AND captured_at IN "
        if where
        else "SELECT * FROM trends WHERE captured_at IN "
    )
    sql += (
        "(SELECT MAX(captured_at) FROM trends t2 WHERE t2.source = trends.source "
        "AND t2.category = trends.category AND t2.kind = trends.kind) "
        "ORDER BY source, category, rank LIMIT ?"
    )
    params.append(limit)
    return db.many(sql, params)


def as_note(limit_per_group: int = 10) -> str:
    """A compact plain-text brief of current trends, for the model prompts."""
    rows = latest(limit=200)
    groups: dict[tuple[str, str, str], list[dict]] = {}
    for row in rows:
        groups.setdefault((row["source"], row["category"], row["kind"]), []).append(row)
    out: list[str] = []
    for (source, category, kind), items in groups.items():
        out.append(f"\n{source} / {category} / {kind} (captured {items[0]['captured_at']}):")
        for item in items[:limit_per_group]:
            bits = [f"  - {item['title']}"]
            if item.get("author"):
                bits.append(f"by {item['author']}")
            if item.get("metric"):
                bits.append(f"({item['metric']})")
            out.append(" ".join(bits))
    return "\n".join(out).strip()


def status() -> dict:
    rows = db.many(
        "SELECT source, category, kind, MAX(captured_at) AS last, COUNT(*) AS n "
        "FROM trends GROUP BY source, category, kind ORDER BY source, category"
    )
    return {
        "youtube_configured": bool(youtube_key()),
        "groups": rows,
    }
