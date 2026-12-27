"""Submagic API client.

Docs: https://docs.submagic.co  -  auth is the `x-api-key` header.

Submagic is the engine's editing hand: it finds the clips worth cutting
(Magic Clips, with a virality score and start/end per clip), and it applies
an approved edit for real - captions, zooms, B-roll at a timestamp, silence
and bad-take removal, audio cleanup, an AI hook title - then renders the file.
"""
from __future__ import annotations

import os
from typing import Any

import requests

BASE = "https://api.submagic.co/v1"
TIMEOUT = 120

# Settings that a suggestion is allowed to turn on, and what each one costs
# in Submagic credits. Shown in the UI so an approval is never a surprise bill.
EDIT_COSTS = {
    "magicBrolls": 2,
    "magicZooms": 1,
    "hookTitle": 2,
    "removeBadTakes": 2,
    "removeSilencePace": 2,
    "cleanAudio": 2,
    "eyeContact": 3,
}
BASE_CAPTION_COST = 3
MAGIC_CLIPS_COST = 8


class SubmagicError(RuntimeError):
    pass


def api_key() -> str | None:
    return os.environ.get("SUBMAGIC_API_KEY") or None


def configured() -> bool:
    return bool(api_key())


def _headers() -> dict[str, str]:
    key = api_key()
    if not key:
        raise SubmagicError("SUBMAGIC_API_KEY is not set")
    return {"x-api-key": key, "Accept": "application/json"}


def _request(method: str, path: str, **kwargs: Any) -> dict:
    url = f"{BASE}{path}"
    try:
        resp = requests.request(method, url, headers=_headers(), timeout=TIMEOUT, **kwargs)
    except requests.RequestException as exc:  # network / DNS / timeout
        raise SubmagicError(f"Submagic request failed: {exc}") from exc
    if resp.status_code >= 400:
        raise SubmagicError(f"Submagic {method} {path} -> {resp.status_code}: {resp.text[:400]}")
    if not resp.content:
        return {}
    try:
        return resp.json()
    except ValueError as exc:
        raise SubmagicError(f"Submagic returned non-JSON: {resp.text[:200]}") from exc


def create_from_url(
    title: str,
    video_url: str,
    language: str = "en",
    *,
    magic_clips: bool = False,
    webhook_url: str | None = None,
    **settings: Any,
) -> dict:
    """Create a project from a public video URL."""
    body: dict[str, Any] = {"title": title[:100], "language": language, "videoUrl": video_url}
    if webhook_url:
        body["webhookUrl"] = webhook_url
    if magic_clips:
        # Magic Clips projects return scored clip candidates on the GET.
        body["magicClips"] = True
    body.update({k: v for k, v in settings.items() if v is not None})
    return _request("POST", "/projects", json=body)


def create_from_file(
    title: str,
    file_path: str,
    language: str = "en",
    *,
    magic_clips: bool = False,
    webhook_url: str | None = None,
    **settings: Any,
) -> dict:
    """Create a project by uploading a local MP4/MOV (under 2 GB)."""
    data: dict[str, Any] = {"title": title[:100], "language": language}
    if webhook_url:
        data["webhookUrl"] = webhook_url
    if magic_clips:
        data["magicClips"] = "true"
    for key, value in settings.items():
        if value is None:
            continue
        data[key] = "true" if value is True else ("false" if value is False else str(value))
    with open(file_path, "rb") as fh:
        files = {"file": (os.path.basename(file_path), fh, "video/mp4")}
        key = api_key()
        if not key:
            raise SubmagicError("SUBMAGIC_API_KEY is not set")
        try:
            resp = requests.post(
                f"{BASE}/projects/upload",
                headers={"x-api-key": key, "Accept": "application/json"},
                data=data,
                files=files,
                timeout=900,
            )
        except requests.RequestException as exc:
            raise SubmagicError(f"Submagic upload failed: {exc}") from exc
    if resp.status_code >= 400:
        raise SubmagicError(f"Submagic upload -> {resp.status_code}: {resp.text[:400]}")
    return resp.json()


def get_project(project_id: str) -> dict:
    return _request("GET", f"/projects/{project_id}")


def update_project(project_id: str, **fields: Any) -> dict:
    body = {k: v for k, v in fields.items() if v is not None}
    return _request("PUT", f"/projects/{project_id}", json=body)


def export_project(project_id: str) -> dict:
    return _request("POST", f"/projects/{project_id}/export", json={})


def templates() -> list[dict]:
    data = _request("GET", "/templates")
    if isinstance(data, dict):
        return data.get("templates") or data.get("data") or []
    return data or []


def transcript_text(project: dict) -> str:
    """Flatten the `words` array a completed project returns into plain text."""
    words = project.get("words") or []
    out: list[str] = []
    for word in words:
        if isinstance(word, dict):
            out.append(str(word.get("text") or word.get("word") or ""))
        else:
            out.append(str(word))
    return " ".join(w for w in out if w).strip()


def transcript_with_times(project: dict, every: float = 8.0) -> str:
    """Transcript with a [mm:ss] stamp every few seconds, for the model to cite."""
    words = project.get("words") or []
    lines: list[str] = []
    buf: list[str] = []
    mark = 0.0
    for word in words:
        if not isinstance(word, dict):
            buf.append(str(word))
            continue
        start = word.get("start") or word.get("startTime") or 0
        try:
            start = float(start)
        except (TypeError, ValueError):
            start = 0.0
        if start > 1000:  # some payloads use milliseconds
            start = start / 1000.0
        if not buf:
            mark = start
        buf.append(str(word.get("text") or word.get("word") or ""))
        if start - mark >= every:
            lines.append(f"[{int(mark // 60):02d}:{int(mark % 60):02d}] " + " ".join(buf).strip())
            buf = []
    if buf:
        lines.append(f"[{int(mark // 60):02d}:{int(mark % 60):02d}] " + " ".join(buf).strip())
    return "\n".join(lines)


def cost_of(settings: dict) -> int:
    """Credits an approved render will cost, so the UI can show it up front."""
    total = BASE_CAPTION_COST
    for key, cost in EDIT_COSTS.items():
        value = settings.get(key)
        if value:
            total += cost
    if settings.get("items"):
        if any(i.get("type") == "ai-broll" for i in settings["items"] if isinstance(i, dict)):
            total += EDIT_COSTS["magicBrolls"]
    return total
