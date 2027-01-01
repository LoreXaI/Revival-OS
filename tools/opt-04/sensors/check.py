#!/usr/bin/env python3
"""Replay the HDD fan cache against the installed 1.91 shell, without mounting p1."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import shlex
import shutil
import subprocess
import tempfile

THERMAL = Path(__file__).resolve().parents[3] / 'buildroot/thermal-autonomy'
SOURCE = THERMAL / 'stable/fan-sensors.sh'
P1 = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
BASE = '207d210e38861faf69e24cfdee81b5180edba8486b14637a6bb00e07a4c89ebc'
SCRIPT = r"""
set -eu
. "$1"
run=$PWD sys=$PWD/sys md=$PWD/sys/class/block/md0/md dev=$PWD/dev production=0
disk=outer cached=outer first=outer now=outer
check() {
    hdd0=previous hdd1=previous
    if ! fan_cached_pair 600; then hdd0= hdd1=; fi
    [ "$disk:$cached:$first:$now" = outer:outer:outer:outer ]
    [ "$hdd0:$hdd1" = "$1" ] || { echo "expected=$1 got=$hdd0:$hdd1" >&2; exit 1; }
    printf '%s\n' "$hdd0:$hdd1"
}
if [ "$2" = records ]; then
    while read -r expected stamp power temp sampled quiet; do
        printf '%s\n0 sdb 20 spinning 24 600 -\n1 sdc 21 %s %s %s %s\n' \
            "$stamp" "$power" "$temp" "$sampled" "$quiet" > revival-storage-health/thermal
        check "$expected"
    done
else
    check "$2"
fi
"""


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def extract(image, folder, name, dst):
    data = subprocess.check_output(['debugfs', '-R', 'cat ' + name, image],
                                   stderr=subprocess.DEVNULL, timeout=10)
    if not data:
        raise ValueError(name)
    (folder / dst).write_bytes(data)


def probe(shell, source, root, expected, records='', trace=None):
    # A script file leaves stdin available for the test table.
    target = root / 'check.sh'
    target.write_text(SCRIPT)
    cmd = [*shell, target, source, expected]
    if trace:
        cmd = [shutil.which('strace'), '-qq', '-ff', '-e', 'trace=process', '-o', trace, *cmd]
    output = subprocess.check_output(cmd, cwd=root, env={'PATH': str(root / 'bin'), 'LC_ALL': 'C'},
                                     input=records, text=True, timeout=25)
    if not trace:
        return output
    births = []
    for log in trace.parent.glob(trace.name + '.*'):
        for line in log.read_text().splitlines():
            if ('CLONE_THREAD' not in line and re.match(r'(v?fork|clone3?)\(', line)
                    and re.search(r'= [1-9][0-9]*$', line)):
                births.append(line)
    return len(births)


def run(image, qemu, root):
    if sha(image) != P1:
        raise ValueError('p1')
    fixture = runpy.run_path(str(THERMAL / 'test-fan-sensors.py'))['fixture']
    fixture(root)
    (root / 'lib').mkdir()
    (root / 'bin').mkdir()
    for name in ('bin/busybox', 'lib/ld-linux.so.3', 'lib/libc.so.6', 'lib/libresolv.so.2'):
        extract(image, root, '/' + name, name)
    reference = root / 'reference'
    extract(image, root, '/usr/libexec/revival/thermal/fan-sensors.sh', reference)
    if sha(reference) != BASE:
        raise ValueError('reference')
    binary = root / 'bin/busybox'
    binary.chmod(0o700)
    arm = [qemu, '-cpu', 'arm926', '-L', root, binary]
    shell = [*arm, 'sh']
    for tool in ('cat', 'readlink'):
        wrapper = root / 'bin' / tool
        wrapper.write_text('#!/bin/sh\nexec ' + shlex.join([*map(str, arm), tool]) + ' "$@"\n')
        wrapper.chmod(0o700)

    data = dict(p1=P1, baseline=BASE, variant=sha(SOURCE), busybox=sha(binary),
                qemu_arm=sha(qemu), births={})
    records = """24:26 600 standby 26 1 -
24:30 600 standby null null -
24:43 600 standby 43 1 -
24:25 525 spinning 25 300 -
: 524 spinning 25 300 -
: 601 spinning 25 300 -
: 600 spinning 25 601 -
: 600 spinning 25 299 -
: 600 spinning 25 299 600
24:quiet:25 600 spinning 25 299 601
: 600 unknown 25 600 -
: 600 spinning null 600 -
: 600 spinning 101 600 -
: 600 spinning 25 null -
: 600 spinning 25 123456789012 -
24:26 600 spinning 26 600 -
"""
    (root / 'revival-storage-health/thermal').write_text(
        '600\n0 sdb 20 spinning 24 600 -\n1 sdc 21 standby 26 240 -\n')
    for label, src in [('ref', reference), ('cache', SOURCE)]:
        data['births'][label] = probe(shell, src, root, '24:26', trace=root / label)
    if data['births'] != {'ref': 10, 'cache': 4}:
        raise ValueError(data['births'])
    for src in (reference, SOURCE):
        if len(probe(shell, src, root, 'records', records).splitlines()) != len(records.splitlines()):
            raise ValueError('records')
    data['paired_records'] = len(records.splitlines())
    malformed = ': 600 spinning 25 009 -\n: 0599 spinning 25 600 -\n24:26 600 spinning 26 600 -\n'
    if probe(shell, SOURCE, root, 'records', malformed) != ':\n:\n24:26\n':
        raise ValueError('noncanonical uptime and recovery')
    data['noncanonical_rejected'] = 2

    publication = root / 'revival-storage-health/thermal'
    original = publication.read_text()
    for i, bad in enumerate((original.replace('sdc 21 spinning','sdc 21 unknown'),
                             original + '2 sdd 22 standby null null -\n',
                             original + 'partial')):
        publication.write_text(bad)
        if probe(shell, SOURCE, root, ':', trace=root/f'bad{i}') != 0:
            raise ValueError('rejected sample opened external helpers')
    publication.write_text(original)
    data['early_rejections_without_fork'] = 3
    sys = root / 'sys'
    link = sys / 'class/block/md0/md/rd1/block'
    disk = link.resolve().parent
    other = sys / 'devices/pci/ata7/host/block/sdc'
    usb = sys / 'devices/pci/usb1/ata7/host/block/sdc'
    for dest in (other, usb):
        shutil.copytree(disk, dest)
    # Same basename, temperature and diskseq are insufficient. Check aliases,
    # mismatched partition links, non-ATA ancestry and missing targets.
    alias = sys / 'alias'
    alias.symlink_to(disk)
    (disk / 'sdd3').mkdir()
    (disk / 'sdd3/partition').write_text('3\n')
    negative = [
        (other / 'sdc3', disk), (disk / 'sdc3', other),
        (disk / 'sdc3', disk / 'sdc3'), (disk / 'sdd3', disk),
        (disk / 'sdc3', sys / 'missing'), (sys / 'missing', disk),
        (usb / 'sdc3', usb),
    ]
    for part, parent in [*negative, (alias / 'sdc3', alias)]:
        for pointer, target in [(link, part), (sys / 'block/sdc', parent)]:
            pointer.unlink()
            pointer.symlink_to(target)
        expected = '24:26' if parent == alias else ':'
        for src in (reference, SOURCE):
            if probe(shell, src, root, expected) != expected + '\n':
                raise ValueError('identity')
    data.update(identity_rejections=len(negative), valid_aliases=1)
    return data


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('p1', type=Path)
    cli.add_argument('qemu_arm', type=Path)
    args = cli.parse_args()
    with tempfile.TemporaryDirectory(prefix='thermal-') as tmp:
        print(json.dumps(run(args.p1, args.qemu_arm.resolve(), Path(tmp)), indent=2, sort_keys=True))
