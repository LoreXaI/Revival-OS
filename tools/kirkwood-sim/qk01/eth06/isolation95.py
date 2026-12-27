# SPDX-License-Identifier: GPL-3.0-or-later
"""Prospective GE1 isolation check for the three remaining standalone SMB slots only.

The caller authenticates manifests, binds every frame to the same R4 boot,
ifindex and profile and reviews custody separately. Only PC monotonic timestamps
are compared here, including host request/response bounds for NAS clocks.
"""
import csv
import json
from pathlib import Path

from .supplement95 import plan, require

MIN_NS = 1_000_000_000
KEYS = ('rx_bytes', 'tx_bytes', 'rx_packets', 'tx_packets', 'rx_errors',
        'tx_errors', 'rx_dropped', 'tx_dropped', 'multicast')


def bounds(folder):
    folder = Path(folder)

    def read(name):
        return json.loads((folder/(name+'.json')).read_bytes())

    clocks = read('guard-clocks')
    roles = clocks['roles']
    require(clocks['verified'] and clocks['clock'] == 'host-monotonic-ns'
            and set(roles) == set(clocks['posts']) == {'health', 'irq'}, 'reader clocks')
    begin = min(r['first_ns'] for r in roles.values())
    end = max(r[k] for r in roles.values() for k in ('reap_ns', 'stdout_eof_ns', 'stderr_eof_ns'))
    edge = read('edge-rpc')
    census = read('census')
    require([r['side'] for r in edge] == [r['side'] for r in census] == ['before', 'after']
            and [r['pc_ns'] for r in edge] == [r['pc_ns'] for r in census], 'census clock')
    pair, worker = read('endpoint-pair'), read('worker')
    require(pair['status'] == 'complete' and not pair['partial'] and worker['verified'],
            'measurement sources')
    with (folder/'get.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    get = int(rows[0]['start_ns']), int(rows[-1]['end_ns'])
    require(rows[0]['event'] == 'begin' and rows[-1]['event'] == 'end' and get[0] < get[1], 'GET')
    stamps = [*get]
    for samples, start, stop in (
            (edge, 'begin_ns', 'pc_ns'),
            (worker['boundaries'], 'start_ns', 'end_ns'),
            *[([r[peer]['system'] for r in pair['rows']], 'send_ns', 'reply_ns')
              for peer in ('nas', 'pc')]):
        a, b = samples
        require(begin <= a[start] <= a[stop] <= get[0] < get[1] <= b[start] <= b[stop] <= end,
                'unbracketed metric')
        stamps.extend((a[start], b[stop]))
    return begin, min(stamps), max(stamps), end


def check(spec, clocks, pre_end, post_start, frames):
    """Use inner edges of the two RPCs. Do not infer the time of a packet."""
    require(spec in plan()[5:8], 'scope')
    begin, first, last, end = clocks
    require(all(type(t) is int and t > 0 for t in (*clocks, pre_end, post_start))
            and pre_end <= begin <= first < last <= end <= post_start
            and min(first-pre_end, post_start-last) >= MIN_NS, 'isolation margins')
    require(len(frames) == 6 and all(set(f) == set(KEYS) and
            all(type(n) is int and 0 <= n < 2**64 for n in f.values()) for f in frames),
            'incomplete counter trace')
    changes = []
    for left, right in zip(frames, frames[1:]):
        delta = {key: right[key]-left[key] for key in KEYS}
        require(min(delta.values()) >= 0 and not any(delta[k] for k in
                ('tx_bytes', 'tx_packets', 'rx_errors', 'tx_errors', 'rx_dropped', 'tx_dropped')),
                'GE1 custody')
        changes.append(delta)
    require(not any(changes[2].values()), 'GE1 measurement traffic')
    return dict(pre_margin_ns=first-pre_end, post_margin_ns=post_start-last,
                measurement_ns=last-first, quiet_ns=post_start-pre_end,
                intervals=changes)


def review(folder, spec, boot, outer):
    """Align the receiver snapshots with the local audit. Preserve all outer deltas."""
    report = json.loads((Path(folder)/'ge1-smb-interval.json').read_bytes())
    require(report['schema'] == 'eth06-95-s-ge1-v1' and report['admitted'] is True
            and report['boot_sha256'] == boot and report['ifindex'] == 3
            and tuple(report['counter_names']) == KEYS, 'GE1 identity')
    x, y = report['before'], report['after']
    require(0 < x['pc_begin_ns'] <= x['pc_end_ns'] < y['pc_begin_ns'] <= y['pc_end_ns'],
            'GE1 clock order')
    return check(spec, bounds(folder), x['pc_end_ns'], y['pc_begin_ns'],
                 [*outer[:2], *(dict(zip(KEYS, v['counters'], strict=True)) for v in (x, y)),
                  *outer[2:]])
