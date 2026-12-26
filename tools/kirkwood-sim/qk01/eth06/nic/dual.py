# SPDX-License-Identifier: GPL-3.0-or-later
"""Functional two-lane test for the private ARM926 guest only."""
import argparse
import json
from pathlib import Path
import subprocess

if __package__:
    from .guest import INIT, sha
else:
    from guest import INIT, sha


def parse(lines):
    marks = [line for line in lines if line.startswith(('NS_', 'DUAL_'))]
    if marks != ['DUAL_ISOLATED', 'DUAL_RETURNED', 'NS_PCI_EXIT=0']:
        raise ValueError(marks)
    rows = [list(map(int, line.split()[1:])) for line in lines if line.startswith('FLOW ')]
    if len(rows) != 54 or any(len(row) != 9 for row in rows):
        raise ValueError("flow frame")
    expected = [(lanes, bits, rate, first)
                for rate in (0, 2, 4) for lanes in (1, 2)
                for bits in range(1 << lanes) for first in range(lanes)]
    results = []
    for i, key in enumerate(expected, 1):
        lanes, bits, rate, first = key
        sample = sorted((r for r in rows if r[0] == i), key=lambda r: r[5])
        if [r[:6] for r in sample] != [[i, *key, k] for k in range(lanes)]:
            raise ValueError('matrix')
        for *_, start, end, gap in sample:
            if not (0 < start < end and 0 < gap <= end-start):
                raise ValueError('clock')
        overlap = min(r[7] for r in sample)-max(r[6] for r in sample)
        results.append(dict(id=i, directions=['rx' if bits & 1 << k else 'tx'
                                              for k in range(lanes)],
                            per_lane_MiB_s=rate or None, first_sender=first,
                            receiver_first_last_gap_ns=[r[6:] for r in sample],
                            simultaneous_ns=max(0, overlap) if lanes == 2 else None))
    return results


def main():
    parser = argparse.ArgumentParser()
    for name in ('cc', 'qemu', 'kernel', 'dtb', 'busybox', 'exit', 'cpio', 'out'):
        parser.add_argument('--'+name, type=Path, required=True)
    p = parser.parse_args()
    out = p.out.resolve()
    out.mkdir(mode=0o700)
    src = Path(__file__).with_suffix('.c')
    inputs = {k: sha(v) for k, v in vars(p).items() if k != 'out'}
    for source in (src, src.with_name('return.c'), src.with_name('guest.py')):
        inputs[source.name] = sha(source)
    subprocess.run([p.cc, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-s', '-static', '-o', out/'probe', src], check=True)
    (out/'init').write_text(INIT)
    layout = """dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
dir /proc 0755 0 0
dir /sys 0755 0 0
dir /bin 0755 0 0
"""
    for name, file in [('init', out/'init'), ('bin/busybox', p.busybox),
                       ('guest-exit', p.exit), ('probe', out/'probe')]:
        layout += f'file /{name} {file} 0755 0 0\n'
    (out/'list').write_text(layout)
    raw = subprocess.check_output([p.cpio, '-t', '1796052516', out/'list'])
    ram = out/'initrd.gz'
    ram.write_bytes(subprocess.check_output(['gzip', '-n', '-1'], input=raw))
    cmd = [p.qemu, '-M', 'versatilepb', '-cpu', 'arm926', '-m', '256',
           '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
           '-icount', 'shift=3,sleep=off', '-nic', 'none', '-no-reboot',
           '-kernel', p.kernel, '-dtb', p.dtb, '-initrd', ram,
           '-append', 'console=ttyAMA0 rdinit=/init panic=1']
    for i in range(4):
        cmd += ['-netdev', f'hubport,id=n{i},hubid={7+i//2}', '-device',
                f'rtl8139,romfile=,netdev=n{i},mac=52:54:00:12:34:0{i+1}']
    with (out/'log').open('xb') as log:
        subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT,
                       stdin=subprocess.DEVNULL, timeout=100)
    cases = parse((out/'log').read_text(errors='replace').splitlines())
    (out/'dual.json').write_text(json.dumps(dict(inputs=inputs, cases=cases,
        initrd_sha256=sha(ram), probe_sha256=sha(out/'probe'), log_sha256=sha(out/'log'),
        block_B=16384, blocks_per_flow=32, clock='guest icount shift=3',
        scope='QEMU ARM926 4x8139cp, 2 internal hubs, 4 netns, no physical timing'),
        sort_keys=True, indent=2)+'\n')


if __name__ == '__main__':
    main()
