#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the real producer built with -DSYS01_TEST on synthetic paths.

Pass the executable as a command, e.g. /path/to/evaluator or
qemu-arm -cpu arm926 /path/to/static-evaluator. No installed service is used.
"""
import fcntl
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile


Lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'test-generation.py'))['Lab']


def invoke(f, command='evaluate', phase=None):
    env = dict(os.environ)
    for name in ('SYS01_PAUSE', 'SYS01_CRASH', 'FIXTURE_RENAME_EIO'):
        env.pop(name, None)
    if phase:
        env['SYS01_CRASH'] = phase
    rc = sp.run(f.argv(command), env=env, timeout=10).returncode
    assert rc == (86 if phase else 0), (phase, rc)


def stress(f):
    names = ('sdb', 'sdc', 'sdd', 'sde')
    f.policy(True, ' '.join(c*64 + ':55' for c in 'abcd'))
    for i, name in enumerate(names):
        f.write('sys/class/block/' + name + '/diskseq', str(40+i) + '\n')
    # One synthetic primary and seven independent saved capacity records.
    # No actual mounts or capacity syscalls, as in test-storage-protection.py.
    mount = f.path / 'proc/self/mountinfo'
    volumes = [f'/srv/revival/volumes/2e2f1e4e-9ef7-4240-aaf3-4fdb2ad359f{i}' for i in range(7)]
    mount.write_text(mount.read_text().splitlines()[0] + '\n' + ''.join(
        f'{31+i} 21 9:72 / {v} rw - ext4 /dev/md72 rw\n' for i, v in enumerate(volumes)))
    for t in range(1000, 3500, 60):
        f.at(t)
        stamp = 1 if t == 1000 else t
        text = str(stamp) + '\n' + ''.join(
            f'{40+i} {name} spinning {stamp} 64 passed good {i+1} {c*64}\n'
            for i, (name, c) in enumerate(zip(names, 'abcd')))
        # Exercise the byte limit twice, once in last_expired and once in
        # request. This is a size test, not a physical SMART frame.
        text += ' ' * (2046-len(text)) + '\n'
        assert len(text) == 2047
        f.write('run/revival-storage-health/protection-input', text)
        if t == 1060:
            old = f.read('history')
            for i, v in enumerate(volumes):
                old[v] = dict(used=98, sequence=90, mount_id=31+i, sampled=1000, space=2)
            f.write('run/revival-storage-protection/history', json.dumps(old), 0o600)
        if t == 3400:
            invoke(f, phase='gate')
            raw = (f.r / 'history.prepared').read_bytes()
            invoke(f, 'drain')
            assert raw == (f.r / 'history').read_bytes()
        else:
            invoke(f)
    h = f.read('history')
    assert all(v in h for v in volumes) and len(h['receipts']) == 32
    assert len(h['request']['input']) == len(h['last_expired']['input']) == 2047
    assert h['last_confirmed']['mode'] == 'shutdown' and h['receipts'][-1]['disks'] == 4
    size = (f.r / 'history').stat().st_size
    assert size <= 32768
    print('PASS 4 disks, 7 saved volume states, 32 receipts, 4 policy overrides, '
          '2 x 2047 ASCII, history bytes', size)


def interrupted(f, phase):
    f.send(100)
    f.write('run/revival-storage-health/protection-input', f.frame(160))
    invoke(f, phase=phase)
    f.policy(False)
    f.at(165)
    if phase == 'staging':
        assert not (f.r / 'history.prepared').exists() and (f.r / 'gate.next').exists()
    if phase in ('prepared', 'gate'):
        invoke(f, 'drain', phase='history')
    invoke(f, 'drain')
    assert not (f.r / 'gate.next').exists() and not (f.r / 'history.prepared').exists()
    assert not (f.r / 'pending').exists()
    assert (f.r / 'overflow').exists() == (phase == 'prepared')
    if phase in ('gate', 'history'):
        # The old episode is still young. Live disarm must veto its use.
        token = (f.r / 'shutdown-episode').read_text().strip()
        (f.r / 'power-reservation').write_text(token + '\n')
        f.call('authorize', token, rc=1)
        assert not (f.r / 'power-attempt').exists()
    f.send(170, temp=28)
    assert not f.shutdown()
    print('PASS disarm and resume', phase)


def queued(f, full):
    f.send(100)
    f.write('run/revival-storage-health/protection-input', f.frame(160))
    invoke(f, phase='prepared')
    with (f.r / 'evaluate.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for t in range(161, 192 if full else 162):
            f.send(t, temp=28, rc=75)
        if full:
            f.send(192, temp=28, rc=77)
    invoke(f, 'drain')
    assert (f.r / 'overflow').exists() == full
    h = f.read('history')
    assert len(h['receipts']) == (32 if full else 3)
    aborted = h['receipts'][0 if full else 1]
    assert aborted['input_uptime'] == 160 and aborted['gate_published'] is False
    assert not f.shutdown()
    f.send(193, temp=28)
    assert not (f.r / 'overflow').exists() and not f.shutdown()
    print('PASS queued resync full=', full)


def main(command):
    if not __debug__ or not command:
        raise SystemExit('python3 -B qualification/stress.py EVALUATOR_COMMAND ...')
    for phase in ('staging', 'prepared', 'gate', 'history'):
        with tempfile.TemporaryDirectory() as d:
            interrupted(Lab(d, command), phase)
    for full in (False, True):
        with tempfile.TemporaryDirectory() as d:
            queued(Lab(d, command), full)
    with tempfile.TemporaryDirectory() as d:
        stress(Lab(d, command))


if __name__ == '__main__':
    main(sys.argv[1:])
