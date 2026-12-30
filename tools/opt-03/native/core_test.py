#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated decision, turnover and lock checks. Never run production actions."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

import build
from full_test import seed, put, LOCKS, RT, NFS, OBS

if not __debug__:
    raise RuntimeError('Assertions required')


def compile_fixture(cc, directory, root, *flags):
    assert re.fullmatch(r'/[a-zA-Z0-9._/-]+', str(root)) and root.parent == directory
    policy = build.read(build.FULL/'storage-protection/admission.h', build.ADMIT)
    policy = policy.replace('"/run/', f'"{root}/run/').replace('st_uid==0', 'st_uid==geteuid()')
    policy = policy.replace('st_gid==0', 'st_gid==getegid()')
    # Never embed production paths into an executable run outside the ARM guest.
    # This mock exercises the inherited lock and records only entry to fallback.
    replacement = f'''set -eu
run={root}/run/revival-supervision
[ "$1" = check ] && [ ! -e /proc/self/fd/8 ] && [ ! -e /proc/self/fd/7 ] || exit 91
check() (
    exec 9>"$run/check.lock"
    flock -n 9 || exit 0
    ! flock -n "$run/check.lock" true || exit 92
    ! flock -n "$run/worker.lock" true || exit 93
    printf '%s\\n' check >>"$run/called"
)
check
'''
    box = directory/'box'
    box.write_text("""#!/bin/sh
set -eu
case "$1" in
  -c) exec /bin/busybox sh "$@" ;;
  15) [ ! -e /proc/self/fd/7 ] && [ ! -e /proc/self/fd/8 ] && [ ! -e /proc/self/fd/9 ] || exit 94
      : >"""+str(root)+"""/run/revival-supervision/shutdown ;;
  *) exit 95 ;;
esac
""")
    box.chmod(0o700)
    build.headers(directory, policy, replacement, str(box))
    build.compile_core(cc, directory/'worker', directory, '-DSN_FIXTURE', f'-DSN_ROOT="{root}"', *flags)


def prepare(root):
    sup = root/'run/revival-supervision'
    sup.mkdir(exist_ok=True)
    sup.chmod(0o755)
    put(sup/'worker.lock')
    put(sup/'check.lock')
    put(sup/'snapshot', 'mode=normal\nraid=healthy\n', mode=0o644)
    for field, value in [('degraded', '0'), ('sync_action', 'idle'), ('level', 'raid1')]:
        put(root/'sys/class/block/md0/md'/field, value+'\n')
    proof = root/'run/revival-storage-protection'
    gate = proof/'gate'
    now = int(time.clock_gettime(time.CLOCK_BOOTTIME))
    put(gate, f'v1 {now} 0 0 0 0 0\n', mode=0o644)
    put(proof/'gate-proof', f'v1 1 {gate.stat().st_ino} {now} 0 0 0 0 0 0 0 0 0 0\n', mode=0o644)
    return sup


@contextmanager
def altered(path, text):
    orig = (path.read_bytes(), path.stat().st_mode & 0o777) if path.exists() else None
    put(path, text)
    try:
        yield
    finally:
        if orig:
            path.write_bytes(orig[0])
            path.chmod(orig[1])
        else:
            path.unlink()


def exercise(command, root, guest):
    sup = prepare(root)
    cases = {}
    def call(op, status=0):
        p = subprocess.run([*command, op], capture_output=True, timeout=5, cwd=root)
        assert not p.stderr and p.returncode == status, (op, p.returncode, p.stdout, p.stderr)
        return p.stdout

    def verdict(tag, reason, mask=0):
        before = {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in (root/'run').rglob('*')}
        status = 0 if reason == 'ok' else 3
        reply = call('observe', status).decode()
        assert reply == f'SN_OBSERVE reason={reason} mask={mask}\n', (tag, reply)
        assert before == {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in (root/'run').rglob('*')}
        cases[tag] = reply.strip()

    verdict('healthy','ok',31)
    assert not call('bad',64)
    with (sup/'check.lock').open() as guard:
        fcntl.flock(guard, fcntl.LOCK_EX|fcntl.LOCK_NB)
        verdict('check busy','busy')
    with (sup/'worker.lock').open() as guard:
        fcntl.flock(guard, fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert not call('run') and not (sup/'shutdown').exists()
    for i, name in enumerate(LOCKS):
        with (root/name).open() as guard:
            fcntl.flock(guard, fcntl.LOCK_EX|fcntl.LOCK_NB)
            verdict('service busy '+str(i),'service',31 ^ (1 << i))
    for tag in ['maintenance','shutdown']:
        with altered(sup/tag,''):
            verdict(tag,'control')
    for flag in ['pending','overflow','resume-rtorrent','resume-amule','power-attempt','gate-proof','gate']:
        with altered(root/'run/revival-storage-protection'/flag,'malformed\n'):
            verdict(flag,'storage')
    for name in ['primary.owner','sample.clients/services','foo.status']:
        with altered(root/'run'/('revival-boot-'+name),'missing thermal\n'):
            verdict(name,'boot')
    for name, value in [('sync_action','repair'), ('degraded','1'), ('level','raid0')]:
        with altered(root/'sys/class/block/md0/md'/name,value+'\n'):
            verdict(name,'array')
    with altered(root/'var/lib/revival-state/storage-layout-hold',''):
        verdict('hold','control')
    with altered(sup/'snapshot','mode=normal\nraid=healthy\nextra'):
        verdict('snapshot','snapshot')
    with altered(root/NFS/'recovery-intent','bad\n'):
        verdict('intent','intent')
    with altered(root/RT/'managed.pid','321 99 901 87\n'):
        verdict('generation','service',27)
    with altered(root/OBS/'endpoint','missing\n'):
        verdict('listener','service',15)
    verdict('restored','ok',31)
    if not guest:
        assert not call('run') and not (sup/'called').exists()
        (sup/'shutdown').unlink()
        with altered(sup/'maintenance',''):
            assert not call('run') and (sup/'called').read_text() == 'check\n'
            (sup/'shutdown').unlink()
        assert not call('run') and (sup/'called').read_text() == 'check\n'
    return cases


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cc',default='cc')
    ap.add_argument('--runner')
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp).resolve()
        root = directory/'root'
        with seed(root):
            compile_fixture(args.cc, directory, root)
            cmd = ([args.runner,'-cpu','arm926'] if args.runner else [])+[directory/'worker']
            print(json.dumps(exercise(cmd, root, bool(args.runner)),sort_keys=True))
