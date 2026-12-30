# SPDX-License-Identifier: GPL-3.0-or-later
"""Differential replay. Temporary files only, no services or real process probes."""
import argparse
import contextlib
import shutil
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'supervision'))
import fixture


def compile_replay(args, folder, root):
    binary = folder / 'probe'
    subprocess.run([args.cc, '-Wall', '-Wextra', '-Werror', '-Wconversion', '-Os',
                    '-std=c11', '-static', '-Wl,--wrap=flock', f'-DSN_ROOT="{root}"',
                    HERE / 'managed_test.c', HERE / 'managed.c', '-o', binary], check=True)
    return [*([args.runner] if args.runner else []), binary]


def stat_line(pid, generation, parent=1, state='S'):
    return f'{pid} (task ) name) {state} {parent} ' + '0 ' * 17 + f'{generation} 10 4 5\n'


def run_case(root, command, scripts, key, case):
    rt = root / 'run/revival-rtorrent'
    obs = root / 'run/revival-observer-service'
    runtime = rt if key == 'rt' else obs
    path = runtime / 'manage.lock'
    worker = obs / 'worker.lock'
    intent = runtime / 'recovery-intent'
    marker = rt / 'managed.pid'
    auto = root / 'var/lib/revival-state/rtorrent-autostart'
    svc = root / 'etc/init.d/S53revival-rtorrent'
    executable = root / 'usr/sbin/revival-rtorrent'
    shell = executable if key == 'rt' else root / 'etc/init.d/S55revival-observer'
    binary = root / 'usr/bin/rtorrent'
    master = root / 'proc/321/stat'
    child = root / 'proc/901/stat'
    link = root / 'proc/901/exe'
    write = fixture.write
    # This fixture cuts off before launching or retrying real services.
    with fixture.render(root, scripts) as held, contextlib.ExitStack() as extra:
        obs.chmod(0o700)
        svc.rename(executable)
        svc.symlink_to('/usr/sbin/revival-rtorrent')
        write(path, '')
        worker.chmod(0o600)
        write(binary, 'synthetic', 0o700)
        write(master, stat_line(321, 88))
        write(child, stat_line(901, 87, 321))
        link.symlink_to('../../usr/bin/rtorrent')
        write(marker, '321 88 901 87\n')
        write(rt / 'spare', '')
        if case == 'dht':
            write(marker, '321 88 901 87 10.1.2.3 4000\n')
        elif case == 'maintenance' or case == 'shutdown':
            write(root / 'run/revival-supervision' / case, '')
        elif case == 'unavailable':
            shell.chmod(0o600)
        elif case == 'hold':
            (auto.parent / 'storage-layout-hold').symlink_to('missing')
        elif case == 'bad-mode':
            runtime.chmod(0o777)
        elif case == 'unsafe-runtime':
            runtime.rename(root / 'elsewhere')
            runtime.symlink_to(root / 'elsewhere')
        elif case == 'auto-missing':
            auto.unlink()
        elif case == 'auto-link':
            auto.rename(rt / 'file')
            auto.symlink_to(rt / 'file')
        elif case == 'alias':
            svc.unlink()
            svc.symlink_to('/usr/sbin/other')
        elif case == 'bad-intent':
            write(intent, 'managed\nmore\n')
        elif case == 'nul':
            write(intent, 'managed\0\n')
        elif case == 'wrong-intent':
            write(intent, 'read-only\n')
        elif case == 'intent-link':
            intent.rename(runtime / 'saved')
            intent.symlink_to(runtime / 'saved')
        elif case == 'intent-hardlink':
            (runtime / 'other').hardlink_to(intent)
        elif case == 'lock-link':
            path.unlink()
            path.symlink_to(intent)
        elif case == 'lock-dirty':
            write(path, 'keep\n')
        elif case == 'lock-missing':
            path.unlink()
        elif case == 'busy':
            # flock on a distinct open file description, held past the call.
            busy = extra.enter_context(path.open('a'))
            fcntl.flock(busy, fcntl.LOCK_EX)
        elif case == 'worker-free':
            fcntl.flock(held, fcntl.LOCK_UN)
        elif case == 'worker-missing':
            worker.unlink()
        elif case == 'worker-replaced':
            worker.unlink()
            write(worker, '')
        elif case == 'worker-link':
            worker.rename(obs / 'other')
            worker.symlink_to(obs / 'other')
        elif case == 'worker-dirty':
            write(worker, 'keep\n')
        elif case == 'generation':
            write(master, stat_line(321, 89))
        elif case == 'client-generation':
            write(child, stat_line(901, 90, 321))
        elif case == 'ppid':
            write(child, stat_line(901, 87, 322))
        elif case == 'exe':
            link.unlink()
            link.symlink_to('../../usr/sbin/revival-rtorrent')
        elif case == 'zombie':
            write(master, stat_line(321, 88, state='Z'))
        elif case == 'stat-short':
            write(master, '321 (task) S 1\n')
        elif case == 'stat-missing':
            master.unlink()
        elif case == 'stat-split':
            write(master, stat_line(321, 88).replace('task', 'task\n'))
        elif case == 'record-link':
            marker.rename(rt / 'other')
            marker.symlink_to(rt / 'other')
        elif case == 'record-fifo':
            marker.unlink()
            os.mkfifo(marker, 0o600)
        elif case == 'zero':
            write(marker, '321 88 0 0\n')
        elif case == 'trailing':
            write(marker, '321 88 901 87 10.1.2.3 4000 extra\n')
        elif case == 'invalid-port':
            write(marker, '321 88 901 87 10.1.2.3 65536\n')
        elif case == 'no-lf':
            write(marker, '321 88 901 87')
        elif case == 'pid-invalid':
            write(marker, '../2 88 901 87\n')
        elif case == 'pid-oversized':
            write(marker, '321 88 ' + '8'*1000 + ' 87\n')

        def snapshot():
            return [(s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
                    for item in (path, worker, intent, marker)
                    if item.exists() for s in [item.lstat()]]

        before = snapshot()
        p = subprocess.run([*command, key, case], check=True, capture_output=True, timeout=3)
        ok = case in ('healthy', 'dht')
        fixture.require(not p.stderr and p.stdout == (b'1\n' if ok else b'0\n'), (key, case, p))
        if case not in ('swap-lock', 'swap-intent'):
            fixture.require(before == snapshot(), (key, case, 'changed object'))
        # Compare accepted cases with the actual healthy wrapper branch.
        if ok:
            write(root / 'fake-stat', master.read_text())
            result = subprocess.run([shell, 'recover'], cwd=root, env=dict(PATH=str(root / 'bin')),
                                    capture_output=True, timeout=3)
            fixture.require(result.returncode == 3 and not result.stdout and not result.stderr,
                            (key, case, result))
            fixture.require(not (runtime / 'recovery-attempts').exists(), 'attempt charged')
            with path.open('a') as released:
                fcntl.flock(released, fcntl.LOCK_EX | fcntl.LOCK_NB)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc', default='cc')
    parser.add_argument('--runner', help='optional qemu-arm path for the static probe only')
    args = parser.parse_args()
    scripts = fixture.sources('ref')
    common = ('healthy maintenance shutdown unavailable bad-mode unsafe-runtime bad-intent nul '
              'wrong-intent intent-link intent-hardlink lock-link lock-dirty lock-missing busy')
    cases = dict(
        rt=(common + ' dht hold auto-missing auto-link alias generation client-generation ppid exe '
            'zombie stat-short stat-missing stat-split record-link record-fifo zero trailing invalid-port '
            'no-lf pid-invalid pid-oversized guard-change guard-error swap-lock swap-intent'),
        observer=(common + ' worker-free worker-missing worker-replaced worker-link worker-dirty worker-error'))
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        root = folder / 'root'
        command = compile_replay(args, folder, root)
        for key, names in cases.items():
            for case in names.split():
                root.mkdir()
                run_case(root, command, scripts, key, case)
                shutil.rmtree(root)
    print(json.dumps({key: len(names.split()) for key, names in cases.items()}, sort_keys=True))


if __name__ == '__main__':
    main()
