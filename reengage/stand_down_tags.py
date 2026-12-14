"""Tag the leads a bot should stand down from, so the AI stops texting over a rep.

Darren Shanks, 2026-12-14: "do you know why AI sent this message to the lead
after I sent my precall text? ... is there a way to turn off the AI after we
have personally engaged with the lead?"

Two real cases sat behind that question.

  * Arturo Ledesma texted "I have cancelled my booking for some emergency
    reasons" at 10:59 UTC. Darren answered him personally at 13:33 with his
    own rebooking link. At 14:21 the AI answered the same cancellation anyway,
    with a DIFFERENT calendar link. At 16:06 he got "we missed you today!"
    even though his 15:00 appointment is recorded `cancelled`.
  * Max Dvoyakin got Darren's own pre-call text at 15:56 and the automated
    "your call starts in 1 hour" ten minutes later, saying much the same
    thing. That reminder is time-driven off the appointment and reads nothing
    in the thread.

This script writes the three facts those guards need, as tags the GHL
workflows can gate on:

  `rep engaged`           a human typed an SMS to this lead inside --hours
                          (default 24). Sticky: the lead is theirs now.
  `rep texted last hour`  a human typed one inside the last 60 minutes. This
                          is the one the "call starts in 1 hour" reminder
                          checks, so it is REMOVED again once it goes stale -
                          otherwise it would mute the reminder forever.
  `appt cancelled`        the lead's appointment is recorded cancelled, which
                          is what should stop "we missed you today".

HOW A HUMAN IS TOLD FROM A BOT (the thing that makes this work at all):
a manual send from the GHL app carries source "app"; a workflow send carries
source "workflow" AND ALSO a userId - the contact's assigned rep - so userId
alone proves nothing. Only `source` separates them. The test lives in
`active_sales_screen.rep_texted_recently()`.

THE TAGS ON THEIR OWN CHANGE NOTHING. Each still has to be read inside
GoHighLevel: `rep engaged` in the "0 - Do not contact check" step of both AI
workflows, `rep texted last hour` on the 1-hour reminder, `appt cancelled` on
the no-show workflow's "Skip bot cancels" step. Those are builder changes this
script cannot make - the API token has no workflow scope.

Dry run by default: prints what it would write and writes nothing.

Usage:  python3 reengage/stand_down_tags.py [--hours N] [--scan N] [--go]
Needs:  GHL_SMS_API_KEY, GHL_SMS_LOCATION_ID
"""
import sys, os, pathlib, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ghl.client import GHLClient
from reengage.active_sales_screen import rep_texted_recently

TAG_ENGAGED = 'rep engaged'
TAG_HOUR = 'rep texted last hour'
TAG_CANCELLED = 'appt cancelled'

# Tags that mean the lead is out of reach anyway; never touch those records.
SKIP_TAGS = {'do not contact', 'never send', 'dnd'}

# How far back a rep's text still counts as "this lead is theirs now".
DEFAULT_HOURS = 24

# How many of the most recently active conversations to walk.
DEFAULT_SCAN = 300

PAGE = 100


def recent_conversations(cl, want, since_ms):
    """The most recently active conversations, newest first.

    `/conversations/search` caps `limit` at 100 and IGNORES `offset` entirely -
    passing offset=100 returns page one again, which silently double-counted
    every hit on the first dry run. Paging is done with `startAfterDate`, the
    oldest `lastMessageDate` of the page just read, which returns the next
    block with no overlap. Reading stops as soon as a page runs past the
    lookback window, because the sort is newest-first and nothing older can
    qualify.
    """
    out, cursor = [], None
    while len(out) < want:
        params = dict(limit=min(PAGE, want - len(out)), sort='desc',
                      sortBy='last_message_date')
        if cursor is not None:
            params['startAfterDate'] = cursor
        batch = cl.get('/conversations/search', **params).get('conversations', []) or []
        if not batch:
            break
        out.extend(batch)
        cursor = batch[-1].get('lastMessageDate')
        if not cursor or cursor < since_ms:
            break
    seen, uniq = set(), []
    for cv in out:
        if cv['id'] in seen:
            continue
        seen.add(cv['id'])
        uniq.append(cv)
    return uniq[:want]


def sms_messages(cl, conv_id):
    box = cl.request('GET', '/conversations/%s/messages' % conv_id,
                     params={'limit': 100}).get('messages', {})
    return box.get('messages', []) or []


def cancelled_appointment(cl, contact_id, today):
    """True when this contact's nearest appointment from today on is cancelled.

    GHL's `appointmentStatus` is new/confirmed/showed/noshow/cancelled/invalid.
    A cancelled call is still returned by the appointments endpoint, which is
    how "we missed you today" went out to a lead who had cancelled that
    morning.
    """
    try:
        evs = cl.get('/contacts/%s/appointments' % contact_id).get('events', []) or []
    except Exception:
        return False
    live = [e for e in evs if str(e.get('startTime') or '')[:10] >= today]
    if not live:
        return False
    live.sort(key=lambda e: str(e.get('startTime') or ''))
    return (live[0].get('appointmentStatus') or '').lower() == 'cancelled'


def contacts_with_tag(cl, tag):
    """Every contact carrying `tag`, for the stale-tag sweep."""
    out, page = [], 1
    while True:
        r = cl.post('/contacts/search', {
            'locationId': cl.location_id, 'pageLimit': 100, 'page': page,
            'filters': [{'field': 'tags', 'operator': 'eq', 'value': tag}]})
        cs = r.get('contacts', []) or []
        out += cs
        if len(cs) < 100:
            return out
        page += 1


def set_tags(cl, contact_id, tags, go):
    if go:
        cl.request('PUT', '/contacts/%s' % contact_id, json={'tags': tags})


def main():
    args = sys.argv[1:]
    go = '--go' in args
    hours = DEFAULT_HOURS
    scan = DEFAULT_SCAN
    if '--hours' in args:
        hours = int(args[args.index('--hours') + 1])
    if '--scan' in args:
        scan = int(args[args.index('--scan') + 1])

    cl = GHLClient(os.environ['GHL_SMS_API_KEY'],
                   os.environ['GHL_SMS_LOCATION_ID'])

    now = datetime.datetime.now(datetime.timezone.utc)
    since = now - datetime.timedelta(hours=hours)
    today = now.date().isoformat()

    convs = recent_conversations(cl, scan, int(since.timestamp() * 1000))
    print('walking %d recently-active conversations; rep texts inside %dh'
          % (len(convs), hours))
    if not go:
        print('DRY RUN - nothing will be written. Add --go to apply.\n')

    still_hot = set()
    counts = {TAG_ENGAGED: 0, TAG_HOUR: 0, TAG_CANCELLED: 0}
    suppressed = 0

    for cv in convs:
        cid = cv.get('contactId')
        if not cid:
            continue
        try:
            msgs = sms_messages(cl, cv['id'])
        except Exception as exc:                      # one dead thread, carry on
            print('  ! conversation %s unreadable: %s' % (cv['id'], exc))
            continue

        when = rep_texted_recently(msgs, now=now, hours=hours)
        if when is None:
            continue

        contact = cl.request('GET', '/contacts/%s' % cid).get('contact', {}) or {}
        tags = [t for t in (contact.get('tags') or [])]
        low = {str(t).strip().lower() for t in tags}
        name = (contact.get('name')
                or ' '.join(filter(None, (contact.get('firstName'),
                                          contact.get('lastName'))))
                or cid)

        if low & SKIP_TAGS:
            suppressed += 1
            print('  - %s: suppressed (%s)' % (name, ', '.join(sorted(low & SKIP_TAGS))))
            continue

        want = []
        if TAG_ENGAGED not in low:
            want.append(TAG_ENGAGED)
        fresh = when >= now - datetime.timedelta(hours=1)
        if fresh:
            still_hot.add(cid)
            if TAG_HOUR not in low:
                want.append(TAG_HOUR)
        if cancelled_appointment(cl, cid, today) and TAG_CANCELLED not in low:
            want.append(TAG_CANCELLED)

        if not want:
            continue
        print('  + %s: %s (rep texted %s)'
              % (name, ', '.join(want), when.strftime('%H:%M UTC')))
        for t in want:
            counts[t] += 1
        set_tags(cl, cid, tags + want, go)

    # `rep texted last hour` has to come off again, or it mutes the reminder
    # for good. Anyone carrying it who is no longer inside the hour loses it.
    stale = 0
    for c in contacts_with_tag(cl, TAG_HOUR):
        if c['id'] in still_hot:
            continue
        tags = [t for t in (c.get('tags') or [])
                if str(t).strip().lower() != TAG_HOUR]
        stale += 1
        print('  - %s: clearing `%s`' % (c.get('contactName') or c['id'], TAG_HOUR))
        set_tags(cl, c['id'], tags, go)

    verb = 'tagged' if go else 'would tag'
    print('\n%s %d `%s`, %d `%s`, %d `%s`; %d stale `%s` %s; %d suppressed'
          % (verb, counts[TAG_ENGAGED], TAG_ENGAGED, counts[TAG_HOUR], TAG_HOUR,
             counts[TAG_CANCELLED], TAG_CANCELLED, stale, TAG_HOUR,
             'cleared' if go else 'would be cleared', suppressed))
    if not go:
        print('Re-run with --go to write them.')
    print('Reminder: these tags only stop a bot once they are read inside the '
          'GoHighLevel workflows.')


if __name__ == '__main__':
    main()
