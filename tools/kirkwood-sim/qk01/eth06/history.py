# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile each historical acquisition exactly once before opening ETH-06."""
from collections import Counter
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adapters import physical, k5_ethernet as eth
from adapters.k5_ethernet.validate import evaluation
from adapters.physical.calibrate import tsv
from adapters.physical import check


def archive():
    old, additions = physical.observations(), eth.additions()
    rows = old + additions
    keys = {(r['session'], r['index']) for r in rows}
    check(len(keys) == len(rows) == 99 and len(old) == 76, 'physical identity')
    manifest = json.loads(eth.verified(eth.HERE/'sources.json', eth.MANIFEST_SHA))
    counts = eth.check_tables(eth.tables(), rows, manifest['intervals'])
    groups = physical.sessions()
    sessions = Counter(r['session'] for r in rows)
    splits = {sid:dict(split=groups.get(sid, ('validation',))[0], windows=count)
              for sid, count in sorted(sessions.items())}
    excluded = {eth.session(k) for k in eth.plan()['excluded']}
    interrupted = [r for r in rows if r['session'] in excluded]
    check(len(interrupted) == 7 and all(r['context']['session_aborted'] for r in interrupted),
          'C2 stops')
    return dict(distinct=len(rows), retained=len(old), added=len(additions),
                raw_status=dict(Counter(r['status'] for r in rows)),
                successful_in_aborted_sessions=sum(
                    r['status']=='success' and bool(r['context'].get('session_aborted'))
                    for r in rows),
                c2_aborted_windows=len(interrupted), joins=counts, sessions=splits)


def exchange():
    folder = ROOT/'examples/k5/exchange'
    ledger = json.loads(eth.verified(folder/'bench.json',
        '9a5c6892fdb3dbe248f7ba2b93d5a48f486520182fb3ec781328de422f7038dc'))
    # The paused batch replacement is already included. Reconcile imports
    # against their parent rows rather than adding projected records.
    index = {}
    counts = {}
    for batch in ledger['sessions']:
        sid, = batch['sessions']
        for row in batch['records']:
            key = sid, row['run_id'], row['window_id']
            check(key not in index, 'duplicate exchange record')
            index[key] = batch['manifest_sha256']
        counts[batch['batch']] = batch['counts']['windows']
    check(len(index) == ledger['distinct_records'] == 31, 'incomplete ledger')
    covered = set()
    for role, pin in [('retrospective','be3391026f36bd3d8ff4cd33a8753cb101251f089ed2f5ff9d583c03c435de6f'),
                      ('prospective','3e89ab54aa37e5ffbcc8918f554203b0e12a90a620210f9beea40e8a75ba9508')]:
        info = json.loads(eth.verified(folder/role/'import.json', pin))
        eth.verified(folder/role/'scores.tsv', info['scores_sha256'])
        for record in info['projected']:
            key = tuple(record['ref'])
            check(key not in covered and index.get(key) == info['manifest_sha256'],
                  'projection identity')
            covered.add(key)
    check(len(covered) == 18, 'external projection count')
    return dict(records=len(index), successful=ledger['successful_windows'],
                batches=counts, projected_already_included=len(covered),
                superseded='pause-01', previously_opened_session='s3')


def controls():
    buf = io.StringIO()
    tsv(evaluation(), buf)
    data = eth.verified(eth.HERE/'validation.tsv',
        'cd1ab0e3c4839e30400e9fc6104d5418d74de7ff613b99a64d1c4322c1bfbac6')
    check(buf.getvalue().encode() == data, 'historical control drift')
    return [dict(load=r['load'], series=int(r['series']), metric=r['metric'],
                 pairs=int(r['pairs_vs_first']), inversions=int(r['opposite']),
                 mae=float(r['mae']), mape_pct=float(r['mape_pct']))
            for r in csv.DictReader(buf.getvalue().splitlines(), delimiter='\t')
            if r['metric'] in ('irq_eth_per_s', 'poll_per_s')]


def report():
    return dict(schema='eth06-history-v1', fit_allowed=False, new_holdout_windows=0,
                physical=archive(), exchange=exchange(), conditional_mac_controls=controls())


if __name__ == '__main__':
    print(json.dumps(report(), indent=2, sort_keys=True))
