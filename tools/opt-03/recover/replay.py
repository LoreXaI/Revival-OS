#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""OPT-03. Reversible service wrapper deltas and offline synthetic recovery checks."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess as sp
import sys
import tempfile
import time

if not __debug__:
    raise RuntimeError("Run without -O")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FS = ROOT / 'buildroot/full-system'
PINS = json.loads((HERE / 'files.json').read_text())
TARGETS = {
    'smb': '/usr/sbin/revival-smb-read-only',
    'nfs': '/usr/sbin/revival-nfs-read-only',
    'rt': '/usr/sbin/revival-rtorrent',
    'observer': '/etc/init.d/S55revival-observer',
}
ENTRY = {**TARGETS, 'rt': '/etc/init.d/S53revival-rtorrent'}
RUNTIME = dict(smb='smb', nfs='nfs-read-only', rt='rtorrent', observer='observer-service')
sys.path.insert(0, str(HERE.parent / 'supervision'))


def digest(b):
    return hashlib.sha256(b).hexdigest()


def source(key):
    if key == 'observer':
        return FS.parent / 'package/revival-lan-observer/S55revival-observer'
    return FS / Path(TARGETS[key]).name


def delta(folder, key, initial, reverse=False):
    """Apply a patch to an explicit temporary file only."""
    temp = folder / 'wrapper'
    temp.write_bytes(initial)
    patch = (HERE / (key + '.patch')).read_bytes()
    if key in TARGETS:
        assert digest(patch) == PINS['files'][TARGETS[key]]['patch']
    command = ['patch', '--batch', '--fuzz=0', '-s', '-R' if reverse else '-N', temp]
    sp.run(command, cwd=folder, input=patch, capture_output=True, check=True, timeout=5)
    return temp.read_bytes()


def variants(folder, arm):
    """Accept the pinned baseline or the exact promoted bytes."""
    blobs = {}
    for key, name in TARGETS.items():
        pin = PINS['files'][name]
        original = source(key).read_bytes()
        if digest(original) == pin['ram']:
            original = delta(folder, key, original, True)
        assert digest(original) == pin['ref'], key
        updated = delta(folder, key, original)
        assert digest(updated) == pin['ram'], key
        assert original == delta(folder, key, updated, True)
        for script in (original, updated):
            shell = arm or ['/bin/busybox']
            sp.run([*shell, 'ash', '-n'], input=script, check=True, timeout=5)
        blobs[name] = dict(ref=original, ram=updated)
    assert sum(len(v['ram']) for v in blobs.values()) == PINS['ram_bytes_total']
    return blobs


def aliases(blobs):
    return {**{k: k for k in blobs},
            **{a: str(Path(a).parent / v) for a, v in PINS['aliases'].items()}}


def export(dest, blobs):
    dest.mkdir(mode=0o700)
    pins = {}
    for label in ('ref', 'ram'):
        (dest / label).mkdir(mode=0o700)
        for name, target in aliases(blobs).items():
            file = dest / label / Path(name).name
            with file.open('xb') as f:
                f.write(blobs[target][label])
            file.chmod(0o700)
            pins.setdefault(name, {'target': target})[label] = digest(file.read_bytes())
    (dest / 'pins.json').write_text(json.dumps(pins, sort_keys=True, indent=2))


def verify_image(path, blobs):
    import stat
    assert stat.S_ISREG(path.stat().st_mode)
    def show(cmd):
        return sp.check_output(['debugfs', '-R', cmd, path], stderr=sp.DEVNULL, timeout=8)
    for name in blobs:
        assert show('cat ' + name) == blobs[name]['ref']
    for name, target in PINS['aliases'].items():
        assert ('Fast link dest: "' + target + '"').encode() in show('stat ' + name)
    assert digest(show('cat /bin/busybox')) == PINS['busybox']


def address_cases(blobs):
    """Use the upstream test in its own tree, including its synthetic start/stop calls."""
    result = {}
    for label in ('ref', 'ram'):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            fs = folder / 'buildroot/full-system'
            fs.mkdir(parents=True)
            common = Path('recovery/firstboot-qualification/network-common')
            (folder / common).parent.mkdir(parents=True)
            shutil.copyfile(ROOT / common, folder / common)
            shutil.copyfile(FS / 'service-recovery.sh', fs / 'service-recovery.sh')
            for k in ('nfs', 'smb'):
                (fs / source(k).name).write_bytes(blobs[TARGETS[k]][label])
            filename = 'test-service-address-change.py'
            test = (FS / filename).read_bytes()
            if b'threads_active()' in test:
                test = delta(folder, 'nfs-fixture', test, True)
            updated = delta(folder, 'nfs-fixture', test)
            assert test == delta(folder, 'nfs-fixture', updated, True)
            (fs / filename).write_bytes(updated if label == 'ram' else test)
            r = sp.run([sys.executable, '-B', fs / filename], cwd=folder, check=True,
                       capture_output=True, timeout=15)
            assert r.stdout.strip() == b'PASS 78 service recovery cases'
            result[label] = 78
    return result


@contextmanager
def mutate(path, value):
    before = path.read_bytes() if path.exists() else None
    if value is None:
        path.unlink()
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
    try:
        yield
    finally:
        if before is None:
            path.unlink()
        else:
            path.write_bytes(before)


def execute(root, service, arm, write_mode=False):
    path = root / ENTRY[service][1:]
    if write_mode:
        path = path.with_name(path.name.replace('read-only', 'read-write'))
    env = dict(PATH=str(root / 'bin'), LC_ALL='C')
    cmd = arm or ['/bin/busybox']
    r = sp.run([*cmd, 'ash', path, 'recover'], cwd=root, env=env, capture_output=True, timeout=4)
    assert not r.stdout, (service, r.stdout)
    assert r.returncode in (1, 3, 99), (service, r.returncode, r.stderr[-200:])
    return r.returncode


def arm_applets(root, arm):
    # The upstream fixture keeps fake id, start-stop-daemon and readlink. Use the
    # matched ARM applets where v2 uses BusyBox. Keep host flock semantics.
    for name in ('cat', 'ls', 'awk', 'mkdir', 'stat', 'rm'):
        path = root / 'bin' / name
        assert path.is_symlink()
        path.unlink()
        path.write_text('#!/bin/sh\nexec ' + shlex.join([*arm, name]) + ' "$@"\n')
        path.chmod(0o700)


def observer_lock(root, arm):
    path = root / ENTRY['observer'][1:]
    with (root / 'run/revival-observer-service/manage.lock').open('w') as managed:
        fcntl.flock(managed, fcntl.LOCK_EX)
        cmd = arm or ['/bin/busybox']
        proc = sp.Popen([*cmd, 'ash', path, 'recover'], cwd=root, stdout=sp.DEVNULL,
                        stderr=sp.PIPE, env=dict(PATH=str(root / 'bin')))
        try:
            until = time.monotonic() + 2
            fd = Path('/proc') / str(proc.pid) / 'fd/8'
            while not fd.exists() and time.monotonic() < until:
                time.sleep(.005)
            assert fd.samefile(managed.name)
            time.sleep(.05)
            assert proc.poll() is None
            fcntl.flock(managed, fcntl.LOCK_UN)
            assert proc.wait(3) == 3
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def exercise(root, lock, arm):
    if arm:
        arm_applets(root, arm)
    rows = {}
    run = root / 'run'

    def expect(k, case, code, write_mode=False):
        rc = execute(root, k, arm, write_mode)
        assert rc == code, (k, case, rc, code)
        rows[k + '.' + case] = rc
        for name in ('recovery-attempts', 'stop'):
            assert not (run / ('revival-' + RUNTIME[k]) / name).exists()

    for k, stem in RUNTIME.items():
        runtime = run / ('revival-' + stem)
        expect(k, 'healthy', 3)
        if k != 'observer':
            with (runtime / ('manage.lock' if k == 'rt' else 'lock')).open('a') as h:
                fcntl.flock(h, fcntl.LOCK_EX)
                expect(k, 'contended', 1)
        with mutate(root / 'bin/fake-id', '#!/bin/sh\necho 105\n'):
            expect(k, 'uid', 1)
        other = runtime.with_name('old')
        runtime.rename(other)
        runtime.symlink_to(other)
        expect(k, 'symlink', 1 if k in ('rt', 'observer') else 3)
        runtime.unlink()
        runtime.touch()
        expect(k, 'notdir', 1)
        runtime.unlink()
        expect(k, 'absent', 99)
        assert runtime.is_dir()
        shutil.rmtree(runtime)
        other.rename(runtime)

    for k, name in [('smb', 'revival-smb/managed.pid'), ('nfs', 'revival-nfs-read-only/owner'),
                    ('rt', 'revival-rtorrent/managed.pid')]:
        with mutate(run / name, None):
            expect(k, 'owner_missing', 99)
            guards = ('editing', 'maintenance', 'shutdown') if k != 'rt' else ('pending', 'overflow', 'proof')
            for guard in guards:
                marker = {'editing': 'network-edit/pending', 'maintenance': 'supervision/maintenance',
                          'shutdown': 'supervision/shutdown', 'pending': 'storage-protection/pending',
                          'overflow': 'storage-protection/overflow', 'proof': 'storage-protection/gate-proof'}
                with mutate(run / ('revival-' + marker[guard]), 'invalid\n'):
                    expect(k, guard, 3)
            if k != 'rt':
                with mutate(run / 'interface', 'eth0 169.254.1.1 link-local\n'):
                    expect(k, 'link_local', 3)
            else:
                with mutate(root / 'var/lib/revival-state/storage-layout-hold', ''):
                    expect(k, 'hold', 3)
    for k in ('smb', 'nfs'):
        with mutate(run / 'interface', 'eth0 10.1.2.9 dhcp\n'):
            expect(k, 'leasechange', 99)
    for k in ('smb', 'nfs'):
        ro = root / ENTRY[k][1:]
        rw = ro.with_name(ro.name.replace('read-only', 'read-write'))
        rw.symlink_to(ro.name)
        with mutate(run / ('revival-' + RUNTIME[k]) / 'recovery-intent', 'read-write\n'):
            with mutate(run / 'revival-nfs-read-only/owner', '10.1.2.4 10.1.2.3 read-write\n'):
                expect(k, 'rw_healthy', 3, True)
                with mutate(run / 'interface', 'eth0 10.1.2.9 dhcp\n'):
                    expect(k, 'rw_leasechange', 99, True)
                    if k == 'nfs':
                        expect(k, 'mode_mismatch', 3)
    with mutate(root / 'bin/fake-readlink', '#!/bin/sh\necho /non-owner\n'):
        expect('smb', 'wrongexe', 99)
    with mutate(run / 'revival-smb/managed.pid', '12oops\n'):
        expect('smb', 'invalidpid', 99)
    workers = (None, '', '0\n', '7', '5\n', '7\n4\n', ' 1\n', '1\n\n', '-1\n',
               'none\n', '99no\n', '8\n9', '999999999999999999999999999\n')
    for num, content in enumerate(workers):
        with mutate(root / 'threads', content):
            expect('nfs', 'workers' + str(num), 3 if num in (3, 4, 6, 7) else 99)
    for role in ('rpcbind', 'rpc.mountd'):
        stub = '#!/bin/sh\ncase "$*" in *' + role + '*) exit 1 ;; esac\nexit 0\n'
        with mutate(root / 'bin/fake-start-stop-daemon', stub):
            expect('nfs', role, 99)
    rec = run / 'revival-rtorrent/managed.pid'
    for num, text in enumerate(('', '321 89 901 87\n', '321 88 901 87 one two extra\n', '0 88\n', 'bad 88\n')):
        with mutate(rec, text):
            expect('rt', 'record' + str(num), 99)
    for num, text in enumerate((None, '', '321 (worker) Z ' + '0 ' * 18 + '88\n', '321 (worker) S 0 0\n')):
        with mutate(root / 'fake-stat', text):
            expect('rt', 'stat' + str(num), 99)
    with mutate(root / 'var/lib/revival-state/rtorrent-autostart', None):
        expect('rt', 'noautostart', 3)
    rec.parent.chmod(0o700)
    expect('rt', 'badmode', 1)
    rec.parent.chmod(0o711)
    observer_lock(root, arm)
    fcntl.flock(lock, fcntl.LOCK_UN)
    expect('observer', 'workerunlocked', 99)
    return rows


def run_pair(arm):
    import fixture
    results = []
    for label in ('ref', 'recover'):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            with fixture.render(root, fixture.sources(label)) as lock:
                results.append(exercise(root, lock, arm))
    assert results[0] == results[1]
    return results[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, help='new private subdirectory for seven launch names')
    parser.add_argument('--p1', type=Path, help='optional local baseline ext4 image for debugfs readback')
    parser.add_argument('--qemu-arm', type=Path, help='optional local qemu-arm executable')
    parser.add_argument('--arm-root', type=Path, help='local root with matching lib/ and bin/busybox')
    parser.add_argument('--arm-busybox', type=Path, help='override the ARM BusyBox location')
    args = parser.parse_args()
    if bool(args.qemu_arm) != bool(args.arm_root) or (args.arm_busybox and not args.arm_root):
        parser.error('provide both --qemu-arm and --arm-root for ARM replay')
    os.umask(0o022)
    arm = []
    if args.qemu_arm:
        binary = args.arm_busybox or args.arm_root / 'bin/busybox'
        assert digest(binary.read_bytes()) == PINS['busybox']
        arm = [str(args.qemu_arm.resolve()), '-L', str(args.arm_root.resolve()), str(binary.resolve())]
    with tempfile.TemporaryDirectory() as work:
        blobs = variants(Path(work), arm)
    if args.p1:
        verify_image(args.p1, blobs)
    report = dict(pins=digest((HERE / 'files.json').read_bytes()), image_checked=bool(args.p1),
                  address=address_cases(blobs), host=run_pair([]))
    if arm:
        report['arm'] = run_pair(arm)
        assert report['arm'] == report['host']
    if args.export:
        export(args.export, blobs)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
