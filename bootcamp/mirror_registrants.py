"""Make every `bootcamp registered` contact exist, and be tagged, in BOTH GHL
sub-accounts.

sync_registrants.py only copies the tag one way (SMS -> EMAIL) and only onto a
contact that already exists on the other side. Audry asked for registrants to
be present in both accounts, so this one goes both ways and CREATES the contact
where it is missing, carrying over name, email and phone.

Matching is on email first, then the last 10 digits of the phone, because the
two accounts often hold different addresses for one person.

Usage:  python3 bootcamp/mirror_registrants.py [--go]
"""
import os, re, sys, time, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ghl.client import GHLClient

TAG = 'bootcamp registered'
EMAIL_LOCATION = 'IyorbIIbJLsMLaqy8j1P'


def digits(p):
    d = re.sub(r'\D', '', p or '')
    return d[-10:] if len(d) >= 10 else ''


def find(client, contact):
    """Return the matching contact in `client`'s account, or None."""
    for field, value in (('email', (contact.get('email') or '').strip().lower()),
                         ('phone', contact.get('phone'))):
        if not value:
            continue
        try:
            r = client.request('POST', '/contacts/search', json={
                'locationId': client.location_id, 'pageLimit': 1,
                'filters': [{'field': field, 'operator': 'eq', 'value': value}]})
            hit = (r.get('contacts') or [None])[0]
        except Exception:
            hit = None
        if hit:
            return hit
    return None


def mirror(src, dst, src_name, dst_name, go):
    """Tag or create every src registrant in dst. Returns (tagged, created, skipped)."""
    want = list(src.search_contacts(
        filters=[{'field': 'tags', 'operator': 'eq', 'value': TAG}]))
    have = list(dst.search_contacts(
        filters=[{'field': 'tags', 'operator': 'eq', 'value': TAG}]))
    tagged_emails = {(c.get('email') or '').lower() for c in have if c.get('email')}
    tagged_phones = {digits(c.get('phone')) for c in have if digits(c.get('phone'))}

    tagged = created = skipped = 0
    for c in want:
        e = (c.get('email') or '').strip().lower()
        p = digits(c.get('phone'))
        if (e and e in tagged_emails) or (p and p in tagged_phones):
            continue
        match = find(dst, c)
        if match:
            print('  tag   %s %s' % (c.get('email'), c.get('phone')))
            if go:
                dst.request('POST', '/contacts/%s/tags' % match['id'],
                            json={'tags': [TAG]})
                time.sleep(0.12)
            tagged += 1
            continue
        if not e and not p:
            print('  SKIP  no email or phone, cannot create: %s' % c.get('id'))
            skipped += 1
            continue
        print('  create %s %s' % (c.get('email'), c.get('phone')))
        if go:
            body = {'locationId': dst.location_id, 'tags': [TAG]}
            for k in ('firstName', 'lastName', 'email', 'phone'):
                if c.get(k):
                    body[k] = c[k]
            try:
                dst.request('POST', '/contacts/', json=body)
                time.sleep(0.12)
            except Exception as ex:
                print('  ERROR creating %s: %s' % (c.get('email'), ex))
                skipped += 1
                continue
        created += 1
    print('%s -> %s: %d to tag, %d to create, %d skipped (of %d registrants)'
          % (src_name, dst_name, tagged, created, skipped, len(want)))
    return tagged, created, skipped


def main():
    go = '--go' in sys.argv
    sms = GHLClient(os.environ['GHL_SMS_API_KEY'], os.environ['GHL_SMS_LOCATION_ID'])
    em = GHLClient(os.environ['GHL_EMAIL_API_KEY'], EMAIL_LOCATION)

    totals = [0, 0, 0]
    for src, dst, sn, dn in ((sms, em, 'SMS', 'EMAIL'), (em, sms, 'EMAIL', 'SMS')):
        for i, v in enumerate(mirror(src, dst, sn, dn, go)):
            totals[i] += v

    print('TOTAL tagged %d, created %d, skipped %d' % tuple(totals))
    if not go:
        print('DRY RUN - add --go to apply.')
        return
    for name, c in (('SMS', sms), ('EMAIL', em)):
        n = len(list(c.search_contacts(
            filters=[{'field': 'tags', 'operator': 'eq', 'value': TAG}])))
        print('%s now has %d tagged' % (name, n))


if __name__ == '__main__':
    main()
