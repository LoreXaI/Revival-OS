# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the two physical series and the independent Samba guest cases."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from . import MIB, NS, minimum, require
from .review83 import flow


def windows(times, totals, stop):
    """Collapse simultaneous completions before applying the half-open window."""
    compact = dict(zip(times, totals))
    return {f'min_{s}s_MiB_s': v['MiB_s'] if v else None for s in (1, 5)
            for v in [minimum(list(compact), list(compact.values()), stop, s*NS)]}


def group(rows):
    starts, stops, drains, marks = [], [], [], []
    require(len({r['port'] for r in rows}) == len(rows), 'ports')
    for r in rows:
        flow(r)
        start, first, last, drain = r['time']
        require(start <= first < last <= drain and
                r['port'] == r['sender' if r['role'] == 'tx' else 'receiver'], 'clock or role')
        steps = r['progress']
        require(len(steps)*MIB == r['size_B'] and 0 <= steps[0] and
                steps == sorted(steps) and first+steps[-1] == last, 'milestones')
        starts.append(first)
        stops.append(last)
        drains.append(drain)
        marks.extend(first+t for t in steps)
    span = max(stops)-min(starts)
    overlap = min(stops)-max(starts)
    require(overlap > 0, 'disjoint')
    totals = [i*MIB for i in range(len(marks)+1)]
    senders = [r['tx']['tcp'] for r in rows]
    return dict(ids=sorted(r['id'] for r in rows), span_ns=span,
                body_MiB_s=len(marks)*NS/span,
                drain_MiB_s=len(marks)*NS/(max(drains)-min(starts)),
                common_ns=overlap, overlap_fraction=overlap/max(b-a for a,b in zip(starts,stops)),
                **{k: sum(t[k] for t in senders)
                   for k in ('total_retrans', 'bytes_retrans', 'dsack_dups', 'total_rto')},
                **windows([0]+[v-min(starts) for v in sorted(marks)], totals, span))


def physical(data, size):
    receipt = data['returned']
    require(data['origin'] == 'physical' and not data['fit_allowed'] and data['md_no_io']
            and receipt['status'] == 'pass' and all(receipt[k] for k in
            ('tcp_cleanup', 'ge0_equivalent', 'ge1_address_absent', 'proxy_dir_removed')), 'return')
    expected = ([(8, 'tx', 2), (8, 'rx', 2)] if size == 64 else [])
    expected += [(0, 'tx', 2), (0, 'rx', 2)]
    if size == 256:
        expected += [(0, side, 1) for side in ('tx', 'rx') for _ in range(2)]
    rows = data['rows']
    require(len(rows) == 8 and len({r['id'] for r in rows}) == 8, 'coverage')
    first = i = 0
    results = []
    for rate, side, n in expected:
        subset = rows[i:i+n]
        require(all(r['role'] == side and r['offer_MiB_s'] == rate and
                    r['time'][1] >= first and r['size_B'] == size*MIB for r in subset), 'plan')
        if n == 1 and i % 2:
            require(rows[i-1]['port'] != rows[i]['port'], 'singles')
        results.append(group(subset))
        first = max(r['time'][3] for r in subset)
        i += n
    return results


def guest(data):
    require(data['client_buffer_B'] == 0 and [r['max_read_KiB'] for r in data['results']]
            == [8192, 1024, 256, 256, 1024, 8192], 'order')
    digest = sha256(bytes(49*MIB)).hexdigest()
    results = []
    for d in data['results']:
        size, rows, end = d['max_read_KiB']*1024, d['rows'], d['duration_ns']
        require(d['digest'] == digest and len(rows) == (49*MIB+size-1)//size, 'guest bytes')
        times = [0]
        for s, r, w in rows:
            require(0 < s <= r <= w <= end and w > times[-1], 'guest time')
            times.append(w)
        totals = [min(i*size, 49*MIB) for i in range(len(times))]
        # Intervals are submit completion to receive callback, not NIC timestamps.
        depth = max(sum(s <= t < r for s, r, _ in rows) for t, _, _ in rows)
        results.append(dict(id=d['id'], reads=len(rows), max_outstanding=depth,
                            MiB_s=49*NS/end, gap_ns=max(b-a for a,b in zip(times,times[1:]+[end])),
                            **windows(times, totals, end)))
    return results


def replay(root):
    def load(name):
        return json.loads((root/(name+'.json')).read_bytes())
    return dict(ladder=physical(load('ladder-84'), 64), plateau=physical(load('plateau-84a'), 256),
                guest=guest(load('qd84')))


if __name__ == '__main__':
    print(json.dumps(replay(Path(sys.argv[1])), indent=2, sort_keys=True))
