#!/usr/bin/env python3
"""Report admitted SMB/check sessions independently of the physical launcher."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'raid1-opt-01'))
from custody import need, summary

FREEZE = 'ff449823faf98d4dbe428ea6e1d594f4eb3c4ec3411d7ab73e28f8b396a027cd'


def pauses(sample):
    t = sample['delivered_ns']
    gaps = [b-a for a,b in zip(t, t[1:])]
    need(len(gaps) == 48 and min(gaps) > 0, 'full 49 MiB sequence')
    return {'intervals': len(gaps), 'gt16_ms': sum(i > 16_000_000 for i in gaps),
            'gt100_ms': sum(i > 100_000_000 for i in gaps), 'p99_ms': None}


def session(root, pin):
    report = summary(root, pin)
    gate = json.loads((root/'gate.json').read_bytes())
    plan = gate['plan']
    need(root.name.startswith('raid1-opt-02-') and gate['id'] == root.name and all(
        gate[k] is True for k in ('authorization','authorizes_load','bench_stop_confirmed')),
        'session')
    need(gate['a_freeze_sha256'] == FREEZE == hashlib.sha256((HERE/'PLAN.md').read_bytes()).hexdigest(),
         'criteria')
    need(plan['concurrent_client'] and plan['read_B'] == 1048576 and
         plan['bytes'] == 49*1048576 and plan['gets'] == 1, 'profile')
    report['pauses'] = pauses(report['data']['sample'])
    report['loaded_raid1_note'] = plan['live_note']
    report['p1_sha256'] = plan['p1_sha256']
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('sha256')
    args = parser.parse_args()
    print(json.dumps(session(args.archive,args.sha256), indent=2, sort_keys=True))
