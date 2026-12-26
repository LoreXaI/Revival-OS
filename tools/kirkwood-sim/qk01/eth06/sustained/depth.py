# SPDX-License-Identifier: GPL-3.0-or-later
"""F1/F3 Linux reader depth and F2.5 trace budget. Offline only."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from . import MIB, minimum, NS, require
from ..observer.read_pairs import gaps, summarize, replay as history
from ..observer.cumulative.deferred import SHAPE, ZERO, SIZE

F25 = 'e9502f792170b7553b755bf6a5c1ea5d3fadc8503f33eead951a3470093714df'
EXPLORATION = [0, 8*MIB, MIB, 16*MIB-256, 8*MIB, 0]
CHECK = [8*MIB, 0, 0, 8*MIB]


def reader(row):
    """Submit and receive returns in request order. Sink in delivery order."""
    sub, recv, sink = [row[k] for k in ('submit', 'recv', 'sink')]
    require(row['digest'] == ZERO and row['lengths'] == list(SHAPE)
            and row['offsets'] == [i*8*MIB for i in range(7)], 'object')
    require(row['cipher_id'] == 1 and row['max_read'] == 8*MIB
            and row['eligible'] == 7 and row['blocked'] == 0 and row['min_credit'] > 0,
            'service')
    end = row['duration_ns']
    require(all(len(s) == 7 for s in (sub, recv, sink))
            and all(type(t) is int for t in sub + recv + sink + [end])
            and min(gaps(sub)+gaps(sorted(recv))+gaps(sink)) > 0 and end >= sink[-1],
            'clock')
    require(all(a < b < c for a,b,c in zip(sub, recv, sink)), 'lifetime')
    order = sorted(range(7), key=recv.__getitem__)
    require(order[-1] == 6, 'tail')
    depth = prev = 0
    occupancy = [0, 0, 0]
    for now, delta in sorted([(t, 1) for t in sub] + [(t, -1) for t in recv]):
        require(now > prev, 'ambiguous order')
        occupancy[depth] += now-prev
        depth += delta
        require(0 <= depth <= 2, 'depth')
        prev = now
    require(depth == 0, 'unclosed request')
    occupancy[0] += end-prev
    intervals = gaps(sink)
    margin = min(intervals[2:6:2])-max(intervals[1:6:2])
    amounts = [0]+[sum(SHAPE[:i]) for i in range(1,8)]
    return dict(id=row['id'], window_B=row['window_B'], max_depth=2 if occupancy[2] else 1,
                outstanding_ns=occupancy, recv_order=[i+1 for i in order],
                recv_gaps_ns=gaps(sorted(recv)), sink_gaps_ns=intervals,
                margin_ns=margin, alternating_after_start=margin > 0,
                max_gap_ns=max(intervals), duration_ns=end,
                min_MiB_s={str(w):minimum([0]+sink, amounts, sink[-1], w*NS)
                           for w in (1,5)},
                mean_MiB_s=round(SIZE*NS/MIB/end, 4))


def series(rows, order, name):
    require([r['id'] for r in rows] == [f'{name}-{i}' for i in range(len(order))]
            and [r['window_B'] for r in rows] == order
            and len({r['trace_sha256'] for r in rows}) == len(order), 'sequence')
    observations = list(map(reader, rows))
    groups = {}
    for d in (1, 2):
        part = [r for r in observations if r['max_depth'] == d]
        groups[str(d)] = summarize(part, 'sink_gaps_ns') if part else None
    return dict(rows=observations, by_depth=groups)


def budget(source):
    """Sensitivity only. Repeat historical count density, without the 25% reserve."""
    require(sha256(source).hexdigest() == F25, 'F2.5 source')
    records = json.loads(source)['per_id']
    require(len(records) == 28, 'historical set')
    limits = {'events':524288, 'polls':65536}
    result = {}
    for model in ('gso16','gso4','plain','dense'):
        rows = [r['modes'][model] for r in records.values()]
        report = {}
        for length in (4_000_000_000, 2**32+MIB, 8*1024*MIB):
            projected = [{k:(r[k]*length + SIZE-1)//SIZE for k in limits} for r in rows]
            report[str(length)] = dict(
                bounds={k:[min(r[k] for r in projected),max(r[k] for r in projected)]
                        for k in limits},
                fits=sum(all(r[k] <= cap for k,cap in limits.items()) for r in projected))
        result[model] = report
    return dict(origin='sensitivity', upper_cap_per_port=limits,
                source_bytes=SIZE, profiles=28, scenarios=result)


def replay(folder):
    raw = json.loads((folder/'guest.json').read_bytes())
    require(raw['origin']=='qemu-arm926' and raw['source_p1']==
            'a9cf1df48ca2af6a825d6978c428bae9782f5e3a16b74cbb183eabb4be098b21', 'P4')
    initial = series(raw['w1'], EXPLORATION, 'w1')
    test = series(raw['w2'], CHECK, 'w2')
    matched = all((r['max_depth'], r['alternating_after_start']) ==
                  ((2, True) if size == 0 else (1, False))
                  for size,r in zip(CHECK, test['rows'], strict=True))
    root = folder.parent
    return dict(schema='eth06-depth-v1', fit_allowed=False, physical_verdict=None,
                historical_sink=history(root/'read-pairs-v1')['all']['sink'],
                guest_exploration=initial, guest_check=test, expected_pattern=matched,
                capacity=budget((root/'f25-v2/history.json').read_bytes()))


if __name__ == '__main__':
    dest = Path(sys.argv[1])
    require(replay(dest) == json.loads((dest/'results.json').read_bytes()), 'mismatch')
    print('PASS eth06-depth-v1')
