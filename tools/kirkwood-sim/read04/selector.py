# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline two healthy rotational copies only. Cross-check against the archived C harness."""
import hashlib
import json
from pathlib import Path
from diagv3.hdd.next.replay import run

ARCHIVE = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/diag-v3-storage/next-v1/next.json'
PIN = '23040e7362db969b975bd8dad0ff95de715dcefd0d6143bc0dfc42b2bb2dacd9'


def choose(x, nxt, head, pending, threshold=0, start=None):
    """Member and R1BIO_FailFast on a pair of readable HDDs. Ties take first."""
    seq = idle = None
    for d in (0, 1):
        if x in (nxt[d],head[d]):
            if not (threshold and start[d] is not None and
                    nxt[d] > threshold and nxt[d]-start[d] >= threshold):
                return d, bool(d)
            seq = d  # Linux adds one to pending here, so d cannot be idle.
        elif not pending[d] and idle is None:
            idle = d
    if idle is not None:
        return idle, True
    if seq is not None:
        return seq, True
    return min((0,1),key=lambda d:abs(head[d]-x)), True


class Pair:
    def reset(self, threshold, *unused):
        self.threshold = threshold * 2
        self.start = [None, None]
        self.next = [0, 0]
        self.pending = [0, 0]
        self.head = [0, 0]

    def issue(self, pos, sectors, rr, skip=-1):
        assert skip == -1
        d = (pos // (2*rr)) % 2 if rr else choose(
            pos,self.next,self.head,self.pending,self.threshold,self.start)[0]
        self.pending[d] += 1
        if self.next[d] != pos:
            self.start[d] = pos
        self.next[d] = pos + sectors
        return d

    def done(self, d, end):
        self.head[d] = end
        self.pending[d] -= 1
        assert self.pending[d] >= 0
        return self.pending[d]


def replay():
    raw = ARCHIVE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PIN
    src = json.loads(raw)
    checks = {}
    for key in ('512-16640-128-0-80-10', '512-0-128-0-80-10', '8192-0-128-0-80-10', '8192-0-128-0-40-10',
                '512-16640-128-3072-80-10','512-16640-512-0-80-10'):
        budget, start, cmd, gap, speed, cost = map(int, key.split('-'))
        rows = {}
        for label, mode, size in [('native','native',4096),('next4096','next',4096),
                                  ('rr4096','rr',4096),('next256','next',256),
                                  ('rr256','rr',256),('inter','inter',4096)]:
            row = run(Pair(), mode, budget, cost, (80,speed), size, start=start, cmd=cmd, gap=gap)
            assert row == src['cases'][key][label], (key,label,row,src['cases'][key][label])
            rows[label] = row
        checks[key] = rows
    return dict(sha256=PIN, columns=src['columns'], key=src['key'], cases=checks)
