"""GoHighLevel social planner client.

The University of Options main/EMAIL sub-account already holds live
connections to YouTube, Facebook, Instagram, TikTok and LinkedIn, so this is
the publishing layer - no third-party scheduler needed.

The token must carry the `socialplanner/*` scopes. In this project that is
GHL_EMAIL_API_KEY_2 against location IyorbIIbJLsMLaqy8j1P; the plain
GHL_EMAIL_API_KEY does NOT have the scope.
"""
from __future__ import annotations

import os
from typing import Any

import requests

BASE = "https://services.leadconnectorhq.com"
VERSION = "2021-07-28"
TIMEOUT = 60

# Caption limits GHL/the platforms enforce. One request per platform keeps a
# long caption from being trimmed to the strictest limit in the batch.
CAPTION_LIMITS = {
    "youtube": 5000,
    "facebook": 5000,
    "instagram": 2200,
    "tiktok": 2200,
    "linkedin": 3000,
}
TITLE_LIMITS = {"youtube": 100, "tiktok": 90}


class GHLError(RuntimeError):
    pass


def token() -> str | None:
    return (
        os.environ.get("GHL_SOCIAL_API_KEY")
        or os.environ.get("GHL_EMAIL_API_KEY_2")
        or None
    )


def location_id() -> str | None:
    return os.environ.get("GHL_SOCIAL_LOCATION_ID") or os.environ.get("GHL_EMAIL_LOCATION_ID")


def configured() -> bool:
    return bool(token() and location_id())


def _headers() -> dict[str, str]:
    tok = token()
    if not tok:
        raise GHLError("No GHL social token (set GHL_SOCIAL_API_KEY or GHL_EMAIL_API_KEY_2)")
    return {
        "Authorization": f"Bearer {tok}",
        "Version": VERSION,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def _request(method: str, path: str, **kwargs: Any) -> dict:
    try:
        resp = requests.request(method, f"{BASE}{path}", headers=_headers(), timeout=TIMEOUT, **kwargs)
    except requests.RequestException as exc:
        raise GHLError(f"GHL request failed: {exc}") from exc
    if resp.status_code >= 400:
        raise GHLError(f"GHL {method} {path} -> {resp.status_code}: {resp.text[:400]}")
    if not resp.content:
        return {}
    try:
        return resp.json()
    except ValueError as exc:
        raise GHLError(f"GHL returned non-JSON: {resp.text[:200]}") from exc


def accounts() -> list[dict]:
    """Connected social accounts, normalised for the UI."""
    loc = location_id()
    if not loc:
        raise GHLError("No GHL location id")
    data = _request("GET", f"/social-media-posting/{loc}/accounts")
    out = []
    for acc in (data.get("results") or {}).get("accounts") or []:
        out.append(
            {
                "id": acc.get("id"),
                "platform": acc.get("platform"),
                "name": acc.get("name"),
                "type": acc.get("type"),
                "avatar": acc.get("avatar"),
                "expired": bool(acc.get("isExpired")),
                "expires": acc.get("expire"),
            }
        )
    return out


def _platform_details(platform: str, post_type: str, title: str | None) -> dict:
    """The per-platform object GHL wants alongside the caption."""
    platform = (platform or "").lower()
    if platform == "youtube":
        kind = "short" if post_type in ("short", "reel") else "video"
        details: dict[str, Any] = {"type": kind, "privacyLevel": "public"}
        if title:
            details["title"] = title[: TITLE_LIMITS["youtube"]]
        return {"youtubePostDetails": details}
    if platform == "tiktok":
        return {
            "tiktokPostDetails": {
                "privacyLevel": "PUBLIC_TO_EVERYONE",
                "enableComment": True,
                "enableDuet": True,
                "enableStitch": True,
                "promoteYourBrand": False,
                "promoteOtherBrand": False,
            }
        }
    if platform == "instagram":
        kind = post_type if post_type in ("post", "story", "reel") else "reel"
        return {"instagramPostDetails": {"type": kind, "showOnFeed": True}}
    if platform == "facebook":
        kind = post_type if post_type in ("post", "story", "reel") else "reel"
        return {"facebookPostDetails": {"type": kind}}
    return {}


def _media_type(url: str) -> str:
    low = (url or "").split("?")[0].lower()
    if low.endswith(".mov"):
        return "video/mov"
    if low.endswith(".webm"):
        return "video/webm"
    if low.endswith(".png"):
        return "image/png"
    if low.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if low.endswith(".gif"):
        return "image/gif"
    return "video/mp4"


def build_post_body(
    *,
    platform: str,
    account_id: str,
    caption: str,
    media_url: str | None,
    post_type: str = "reel",
    title: str | None = None,
    thumbnail_url: str | None = None,
    schedule_iso: str | None = None,
    status: str | None = None,
) -> dict:
    """Assemble one GHL social planner post. One platform per call, on purpose."""
    platform = (platform or "").lower()
    limit = CAPTION_LIMITS.get(platform, 2200)
    ghl_type = "post"
    if post_type in ("reel", "short"):
        ghl_type = "post" if platform == "youtube" else "reel"
    elif post_type == "story":
        ghl_type = "story"

    body: dict[str, Any] = {
        "accountIds": [account_id],
        "summary": (caption or "")[:limit],
        "type": ghl_type,
        "status": status or ("scheduled" if schedule_iso else "draft"),
    }
    if schedule_iso:
        body["scheduleDate"] = schedule_iso
    if media_url:
        media: dict[str, Any] = {"url": media_url, "type": _media_type(media_url)}
        if thumbnail_url:
            media["thumbnail"] = thumbnail_url
        body["media"] = [media]
    body.update(_platform_details(platform, post_type, title))
    return body


def create_post(body: dict) -> dict:
    loc = location_id()
    if not loc:
        raise GHLError("No GHL location id")
    data = _request("POST", f"/social-media-posting/{loc}/posts", json=body)
    return (data.get("results") or {}).get("post") or data.get("post") or data


def delete_post(post_id: str) -> None:
    loc = location_id()
    if not loc:
        raise GHLError("No GHL location id")
    _request("DELETE", f"/social-media-posting/{loc}/posts/{post_id}")


def list_posts(from_iso: str, to_iso: str, limit: int = 100) -> list[dict]:
    loc = location_id()
    if not loc:
        raise GHLError("No GHL location id")
    body = {"type": "all", "fromDate": from_iso, "toDate": to_iso, "limit": limit, "skip": 0}
    data = _request("POST", f"/social-media-posting/{loc}/posts/list", json=body)
    return (data.get("results") or {}).get("posts") or []
