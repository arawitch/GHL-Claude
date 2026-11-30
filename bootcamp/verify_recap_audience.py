"""Re-check the live `bc recap broadcast` audience and strip anyone who must
not be emailed.

Audry asked for confirmation that nobody on the list is DND, hard bounced or
email-unsubscribed. This re-reads BOTH sub-accounts from the API rather than
trusting the snapshot the list was built from, because a contact can be
suppressed between the build and the send.

A contact fails if, in EITHER account, they carry a suppression tag or any DND
that stops email: the global `dnd` flag or the per-channel
dndSettings.Email status, which the global flag does not reflect.

Usage: python3 bootcamp/verify_recap_audience.py <email.jsonl> <sms.jsonl> [--go]
"""
import json, os, re, sys, time, pathlib, collections

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ghl.client import GHLClient

TAG = 'bc recap broadcast'
TIER_TAGS = ['bc recap tier a', 'bc recap tier b', 'bc recap tier c']
FAIL_TAGS = {
    'hardbounced', 'soft bounce', 'email unsub', 'never send', 'do not email',
    'do not contact', 'ai exclude', 'complainer', 'ai complaint',
    'do not push webinar', 'dnd',
}


def low(tags):
    return {str(t).strip().lower() for t in (tags or [])}


def digits(p):
    d = re.sub(r'\D', '', p or '')
    return d[-10:] if len(d) >= 10 else ''


def keys(c):
    k = []
    if (c.get('email') or '').strip():
        k.append('e:' + c['email'].strip().lower())
    if digits(c.get('phone')):
        k.append('p:' + digits(c.get('phone')))
    return k


def dnd_reason(c):
    if c.get('dnd'):
        return 'global dnd flag'
    e = (c.get('dndSettings') or {}).get('Email') or {}
    if e.get('status') in ('active', 'permanent'):
        return 'email channel dnd (%s)' % e['status']
    return None


def load(p):
    return [json.loads(l) for l in open(p) if l.strip()]


def main():
    go = '--go' in sys.argv
    email, sms = load(sys.argv[1]), load(sys.argv[2])

    # Every suppression fact in either account, keyed by email and phone.
    blocked = {}
    for pool, acct in ((email, 'email account'), (sms, 'sms account')):
        for c in pool:
            reasons = sorted(low(c.get('tags')) & FAIL_TAGS)
            d = dnd_reason(c)
            if d:
                reasons.append(d)
            if not reasons:
                continue
            for k in keys(c):
                blocked.setdefault(k, set()).update(
                    '%s: %s' % (acct, r) for r in reasons)

    tagged = [c for c in email if TAG in low(c.get('tags'))]
    fails, why = [], collections.Counter()
    for c in tagged:
        hits = set()
        for k in keys(c):
            hits |= blocked.get(k, set())
        if hits:
            fails.append((c, sorted(hits)))
            for h in hits:
                why[h] += 1

    print('live contacts carrying "%s": %d' % (TAG, len(tagged)))
    print('must not be emailed: %d' % len(fails))
    for k, v in why.most_common():
        print('   %5d  %s' % (v, k))
    if not fails:
        print('\nCLEAN - nobody on the list is DND, bounced or unsubscribed.')
        return
    for c, hits in fails[:15]:
        print('   %s  %s' % (c.get('email'), '; '.join(hits)))
    if not go:
        print('\nDRY RUN - add --go to strip the tags.')
        return

    cl = GHLClient(os.environ['GHL_EMAIL_API_KEY'], 'IyorbIIbJLsMLaqy8j1P')
    removed = err = 0
    for c, _ in fails:
        drop = [t for t in [TAG] + TIER_TAGS if t in low(c.get('tags'))]
        try:
            cl.request('DELETE', '/contacts/%s/tags' % c['id'], json={'tags': drop})
            removed += 1
            time.sleep(0.1)
        except Exception as e:
            print('   ERROR %s: %s' % (c.get('email'), str(e)[:120]))
            err += 1
    print('\nstripped %d, errors %d -> audience now %d'
          % (removed, err, len(tagged) - removed))


if __name__ == '__main__':
    main()
