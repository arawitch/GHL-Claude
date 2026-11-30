"""Build the audience for the bootcamp recap broadcast email.

Audry (2026-11-30): "a solid list for a broadcast email ... wide general group
of people, mainly non members and none who have already registered. i will be
sending recap video and telling people it is not too late to still sign up and
catch up".

Reads cached full-contact pulls of BOTH sub-accounts (exclusions must be
honoured whichever account carries them), screens, tiers by email engagement
so the send can ramp safely, and writes a CSV. Tagging is a separate step so
the list can be reviewed first.

The tag deliberately avoids a "bootcamp" prefix: the live dashboard counts
every tag starting with that word.

Usage: python3 bootcamp/build_recap_audience.py <email.jsonl> <sms.jsonl> \
           <txns.json> <out.csv>
"""
import csv, json, re, sys, collections, datetime as dt

TAG = 'bc recap broadcast'

# -- hard suppression: never email, whichever account says so ---------------
SUPPRESS = {
    'do not contact', 'do not email', 'never send', 'ai exclude', 'complainer',
    'ai complaint', 'do not push webinar', 'email unsub', 'hardbounced',
    'soft bounce', 'dnd',
}
# -- already in the bootcamp -----------------------------------------------
REGISTERED = {'bootcamp registered'}
# -- members, owners and buyers: "mainly non members" ----------------------
MEMBER = {
    'options member', 'uoo member', 'gold member', 'fs member',
    'flight path member', 'current masters member', 'prop bootcamp member',
    'foundingmembermarketmentor', 'grandfathered - active subscription',
    'customer', 'fx customer', 'purchased', 'purchased workshop',
    'purchased tv bundle', 'bootcamp purchase', 'oh purchase',
    'june oh purchase', 'njc workshop purchase', 'njc frontend buyer',
    'new combo purchase', 'new options purchase', 'options nav new purchase',
    'options nav 4k new purchase', 'futures new purchase',
    'futures 4k new purchase', 'options navigator purchased',
    'options bot presale', 'options bot sale', 'option and bot combo',
    'option bot combo', 'new bot', 'new bot user', 'bot installed',
    'automated forex bots',
}
# -- people who asked to cancel or refund ----------------------------------
CANCELLED = {
    'am options cancel', 'am options cancel request', 'uoo vsl: cancelled',
    'cancelled masters program',
}

# Engagement, graded. A click or an attendance is a far better deliverability
# bet than an open, and an open is better than nothing. Tags that merely record
# where a lead came from (e.g. "8/6 replay lead") are NOT engagement, so they
# are matched last and ignored.
STRONG_RE = re.compile(
    r'^clicked |clicked invite|clicked link|clicked wed|invite click'
    r'|^\d+/\d+ clicked|attended|watched|highly engaged|^engaged$'
    r'|outbound engaged|reengaged|newsletter subscriber|replied ', re.I)
WEAK_RE = re.compile(r'^opened |opened newsletter|^newsletter', re.I)
SOURCE_ONLY_RE = re.compile(r'replay lead|lead$|list$', re.I)

ROLE_RE = re.compile(r'^(info|admin|support|sales|billing|noreply|no-reply|'
                     r'postmaster|webmaster|contact|help|team)@')


def low(tags):
    return {str(t).strip().lower() for t in (tags or [])}


def digits(p):
    d = re.sub(r'\D', '', p or '')
    return d[-10:] if len(d) >= 10 else ''


def email_dnd(c):
    e = (c.get('dndSettings') or {}).get('Email') or {}
    return bool(c.get('dnd')) or e.get('status') in ('active', 'permanent')


def keys(c):
    k = []
    if (c.get('email') or '').strip():
        k.append('e:' + c['email'].strip().lower())
    if digits(c.get('phone')):
        k.append('p:' + digits(c.get('phone')))
    return k


def load(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def age_days(ts, now):
    if not ts:
        return None
    try:
        d = dt.datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
    except ValueError:
        return None
    return (now - d).days


def main():
    email_path, sms_path, txn_path, out_path = sys.argv[1:5]
    now = dt.datetime.now(dt.timezone.utc)

    email = load(email_path)
    sms = load(sms_path)
    txns = json.load(open(txn_path))

    # Cross-account exclusion keys: a suppression or ownership fact in either
    # account disqualifies the person in both.
    bad = {'suppress': set(), 'registered': set(), 'member': set(),
           'cancelled': set(), 'dnd': set()}
    for pool in (email, sms):
        for c in pool:
            t = low(c.get('tags'))
            ks = keys(c)
            if t & SUPPRESS:
                bad['suppress'].update(ks)
            if t & REGISTERED:
                bad['registered'].update(ks)
            if t & MEMBER:
                bad['member'].update(ks)
            if t & CANCELLED:
                bad['cancelled'].update(ks)
            if email_dnd(c):
                bad['dnd'].update(ks)

    # Buyers per the payments ledger, not just tags. A refund-only history is
    # a cancel/refund signal, a successful charge is ownership.
    buyers, refunders = set(), set()
    for t in txns:
        e = (t.get('email') or '').strip().lower()
        if not e:
            continue
        if t.get('status') in ('succeeded', 'partially_refunded'):
            buyers.add('e:' + e)
        if t.get('status') in ('refunded', 'partially_refunded'):
            refunders.add('e:' + e)
    bad['member'].update(buyers)
    bad['cancelled'].update(refunders)

    cut = collections.Counter()
    rows, seen = [], set()
    for c in email:
        addr = (c.get('email') or '').strip().lower()
        ks = keys(c)
        if not addr or '@' not in addr or addr.endswith('@'):
            cut['no usable email address'] += 1
            continue
        if addr in seen:
            cut['duplicate address'] += 1
            continue
        if ROLE_RE.match(addr) or addr.startswith('test@'):
            cut['role or test address'] += 1
            continue
        t = low(c.get('tags'))
        checks = (('suppression tag', 'suppress', SUPPRESS),
                  ('already registered', 'registered', REGISTERED),
                  ('member, owner or buyer', 'member', MEMBER),
                  ('asked to cancel or refund', 'cancelled', CANCELLED),
                  ('email DND', 'dnd', None))
        hit = None
        for label, key, tagset in checks:
            own = email_dnd(c) if tagset is None else bool(t & tagset)
            if own:
                hit = label
                break
            if any(k in bad[key] for k in ks):
                hit = label + ', other account'
                break
        if hit:
            cut[hit] += 1
            continue
        seen.add(addr)

        sigs = [x for x in sorted(t) if not SOURCE_ONLY_RE.search(x)]
        strong = [x for x in sigs if STRONG_RE.search(x)]
        weak = [x for x in sigs if WEAK_RE.search(x) and x not in strong]
        recency = age_days(c.get('lastActivity') or c.get('dateUpdated'), now)
        if strong:
            tier = 'A clicked or attended'
        elif weak:
            tier = 'B opened'
        else:
            tier = 'C no engagement on record'
        engaged = strong + weak
        rows.append({
            'tier': tier,
            'first_name': c.get('firstName') or '',
            'last_name': c.get('lastName') or '',
            'email': addr,
            'phone': c.get('phone') or '',
            'days_since_activity': '' if recency is None else recency,
            'engagement_signals': '; '.join(engaged[:6]),
            'contact_id': c['id'],
        })

    rows.sort(key=lambda r: (r['tier'], r['days_since_activity'] if
                             isinstance(r['days_since_activity'], int) else 10**6))
    with open(out_path, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print('email account contacts read: %d' % len(email))
    print('sms account contacts read:   %d' % len(sms))
    print('\nexcluded:')
    for k, v in cut.most_common():
        print('  %-40s %6d' % (k, v))
    print('  %-40s %6d' % ('TOTAL excluded', sum(cut.values())))
    print('\naudience: %d' % len(rows))
    for t, n in sorted(collections.Counter(r['tier'] for r in rows).items()):
        print('  %-12s %6d' % (t, n))
    print('\nwrote %s   tag to apply: %s' % (out_path, TAG))


if __name__ == '__main__':
    main()
