#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the limits of waiting for pending. No new admission path.

Use the same environment as test-gate-transaction.py. The clock, volume
and queue are fixtures. The schedule gives event order, not elapsed times.
"""
import fcntl
import json
from pathlib import Path
import runpy
import tempfile

source = Path(__file__).resolve().parents[1]
tx = runpy.run_path(str(source / 'test-gate-transaction.py'))
proof = runpy.run_path(str(source / 'test-gate-proof.py'))


class Fixture(tx['Case']):
    check = proof['Lab'].check

    def __init__(self, path, commands):
        super().__init__(path, commands)
        self.proof = self.r / 'gate-proof'


def scenario(f, name):
    f.send(100, 28)
    f.readers(tx['OPEN'])
    start = f.check(bits=[0]*5)
    before = f.proof.read_bytes()
    overflow = f.r / 'overflow'
    with (f.r / 'evaluate.lock').open('w') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        f.invoke('evaluate', rc=75)
        request, = f.read('pending')
        assert request['submit'] is False
        assert request['id'] > start[0] and not overflow.exists()
        assert f.proof.read_bytes() == before and f.gate.read_text() == 'v1 100 0 0 0 0 0\n'
        assert f.read('history')['evaluated_id'] == start[0]
        f.blocked()
        if name in ('volume_lost', 'transient', 'published_stop'):
            f.mount.write_bytes(b'')
            if name == 'transient':
                f.mount.write_bytes(f.original_mount)
        if name == 'overflow':
            for _ in range(31):
                f.send(100, 28, rc=75)
            f.send(100, 28, rc=77)
            assert overflow.exists() and len(f.read('pending')) == 32
            f.blocked()
    f.invoke('drain')
    if name == 'overflow':
        assert overflow.exists() and not f.pending.exists()
        f.readers(tx['STOP'], 0)
        f.send(101, 28)
    prior = start
    if name == 'published_stop':
        f.readers(tx['STOP'])
        stop = f.check(start, [1, 1, 1, 0, 0])
        f.mount.write_bytes(f.original_mount)
        # The P2P bit stays set until the hysteresis period has elapsed.
        f.invoke('evaluate')
        prior = f.check(stop, [1, 0, 0, 0, 0])
        f.at(130)
        f.invoke('evaluate')
        assert stop[1][1] == request['id']
    expected = tx['STOP'] if name == 'volume_lost' else tx['OPEN']
    f.readers(expected)
    assert not f.pending.exists() and not overflow.exists()
    # Read the final proof directly, even if an intermediate commit was missed.
    rev, last = f.check(prior)
    assert rev >= request['id']
    blocked = [int(x > start[0]) for x in last]
    assert blocked == ([1, 1, 1, 0, 0] if name in ('volume_lost', 'published_stop')
                       else [0]*5)
    return dict(case=name, pending_readers_denied=True, final_gate=f.gate.read_text().strip(),
                final_overflow=overflow.exists(), newer_block_by_class=blocked)


def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        parent = Path(tmp)
        commands = tx['build'](parent, None)
        for name in ('stable', 'volume_lost', 'transient', 'published_stop', 'overflow'):
            path = parent / name
            path.mkdir()
            rows.append(scenario(Fixture(path, commands), name))
    print(json.dumps(rows, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
