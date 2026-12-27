"""Descript API (open beta) - the on-ramp for footage already cut in Descript.

Only what is documented and verifiable is hard-coded here: the base URL, the
bearer auth and the job-status endpoint. The import, agent-edit, publish and
transcript-export paths are documented by Descript but their request shapes
are not published in full, so `call()` is deliberately generic: once Audry
turns the Descript side on we confirm the exact paths against her account
rather than guessing them in code.

The engine does not need Descript to work. Submagic is the editing path; this
is for pulling a finished cut or a transcript out of Descript.
"""
from __future__ import annotations

import os
import time
from typing import Any

import requests

BASE = os.environ.get("DESCRIPT_API_BASE", "https://descriptapi.com/v1")
TIMEOUT = 120


class DescriptError(RuntimeError):
    pass


def token() -> str | None:
    return os.environ.get("DESCRIPT_API_TOKEN") or None


def configured() -> bool:
    return bool(token())


def _headers() -> dict[str, str]:
    tok = token()
    if not tok:
        raise DescriptError("DESCRIPT_API_TOKEN is not set")
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


def call(method: str, path: str, **kwargs: Any) -> Any:
    """Generic call. path is relative to BASE, e.g. 'jobs/abc123'."""
    url = f"{BASE}/{path.lstrip('/')}"
    try:
        resp = requests.request(method, url, headers=_headers(), timeout=TIMEOUT, **kwargs)
    except requests.RequestException as exc:
        raise DescriptError(f"Descript request failed: {exc}") from exc
    if resp.status_code == 402:
        raise DescriptError("Descript is out of media minutes or AI credits (402)")
    if resp.status_code >= 400:
        raise DescriptError(f"Descript {method} {path} -> {resp.status_code}: {resp.text[:300]}")
    ctype = resp.headers.get("Content-Type", "")
    if "json" in ctype:
        return resp.json()
    return resp.text


def job(job_id: str) -> dict:
    data = call("GET", f"jobs/{job_id}")
    return data if isinstance(data, dict) else {"raw": data}


def wait_for_job(job_id: str, *, timeout_s: int = 900, every_s: int = 10) -> dict:
    deadline = time.time() + timeout_s
    last: dict = {}
    while time.time() < deadline:
        last = job(job_id)
        state = str(last.get("status") or last.get("state") or "").lower()
        if state in ("complete", "completed", "succeeded", "success", "done"):
            return last
        if state in ("failed", "error", "cancelled"):
            raise DescriptError(f"Descript job {job_id} {state}: {last}")
        time.sleep(every_s)
    raise DescriptError(f"Descript job {job_id} did not finish within {timeout_s}s")
