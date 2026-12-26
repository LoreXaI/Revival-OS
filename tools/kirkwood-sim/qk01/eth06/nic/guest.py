# SPDX-License-Identifier: GPL-3.0-or-later
"""ARM926-only PCI return. Internal QEMU hub, no network backend or disk."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import tempfile

EXPECTED = """NS_PCI_DOWN_ON_BOOT
NS_MOVE_OK
NS_WILDCARD_SEPARATE_OK
NS_TCP_4096_OK
NS_UNICAST_BROADCAST_MULTICAST_SEPARATE
NS_DUPLICATE_LOCAL_ADDRESS_SEPARATE
NS_READY_WITH_LIVE_SOCKETS
NS_SOCKET_RETAINS_DOMAIN
NS_LOST_LAST_REF_PCI_DOWN_NO_ADDRESS
NS_EXPLICIT_PCI_RETURN_DOWN_NO_ADDRESS
NS_MANAGEMENT_OK
NS_PCI_EXIT=0""".splitlines()

INIT = """#!/bin/busybox sh
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs -o ro sysfs /sys
/probe
/bin/busybox cat <<RESULT
NS_PCI_EXIT=$?
RESULT
/guest-exit
"""


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(p, out):
    src = Path(__file__).with_name('return.c')
    probe = out/'probe'
    subprocess.run([p.cc, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-s', '-static', '-o', probe, src], check=True)
    (out/'init').write_text(INIT)
    layout = """dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
dir /proc 0755 0 0
dir /sys 0755 0 0
dir /bin 0755 0 0
"""
    for name, file in [('init', out/'init'), ('bin/busybox', p.busybox),
                       ('guest-exit', p.exit), ('probe', probe)]:
        layout += f'file /{name} {file} 0755 0 0\n'
    (out/'list').write_text(layout)
    raw = subprocess.check_output([p.cpio, '-t', '1796052516', out/'list'])
    initrd = out/'initrd.gz'
    initrd.write_bytes(subprocess.check_output(['gzip', '-n', '-1'], input=raw))
    return dict(probe=sha(probe), initrd=sha(initrd), source=sha(src))


def restart(path):
    with socket.socket(socket.AF_UNIX) as control:
        control.settimeout(3)
        control.connect(path)
        with control.makefile('rb') as messages:
            if 'QMP' not in json.loads(messages.readline()):
                raise ValueError('missing QMP greeting')
            for command in ('qmp_capabilities', 'system_reset'):
                control.sendall(json.dumps({'execute': command}).encode()+b'\n')
                while True:
                    message = json.loads(messages.readline())
                    if 'event' in message:
                        continue
                    if 'return' not in message:
                        raise ValueError(command)
                    break


def guest(p, out, monitor):
    # This monitor exists only inside the private temporary directory.
    cmd = [p.qemu, '-M', 'versatilepb', '-cpu', 'arm926', '-m', '256',
           '-display', 'none', '-monitor', 'none', '-qmp', 'unix:'+monitor+',server=on,wait=off',
           '-serial', 'stdio', '-icount', 'shift=3,sleep=off', '-nic', 'none',
           '-kernel', p.kernel, '-dtb', p.dtb, '-initrd', out/'initrd.gz',
           '-append', 'console=ttyAMA0 rdinit=/init panic=1']
    for i in [1, 2]:
        cmd += ['-netdev', f'hubport,id=n{i},hubid=7', '-device',
                f'rtl8139,romfile=,netdev=n{i},mac=52:54:00:12:34:0{i}']
    markers = []
    with (out/'log').open('xb') as log, subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT) as vm:
        try:
            for line in vm.stdout:
                log.write(line)
                line = line.rstrip().decode('ascii', 'replace')
                if not line.startswith('NS_'):
                    continue
                markers.append(line)
                if line.startswith('NS_FAIL'):
                    break
                if line == EXPECTED[6]:
                    if len(markers) == 7:
                        restart(monitor)
                    else:
                        vm.stdin.write(b'\n')
                        vm.stdin.flush()
                if line.startswith('NS_PCI_EXIT='):
                    break
        finally:
            if vm.poll() is None:
                vm.terminate()
                try:
                    vm.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    vm.kill()
                    vm.wait()
                    raise
    if markers != EXPECTED[:7]+EXPECTED:
        raise ValueError(markers)
    return markers


def main():
    parser = argparse.ArgumentParser()
    for name in ('cc', 'qemu', 'kernel', 'dtb', 'busybox', 'exit', 'cpio', 'out'):
        parser.add_argument('--'+name, type=Path, required=True)
    p = parser.parse_args()
    out = p.out.resolve()
    out.mkdir(mode=0o700)
    inputs = {k:sha(v) for k,v in vars(p).items() if k != 'out'}
    inputs.update(prepare(p, out))
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        markers = guest(p, out, tmp+'/m')
    report = dict(inputs=inputs, markers=markers, log_sha256=sha(out/'log'),
                  scope='ARM926 VersatilePB, two 8139cp on one internal hub, no host network or disks',
                  limitations='Minimal initramfs. No H3, Marvell, production boot scripts or physical link.')
    (out/'guest.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')


if __name__ == '__main__':
    main()
