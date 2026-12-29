#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline replay of the check opening with two real files per generation."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory
import opening


def pair(folder, suffix, rev, stamp, flags, last):
    gate = folder / ('gate' + suffix)
    proof = folder / ('gate-proof' + suffix)
    gate.write_text(f'v1 {stamp} {flags}\n')
    token = f'v1 {rev} {gate.stat().st_ino} {stamp} {flags} {last}'
    proof.write_text(token + '\n')
    for f in (gate, proof):
        f.chmod(0o644)
    return token


def replay(cmd, label, expected):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        quiet = '0 0 0 0 0'
        stamp = 600
        old = pair(path, '', 100, stamp, quiet, quiet)
        new_bits = [0]*5
        history = [0]*5
        if label.startswith('activation'):
            history[int(label[-1])] = 150
        if label.startswith('block'):
            k = int(label[-1])
            new_bits[k] = 1
            history[k] = 200
        rev = 99 if label == 'regression' else 200
        later = 599 if label == 'older' else 601
        pair(path, '.new', rev, later, ' '.join(map(str, new_bits)), ' '.join(map(str, history)))
        if label in ('overflow', 'pending'):
            (path/label).touch()
        if label == 'permissions':
            (path/'gate').chmod(0o600)
        if label == 'format':
            (path/'gate-proof').write_text('v1 1\n')
        if label == 'acquisition':
            (path/'gate-proof').write_text('')
        if label == 'bad-next':
            (path/'gate-proof.new').write_text('v1 1\n')
        if label == 'symlink':
            (path/'gate-proof').unlink()
            (path/'gate-proof').symlink_to('gate-proof.new')
        (path/'uptime').write_text('931.00 0\n' if label == 'expired' else '610.00 0\n')
        body = opening.functions().replace('/run/revival-storage-protection', '"$PWD"')
        body = body.replace('prefix=0:0:1:644', f'prefix={os.getuid()}:{os.getgid()}:1:644')
        body = body.replace('</proc/uptime', '<uptime')
        # Force the race between descriptor validation and pathname checkout.
        if label not in ('ordinary', 'expired', 'stat-failure'):
            body = opening.once(body, opening.TYPED_CHECKOUT.splitlines()[0],
                '''    if [ -e gate.new ]; then
        mv gate.new gate || exit 99
        mv gate-proof.new gate-proof || exit 99
    fi
''' + opening.TYPED_CHECKOUT.splitlines()[0])
        stat = shlex.join(cmd[:-1]+['stat']) if label != 'stat-failure' else 'false'
        shell = opening.NATIVE.read_text().split('storage_bound_gate() {')[0]
        shell += opening.BASE + opening.SCOPE + body
        shell += f"""
stat() {{ {stat} "$@"; }}
bound() {{ test '{label}' != scope; }}
no_clients() {{ :; }}
target_action=check
md=fixture
read_attribute() {{ echo check; }}
admission_hold() {{ test '{label}' = hold; }}
opening_prior='{'' if label == 'first' else old}'
opening_used={int(label == 'spent')}
{opening.ENTRY}
echo "$discarded"
"""
        result = subprocess.run(cmd, input=shell, cwd=path, text=True, capture_output=True, timeout=5)
        out = ('52\n' if label == 'clean' else '0\n') if not expected else ''
        if (result.returncode, result.stdout, result.stderr) != (expected, out, ''):
            raise ValueError((label, expected, result.returncode, result.stdout, result.stderr))
        return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('qemu', 'lib', 'busybox'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    cmd = [str(args.qemu.resolve()), '-cpu', 'arm926', '-L', str(args.lib.resolve()),
           str(args.busybox.resolve()), 'sh']
    cases = dict(ordinary=0, clean=0, pending=117, overflow=118, expired=121, scope=125, hold=51,
                 first=123, spent=123, older=124, regression=124, permissions=120, symlink=120,
                 format=120, acquisition=126)
    cases.update({'bad-next': 124, 'stat-failure': 126})
    for i in range(5):
        cases[f'activation-{i}'] = 119
        cases[f'block-{i}'] = 122
    report = dict(cases={k: replay(cmd, k, v) for k, v in cases.items()},
                  private_adapter=opening.SAMPLER_PIN, native=opening.PINS[opening.NATIVE],
                  qemu=sha256(args.qemu.read_bytes()).hexdigest(),
                  busybox=sha256(args.busybox.read_bytes()).hexdigest())
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
