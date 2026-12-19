#!/usr/bin/env python3
"""Compare mixed and solo windows using verified delivery and relative clocks."""
import csv
import json
from pathlib import Path
from statistics import median
import sys

from correlate import MIB, NS, lines
from reduce import check

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'timeline'))
from replay import replay


def summary(root, workload):
    phase, = lines(root / 'phases.jsonl')
    check(phase['name'] == workload, 'unexpected workload')
    cleanup = json.loads((root / 'cleanup.json').read_text())
    check(cleanup['verified'] and cleanup['production_listener_unchanged'], 'unverified cleanup')
    timeline = replay(root)
    origin = round(phase['start'] * NS)
    deadline = origin + round(phase['seconds'] * NS)
    clocks = json.loads((root / 'clocks-ns.json').read_text())
    check(len(clocks) == 2 and all(rtt > 0 for rtt, _ in clocks), 'missing clock probes')
    low = min(offset - (rtt + 1) // 2 for rtt, offset in clocks) - 1000
    high = max(offset + (rtt + 1) // 2 for rtt, offset in clocks) + 1000

    with (root / 'aead.csv').open() as f:
        rows = [tuple(map(int, row)) for row in csv.reader(f)]
    bulk = [row for row in rows if row[3] == 8 * MIB + 80]
    check(all(0 <= cpu <= end - start and iov == 3 and result == 0
              for start, end, cpu, _, iov, result in bulk), 'invalid bulk records')
    check(all(left[1] <= right[0] for left, right in zip(bulk, bulk[1:])), 'overlapping bulk records')
    inside = [row for row in bulk if row[0] + low >= origin and row[1] + high <= deadline]
    check(inside, 'no complete bulk calls within deadline')
    first = timeline['requests'][0]
    internal_gaps = timeline['gaps'][1:-1]
    stats = phase['stats']
    return {
        'verified_smb_MiB': phase['smb_bytes'] / MIB,
        'smb_MiB_s': phase['smb_mib_s'],
        'nfs_MiB_s': phase['nfs_mib_s'],
        'first_READ_s': (first['recv_us'] - first['submitted_us']) / 1e6,
        'max_internal_client_sink_gap_s': max(gap['duration_us'] for gap in internal_gaps) / 1e6,
        'bulk_calls_complete_within_deadline': len(inside),
        'bulk_call_median_elapsed_s': median((end - start) / NS for start, end, *_ in inside),
        'bulk_call_median_thread_cpu_s': median(row[2] / NS for row in inside),
        'global_interval_s': stats['interval_s'],
        'global_busy_pct': stats['busy_pct'],
        'global_softirq_ms': stats['cpu_ms']['softirq'],
        'global_nfsd_ms': stats['nfsd']['matched_ms'],
        'array_read_sectors': phase['md_read_sectors'],
        'warm_verified': phase['warm_verified'],
    }


if __name__ == '__main__':
    mixed, solo = map(Path, sys.argv[1:])
    print(json.dumps({'mixed': summary(mixed, 'H'), 'solo': summary(solo, 'W')}, indent=2))
