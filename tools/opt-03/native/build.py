#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a standalone laboratory supervisor. No installation or transport."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FULL = HERE.parents[2] / 'buildroot/full-system'
SUP = '313dfe956fca8536f8ebf1ee65e8ee9730d61bdf25a43e0c443898bc3979d2d9'
ADMIT = '0296f3a256bd2a5c8d21b02dfc9cdf762d9c0a2b543ac47cd47d444c350e99f0'
SOURCES = ['supervise.c', 'fileservices.c', 'managed.c', 'discovery.c']
FLAGS = ['-std=c11', '-O2', '-Wall', '-Wextra', '-Wshadow', '-Werror', '-static', '-s']


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def read(file, expected):
    if file.is_symlink() or sha(file) != expected:
        raise ValueError(f'changed policy {file.name}')
    return file.read_text(encoding='ascii')


def fallback(source):
    # The caller owns check.lock. Do not reopen it or drop it across exec.
    before = '\n    exec 9>"$run/check.lock"'
    if source.count(before) != 1 or source.count('    flock -n 9 || exit 0') != 1:
        raise ValueError('check lock')
    return source.replace(before, '\n    [ /proc/self/fd/9 -ef "$run/check.lock" ] || exit 1')


def headers(directory, policy, source, busybox='/bin/busybox'):
    (directory/'sn-admission.h').write_text(policy)
    (directory/'sn-check.h').write_text(
        '#define SN_BUSYBOX ' + json.dumps(busybox) + '\n' +
        'static const char sn_check[] = ' + json.dumps(fallback(source)) + ';\n')


def compile_core(cc, target, headers_dir, *extra):
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    subprocess.run([cc, *FLAGS, '-I', headers_dir, *extra, *(HERE/f for f in SOURCES),
                    '-o', target], check=True)


def build(cc, output, measure=False):
    with tempfile.TemporaryDirectory() as work:
        d = Path(work)
        headers(d, read(FULL/'storage-protection/admission.h', ADMIT),
                read(FULL/'revival-supervise', SUP))
        compile_core(cc, output, d, *(['-DSN_MEASURE'] if measure else []))
        return {'sha256': sha(output), 'size': output.stat().st_size,
                'measure': measure,
                'inputs': {f: sha(HERE/f) for f in SOURCES + ['build.py']},
                'reference': SUP, 'admission': ADMIT, 'locked_check': sha(d/'sn-check.h')}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cc', required=True)
    ap.add_argument('--measure', action='store_true', help='emit cycle witnesses on pipe FD 7')
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    print(json.dumps(build(args.cc, args.output, args.measure), indent=2, sort_keys=True))
