"""Enroll every `bootcamp registered` contact into that account's daily trade
room reminder workflow.

A tag-added trigger never fires retroactively, so the people tagged before the
workflow was published have to be put in by hand. Idempotent in practice:
GoHighLevel skips a contact that is already actively enrolled.

Usage:  python3 bootcamp/enroll_reminders.py [--go]
"""
import os, sys, time, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ghl.client import GHLClient

TAG = 'bootcamp registered'
EMAIL_LOCATION = 'IyorbIIbJLsMLaqy8j1P'
WORKFLOWS = {
    'SMS':   '36af69e7-be00-483d-a64a-a960719391de',
    'EMAIL': 'dbb9b3ff-2589-4120-a492-631ae1e43386',
}


def enroll(client, name, workflow_id, go):
    people = list(client.search_contacts(
        filters=[{'field': 'tags', 'operator': 'eq', 'value': TAG}]))
    ok = failed = 0
    for c in people:
        if not go:
            continue
        try:
            client.request('POST', '/contacts/%s/workflow/%s' % (c['id'], workflow_id),
                           json={'eventStartTime': '2026-11-30T06:45:00-08:00'})
            ok += 1
            time.sleep(0.12)
        except Exception as ex:
            print('  ERROR %s %s: %s' % (c.get('email'), c.get('phone'), ex))
            failed += 1
    print('%s: %d registrants, %d enrolled, %d failed' % (name, len(people), ok, failed))
    return len(people), ok, failed


def main():
    go = '--go' in sys.argv
    clients = {
        'SMS':   GHLClient(os.environ['GHL_SMS_API_KEY'], os.environ['GHL_SMS_LOCATION_ID']),
        'EMAIL': GHLClient(os.environ['GHL_EMAIL_API_KEY'], EMAIL_LOCATION),
    }
    for name, client in clients.items():
        enroll(client, name, WORKFLOWS[name], go)
    if not go:
        print('DRY RUN - add --go to apply.')


if __name__ == '__main__':
    main()
