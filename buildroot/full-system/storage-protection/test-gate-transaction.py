#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Crash consistency of /run gate publication, using synthetic fixtures only.

Set JSON_PREFIX to a Jansson prefix with include/ and lib/libjansson.a.
For ARM use CC, CFLAGS='-static -D_FILE_OFFSET_BITS=64' and
RUNNER='qemu-arm -cpu arm926'. BusyBox ash always runs on the host.

Optional full run:
  python3 -B test-gate-transaction.py --legacy-dir OLD --sd1-tree TREE --sd1 BINARY
OLD is buildroot/full-system/storage-protection from ab2001cc.
TREE and BINARY are standalone standby_diagnostic fixture inputs as described
at 1bd7231 in qk01/eth06/observer/standby_diagnostic/README.md. They are
only needed for SD1, never installed or run on a device. Optionally add
-DSTORAGE_BARRIER to CPPFLAGS for its build and pass --sd1-barrier here.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import select
import shlex
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
Lab = runpy.run_path(str(HERE/'test-generation.py'))['Lab']
LEGACY = {
    'storage-protection.c': '219eebc040f6a2e4058c6df4985635e5fda5cb01dc7366d8e8892529ed9c4d75',
    'generation.h': 'bf9f7729ab5c133e33e1c43655e228b68c5a7ce0f6aad1a8f57c91b7a4892d63',
}
RUN = '/run/revival-storage-protection'
PHASES = ('prepared', 'gate', 'history', 'proof', 'dequeue')
OPEN = '0 0 0 0 0'
STOP = '1 1 1 0 0'
PAUSED = '1 0 0 0 0'
# Same final-rename fault as the SD1 counterexample. No preload or clocks
# inside the producer. Production compilation never links the wrapper.
FAULT = r"""
#include <errno.h>
#include <stdlib.h>
#include <string.h>
int __real_rename(const char *, const char *);
int __wrap_rename(const char *from, const char *to)
{
    const char *path = getenv("FIXTURE_RENAME_EIO");
    if (path && !strcmp(to, path)) {
        errno = EIO;
        return -1;
    }
    return __real_rename(from, to);
}
"""


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(tmp, old):
    compiler = shlex.split(os.environ.get('CC', 'cc'))
    flags = shlex.split(os.environ.get('CFLAGS', ''))
    cc = compiler + ['-std=c11', '-O2', '-Werror', '-Wall', '-Wextra'] + flags
    runner = shlex.split(os.environ.get('RUNNER', ''))
    prefix = Path(os.environ['JSON_PREFIX']).resolve()
    (tmp/'fault.c').write_text(FAULT)
    commands = {}
    if old:
        assert all(digest(old/k) == v for k,v in LEGACY.items()), 'wrong legacy build'
    for name, src in [('current', HERE), ('old', old)]:
        if src:
            sp.run(cc + ['-DSYS01_TEST', '-I'+str(prefix/'include'), src/'storage-protection.c',
                         tmp/'fault.c', prefix/'lib/libjansson.a', '-Wl,--wrap=rename',
                         '-o', tmp/name], check=True)
            commands[name] = runner + [str(tmp/name)]

    # Run production readers with only the path, the synthetic uptime and
    # expected owner remapped. Mode and nlink tests remain effective.
    code = (HERE/'admission.h').read_text().replace(RUN, RUN[1:])
    assert 'status.st_uid==0' in code and 'clock_gettime(CLOCK_BOOTTIME,&uptime)' in code
    code = code.replace('status.st_uid==0', 'status.st_uid==geteuid()')
    code = code.replace('status.st_gid==0', 'status.st_gid==getegid()')
    code = code.replace('s.st_uid==0', 's.st_uid==geteuid()').replace('s.st_gid==0','s.st_gid==getegid()')
    code = code.replace('clock_gettime(CLOCK_BOOTTIME,&uptime)', 'fixture_clock(&uptime)')
    code = """#define _GNU_SOURCE
#include <time.h>
#include <stdlib.h>
#include <stdio.h>
static int fixture_clock(struct timespec *t) {
    if (getenv("FIXTURE_READER_WAIT")) {
        puts("ready");
        fflush(stdout);
        if (getchar() != 'g') exit(98);
    }
    t->tv_sec = atol(getenv("FIXTURE_NOW"));
    return 0;
}
""" + code + '\nint main(void) { return revival_acquisition_blocked() ? 1 : 0; }\n'
    sp.run(cc + ['-x', 'c', '-', '-o', tmp/'native'], input=code, text=True, check=True)
    commands['native'] = runner + [str(tmp/'native')]
    shell = (HERE/'storage-protection.sh').read_text().replace(RUN, RUN[1:])
    shell = shell.replace('/proc/uptime', 'proc/uptime')
    assert shell.count('prefix=0:0:1:644') == 1
    shell = shell.replace('prefix=0:0:1:644', f'prefix={os.geteuid()}:{os.getegid()}:1:644')
    commands['guard'] = ['busybox', 'sh', '-c', shell + """
storage_guard || exit 99
echo "$protect_p2p $protect_index $protect_maintenance $protect_capacity $protect_shutdown $protect_fresh"
"""]
    cut = "IFS=' ' read -r uptime"
    assert commands['guard'][-1].count(cut) == 1
    commands['ash-wait'] = commands['guard'][:-1] + [
        commands['guard'][-1].replace(cut, 'echo ready; read -r go || exit 98; '+cut)]
    return commands


class Case(Lab):
    def __init__(self, path, commands):
        super().__init__(path, commands['current'])
        self.commands = commands
        self.gate = self.r/'gate'
        self.prepared = self.r/'history.prepared'
        self.pending = self.r/'pending'
        self.history = self.r/'history'
        self.mount = path/'proc/self/mountinfo'
        self.original_mount = self.mount.read_bytes()
        self.write('sys/class/block/md72/md/degraded', '0\n')

    def invoke(self, action='evaluate', *, crash='', fail='', legacy=False, rc=0):
        env = dict(os.environ)
        for key in ('SYS01_PAUSE', 'SYS01_CRASH', 'FIXTURE_RENAME_EIO'):
            env.pop(key, None)
        if crash:
            assert crash in PHASES+('staging',) and not legacy
            env['SYS01_CRASH'] = crash
            rc = 86
        if fail:
            env['FIXTURE_RENAME_EIO'] = str(self.r/fail)
            rc = 1
        cmd = self.commands['old' if legacy else 'current']
        result = sp.run(cmd+[action, '--fixture', self.path], env=env, timeout=8, umask=0o077)
        assert result.returncode == rc, (action, crash, fail, result.returncode, rc)

    def readers(self, flags, fresh=1):
        output = sp.check_output(self.commands['guard'], cwd=self.path, text=True, timeout=4)
        assert output.strip() == f'{flags} {fresh}', (flags, fresh, output)
        now = (self.path/'proc/uptime').read_text().split('.')[0]
        result = sp.run(self.commands['native'], cwd=self.path, timeout=4,
                        env=dict(os.environ, FIXTURE_NOW=now))
        assert result.returncode == int(flags[0]), (flags, result)

    def unverifiable(self):
        # A legacy producer can still publish gate v1. Without a matching
        # proof the new readers must deny the request, even with clear bits.
        shell = sp.run(self.commands['guard'], cwd=self.path, capture_output=True, timeout=4)
        assert shell.returncode == 99 and not shell.stdout
        env = dict(os.environ, FIXTURE_NOW='3210')
        assert sp.run(self.commands['native'], cwd=self.path, env=env, timeout=4).returncode == 1

    def blocked(self):
        assert self.pending.is_file()
        self.readers(STOP, 0)

    def committed(self, stamp, flags):
        assert not self.pending.exists() and not self.prepared.exists()
        assert not (self.r/'gate.next').exists() and not (self.r/'overflow').exists()
        assert self.gate.read_text() == f'v1 {stamp} {flags}\n', self.gate.read_bytes()
        for name, mode in (('gate', 0o644), ('gate-proof', 0o644), ('history', 0o600)):
            st = (self.r/name).lstat()
            assert st.st_nlink == 1 and st.st_uid == os.geteuid() and st.st_mode & 0o7777 == mode
        history = self.read('history')
        assert history['gate'] == self.gate.read_text()
        assert history['gate_inode'] == self.gate.stat().st_ino
        assert history['gate_proof'] == (self.r/'gate-proof').read_text()
        assert history['gate_proof'].startswith(
            f"v1 {history['evaluated_id']} {history['gate_inode']} {stamp} {flags} ")
        assert history['receipts'][-1]['gate_published'] is True
        assert history['receipts'][-1]['gate'] == history['gate']
        ids = [r['id'] for r in history['receipts']]
        assert ids == sorted(set(ids))
        assert history['evaluated_id'] == ids[-1] == self.read('status.json')['evaluated_generation']
        self.readers(flags)
        return history

    def snapshot(self):
        return {name: ((self.r/name).stat().st_ino, (self.r/name).read_bytes())
                for name in ('gate', 'gate-proof', 'history', 'status.json', 'pending', 'history.prepared', 'gate.next', 'overflow')
                if (self.r/name).exists()}

    def baseline(self, t=3209, legacy=False):
        self.at(t)
        self.write('run/revival-storage-health/protection-input',
                   '3205\n81 sdb standby - - passed good 1 -\n82 sdc standby - - passed good 2 -\n')
        for i, disk in enumerate(('sdb', 'sdc')):
            self.write(f'sys/class/block/{disk}/diskseq', f'{81+i}\n')
        self.invoke(legacy=legacy)
        if legacy:
            assert not (self.r/'gate-proof').exists()
            self.unverifiable()
        else:
            self.readers(OPEN)
        assert self.gate.read_text() == f'v1 {t} {OPEN}\n'
        self.at(3210)


def resample(f, t, rc=0):
    f.at(t)
    data = (f.h/'protection-input').read_text().split('\n', 1)[1]
    proc = sp.run(['sh', '-ec', 'exec 8>"$1"; shift; exec "$@"', 'sh',
            f.h/'sample.lock', *f.argv('submit')], input=f'{t}\n{data}',
           text=True, timeout=8)
    assert proc.returncode == rc, (proc, rc)


def interrupt(f, crash='', fail=''):
    f.baseline()
    old = f.history.read_bytes()
    f.mount.write_bytes(b'')
    f.invoke(crash=crash, fail=fail)
    visible = crash != 'prepared' and fail != 'gate'
    assert f.gate.read_text() == ('v1 3210 '+STOP+'\n' if visible else 'v1 3209 '+OPEN+'\n')
    if crash != 'dequeue':
        f.blocked()
    staged = crash in ('prepared', 'gate') or fail in ('gate', 'history')
    assert f.prepared.exists() == staged
    if staged:
        assert f.prepared.stat().st_mode & 0o7777 == 0o600
        assert f.history.read_bytes() == old
    desired = (f.prepared if staged else f.history).read_bytes()
    assert json.loads(desired)['gate'] == f'v1 3210 {STOP}\n'
    f.mount.write_bytes(f.original_mount)
    f.at(3211)
    with f.gate.open('rb') as previous:
        f.invoke('drain')
        assert os.fstat(previous.fileno()).st_ino == f.gate.stat().st_ino
    if visible:
        h = f.committed(3210, STOP)
        assert f.history.read_bytes() == desired
    else:
        assert not f.pending.exists() and not f.prepared.exists()
        assert not (f.r/'gate.next').exists()
        assert (f.r/'overflow').read_text() == 'sample-required\n'
        assert f.gate.read_text() == f'v1 3209 {OPEN}\n'
        f.readers(STOP, 0)
        h = f.read('history')
    last = h['receipts'][-1]
    assert last['gate_published'] is visible and last['current'] is visible
    assert last['gate'] == f'v1 3210 {STOP}\n'
    assert len(h['receipts']) == 2 and h['p2p_paused']
    settled = f.snapshot()
    f.invoke('drain')
    assert f.snapshot() == settled
    for t in (3211, 3240, 3241):
        f.at(t)
        if t == 3211 and not visible:
            resample(f, t)
        else:
            f.invoke()
        h = f.committed(t, PAUSED if t < 3241 else OPEN)
        assert h['receipts'][1] == last
        assert h['p2p_clear_since'] == 3211


def prestage(f, target=''):
    # No journal yet, no gate rename. Re-evaluate the admitted row on drain.
    f.baseline()
    state = f.snapshot()
    if target:
        f.invoke(fail=target)
    else:
        f.invoke(crash='staging')
    f.blocked()
    assert not f.prepared.exists()
    assert (f.r/'gate.next').exists() == (target != 'gate.next')
    pending, = f.read('pending')
    for key in ('gate', 'gate-proof', 'history'):
        assert f.snapshot()[key] == state[key]
    f.mount.write_bytes(b'')
    f.at(3211)
    f.invoke('drain')
    h = f.committed(3211, STOP)
    assert h['request'] == pending and len(h['receipts']) == 2


def veto_then_healthy(f):
    # The input and timestamp below are identical across all three decisions.
    # The mount state changes. A single gate snapshot cannot encode the history.
    f.baseline(3210)
    f.mount.write_bytes(b'')
    f.invoke(fail='history')
    f.blocked()
    staged = f.read('history.prepared')
    assert staged['gate_inode'] == f.gate.stat().st_ino
    f.mount.write_bytes(f.original_mount)
    f.invoke()
    h = f.committed(3210, PAUSED)
    assert h['receipts'][:-1] == staged['receipts']
    assert [r['gate'] for r in h['receipts']] == [
        f'v1 3210 {flags}\n' for flags in (OPEN, STOP, PAUSED)]
    assert all(r['gate_published'] and r['current'] for r in h['receipts'])
    assert h['request']['input'] == staged['request']['input']
    assert h['p2p_clear_since'] == 3210


def staged_collision(f, published):
    # Both files have exactly the same bytes. Only one of the renames happened.
    f.baseline(3210)
    before = f.gate.stat().st_ino
    f.invoke(crash='gate' if published else 'prepared')
    stage = f.read('history.prepared')
    assert stage['gate'] == f.gate.read_text() and stage['gate_inode'] != before
    assert (f.gate.stat().st_ino != before) == published
    f.invoke('drain')
    if published:
        assert f.committed(3210, OPEN) == stage
    else:
        f.readers(STOP, 0)
        assert not f.read('history')['receipts'][-1]['gate_published']
        assert f.gate.stat().st_ino == before
        # The mount may have disappeared while the pre-rename state was pending.
        f.mount.write_bytes(b'')
        resample(f, 3211)
        f.committed(3211, STOP)


def queued_recovery(f, published):
    f.baseline()
    f.mount.write_bytes(b'')
    f.invoke(crash='gate' if published else 'prepared')
    head, = f.read('pending')
    f.mount.write_bytes(f.original_mount)
    with (f.r/'evaluate.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        resample(f, 3211, rc=75)
        _, tail = f.read('pending')
        assert tail['submit'] and head['id'] < tail['id']
        f.blocked()
    f.invoke('drain', crash='dequeue')
    assert f.read('pending') == [tail]
    f.blocked()
    f.invoke('drain')
    h = f.committed(3211, PAUSED)
    assert len(h['receipts']) == 3
    first, last = h['receipts'][-2:]
    assert (first['id'], last['id']) == (head['id'], tail['id'])
    assert first['gate_published'] is published and first['gate'] == f'v1 3210 {STOP}\n'


def recovery_cut(f, published):
    f.baseline()
    f.mount.write_bytes(b'')
    f.invoke(crash='gate' if published else 'prepared')
    f.mount.write_bytes(f.original_mount)
    start = f.gate.stat().st_ino
    f.invoke('drain', fail='history')
    f.blocked()
    f.invoke('drain', crash='history')
    f.blocked()
    decision = f.history.read_bytes()
    f.invoke('drain')
    assert f.gate.stat().st_ino == start and f.history.read_bytes() == decision
    if published:
        f.committed(3210, STOP)
    else:
        assert not f.pending.exists() and not (f.r/'gate.next').exists()
        f.readers(STOP, 0)
        resample(f, 3211)
        f.committed(3211, PAUSED)


def replaced_gate(f):
    f.baseline()
    f.mount.write_bytes(b'')
    f.invoke(crash='gate')
    original = f.r/'saved'
    f.gate.rename(original)
    f.gate.write_bytes(original.read_bytes())
    f.gate.chmod(0o644)
    assert f.gate.stat().st_ino != original.stat().st_ino
    f.invoke('drain', rc=1)
    f.blocked()
    original.replace(f.gate)
    f.invoke('drain')
    f.committed(3210, STOP)


def reader_overlap(f, reader):
    # Overlap the last identity checks, not the action after the response.
    # The earlier proof and newly published gate no longer form a pair.
    f.baseline()
    env = dict(os.environ, FIXTURE_NOW='3210', FIXTURE_READER_WAIT='1')
    with sp.Popen(f.commands[reader], cwd=f.path, env=env, stdin=sp.PIPE,
                  stdout=sp.PIPE, text=True) as p:
        try:
            assert select.select([p.stdout], [], [], 5)[0] and p.stdout.readline() == 'ready\n'
            f.mount.write_bytes(b'')
            f.invoke(crash='gate')
            assert f.pending.exists() and f.gate.read_text() == f'v1 3210 {STOP}\n'
            output = p.communicate('go\n', timeout=5)[0]
            assert p.returncode == (99 if reader == 'ash-wait' else 1) and not output
        finally:
            if p.poll() is None:
                p.kill()
    f.blocked()
    f.invoke('drain')
    f.committed(3210, STOP)
    print('DENY', reader, 'in-flight replaced gate, new reader STOP')


def legacy_witness(f, t):
    # This counterexample must still be reproducible on the original code.
    f.baseline(t, legacy=True)
    f.mount.write_bytes(b'')
    f.invoke(legacy=True, fail='history')
    f.blocked()
    assert f.gate.read_text() == f'v1 3210 {STOP}\n'
    f.mount.write_bytes(f.original_mount)
    f.invoke('drain', legacy=True)
    assert f.gate.read_text() == f'v1 3210 {OPEN}\n'
    assert len(f.read('history')['receipts']) == 2
    f.unverifiable()


def migrate(f):
    f.baseline(legacy=True)
    original = f.read('history')
    assert 'gate' not in original
    f.mount.write_bytes(b'')
    f.invoke()
    current = f.committed(3210, STOP)
    assert current['receipts'][:-1] == original['receipts']
    f.mount.write_bytes(f.original_mount)
    f.at(3211)
    f.invoke(legacy=True)
    assert f.gate.read_text() == f'v1 3211 {PAUSED}\n'
    f.unverifiable()  # old gate, stale proof from the earlier writer
    f.at(3241)
    f.invoke()
    assert len(f.committed(3241, OPEN)['receipts']) == 4


def old_queue(f):
    f.baseline(legacy=True)
    with (f.r/'evaluate.lock').open('a') as owner:
        fcntl.flock(owner, fcntl.LOCK_EX)
        f.invoke(legacy=True, rc=75)
        f.blocked()
    pending, = f.read('pending')
    f.invoke('drain')
    assert f.committed(3210, OPEN)['evaluated_id'] == pending['id']


def contended(f):
    f.baseline()
    f.mount.write_bytes(b'')
    f.invoke(crash='gate')
    state = f.snapshot()
    for name in ('handoff.lock', 'evaluate.lock'):
        with (f.r/name).open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            f.invoke('drain', rc=75)
            f.blocked()
            assert f.snapshot() == state
    for name in ('maintenance', 'shutdown'):
        token = f.path/'run/revival-supervision'/name
        token.touch()
        f.invoke('drain', rc=76)
        f.blocked()
        assert f.snapshot() == state
        token.unlink()
    f.mount.write_bytes(f.original_mount)
    f.invoke('drain')
    f.committed(3210, STOP)


def corrupt(f, kind):
    f.baseline()
    f.mount.write_bytes(b'')
    f.invoke(crash='gate')
    valid = f.prepared.read_bytes()
    obj = json.loads(valid)
    if kind == 'id':
        obj['evaluated_id'] += 1
    elif kind == 'receipt':
        obj['receipts'][-1]['id'] -= 1
    elif kind == 'sample-time':
        obj['receipts'][-1]['evaluated'] -= 1
    elif kind == 'mode-status':
        obj['receipts'][-1]['mode'] = 'mismatch'
    elif kind == 'prior-receipt':
        obj['receipts'][0]['reason'] = 'changed'
    elif kind == 'request':
        obj['request']['input'] += '\n'
    elif kind == 'previous':
        obj['previous_id'] += 1
    elif kind == 'mode':
        f.prepared.chmod(0o644)
    elif kind == 'format':
        obj['gate'] = 'v1 3210 1 1 1 0 0 0\n'
    f.prepared.write_bytes(b'{' if kind == 'truncated' else json.dumps(obj).encode())
    state = f.snapshot()
    f.invoke('drain', rc=1)
    f.blocked()
    assert f.snapshot() == state
    f.prepared.chmod(0o600)
    f.prepared.write_bytes(valid)
    f.invoke('drain')
    f.committed(3210, STOP)


def power(f, fresh=False):
    f.send(100)
    f.write('run/revival-storage-health/protection-input', f.frame(160))
    f.invoke(crash='gate')
    token = (f.r/'shutdown-episode').read_text().strip()
    reservation = f.r/'power-reservation'
    reservation.write_text(token+'\n')
    f.blocked()
    f.call('authorize', token, rc=1)
    f.at(190 if fresh else 191)
    f.invoke('drain')
    f.complete([100, 160])
    assert f.gate.read_text().startswith('v1 160 ') and f.shutdown()
    if fresh:
        f.call('authorize', token)
        assert not reservation.exists()
        assert (f.r/'power-attempt').read_text() == token+'\n'
        reservation.write_text(token+'\n')
        f.call('authorize', token, rc=1)
        return
    f.readers(STOP)
    f.call('authorize', token, rc=1)
    assert reservation.read_text() == token+'\n'
    assert not (f.r/'power-attempt').exists()


def sd1_overlap(f, tree, command):
    # Reuse SD1's fixture-only rendezvous, directly before its second check.
    sys.path[:0] = [str(tree/'health'), str(tree/'listener')]
    from fixture import args, locked
    with locked(f.path), tempfile.TemporaryFile() as log:
        signal, writer = os.pipe()
        ack, reply = os.pipe()
        env = dict(os.environ, FIXTURE_POINT='gate', FIXTURE_IN=str(ack),
                   FIXTURE_OUT=str(writer))
        try:
            with sp.Popen(command+args(f.path), stdin=sp.PIPE, stdout=log,
                          env=env, pass_fds=(ack, writer)) as p:
                try:
                    p.stdin.write(b'1\n')
                    p.stdin.close()
                    assert select.select([signal], [], [], 5)[0], 'need -DSTORAGE_BARRIER'
                    assert os.read(signal, 1) == b'!'
                    f.mount.write_bytes(b'')
                    f.invoke(fail='history')
                    f.mount.write_bytes(f.original_mount)
                    f.invoke('drain')
                    f.committed(3210, STOP)
                    f.invoke()
                    f.committed(3210, PAUSED)
                    os.write(reply, b'!')
                    assert p.wait(timeout=5) == 1
                finally:
                    if p.poll() is None:
                        p.kill()
            log.seek(0)
            output = log.read()
            assert b'sd1=GATE_INODE:' in output, output
        finally:
            for fd in (signal, writer, ack, reply):
                os.close(fd)


def sd1(f, tree, command, overlap=False):
    sys.path[:0] = [str(tree/'health'), str(tree/'listener')]
    from fixture import args, create_health, locked
    from listener_fixture import create_listener
    create_listener(f.path)
    create_health(f.path)
    f.gate.unlink()
    f.write('run/revival-storage-health/diagnostic-0', '81 passed good 3200 yes\n{}\n')
    f.write('run/revival-storage-health/diagnostic-1', '82 passed good 1410 yes\n{}\n')

    def inspect(cause=''):
        with locked(f.path):
            p = sp.run(command+args(f.path), input=b'1\n', capture_output=True, timeout=8)
        assert p.returncode == int(bool(cause)), (p.returncode, p.stdout, p.stderr)
        expected = 'sd1='+cause+':' if cause else ' standby='
        assert expected.encode() in p.stdout, (expected, p.stdout, p.stderr)

    f.baseline()
    inspect()
    if overlap:
        sd1_overlap(f, tree, command)
        inspect()
        return
    f.mount.write_bytes(b'')
    f.invoke(fail='history')
    f.mount.write_bytes(f.original_mount)
    inspect('PENDING')
    f.invoke('drain')
    inspect('GATE_HOLD')
    f.invoke()
    f.committed(3210, PAUSED)
    # P2P hysteresis remains active but cannot independently veto maintenance.
    inspect()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--legacy-dir', type=Path)
    parser.add_argument('--sd1-tree', type=Path)
    parser.add_argument('--sd1', type=Path)
    parser.add_argument('--sd1-barrier', action='store_true')
    args = parser.parse_args()
    if args.sd1_barrier and not args.sd1:
        parser.error('--sd1-barrier requires SD1 fixture')
    if not __debug__ or bool(args.sd1_tree) != bool(args.sd1):
        parser.error('assertions and paired SD1 arguments required')
    with tempfile.TemporaryDirectory() as work:
        commands = build(Path(work), args.legacy_dir)
        def run(name, fn, *pos, **kw):
            with tempfile.TemporaryDirectory(dir=work) as root:
                fn(Case(Path(root), commands), *pos, **kw)
            print('PASS', name, flush=True)

        if args.legacy_dir:
            for t in (3209, 3210):
                run(f'original-hidden-veto-{t}', legacy_witness, t)
            run('migration-roundtrip', migrate)
            run('migration-queued', old_queue)
        else:
            print('SKIP legacy comparison')
        for name in PHASES:
            run('crash-'+name, interrupt, crash=name)
        for name in ('gate', 'history', 'gate-proof'):
            run('EIO-'+name, interrupt, fail=name)
        run('crash-staging', prestage)
        for name in ('gate.next', 'history.prepared'):
            run('EIO-'+name, prestage, name)
        run('contention', contended)
        run('same-stamp-veto', veto_then_healthy)
        run('replaced-gate', replaced_gate)
        for stage, visible in [('prepared', False), ('gate', True)]:
            run('same-bytes-'+stage, staged_collision, visible)
            run('queued-'+stage, queued_recovery, visible)
            run('recovery-cut-'+stage, recovery_cut, visible)
        for reader in ('native', 'ash-wait'):
            run('overlap-'+reader, reader_overlap, reader)
        for kind in ('id', 'receipt', 'format', 'truncated', 'request', 'previous',
                     'mode', 'sample-time', 'mode-status', 'prior-receipt'):
            run('corrupt-'+kind, corrupt, kind)
        run('shutdown-expired', power)
        run('shutdown-once', power, True)
        if args.sd1:
            cmd = shlex.split(os.environ.get('RUNNER', ''))+[str(args.sd1)]
            run('SD1', sd1, args.sd1_tree, cmd)
            if args.sd1_barrier:
                run('SD1-overlap', sd1, args.sd1_tree, cmd, True)
        else:
            print('SKIP SD1 fixture')


if __name__ == '__main__':
    main()
