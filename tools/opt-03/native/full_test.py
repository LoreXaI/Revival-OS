#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Five positive proofs in one synthetic N256 root, without a network or NAS.

with seed(root) as state:  # root is empty, new and temporary
    ...                    # compile with -DSN_ROOT='"<absolute root>"'
The caller owns root's lifetime. This context manager owns the Observer lock
and three short-lived sleep children used only for the kill(pid, 0) probes.
Admission, storage tokens, snapshot and service recovery belong to the caller.
"""
import argparse
from contextlib import contextmanager, ExitStack
import fcntl
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

if not __debug__:
    raise RuntimeError('Assertions required')
HERE = Path(__file__).resolve().parent
DISCOVERY = runpy.run_path(str(HERE / 'discovery_test.py'))
SERVICES = runpy.run_path(str(HERE / 'fileservices_test.py'))
STAT_LINE = runpy.run_path(str(HERE / 'managed_test.py'))['stat_line']
put = SERVICES['put']
RT = 'run/revival-rtorrent'
OBS = 'run/revival-observer-service'
SMB = SERVICES['S']
NFS = SERVICES['N']
LOCKS = [SMB + '/lock', NFS + '/lock', RT + '/manage.lock', OBS + '/manage.lock',
         DISCOVERY['RUNTIME'] + '/lock']


def _managed(root):
    for name in (RT, OBS):
        put(root / name / 'recovery-intent', 'managed\n')
        put(root / name / 'manage.lock')
    (root / RT).chmod(0o711)
    (root / OBS).chmod(0o700)
    put(root / OBS / 'worker.lock')
    put(root / RT / 'managed.pid', '321 88 901 87 10.0.2.15 4000\n')
    put(root / 'proc/321/stat', STAT_LINE(321, 88))
    put(root / 'proc/901/stat', STAT_LINE(901, 87, 321))
    put(root / 'var/lib/revival-state/rtorrent-autostart', 'enable\n')
    put(root / 'usr/bin/rtorrent', mode=0o755)
    (root / 'proc/901/exe').symlink_to('../../usr/bin/rtorrent')
    put(root / 'usr/sbin/revival-rtorrent', mode=0o755)
    put(root / 'etc/init.d/S55revival-observer', mode=0o755)
    (root / 'etc/init.d/S53revival-rtorrent').symlink_to('/usr/sbin/revival-rtorrent')
    put(root / 'usr/sbin/revival-discovery', mode=0o755)


@contextmanager
def seed(root: Path):
    """Populate an isolated root. Only use the context for mock services."""
    root = Path(root).absolute()
    if root.is_symlink() or root.resolve() != root or (root.exists() and any(root.iterdir())):
        raise ValueError('require an empty, canonical test root')
    with ExitStack() as stack:
        old_mask = os.umask(0o077)
        try:
            DISCOVERY['seed'](root)
            lan = (root / 'run/interface').read_bytes()
            assert lan == b'eth0 10.0.2.15 dhcp\n'
            children = [stack.enter_context(SERVICES['child']('synthetic-' + role))
                        for role in ('smb', 'rpcbind', 'mountd')]
            pids = [child.pid for child in children]
            if set(pids) & {245, 246, 247, 321, 901}:
                raise RuntimeError('synthetic PID collision')
            SERVICES['create'](root, pids)
            put(root / 'run/interface', lan)
            put(root / SMB / 'address', '10.0.2.15\n')
            put(root / NFS / 'owner', '10.0.2.16 10.0.2.15 read-only\n')
            # Give both checks the same S1 executable and owned socket.
            smb = root / 'proc' / str(pids[0])
            (smb / 'exe').unlink()
            (root / 'proc/245/exe').rename(smb / 'exe')
            (root / 'proc/245/fd').rename(smb / 'fd')
            put(smb / 'cmdline', str((smb / 'exe').readlink()) + '\0-f\0')
            _managed(root)
            lock = stack.enter_context((root / OBS / 'worker.lock').open('rb'))
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.umask(old_mask)
        assert all(child.poll() is None for child in children)
        yield dict(root=root, smb_pid=pids[0], rpcbind_pid=pids[1], mountd_pid=pids[2],
                   observer_lock=lock)
        assert all(child.poll() is None for child in children)


PROBE = r'''/* Unit test only. No supervisor or storage claim. */
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
_Static_assert(sizeof(SN_ROOT) > 2, "require synthetic root");
int healthy_smb(void);
int healthy_nfs(void);
int healthy_rtorrent(void);
int healthy_observer(void);
int healthy_discovery(void);
int sn_storage_same(void);
int sn_storage_same(void) { return 1; }
int main(void)
{
    int (*const checks[])(void) = {
        healthy_smb, healthy_nfs, healthy_rtorrent, healthy_observer, healthy_discovery
    };
    int first = open(SN_ROOT, O_RDONLY);
    if (first < 0 || close(first)) return 1;
    for (unsigned round = 0; round < 2; round++) {
        for (unsigned i = 0; i < sizeof(checks) / sizeof(*checks); i++) {
            int verdict = checks[i]();
            if (verdict != 0 && verdict != 1) return 2;
            if (putchar('0' + verdict) < 0) return 3;
        }
        if (putchar('\n') < 0) return 4;
        int last = open(SN_ROOT, O_RDONLY);
        if (last != first || close(last)) return 5;
    }
    return fflush(stdout) != 0;
}
'''


def exercise(root, command):
    report = {}

    def check(label, expected='11111'):
        def snapshot():
            return {p: (s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
                    for p in (root / 'run').rglob('*') for s in [p.lstat()]}

        before = snapshot()
        proc = subprocess.run(command, cwd=root, capture_output=True, timeout=5)
        assert not proc.returncode and not proc.stderr, (label, proc)
        assert proc.stdout == (expected + '\n').encode() * 2, (label, proc.stdout, expected)
        assert before == snapshot(), (label, 'unexpected runtime mutation')
        report[label] = expected

    check('healthy')
    for index, name in enumerate(LOCKS):
        with (root / name).open('rb') as guard:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            check('busy-' + str(index), '1' * index + '0' + '1' * (4 - index))
    faults = [
        ('interface', 'run/interface', b'eth0 10.0.2.16 dhcp\n', '00110'),
        ('shared-pid', SMB + '/managed.pid', b'0\n', '01110'),
        ('threads', 'proc/fs/nfsd/threads', b'0\n', '10111'),
        ('generation', RT + '/managed.pid', b'321 89 901 87\n', '11011'),
        ('intent', OBS + '/recovery-intent', b'managed\x00\n', '11101'),
        ('endpoint', DISCOVERY['WEB'], b'bad\n', '11110'),
    ]
    for label, name, data, expected in faults:
        path = root / name
        before = path.read_bytes()
        path.write_bytes(data)
        try:
            check(label, expected)
        finally:
            path.write_bytes(before)
    check('restored')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc', default='cc')
    parser.add_argument('--runner', help='qemu-arm for an ARM static probe')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work).resolve()
        target, root = folder / 'probe', folder / 'root'
        with seed(root):
            sources = [HERE / name for name in ['fileservices.c', 'managed.c', 'discovery.c']]
            subprocess.run([args.cc, *DISCOVERY['FLAGS'], '-static', f'-DSN_ROOT="{root}"',
                            *sources, '-x', 'c', '-', '-o', target], input=PROBE.encode(), check=True)
            command = [args.runner, '-cpu', 'arm926', target] if args.runner else [target]
            results = exercise(root, command)
    print(json.dumps(results, sort_keys=True))


if __name__ == '__main__':
    main()
