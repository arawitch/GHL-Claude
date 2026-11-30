"""Apply the `bc recap broadcast` tag to the audience built by
build_recap_audience.py, in the main/EMAIL sub-account.

Tags only. Nothing is sent, and no workflow trigger tag is touched.
Tier tags go on as well so the send can be ramped A -> B -> C.

Usage: python3 bootcamp/tag_recap_audience.py <audience.csv> [--go]
"""
import csv, json, os, sys, time, threading, pathlib, collections
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ghl.client import GHLClient

TAG = 'bc recap broadcast'
TIER_TAG = {'A clicked or attended': 'bc recap tier a',
            'B opened': 'bc recap tier b',
            'C no engagement on record': 'bc recap tier c'}
STATE = '/mnt/project-files/bootcamp/recap-tagging.json'
WORKERS = 8

lock = threading.Lock()
done = err = 0
errors = collections.Counter()


def tag_one(cl, cid, tags):
    global done, err
    for attempt in range(5):
        try:
            cl.request('POST', '/contacts/%s/tags' % cid, json={'tags': tags})
            with lock:
                done += 1
                if done % 2000 == 0:
                    json.dump({'tagged': done, 'errors': err}, open(STATE, 'w'))
                    print('  %d tagged' % done, flush=True)
            return
        except Exception as e:
            if any(c in str(e) for c in ('429', '502', '503', '504')):
                time.sleep(1.5 * (attempt + 1))
                continue
            with lock:
                errors[str(e)[:80]] += 1
            break
    with lock:
        err += 1


def main():
    path = sys.argv[1]
    go = '--go' in sys.argv
    rows = list(csv.DictReader(open(path)))
    print('%d contacts, tag "%s" plus tier tag' % (len(rows), TAG))
    for t, n in sorted(collections.Counter(r['tier'] for r in rows).items()):
        print('  %-28s %6d  -> %s' % (t, n, TIER_TAG[t]))
    if not go:
        print('DRY RUN - add --go to tag.')
        return

    cl = GHLClient(os.environ['GHL_EMAIL_API_KEY'], 'IyorbIIbJLsMLaqy8j1P')
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for r in rows:
            pool.submit(tag_one, cl, r['contact_id'], [TAG, TIER_TAG[r['tier']]])
    json.dump({'tagged': done, 'errors': err}, open(STATE, 'w'))
    print('tagged %d, errors %d, %.1f min' % (done, err, (time.time() - t0) / 60))
    for k, v in errors.most_common(5):
        print('  %4d  %s' % (v, k))


if __name__ == '__main__':
    main()
