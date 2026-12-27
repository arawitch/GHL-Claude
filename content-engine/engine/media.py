"""Local video handling: trimming a window out of a source file, probing it,
and serving it back over HTTPS so GHL can fetch it.

GHL's social planner needs a public HTTPS media URL. Submagic's own
downloadUrl is public, so a Submagic-rendered clip goes straight through.
Anything the engine cuts itself is served from /media/<name> on the app's own
public URL.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA_DIR = os.environ.get("CONTENT_ENGINE_MEDIA", os.path.join(ROOT, "data", "media"))


class MediaError(RuntimeError):
    pass


def ensure_dir() -> str:
    os.makedirs(MEDIA_DIR, exist_ok=True)
    return MEDIA_DIR


def have_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg"))


def _run(args: list[str], timeout: int = 1800) -> str:
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"{args[0]} timed out") from exc
    if proc.returncode != 0:
        raise MediaError(f"{args[0]} failed: {proc.stderr[-500:]}")
    return proc.stdout


def probe(path: str) -> dict:
    out = _run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", path,
    ], timeout=120)
    try:
        return json.loads(out)
    except ValueError as exc:
        raise MediaError("ffprobe returned unreadable JSON") from exc


def duration_of(path: str) -> float | None:
    try:
        info = probe(path)
    except MediaError:
        return None
    try:
        return float((info.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        return None


def save_upload(file_storage, suffix: str = ".mp4") -> str:
    ensure_dir()
    name = f"{uuid.uuid4().hex}{suffix}"
    path = os.path.join(MEDIA_DIR, name)
    file_storage.save(path)
    return path


def download(url: str, suffix: str = ".mp4") -> str:
    ensure_dir()
    name = f"{uuid.uuid4().hex}{suffix}"
    path = os.path.join(MEDIA_DIR, name)
    with requests.get(url, stream=True, timeout=600) as resp:
        resp.raise_for_status()
        with open(path, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                if chunk:
                    fh.write(chunk)
    return path


def trim(src_path: str, start_s: float, end_s: float) -> str:
    """Cut a window out of a file. Stream copy first - it is near-instant and
    lossless - and fall back to a re-encode when the cut lands between
    keyframes and the copy comes out short or empty."""
    if not have_ffmpeg():
        raise MediaError("ffmpeg is not installed")
    ensure_dir()
    want = max(float(end_s) - float(start_s), 0.5)
    out = os.path.join(MEDIA_DIR, f"{uuid.uuid4().hex}.mp4")
    _run([
        "ffmpeg", "-nostdin", "-y", "-ss", f"{start_s:.3f}", "-i", src_path,
        "-t", f"{want:.3f}", "-c", "copy", "-movflags", "+faststart", out,
    ])
    got = duration_of(out) or 0.0
    if got < want * 0.8:
        _run([
            "ffmpeg", "-nostdin", "-y", "-ss", f"{start_s:.3f}", "-i", src_path,
            "-t", f"{want:.3f}", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-c:a", "aac", "-movflags", "+faststart", out,
        ])
    return out


def public_url(path: str, base_url: str) -> str:
    """The HTTPS URL GHL will fetch this file from."""
    return f"{base_url.rstrip('/')}/media/{os.path.basename(path)}"
