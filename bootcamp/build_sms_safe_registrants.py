"""Tag the bootcamp registrants who can actually be texted.

Audry (2026-11-30): "i also want to make sure we have an SMS safe list of the
bootcamp registrants tagged in the SMS subaccount".

Every `bootcamp registered` contact in the SMS sub-account, minus anyone who
must not receive a text. Eligibility is checked in BOTH accounts, because the
SMS account's DND state is independent of the main account's and a suppression
tag is sometimes recorded in only one of them.

A contact is dropped when any of these holds, in either account:
  * the global `dnd` flag, or dndSettings.SMS set to active or permanent
    (GHL records an SMS opt-out in that sub-field, not the global flag)
  * a suppression tag: do not contact, never send, never sms, do not text,
    ai exclude, complainer, ai complaint, stop chat bot, remove from bootcamp
  * no usable US mobile number

Tags only. Nothing is sent, and no workflow trigger tag is touched.

Usage: python3 bootcamp/build_sms_safe_registrants.py [--go]
"""
import csv, os, re, sys, time, pathlib, collections

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ghl.client import GHLClient

REG = 'bootcamp registered'
TAG = 'bootcamp sms safe'
EMAIL_LOCATION = 'IyorbIIbJLsMLaqy8j1P'
OUT = '/mnt/project-files/bootcamp/sms-safe-registrants-2026-11-30.csv'

BLOCK = {
    'do not contact', 'never send', 'never sms', 'do not text', 'ai exclude',
    'complainer', 'ai complaint', 'stop chat bot', 'remove from bootcamp',
    'dnd',
}


def low(tags):
    return {str(t).strip().lower() for t in (tags or [])}


def us_mobile(phone):
    d = re.sub(r'\D', '', phone or '')
    if len(d) == 11 and d.startswith('1'):
        d = d[1:]
    if len(d) != 10 or d.startswith('800') or d[0] in '01' or d[3] in '01':
        return None
    return '+1' + d


def sms_dnd(c):
    if c.get('dnd'):
        return 'global dnd flag'
    s = (c.get('dndSettings') or {}).get('SMS') or {}
    if s.get('status') in ('active', 'permanent'):
        return 'sms dnd (%s)' % s['status']
    return None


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


def main():
    go = '--go' in sys.argv
    sms = GHLClient(os.environ['GHL_SMS_API_KEY'], os.environ['GHL_SMS_LOCATION_ID'])
    em = GHLClient(os.environ['GHL_EMAIL_API_KEY'], EMAIL_LOCATION)

    pools = {}
    for name, cl in (('SMS', sms), ('EMAIL', em)):
        pools[name] = list(cl.search_contacts(
            filters=[{'field': 'tags', 'operator': 'eq', 'value': REG}]))
        print('%-5s registrants: %d' % (name, len(pools[name])))

    # Every reason not to text, from either account, keyed by email and phone.
    blocked = {}
    for name in ('SMS', 'EMAIL'):
        for c in pools[name]:
            reasons = sorted(low(c.get('tags')) & BLOCK)
            d = sms_dnd(c)
            if d:
                reasons.append(d)
            for k in keys(c):
                if reasons:
                    blocked.setdefault(k, set()).update(
                        '%s account: %s' % (name.lower(), r) for r in reasons)

    safe, cut, why = [], collections.Counter(), collections.Counter()
    for c in pools['SMS']:
        hits = set()
        for k in keys(c):
            hits |= blocked.get(k, set())
        if hits:
            cut['suppressed or DND'] += 1
            for h in hits:
                why[h] += 1
            continue
        mob = us_mobile(c.get('phone'))
        if not mob:
            cut['no usable US mobile'] += 1
            continue
        if TAG in low(c.get('tags')):
            cut['already tagged'] += 1
        safe.append({'first_name': c.get('firstName') or '',
                     'last_name': c.get('lastName') or '',
                     'email': c.get('email') or '',
                     'mobile': mob,
                     'contact_id': c['id']})

    print('\nexcluded:')
    for k, v in cut.most_common():
        print('  %-24s %4d' % (k, v))
    for k, v in why.most_common():
        print('      %-34s %4d' % (k, v))
    print('\nSMS-safe registrants: %d   tag: %s' % (len(safe), TAG))

    with open(OUT, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(safe[0].keys()))
        w.writeheader()
        w.writerows(safe)
    print('wrote %s' % OUT)

    if not go:
        print('DRY RUN - add --go to tag.')
        return
    done = err = 0
    for p in safe:
        try:
            sms.request('POST', '/contacts/%s/tags' % p['contact_id'],
                        json={'tags': [TAG]})
            done += 1
            time.sleep(0.1)
        except Exception as e:
            print('  ERROR %s: %s' % (p['email'], str(e)[:100]))
            err += 1
    print('tagged %d, errors %d' % (done, err))


if __name__ == '__main__':
    main()
