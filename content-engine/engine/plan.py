"""The filming plan: batch days, the slots on each one, and the mix.

Audry films in bulk every N weeks. One batch day fills three blocks:

  Block A  long form      2 x 12-20 min   -> YouTube + Facebook, one a week
  Block B  education      14 x 30-45 sec  -> the daily shorts
  Block C  entertainment  7 x 15-30 sec   -> memes, trends, reactions
           proof          3 x 20-40 sec   -> student wins, behind the scenes

Two long-form pieces per batch day on purpose: posting one a week off a
fortnightly batch day needs two in the can, not one.

The mix is the point. Education always crowds out the other two if nobody is
counting, so the plan counts.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from . import db

DEFAULTS = {
    "cadence_weeks": 2,
    "film_weekday": 1,            # 0 = Monday, 1 = Tuesday
    "long_form": 2,
    "education": 14,
    "entertainment": 7,
    "proof": 3,
}

BLOCKS = {
    "long_form": ("A", "Long form, 12-20 min, YouTube + Facebook"),
    "education": ("B", "Education short, 30-45 sec, one idea each"),
    "entertainment": ("C", "Entertainment / meme / trend format, 15-30 sec"),
    "proof": ("C", "Proof or behind the scenes, 20-40 sec"),
}

TARGET_MIX = {"education": 0.60, "entertainment": 0.25, "proof": 0.15}


def config() -> dict:
    out = dict(DEFAULTS)
    for key in DEFAULTS:
        stored = db.get_setting(f"plan_{key}")
        if stored is not None:
            try:
                out[key] = int(stored)
            except ValueError:
                pass
    return out


def set_config(values: dict) -> dict:
    for key in DEFAULTS:
        if key in values:
            try:
                db.set_setting(f"plan_{key}", str(int(values[key])))
            except (TypeError, ValueError):
                continue
    return config()


def next_film_dates(count: int = 6, start: date | None = None) -> list[date]:
    cfg = config()
    today = start or date.today()
    ahead = (cfg["film_weekday"] - today.weekday()) % 7
    first = today + timedelta(days=ahead)
    step = timedelta(weeks=max(cfg["cadence_weeks"], 1))
    return [first + step * i for i in range(count)]


def ensure_batches(count: int = 4) -> list[dict]:
    """Make sure the next few batch days exist, each with its empty slots."""
    cfg = config()
    made: list[dict] = []
    for when in next_film_dates(count):
        iso = when.isoformat()
        row = db.one("SELECT * FROM batches WHERE film_date = ?", (iso,))
        if row:
            made.append(row)
            continue
        batch_id = db.insert(
            "batches",
            film_date=iso,
            label=f"Batch day {when.strftime('%a %d %b')}",
            status="planned",
        )
        position = 0
        for kind in ("long_form", "education", "entertainment", "proof"):
            block = BLOCKS[kind][0]
            for _ in range(cfg[kind]):
                position += 1
                db.insert("slots", batch_id=batch_id, block=block, kind=kind,
                          position=position, status="empty")
        made.append(db.one("SELECT * FROM batches WHERE id = ?", (batch_id,)))
    return made


def batch_detail(batch_id: int) -> dict | None:
    batch = db.one("SELECT * FROM batches WHERE id = ?", (batch_id,))
    if not batch:
        return None
    slots = db.many(
        "SELECT * FROM slots WHERE batch_id = ? ORDER BY block, kind, position", (batch_id,)
    )
    batch["slots"] = slots
    batch["filled"] = sum(1 for s in slots if s["status"] != "empty")
    batch["total"] = len(slots)
    return batch


def upcoming(count: int = 4) -> list[dict]:
    ensure_batches(count)
    rows = db.many(
        "SELECT * FROM batches WHERE film_date >= ? ORDER BY film_date LIMIT ?",
        (date.today().isoformat(), count),
    )
    return [batch_detail(r["id"]) for r in rows]


def fill_slot(slot_id: int, **fields: str) -> dict | None:
    allowed = {k: v for k, v in fields.items()
               if k in ("title", "hook", "notes", "idea_id", "asset_id", "status")}
    if allowed.get("title") and not allowed.get("status"):
        allowed["status"] = "planned"
    db.update("slots", slot_id, **allowed)
    return db.one("SELECT * FROM slots WHERE id = ?", (slot_id,))


def mix_report(days: int = 30) -> dict:
    """How the posted/queued mix compares with the target, so drift shows."""
    since = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = db.many(
        "SELECT s.kind AS kind, COUNT(*) AS n FROM slots s "
        "WHERE s.status IN ('filmed','published') AND s.created_at >= ? GROUP BY s.kind",
        (since,),
    )
    counts = {r["kind"]: r["n"] for r in rows}
    shorts = {k: counts.get(k, 0) for k in TARGET_MIX}
    total = sum(shorts.values())
    actual = {k: (v / total if total else 0.0) for k, v in shorts.items()}
    return {
        "days": days,
        "counts": counts,
        "total_shorts": total,
        "actual": actual,
        "target": TARGET_MIX,
        "drift": {k: round(actual[k] - TARGET_MIX[k], 3) for k in TARGET_MIX},
    }


def posting_slots(weeks: int = 2, per_day: int = 1,
                  long_form_weekday: int = 3) -> list[dict]:
    """The publishing calendar the drafts get dropped onto: a short a day,
    one long form a week."""
    today = date.today()
    out: list[dict] = []
    for i in range(weeks * 7):
        day = today + timedelta(days=i)
        for n in range(per_day):
            out.append({"date": day.isoformat(), "kind": "short", "index": n})
        if day.weekday() == long_form_weekday:
            out.append({"date": day.isoformat(), "kind": "long_form", "index": 0})
    return out
