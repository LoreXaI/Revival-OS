# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed-order native GE0 series. The unit of contrast is a complete block.

The sender is GE0 for TX and the peer for RX. DSACKs are observed at
the sender; out-of-order counters are observed at the receiver. Neither
identifies a packet or its loss mechanism. The two streams share one
outer guard bracket, so their CPU cost must not be added twice.
"""
import json
from pathlib import Path
from statistics import median
import sys

from .geometry import hypothesis
from .analysis import require

ORDERS = ('ABDC', 'BCAD', 'CDBA', 'DACB')
CONTRASTS = ('B-A', 'B-C', 'C-A', 'C-D', 'D-A')
COUNTERS = ('bytes_acked', 'total_retrans', 'bytes_retrans',
            'data_segs_out', 'dsack_dups', 'total_rto', 'peer_ooo')
MIB = 1 << 20


def count(value):
    require(type(value) is int and value >= 0, 'nonnegative integer')
    return value


def window(row):
    flows = row['flows']
    arm = row['arm']
    require(len(flows) == (2 if arm == 'B' else 1), 'flow count')
    total = dict.fromkeys(COUNTERS, 0)
    geometry = []
    for flow in flows:
        require(set(flow) == set(COUNTERS), 'socket fields')
        for k in total:
            total[k] += count(flow[k])
        require(flow['bytes_acked'] == (32 if arm == 'C' else 16)*MIB,
                'acknowledged size')
        n = flow['total_retrans']
        require(n < flow['data_segs_out'] and n <= flow['bytes_retrans'] <= 1448*n,
                'sender accounting')
        # Reuse the two F5 hypotheses per socket. Do not mix in reserve scores.
        size = flow['bytes_acked']
        continuous = hypothesis(size, 1448)['segments']
        burst = (size // 65536) * hypothesis(65536, 1448)['segments']
        sent = flow['data_segs_out']
        geometry.append(dict(continuous=continuous, burst=burst,
                             segments_per_ack_MiB=n*MIB/size,
                             sent_minus_continuous=sent-continuous,
                             sent_minus_burst=sent-burst,
                             net_minus_burst=sent-n-burst))
    busy, ticks = count(row['busy_ticks']), count(row['all_ticks'])
    require(0 < ticks and busy <= ticks, 'one GE0 CPU bracket')
    size = total['bytes_acked'] // MIB
    return dict(total, by_socket=geometry, segments_per_ack_MiB=total['total_retrans']/size,
                segments_per_10000=10000*total['total_retrans']/total['data_segs_out'],
                cpu_ns_per_MiB=busy*10_000_000/size,
                irq_per_MiB=count(row['ge0_irq'])/size)


def series(blocks):
    require(len(blocks) == len(ORDERS), 'incomplete series')
    seen = set()
    rows = {'TX': [], 'RX': []}
    for n, (block, order) in enumerate(zip(blocks, ORDERS), 1):
        digest = block['manifest_sha256']
        require(len(digest) == 64 and all(c in '0123456789abcdef' for c in digest)
                and digest not in seen, 'manifest')
        seen.add(digest)
        require(count(block['block']) == n and block['fit_allowed'] is False,
                'block or fit')
        directions = ('TX', 'RX') if n % 2 else ('RX', 'TX')
        require(len(block['windows']) == 8, 'window count')
        for j, direction in enumerate(directions):
            samples = {}
            pattern = order if direction == 'TX' else order[::-1]
            for i, arm in enumerate(pattern):
                row = block['windows'][4*j+i]
                require(row['direction'] == direction and row['arm'] == arm and
                        count(row['slot']) == i+1, 'order')
                samples[arm] = window(row)
            rows[direction].append(samples)
    paired = {}
    for direction, sets in rows.items():
        paired[direction] = {}
        for key in CONTRASTS:
            a, b = key.split('-')
            metrics = {}
            for field in ('segments_per_ack_MiB', 'segments_per_10000',
                          'cpu_ns_per_MiB', 'irq_per_MiB'):
                delta = [s[a][field] - s[b][field] for s in sets]
                metrics[field] = dict(deltas=delta, median=median(delta),
                                      minimum=min(delta), maximum=max(delta),
                                      positive=sum(x > 0 for x in delta),
                                      negative=sum(x < 0 for x in delta),
                                      ties=delta.count(0))
            paired[direction][key] = metrics
    return dict(schema='eth06-repeats-review-v1', fit_allowed=False,
                promotion=False, exploratory=True, rows=rows, paired=paired)


if __name__ == '__main__':
    print(json.dumps(series(json.loads(Path(sys.argv[1]).read_text())),
                     sort_keys=True, indent=2, allow_nan=False))
