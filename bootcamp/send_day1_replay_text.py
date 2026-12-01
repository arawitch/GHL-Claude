"""Fire the Day 1 replay text to the SMS-safe bootcamp registrants.

Adds the tag `11/30 replay send`, which is the only trigger on the published
workflow "Bootcamp - Day 1 replay text 11/30" in the SMS sub-account.

Audience: every contact carrying `bootcamp sms safe` (built by
bootcamp/build_sms_safe_registrants.py). Each contact is re-checked live
immediately before tagging, so anyone who opted out or picked up a
suppression tag since the list was built is skipped.

Usage: python3 bootcamp/send_day1_replay_text.py [--go]
"""
import os, sys, time, pathlib, json

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ghl.client import GHLClient
from build_sms_safe_registrants import BLOCK, low, us_mobile, sms_dnd  # noqa

SAFE = 'bootcamp sms safe'
SEND = '11/30 replay send'
OUT = '/mnt/project-files/bootcamp/day1-replay-send-2026-11-30.json'


def main():
    go = '--go' in sys.argv
    sms = GHLClient(os.environ['GHL_SMS_API_KEY'], os.environ['GHL_SMS_LOCATION_ID'])
    pool = list(sms.search_contacts(
        filters=[{'field': 'tags', 'operator': 'eq', 'value': SAFE}]))
    print('tagged %s: %d' % (SAFE, len(pool)))

    sent, skipped = [], []
    for c in pool:
        live = sms.request('GET', '/contacts/%s' % c['id'])['contact']
        bad = sorted(low(live.get('tags')) & BLOCK)
        d = sms_dnd(live)
        if d:
            bad.append(d)
        if not us_mobile(live.get('phone')):
            bad.append('no usable US mobile')
        if SEND in low(live.get('tags')):
            bad.append('already sent')
        if bad:
            skipped.append({'id': c['id'], 'email': live.get('email'), 'why': bad})
            continue
        if go:
            sms.request('POST', '/contacts/%s/tags' % c['id'], json={'tags': [SEND]})
            time.sleep(0.12)
        sent.append({'id': c['id'], 'email': live.get('email'),
                     'phone': live.get('phone')})

    print('to send: %d   skipped: %d' % (len(sent), len(skipped)))
    for s in skipped:
        print('  skip %s: %s' % (s['email'], ', '.join(s['why'])))
    if not go:
        print('DRY RUN - add --go to fire.')
        return
    with open(OUT, 'w') as f:
        json.dump({'sent': sent, 'skipped': skipped}, f, indent=1)
    print('fired %d, wrote %s' % (len(sent), OUT))


if __name__ == '__main__':
    main()
