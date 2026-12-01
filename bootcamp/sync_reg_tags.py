"""Make bootcamp registrants carry the same *shared* bootcamp tags in both
sub-accounts.

mirror_registrants.py only handles `bootcamp registered`. This one also levels
the tags that are meant to mean the same thing in both accounts:

  bootcamp registered     - they signed up
  bootcamp invited        - broad historical invite tag
  11/30 .. 12/04 bootcamp click - clicked that day's join link

It deliberately does NOT copy the SMS-account bookkeeping tags
(`bootcamp sms invited`, `bootcamp invite workflow`, `bootcamp prop reply`,
`pf bootcamp sms`). Those describe one channel's mechanics, and
`bootcamp sms invited` is the live trigger for the invite drip - copying it
would enroll people in a sending workflow.

Usage: python3 bootcamp/sync_reg_tags.py [--go]
"""
import os, re, sys, time, pathlib, collections

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ghl.client import GHLClient

REG = 'bootcamp registered'
EMAIL_LOCATION = 'IyorbIIbJLsMLaqy8j1P'
SHARED = ['bootcamp registered', 'bootcamp invited',
          '11/30 replay text click'] + [
    '%s bootcamp click' % d for d in ('11/30', '12/01', '12/02', '12/03', '12/04')]


def digits(p):
    d = re.sub(r'\D', '', p or '')
    return d[-10:] if len(d) >= 10 else ''


def keys(c):
    k = []
    if (c.get('email') or '').strip():
        k.append('e:' + c['email'].strip().lower())
    if digits(c.get('phone')):
        k.append('p:' + digits(c['phone']))
    return k


def main():
    go = '--go' in sys.argv
    sms = GHLClient(os.environ['GHL_SMS_API_KEY'], os.environ['GHL_SMS_LOCATION_ID'])
    em = GHLClient(os.environ['GHL_EMAIL_API_KEY'], EMAIL_LOCATION)

    pools = {}
    for name, c in (('SMS', sms), ('EMAIL', em)):
        pools[name] = list(c.search_contacts(
            filters=[{'field': 'tags', 'operator': 'eq', 'value': REG}]))
        print('%s: %d registrants' % (name, len(pools[name])))

    index = {}
    for name in ('SMS', 'EMAIL'):
        index[name] = {}
        for c in pools[name]:
            for k in keys(c):
                index[name][k] = c

    added = collections.Counter()
    unmatched = collections.Counter()
    clients = {'SMS': sms, 'EMAIL': em}
    for src, dst in (('SMS', 'EMAIL'), ('EMAIL', 'SMS')):
        for c in pools[src]:
            match = None
            for k in keys(c):
                if k in index[dst]:
                    match = index[dst][k]
                    break
            if not match:
                unmatched[src] += 1
                print('  NO MATCH in %s: %s %s' % (dst, c.get('email'), c.get('phone')))
                continue
            missing = [t for t in SHARED
                       if t in (c.get('tags') or []) and t not in (match.get('tags') or [])]
            if not missing:
                continue
            print('  %s += %s  (%s %s)' % (dst, missing, c.get('email'), c.get('phone')))
            if go:
                clients[dst].request('POST', '/contacts/%s/tags' % match['id'],
                                     json={'tags': missing})
                match.setdefault('tags', []).extend(missing)
                time.sleep(0.12)
            for t in missing:
                added['%s %s' % (dst, t)] += 1

    print()
    for k, v in added.most_common():
        print('  %4d  %s' % (v, k))
    print('TOTAL tag adds: %d   unmatched: %s' % (sum(added.values()), dict(unmatched)))
    if not go:
        print('DRY RUN - add --go to apply.')


if __name__ == '__main__':
    main()
