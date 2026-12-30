#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the uninstrumented worker and extend only the run branch of the pinned shell."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1] / 'tools/opt-03/native/build.py'
POINT = '    run)\n'
HOOK = '''        native=/usr/libexec/revival/supervise-native
        if [ -f "$native" ] && [ ! -L "$native" ] && [ -x "$native" ]; then
            exec "$native" run
        fi
'''


def install(root, cc):
    kit = runpy.run_path(str(KIT))
    policy = kit['read'](HERE / 'revival-supervise', kit['SUP'])
    if policy.count(POINT) != 1:
        raise ValueError('ambiguous worker entry point')
    with tempfile.TemporaryDirectory() as work:
        worker = Path(work) / 'supervise-native'
        launcher = Path(work) / 'revival-supervise'
        launcher.write_text(policy.replace(POINT, POINT + HOOK), encoding='ascii')
        report = kit['build'](cc, worker, measure=False)
        if report['measure'] or b'SN_CYCLE' in worker.read_bytes():
            raise ValueError('measurement worker prohibited')
        for src, name in ((worker, 'usr/libexec/revival/supervise-native'),
                          (launcher, 'usr/sbin/revival-supervise')):
            subprocess.run(['install', '-D', '-m', '0755', src, root / name], check=True)
        # Build receipt for the subsequent merged-root check, not a release pin.
        print(report['sha256'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('cc')
    args = parser.parse_args()
    install(args.root.resolve(strict=True), args.cc)
