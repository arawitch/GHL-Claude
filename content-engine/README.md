# UOO Content Engine

Upload a video, get suggestions, approve them, and the edits are actually
applied — then the clip becomes a post written separately for each platform
and scheduled through GoHighLevel.

```
upload ──▶ Submagic ──▶ Claude ──▶ you approve ──▶ Submagic renders ──▶ Claude
           transcript    suggests     the card      the real edits       writes
           + clips       edits                                          per platform
                                                                            │
                                                     GHL social planner ◀────┘
                                              YouTube · Facebook · Instagram · TikTok
```

## Why these pieces

| Piece | Job | Why not something else |
| --- | --- | --- |
| **Submagic** | Finds the clips (Magic Clips, scored), and applies an approved edit for real — captions, zooms, B-roll at a timestamp, silence and bad-take removal, hook titles | It is the only one of the three with an API that *renders*. An approval that only produces a note is not an engine. |
| **Claude** | Reads the transcript and decides what to cut, which platform suits it, and writes the copy per platform | — |
| **GHL social planner** | Scheduling and publishing | The UOO main/EMAIL sub-account already has live connections to all five platforms. No Buffer, Hootsuite or Ayrshare needed. |
| **Descript** *(optional)* | Pulling a cut or a transcript out of Descript | Only the on-ramp; Submagic is the editing path. |

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env     # fill it in
python3 main.py          # http://localhost:8080
```

Needs `ffmpeg` on the path for the trim step (the `.replit` file installs it).

### Keys

| Variable | Needed for | Where |
| --- | --- | --- |
| `SUBMAGIC_API_KEY` | everything in the Library and Suggestions screens | submagic.co → Settings → API |
| `ANTHROPIC_API_KEY` | suggestions, per-platform copy, the shot list | console.anthropic.com |
| `GHL_SOCIAL_API_KEY` | scheduling and publishing | the main/EMAIL private integration token **with the `socialplanner` scopes** — the plain `GHL_EMAIL_API_KEY` does not have them |
| `GHL_SOCIAL_LOCATION_ID` | " | `IyorbIIbJLsMLaqy8j1P` |
| `YOUTUBE_API_KEY` | the automatic trend pull | console.cloud.google.com, enable YouTube Data API v3 (free) |
| `DESCRIPT_API_TOKEN` | optional | Descript → App settings → API tokens |
| `PUBLIC_BASE_URL` | only if the auto-detected URL is wrong | — |

The app runs with any subset of these; the dots in the header show what is
live, and a screen that needs a missing key says so rather than failing.

## The screens

- **Library** — add a video by upload or URL. Submagic transcribes it and
  returns scored clip candidates. "Analyse" hands those to Claude.
- **Suggestions** — one card per piece of content, with the edits Claude wants
  and what they will cost in Submagic credits. Approve applies them.
- **Drafts** — the approved clip, written up once per platform. Edit, pick a
  time, schedule.
- **Calendar** — what is queued and which batch days are coming.
- **Trends** — YouTube overall, YouTube finance, and whatever has been imported
  for TikTok.
- **Film this** — the week's shot list.
- **Plan** — batch filming days, their slots, and whether the education /
  entertainment / proof mix is drifting.

## Trends, honestly

YouTube is automatic and reliable: the Data API's own most-popular chart, plus
a finance read built from a keyword search over the last week ranked by
views per hour, plus an optional channel watchlist.

TikTok sounds and hashtags are **not** automatic. There is no free public API,
Creative Center's internal endpoints refuse datacenter IPs and change shape
without notice. So the engine takes them by import:

```bash
curl -X POST $APP/api/trends/import -H 'Content-Type: application/json' -d '{
  "source": "tiktok", "category": "overall", "kind": "audio",
  "rows": [{"title": "original sound - …", "author": "@handle", "metric": "412k posts"}]
}'
```

Claude fills that weekly through a browser, or an Apify actor can post the
same shape.

## Development

```bash
python3 devtools/seed_demo.py   # fills the DB with fake data, no keys, no spend
```

It stubs Submagic and Claude and runs the real pipeline end to end, so it is
also the smoke test.

## Layout

```
main.py              Flask routes, thin over engine/
engine/db.py         SQLite schema and helpers
engine/submagic.py   Submagic client (clips, renders, credit costs)
engine/ghl.py        GHL social planner client (per-platform post bodies)
engine/brain.py      the Claude calls
engine/brand.py      the brand brief and the per-platform writing rules
engine/trends.py     YouTube pull, TikTok import, trend brief for the prompts
engine/plan.py       batch days, slots, the mix report
engine/media.py      ffmpeg trim/probe, public media URLs
engine/pipeline.py   the orchestration
engine/descript.py   optional Descript client
```
