#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit both deployment profiles and optionally boot the assembled read-only ARM image."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shlex
import shutil
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
AUDIT = HERE / 'workload/launch-audit.py'
LAUNCH = 'usr/sbin/revival-supervise'
NATIVE = 'usr/libexec/revival/supervise-native'
START = 'etc/init.d/S58revival-supervise'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_profile_handoff():
    kit = (HERE.parents[1] / 'kit/build-preview-template.sh').read_text()
    profile = kit.split('\nenvironment=(\n', 1)[1].split('\n)\n', 1)[0].splitlines()
    for key in ('REVIVAL_STABLE', 'REVIVAL_NATIVE_SUPERVISION'):
        selected = [line.strip() for line in profile if line.strip().startswith(key + '=')]
        if selected != [key + '=1']:
            raise ValueError('missing integrated preview setting ' + key)
    # Exercise the actual positional argument map at the fakeroot boundary.
    # Running install-supervision.sh alone cannot catch an unset child variable.
    source = (HERE / 'build-ext4-root.sh').read_text()
    before, child = source.split("<<'SCRIPT'\n", 1)
    argv = shlex.split(before.rsplit('fakeroot -- bash -se -- ', 1)[1].replace('\\\n', ''))
    binding = child.split('mkdir "$scratch/root"', 1)[0]
    for mode in ('0', '1'):
        values = [mode if arg == '$native_supervision' else arg for arg in argv]
        script = binding + 'printf "%s" "$native_supervision"'
        got = sp.check_output(['bash', '-c', script, 'child', *values], text=True, env={})
        if got != mode:
            raise ValueError('supervisor selection lost at fakeroot boundary')


def host(root, buildroot, cc):
    check_profile_handoff()
    # Reuse the service launch test's minimal Buildroot layout.
    shutil.copytree(buildroot/'package/initscripts/init.d', root/'etc/init.d')
    shutil.copy(buildroot/'package/busybox/inittab', root/'etc')
    (root/'sbin').mkdir()
    (root/'sbin/init').symlink_to('../bin/busybox')
    (root/'bin').mkdir()
    shutil.copy(shutil.which('busybox'), root/'bin/busybox')
    install = ['sh', HERE/'install-supervision.sh', root]
    checked = []

    def audit(label, reject=None, pin=None):
        cmd = [AUDIT, root]
        if pin:
            cmd.extend(['--native-supervisor-sha256', pin])
        r = sp.run(cmd, capture_output=True, text=True, timeout=10)
        if r.returncode != int(bool(reject)) or (reject and f'/{reject}:' not in r.stderr):
            raise ValueError((label, r.stderr))
        checked.append(label)

    sp.run(install, check=True)
    audit('shell')
    shell = (root/LAUNCH).read_bytes()
    receipt = sp.check_output([*install, cc], text=True).strip()
    worker = root/NATIVE
    if receipt != digest(worker):
        raise ValueError('worker substituted during installation')
    audit('build', pin=receipt)
    audit('release')
    audit('wrong receipt', NATIVE, '0'*64)
    code = worker.read_bytes()
    worker.write_bytes(code + b'SN_CYCLE')
    audit('instrumented', NATIVE, digest(worker))
    worker.write_bytes(code)
    worker.chmod(0o644)
    audit('disabled', NATIVE)
    worker.chmod(0o755)
    launcher = (root/LAUNCH).read_bytes()
    (root/LAUNCH).write_bytes(shell)
    audit('orphan', LAUNCH)
    (root/LAUNCH).write_bytes(launcher)
    pins = {name: digest(root/name) for name in (NATIVE, LAUNCH, START)}
    worker.unlink()
    audit('missing', LAUNCH)
    worker.symlink_to('/bin/busybox')
    audit('link', NATIVE)
    worker.unlink()
    sp.run(install, check=True)
    audit('rollback')
    return {'checks': checked, 'files': pins}


def guest(args, pins, work):
    image = args.p1.resolve(strict=True)
    if not image.is_file() or digest(image) != args.sha256:
        raise ValueError('expected reviewed P1')
    if ',' in str(image) or ',' in str(work):
        raise ValueError('QEMU drive path')
    tools = work/'tools'
    tools.mkdir()
    shutil.copy(HERE/'test-native-supervision-guest.sh', tools/'test')
    (tools/'manifest').write_text(''.join(f'{pin}  /{name}\n' for name, pin in pins.items()))
    drive = work/'tools.raw'
    sp.run(['mkfs.ext4', '-qF', '-O', '^orphan_file', '-d', tools, drive, '8M'], check=True)
    # Same VersatilePB and direct shell as tools/opt-03/native/guest/run.sh.
    cmd = [args.qemu, '-M', 'versatilepb', '-cpu', 'arm926', '-m', '256',
           '-nographic', '-no-reboot', '-nic', 'none', '-audio', 'none',
           '-kernel', args.kernel, '-dtb', args.dtb,
           '-drive', f'file={image},if=scsi,format=raw,readonly=on',
           '-drive', f'file={drive},if=scsi,format=raw,readonly=on',
           '-append', 'root=/dev/sda rootwait ro rootflags=noload console=ttyAMA0,115200 init=/bin/sh']
    with args.console.open('xb') as f:
        # Send only after init is ready. The VM has no network or data disks.
        import pexpect
        with pexpect.spawn(str(cmd[0]), list(map(str, cmd[1:])), timeout=70) as vm:
            vm.logfile_read = f
            vm.expect_exact(b'Run /bin/sh as init process')
            vm.expect_exact(b'# ')
            vm.sendline(b'mount -t ext4 -o ro,noload /dev/sdb /mnt && sh -e /mnt/test; echo DONE=$?; exec reboot -f')
            vm.expect(pexpect.EOF)
    lines = args.console.read_bytes().splitlines()
    if (vm.exitstatus != 0 or digest(image) != args.sha256 or
            [s for s in lines if s in (b'PASS_NATIVE', b'PASS_SHELL', b'DONE=0')] !=
            [b'PASS_NATIVE', b'PASS_SHELL', b'DONE=0']):
        raise ValueError('guest or postflight failed')
    return dict(p1=args.sha256, console=digest(args.console), kernel=digest(args.kernel),
                dtb=digest(args.dtb), native=True, shell=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('buildroot', type=Path)
    ap.add_argument('--arm-cc', required=True)
    for name in ('p1', 'kernel', 'dtb', 'console', 'qemu'):
        ap.add_argument('--'+name, type=Path)
    ap.add_argument('--sha256')
    args = ap.parse_args()
    optional = [args.p1, args.kernel, args.dtb, args.console, args.qemu, args.sha256]
    if any(optional) and not all(optional):
        ap.error('guest requires all optional arguments')
    with tempfile.TemporaryDirectory() as tmp:
        result = host(Path(tmp)/'root', args.buildroot, args.arm_cc)
        if args.p1:
            result['guest'] = guest(args, result['files'], Path(tmp))
        print(json.dumps(result, indent=2, sort_keys=True))
