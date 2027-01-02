# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline two healthy rotational copies only. Cross-check against the archived C harness."""
import hashlib
import json
from pathlib import Path
from diagv3.hdd.next.replay import run

ARCHIVE = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/diag-v3-storage/next-v1/next.json'
PIN = '23040e7362db969b975bd8dad0ff95de715dcefd0d6143bc0dfc42b2bb2dacd9'


class Pair:
    def reset(self, threshold, *unused):
        self.threshold = threshold * 2
        self.start = [None, None]
        self.next = [0, 0]
        self.pending = [0, 0]
        self.head = [0, 0]

    def choose(self, pos):
        n = self.pending.copy()
        seq = None
        for d in (0, 1):
            if pos in (self.next[d], self.head[d]):
                if not (self.threshold and self.start[d] is not None and
                        self.next[d] > self.threshold and self.next[d]-self.start[d] >= self.threshold):
                    return d
                n[d] += 1
                seq = d
        if not min(n):
            return n.index(0)
        if seq is not None:
            return seq
        return min((0, 1), key=lambda d: abs(pos-self.head[d]))

    def issue(self, pos, sectors, rr, skip=-1):
        assert skip == -1
        d = (pos // (2*rr)) % 2 if rr else self.choose(pos)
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
