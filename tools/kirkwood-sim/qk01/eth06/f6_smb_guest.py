# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the encrypted P4 guest GETs by offset. No ARM-to-H3 timing model.

From qk01: python3 -B -m eth06.f6_smb_guest PATH_TO_SMB_EXTRACT
"""
import json
from pathlib import Path
import sys

from .sustained import MIB, NS, depth, require, review84
from .t0_85.evidence import read

PIN = '4a8f17211c91fdadbf1a0acf01707d7eb59d741ba957cfc2409e44cc50a5f3cb'
ORDER = (8192, 960, 1920, 1024, 2048)


def window(item):
    """Client timestamps are offsets from GET begin. Receives can reorder."""
    cap = item['cap_KiB'] * 1024
    rows = item['rows']
    sizes = [min(cap, depth.SIZE-p) for p in range(0, depth.SIZE, cap)]
    require(item['single_tree'] and item['digest'] == depth.ZERO and
            item['cipher_id'] == 1 and item['daemon'] == '/usr/sbin/smbd' and
            item['submit_lengths_B'] == sizes and cap == item['max_read_B'] and
            len(rows) == len(sizes), 'GET geometry')
    end = item['duration_ns']
    submitted, received, sinks = zip(*rows, strict=True)
    require(all(type(t) is int for row in rows for t in row) and
            all(0 < s <= r <= w <= end for s, r, w in rows) and
            all(a < b for seq in (submitted, sinks) for a, b in zip(seq, seq[1:])),
            'submission or delivery order')
    # Outstanding from successful submit return until receive callback return.
    # Keep whole requests, including one that may cross 16 MiB and a short tail.
    inflight = [[b for (s, r, _), b in zip(rows, sizes) if s <= t < r]
                for t in submitted]
    times = (0, *sinks)
    gaps = [b-a for a, b in zip(times, (*sinks, end))]
    totals = [min(depth.SIZE, j*cap) for j in range(len(times))]
    delayed = [max(received[:i+1])-r for i, r in enumerate(received)]
    return dict(id=item['id'], cap_KiB=item['cap_KiB'], client_buffer_B=item['client_buffer_B'],
                max_read_B=item['max_read_B'], reads=len(rows), final_B=sizes[-1],
                peak_reads=max(map(len, inflight)), peak_B=max(map(sum, inflight)),
                duration_ns=end, first_sink_ns=sinks[0], max_between_sinks_ns=max(gaps[1:-1]),
                max_gap_ns=max(gaps), pauses_ge_500ms=sum(n >= NS//2 for n in gaps),
                callbacks_before_predecessor=sum(n > 0 for n in delayed),
                longest_predecessor_wait_ns=max(delayed), **review84.windows(times, totals, end))


def replay(data):
    require(data['origin'] == 'guest ARM926 QEMU' and data['restored']
            and not data['fit_allowed'] and len(data['results']) == 2*len(ORDER), 'session')
    runs = []
    for i, (k, item) in enumerate(zip(ORDER+ORDER[::-1], data['results'], strict=True)):
        require(item['id'] == f'g1-{i}' and item['cap_KiB'] == k and
                item['client_buffer_B'] == (0 if i < len(ORDER) else k*1024) and
                item['guest_edges']['cap'] == k and item['config'] == item['guest_edges']['config'],
                'arm drift')
        runs.append(window(item))
    return dict(schema='eth06-f6-smb-guest-v1', fit_allowed=False, promotion=False,
                scope='One ARM926 boot. Stock smbd. Synthetic RAID on RAM. No S1 or CESA timing.',
                metric='Linux client GET begin, ordered sink completions, GET end, monotonic ns.',
                runs=runs)


def run(path):
    return dict(replay(json.loads(read(Path(path), PIN))), extract_sha256=PIN)


if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1]), indent=2, sort_keys=True, allow_nan=False))
