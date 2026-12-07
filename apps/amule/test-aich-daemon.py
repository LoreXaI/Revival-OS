#!/usr/bin/env python3
"""Exercise the production ARM amuled binary in a networkless ARM926 VM and check native hash stores."""
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import pexpect
import re
import runpy
import shlex
import shutil
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ORACLE = runpy.run_path(str(HERE / 'test-aich-records.py'))
MODES = ['stock', 'software', 'unavailable', 'direct', 'short', 'send', 'kat', 'mismatch', 'parallel', 'resume', 'known-root']


def config(dirpath, i):
    (dirpath / 'temp').mkdir(parents=True)
    (dirpath / 'amule.conf').write_text(
        f'''[eMule]
Autoconnect=0
Reconnect=0
ConnectToED2K=0
ConnectToKad=0
Serverlist=0
IPFilterAutoLoad=0
NewVersionCheck=0
GeoIPAutoUpdate=0
UPnPEnabled=0
AddServerListFromServer=0
AddServerListFromClient=0
Address=127.0.0.1
Port={15000 + i*10}
UDPDisable=1
UDPPort={15001 + i*10}
TempDir=/mnt/{dirpath.name}/temp
IncomingDir=/mnt/share
[ExternalConnect]
AcceptExternalConnections=1
ECAddress=127.0.0.1
ECPort={15002 + i*10}
ECPassword=9dd4e461268c8034f5c8564e155c67a6
RequireEncryption=1
''')


def setup(args, tmp):
    stage = tmp / 'fs'
    share = stage / 'share'
    share.mkdir(parents=True)
    shutil.copytree(args.payload, stage / 'app')
    shutil.copy2(stage / 'app/bin/amuled', stage / 'app/bin/stock')
    shutil.copy2(args.daemon, stage / 'app/bin/amuled')
    sp.run([args.cc, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-fPIC', '-shared',
            HERE / 'test-aich-transport.c', '-ldl', '-o', stage / 'transport-fixture.so'], check=True)
    expected = []
    sizes = [1, 65535, 65536, 65537, ORACLE['LEAF']-1, ORACLE['LEAF'], ORACLE['LEAF']+1,
             ORACLE['PART']-1, ORACLE['PART'], ORACLE['PART']+1, 2*ORACLE['PART']+73]
    for size in sizes:
        path = share / f'synthetic-{size}.bin'
        path.write_bytes(hashlib.shake_256(f'aMule AICH qualification {size}'.encode()).digest(size))
        expected.append(ORACLE['fixture'](path))
    (share / 'empty.bin').touch()
    for i, mode in enumerate(MODES):
        config(stage / mode, i)
    (args.output / 'fixture-hashes.json').write_text(json.dumps(expected, indent=2) + '\n')
    size = 1 + sum(24 + 20*len(f['leaves']) for f in expected)
    runner = stage / 'run'
    runner.write_text(f'''#!/bin/sh
set -eu
mode=$1
fault=${{2:-}}
cd /mnt/$mode
export HOME=$PWD LC_ALL=C REVIVAL_AMULE_AICH_STATS=1
if [ "$mode" = software ]; then export REVIVAL_AMULE_AICH_CESA=0; fi
if [ "$mode" != software ] && [ "$mode" != unavailable ] && [ "$mode" != stock ]; then
    export LD_PRELOAD=/mnt/transport-fixture.so LAB_AICH_FAULT=$fault
fi
binary=amuled
if [ "$mode" = stock ]; then binary=stock; fi
exec /mnt/app/bin/$binary -c "$PWD" --log-stdout
''')
    runner.chmod(0o755)
    expect = stage / 'wait'
    expect.write_text(f'''#!/bin/sh
set -eu
dir=/mnt/$1
for t in $(seq 1 200); do
    if [ -f "$dir/known2_64.met" ] && [ "$(wc -c <"$dir/known2_64.met")" -eq {size} ]; then exit 0; fi
    kill -0 "$(cat "$dir/pid")" || break
    sleep 0.1
done
tail -25 "$dir/engine.log"
exit 1
''')
    expect.chmod(0o755)
    disk = tmp / 'test.ext4'
    with disk.open('xb') as f:
        f.truncate(160 * 2**20)
    sp.run(['mkfs.ext4', '-q', '-d', stage, disk], check=True)
    return disk, expected


def run_guest(args, disk):
    cmd = ['-M', 'versatilepb', '-cpu', 'arm926', '-m', '256', '-nographic', '-no-reboot',
           '-audio', 'none', '-nic', 'none', '-kernel', str(args.kernel), '-dtb', str(args.dtb),
           '-drive', f'file={args.root},if=scsi,format=raw,readonly=on',
           '-drive', f'file={disk},if=scsi,format=raw',
           '-append', 'console=ttyAMA0,115200 root=/dev/sda rootwait ro rootflags=noload init=/bin/sh panic=-1']
    shell = runpy.run_path(str(REPO / 'buildroot/phase5/test-services-qemu.py'))['shell']
    with (args.output / 'arm926.console').open('w') as stream, ExitStack() as stack:
        g = pexpect.spawn(str(args.qemu), cmd, encoding='utf8', codec_errors='replace', timeout=60)
        g.logfile_read = stream
        stack.callback(g.close, force=True)
        g.expect(r'# $')
        shell(g, 'mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount /dev/sdb /mnt && '
                 'mount -t tmpfs -o mode=1777 tmpfs /tmp && mount -t tmpfs tmpfs /run && ip link set lo up && '
                 "grep -q sha1-generic /proc/crypto && ! grep -q mv-sha1 /proc/crypto && ! ip route | grep -q default")

        def start(mode, fault=''):
            shell(g, f'/mnt/run {mode} {fault} >>/mnt/{mode}/engine.log 2>&1 & echo $! >/mnt/{mode}/pid')

        def stop(mode):
            shell(g, f'kill -TERM $(cat /mnt/{mode}/pid) && wait $(cat /mnt/{mode}/pid)')

        for mode in MODES:
            if mode == 'parallel':  # It shares a kernel with the direct run.
                continue
            if mode == 'resume':
                start(mode, 'pause')
                shell(g, 'for i in $(seq 1 100); do grep -q LAB_AICH_WORK_IN_FLIGHT /mnt/resume/engine.log && break; '
                         'sleep 0.1; done; grep -q LAB_AICH_WORK_IN_FLIGHT /mnt/resume/engine.log')
                stop(mode)
                shell(g, 'test ! -e /mnt/resume/known2_64.met || '
                         'test "$(wc -c </mnt/resume/known2_64.met)" -lt "$(wc -c </mnt/stock/known2_64.met)"')
            if mode == 'known-root':
                shell(g, 'cp /mnt/stock/known.met /mnt/known-root/known.met && test ! -e /mnt/known-root/known2_64.met')
            if mode == 'direct':
                start('parallel')
            start(mode, mode if mode != 'resume' else '')
            shell(g, f'/mnt/wait {mode}')
            stop(mode)
            if mode == 'direct':
                shell(g, '/mnt/wait parallel')
                stop('parallel')
            print(f'PASS real ARM926 daemon scan and orderly stop {mode}', flush=True)
        shell(g, 'sync && umount /mnt')


def verify(args, disk, expected):
    for mode in MODES:
        folder = args.output / mode
        folder.mkdir(exist_ok=True)
        for name in ['known2_64.met', 'known.met', 'engine.log']:
            sp.run(['debugfs', '-R', f'dump /{mode}/{name} {folder/name}', disk],
                   check=True, stdout=sp.DEVNULL, stderr=sp.PIPE)
        print(mode, ORACLE['check'](expected, folder/'known2_64.met', folder/'known.met'))
        log = (folder/'engine.log').read_text(errors='replace')
        if mode == 'known-root':
            assert 'revival-aich ' not in log and 'Rebuilding AICH hashset for file:' in log
            print('PASS cached AICH master hashes retained the unmodified software rebuild')
        if mode in ('stock', 'known-root'):
            continue
        rows = [tuple(map(int,m)) for m in re.findall(
            r'revival-aich part=(\d+) hw=(\d+) fallback=(\d+) small=(\d+) checked=(\d+) mismatches=(\d+)',log)]
        assert rows, mode
        hw, fb, small, checked, mis = [sum(r[i] for r in rows) for i in range(1,6)]
        assert small > 0
        if mode in ('direct','parallel','resume'):
            assert hw > 50 and fb == 0 and checked > 0 and 'KAT=pass' in log, mode
        elif mode == 'software':
            assert hw == fb == checked == 0, mode
        elif mode == 'unavailable':
            assert hw == 0 and fb > 0 and 'KAT=pass' not in log, mode
        elif mode == 'kat':
            assert 'KAT=fail' in log and hw == 0 and fb > 0, mode
        elif mode == 'mismatch':
            assert 'KAT=pass' in log and mis > 0 and fb > 0, mode
        else:
            assert 'KAT=pass' in log and hw > 0 and fb > 0, mode
        print(f'{mode} hw={hw} fallback={fb} small={small} checked={checked} mismatches={mis}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ['qemu','kernel','dtb','root','payload','daemon','cc','output']:
        parser.add_argument('--'+opt, required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='revival-aich-vm-', dir='/dev/shm') as temp:
        disk, expected = setup(args, Path(temp))
        run_guest(args, disk)
        verify(args, disk, expected)
