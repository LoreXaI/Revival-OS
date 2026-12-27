# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the F6 sysfs callbacks and real T0/F2.5 control code in an ARM926 TU."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

if __package__:
    from . import review_decode
else:
    import review_decode

HERE = Path(__file__).resolve().parent
ARM = HERE.parent / 'f25' / 'arm'
DRIVER = HERE.parent / 'f6_driver'


def once(body, needle, replacement):
    if body.count(needle) != 1:
        raise ValueError(f'wrong input for {needle!r}')
    return body.replace(needle, replacement)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(src, work):
    if digest(src) != '0e052cbe9cb5cef073ba98f3fb8c7ba03979040399ed58e770238565415b5ed0':
        raise ValueError('unexpected F6 driver source')
    driver = src.read_text()
    if not ('dev->sysfs_groups[0] = &f6_group;' in driver and
            driver.index('dev->sysfs_groups[0] = &f6_group;') < driver.index('err = register_netdev(dev);')):
        raise ValueError('missing per-device F6 group before registration')
    for inc in ('f6.inc', 'f6_counts.inc'):
        once(driver, (DRIVER / inc).read_text().rstrip(), '')
    # F2.5 extracts the original kernel parameter code and procfs readers.
    # Only the net_device and kernel services in its shim are replaced.
    shim = once((ARM / 'shim.h').read_text(),
                'struct net_device { int ifindex; };',
                '#include "netdev.h"')
    (work / 'shim.h').write_text(shim)
    body = subprocess.check_output([sys.executable, '-B', ARM / 'harness.py', src], text=True)
    body = once(body, '#include "exercise.h"', '#include "checks.h"')
    # Exercise the actual completion branch and wire format. The return
    # value of napi_complete_done and MMIO are supplied by the fixture.
    start = driver.index('bool conditional = READ_ONCE(mp->f6_mode)')
    end = driver.index('#else', start)
    snippet = driver[start:end]
    if snippet.count('napi_complete_done(') != 1 or snippet.count('writel(') != 1:
        raise ValueError('F6 completion boundary changed')
    (work / 'complete.inc').write_text('#ifdef CONFIG_MV643XX_ETH_T0\n' + snippet + '#endif\n')
    (work / 'fixture.c').write_text(body)
    flags = ['-std=gnu11', '-Wall', '-Werror', '-Wno-unused-variable',
             '-Wno-unused-function', '-Wno-unused-const-variable', '-march=armv5te',
             '-marm', '-mfloat-abi=soft', '-static', '-O2']
    subprocess.run([os.environ['CC'], *flags, '-I', work, '-I', HERE, '-I', DRIVER, 'fixture.c',
                    '-o', 'fixture'], cwd=work, check=True)
    result = subprocess.check_output([os.environ['QEMU'], '-cpu', 'arm926', './fixture'],
                                     cwd=work, text=True, timeout=30)
    decoded = review_decode.inspect(work)
    files = [ARM / 'shim.h', ARM / 'harness.py', HERE / 'netdev.h',
             HERE / "checks.h", HERE / "exports.h", Path(__file__), DRIVER / "f6.inc",
             DRIVER / "f6_counts.inc", HERE / "review_decode.py", Path(review_decode.decode.__file__),
             Path(review_decode.poll_decode.__file__)]
    return {'scope': 'qemu-arm user, synthetic devices, no kernel or hardware timing',
            'driver_sha256': digest(src), 'inputs': {p.name: digest(p) for p in files},
            'flags': flags, 'result': json.loads(result), 'wire': decoded,
            'samples': {p.name: digest(p) for p in sorted(work.glob('ge?.*'))}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assembled", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR']) as work:
        print(json.dumps(run(args.assembled.resolve(), Path(work)), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
