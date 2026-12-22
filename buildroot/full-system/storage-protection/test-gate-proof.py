#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Publisher and recovery checks, without installing or starting a service.

Use JSON_PREFIX=<Jansson prefix> python3 -B test-gate-proof.py.
Cross build with CC, CFLAGS='-static -D_FILE_OFFSET_BITS=64' and
RUNNER='qemu-arm -cpu arm926'. All paths, mount and device data are fixtures.
"""
import fcntl
import json
import os
from pathlib import Path
import runpy
import shlex
import signal
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
transaction = runpy.run_path(str(HERE/'test-gate-transaction.py'))


def build(path):
    cc = shlex.split(os.environ.get('CC', 'cc'))
    flags = shlex.split(os.environ.get('CFLAGS', ''))
    prefix = Path(os.environ['JSON_PREFIX']).resolve()
    (path/'fault.c').write_text(transaction['FAULT'])
    sp.run(cc + ['-std=c11', '-O2', '-Werror', '-Wall', '-Wextra'] + flags +
           ['-DSYS01_TEST', '-I'+str(prefix/'include'), HERE/'storage-protection.c',
            path/'fault.c', prefix/'lib/libjansson.a', '-Wl,--wrap=rename',
            '-o', path/'evaluator'], check=True)
    return shlex.split(os.environ.get('RUNNER', '')) + [str(path/'evaluator')]


class Lab(transaction['Case']):
    def __init__(self, path, command):
        super().__init__(path, {'current': command})
        self.proof = self.r/'gate-proof'

    def crash(self, phase, action='evaluate'):
        result = sp.run(self.argv(action), timeout=8,
                        env=dict(os.environ, SYS01_CRASH=phase))
        assert result.returncode == 86, (phase, result)
        assert self.pending.exists() == (phase != 'dequeue')

    def check(self, prior=(0, (0,)*5), bits=None):
        data = self.proof.read_bytes()
        st = self.proof.lstat()
        assert st.st_uid == os.geteuid() and st.st_nlink == 1
        assert st.st_mode & 0o7777 == 0o644 and not self.proof.is_symlink()
        assert data.startswith(b'v1 ') and len(data) <= 173
        values = list(map(int, data.split()[1:]))
        assert data == ('v1 '+' '.join(map(str, values))+'\n').encode()
        rev, inode, stamp = values[:3]
        flags, last = values[3:8], values[8:]
        assert len(last) == 5 and all(x in (0, 1) for x in flags)
        assert rev > prior[0] and inode == self.gate.stat().st_ino
        assert self.gate.read_bytes() == ('v1 '+' '.join(map(str, values[2:8]))+'\n').encode()
        h = self.read('history')
        assert h['gate_proof'] == data.decode() and h['evaluated_id'] == rev
        assert h['gate_inode'] == inode and h['receipts'][-1]['id'] == rev
        assert h['receipts'][-1]['gate_published'] is True
        assert stamp >= 0 and last == [rev if flag else x for flag, x in zip(flags, prior[1])]
        if bits is not None:
            assert flags == bits, values
        return rev, last


def eviction(f):
    f.send(100, 28)
    initial = f.check(bits=[0]*5)
    gate = f.gate.read_bytes()
    f.call('evaluate')
    current = f.check(initial)
    assert f.gate.read_bytes() == gate
    f.mount.write_bytes(b'')
    f.call('evaluate')
    stop = f.check(current, [1, 1, 1, 0, 0])
    f.mount.write_bytes(f.original_mount)
    f.call('evaluate')
    state = f.check(stop, [1, 0, 0, 0, 0])
    f.at(130)
    for _ in range(34):
        f.call('evaluate')
        state = f.check(state, [0]*5)
    assert stop[0] < f.read('history')['receipts'][0]['id']
    assert state[1][1:3] == [stop[0]]*2 and state[1][3:] == [0, 0]


def restart(f, phase):
    f.send(100, 28)
    previous = f.check()
    old = f.proof.read_bytes()
    f.mount.write_bytes(b'')
    f.crash(phase)
    if phase in ('gate', 'history'):
        assert f.proof.read_bytes() == old
    f.mount.write_bytes(f.original_mount)
    f.at(101)
    inode = f.gate.stat().st_ino
    handle = f.proof.stat().st_ino
    f.call('drain')
    veto = f.check(previous, [1, 1, 1, 0, 0])
    assert f.gate.stat().st_ino == inode and not f.pending.exists()
    assert f.gate.read_bytes() == b'v1 100 1 1 1 0 0\n'
    assert (handle == f.proof.stat().st_ino) == (phase in ('proof', 'dequeue'))
    f.call('evaluate')
    after = f.check(veto, [1, 0, 0, 0, 0])
    assert after[1][2] == veto[0] > previous[0]


def torn(f):
    f.send(100, 28)
    previous = f.check()
    old = f.proof.read_bytes()
    f.mount.write_bytes(b'')
    f.crash('gate')
    expected = f.prepared.read_bytes()
    f.mount.write_bytes(f.original_mount)
    f.crash('history', 'drain')
    assert f.history.read_bytes() == expected
    f.invoke('drain', fail='gate-proof')
    assert f.pending.exists() and f.proof.read_bytes() == old
    f.crash('proof', 'drain')
    visible = f.check(previous)
    # First retry enqueues a clean input immediately behind the blocked head.
    f.call('evaluate')
    final = f.check(visible, [1, 0, 0, 0, 0])
    assert final[1][2] == visible[0] and len(f.read('history')['receipts']) == 3


def abandon(f):
    f.send(100, 28)
    prior = f.check()
    old = f.proof.read_bytes()
    f.mount.write_bytes(b'')
    f.crash('prepared')
    f.mount.write_bytes(f.original_mount)
    f.crash('history', 'drain')
    f.call('drain')
    assert (f.r/'overflow').exists()
    assert f.proof.read_bytes() == old
    assert f.read('history')['gate_proof'] == old.decode()
    f.send(101, 28)
    assert not (f.r/'overflow').exists()
    assert f.check(prior)[1][1:3] == [0, 0]


def corrupt(f, phase):
    f.send(100, 28)
    old = f.check()
    f.mount.write_bytes(b'')
    f.crash(phase)
    h = f.prepared if phase == 'gate' else f.history
    valid = h.read_bytes()
    for key in ('gate_proof', 'proof_base', 'gate_inode'):
        doc = json.loads(valid)
        del doc[key]
        h.write_text(json.dumps(doc))
        f.call('drain', rc=1)
        assert f.pending.exists()
    # A missing watermark for a published stop cannot authorize dequeue.
    doc = json.loads(valid)
    tokens = doc['gate_proof'].split()
    tokens[-3] = '0'
    doc['gate_proof'] = ' '.join(tokens)+'\n'
    h.write_text(json.dumps(doc))
    f.call('drain', rc=1)
    h.write_bytes(valid)
    live = f.proof.read_bytes()
    for bad in (None, live[:-1], live+b'\0', live.replace(b' ', b'  ', 1)):
        if bad is None:
            f.proof.unlink()
        else:
            f.proof.write_bytes(bad)
            f.proof.chmod(0o644)
        f.call('drain', rc=1)
        assert f.pending.exists()
    f.proof.write_bytes(live)
    f.call('drain')
    f.check(old, [1, 1, 1, 0, 0])


def malformed(f):
    f.send(100, 28)
    old = f.check()
    data = f.proof.read_bytes()
    f.proof.chmod(0o600)
    f.call('evaluate', rc=1)
    assert f.pending.exists()
    f.proof.chmod(0o644)
    link = f.r/'extra'
    os.link(f.proof, link)
    f.call('drain', rc=1)
    f.proof.unlink()
    f.proof.symlink_to(link)
    f.call('drain', rc=1)
    f.proof.unlink()
    link.rename(f.proof)
    assert f.proof.read_bytes() == data
    f.call('drain')
    f.check(old)


def changed_disk(f):
    f.send(100)
    before = f.check()
    proof = f.proof.read_bytes()
    with f.pause(160) as p:
        f.write('sys/class/block/sdb/diskseq', '90\n')
        p.send_signal(signal.SIGCONT)
        assert p.wait(timeout=8) == 1
    assert f.proof.read_bytes() == proof and f.pending.exists()
    f.call('drain')
    assert not f.shutdown() and not f.check(before)[1][-1]


def shutdown(f):
    f.send(100)
    old = f.check()
    f.send(160)
    stop = f.check(old)
    assert f.shutdown() and stop[1][-1] == stop[0]
    f.send(161, 28)
    assert not f.shutdown() and f.check(stop)[1][-1] == stop[0]


def superseded(f):
    f.send(99, 28)
    old = f.check()
    with (f.r/'evaluate.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        f.send(100, rc=75)
        f.send(160, rc=75)
        f.send(161, 28, rc=75)
    f.call('drain')
    rows = f.complete([99, 100, 160, 161])
    assert not rows[2]['current'] and rows[2]['reason'] == 'protective-shutdown'
    assert f.check(old)[1][-1] == 0


def capacity(f):
    f.send(100, 28)
    old = f.check()
    path = 'run/revival-storage-events/protection-capacity'
    f.write(path, '90 100 99\n')
    f.call('evaluate')
    stop = f.check(old)
    assert stop[1][3] == stop[0]
    f.write(path, '89 100 99\n')
    f.call('evaluate')
    assert f.check(stop)[1][3] == stop[0]


def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory() as d:
        parent = Path(d)
        cmd = build(parent)
        cases = [(func, ()) for func in (eviction, torn, abandon, malformed,
                                         changed_disk, shutdown, superseded, capacity)]
        cases += [(restart, (x,)) for x in ('gate', 'history', 'proof', 'dequeue')]
        cases += [(corrupt, (x,)) for x in ('gate', 'history', 'proof')]
        for i, (func, args) in enumerate(cases):
            fixture = parent/str(i)
            fixture.mkdir()
            func(Lab(fixture, cmd), *args)
            print('PASS', func.__name__, *args)


if __name__ == '__main__':
    main()
