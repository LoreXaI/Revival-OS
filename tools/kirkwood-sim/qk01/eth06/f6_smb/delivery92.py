# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce one complete Linux RAM GET after independent custody and file checks."""
import csv
from hashlib import sha256
import re

from ..sustained import MIB, NS, measure, require
from ..sustained.client_csv import HEADER
from ..sustained.depth import SIZE, ZERO

TREE = 'seq offset length tree_id'.split()


def _rows(raw, pin, header, count):
    require(len(raw) <= 65536 and sha256(raw).hexdigest() == pin, 'stream pin')
    lines = list(csv.reader(raw.decode('ascii').splitlines(), strict=True))
    require(len(lines) == count + 1 and lines[0] == header, 'frame')
    for line in lines[1:]:
        require(len(line) == len(header), 'columns')
        row = dict(zip(header, line))
        for key in header:
            if key != 'event':
                require(re.fullmatch(r'-?[0-9]{1,19}', row[key]), 'integer')
                row[key] = int(row[key])
        yield row


def project(raw, tree, *, name, trace_sha256, tree_sha256, digest, cap, window):
    """Client window zero means default. Infer depth from the callbacks."""
    require(digest == ZERO and type(cap) is int and cap in (MIB, 8*MIB)
            and type(window) is int and window in (0, cap), 'GET plan')
    sizes = [min(cap, SIZE-pos) for pos in range(0, SIZE, cap)]
    n = len(sizes)
    wire = list(_rows(tree, tree_sha256, TREE, n))
    require(0 < wire[0]['tree_id'] < 2**32-1 and
            all(r == dict(seq=j+1, offset=j*cap, length=b, tree_id=wire[0]['tree_id'])
                for j, (r, b) in enumerate(zip(wire, sizes))), 'tree')
    begin, *events, end = _rows(raw, trace_sha256, HEADER, 4*n+2)
    require(begin['event'] == 'begin' and begin['result'] == window
            and end['event'] == 'end' and begin['file_bytes'] == 0
            and begin['length'] == end['length'] == end['result'] == end['file_bytes'] == SIZE,
            'object')
    start = prev = begin['start_ns']
    for r in (begin, *events, end):
        require(0 < prev <= r['start_ns'] <= r['end_ns'] <= r['stat_ns']
                and r['status'] == 0, 'clock/status')
        prev = r['end_ns']
    pending, done = set(), set()
    sub, recv, sink, credits, serial = [], [0]*n, [], [], []
    peak = peak_bytes = 0
    eligible = False
    for r in events:
        kind, seq, off, b = (r[k] for k in ('event', 'seq', 'offset', 'length'))
        t = r['end_ns'] - start
        require(not eligible or kind == 'submit', 'eligibility')
        if kind in ('eligible', 'submit', 'recv'):
            require(r['max_read'] == cap and r['cipher_id'] == 1, 'service')
        if kind == 'eligible':
            eligible = True
            continue
        if kind == 'sink':
            seq = len(sink)+1
        require(1 <= seq <= n and off == (seq-1)*cap and b == sizes[seq-1], 'READ')
        if kind == 'submit':
            require(eligible and seq == len(sub)+1 and r['result'] == -1, 'submission')
            eligible = False
            before, after = r['credit_pre'], r['credit_post']
            require(after > 0 and before-after == b//65536, 'credits')
            credits.append(after)
            pending.add(seq)
            peak = max(peak, len(pending))
            peak_bytes = max(peak_bytes, sum(sizes[i-1] for i in pending))
            require(peak_bytes <= (window or 16*MIB), 'outstanding')
            sub.append(t)
        elif kind == 'recv':
            require(seq in pending and r['result'] == b and sub[seq-1] < t, 'callback')
            pending.remove(seq)
            done.add(seq)
            recv[seq-1] = t
        else:
            require(kind == 'sink' and seq in done and r['result'] == b
                    and r['file_bytes'] == off+b and recv[seq-1] < t, 'delivery')
            serial.append((r['start_ns']-start, t, off+b))
            sink.append(t)
    require(len(sink) == n and not pending and not eligible, 'closure')
    duration = end['end_ns']-start
    # Serial sink latency is a local write. Submission-to-callback can overlap.
    service = sorted(r-s for s, r in zip(sub, recv))
    gaps = [b-a for a,b in zip([0]+sink, sink)]
    return dict(id=name, digest=digest, trace_sha256=trace_sha256, tree_sha256=tree_sha256,
                window_B=window, max_read=cap, lengths=sizes, offsets=list(range(0,SIZE,cap)),
                cipher_id=1, eligible=n, blocked=0, min_credit=min(credits),
                submit=sub, recv=recv, sink=sink, max_depth=peak, peak_B=peak_bytes,
                duration_ns=duration, mean_MiB_s=SIZE*NS/MIB/duration,
                sink_metrics=measure(serial, SIZE), max_between_sinks_ns=max(gaps[1:]),
                gap_p99_ns=sorted(gaps)[(99*n-1)//100], tail_ns=duration-sink[-1],
                callback_p99_ns=service[(99*n-1)//100], callback_max_ns=max(service),
                fit_allowed=False)
