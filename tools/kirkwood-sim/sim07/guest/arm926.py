"""One independent SIM-07 service test. Prepare without booting, consume once."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
QK = HERE.parents[1] / 'qk01'
PINS = QK / 'inputs.json'
PLAN = dict(schema='sim07-arm926-v1', order='ABBA', requests=16, depth=1,
            response_bytes=65536, service_cpu_ns=80_000_000, pause_ns=130_000_000,
            work_cpu_ns=20_000_000, concurrent='B', split='validation', fit=False)
WAITS = dict(PLAN, schema='sim07-arm926-wait-v1', pause_ns=300_000_000,
             concurrent=None, work_cpu_ns=0,
             wait_ns={'A': [80_000_000]*16, 'B': [0, 0, 0, 320_000_000]*4})
CC = ('legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/'
      'host/opt/ext-toolchain/bin/arm-linux-gcc')
FLAGS = '-static -s -Os -Wall -Wextra -Werror -march=armv5te -mfloat-abi=soft'.split()
OPTIONS = ('-M versatilepb -cpu arm926 -smp 1 -m 256 -nographic -no-reboot '
           '-audio none -monitor none -nic none').split()
APPEND = 'console=ttyAMA0,115200 root=/dev/sda rootwait ro rootflags=noload init=/init panic=-1 quiet'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def write(path, data):
    with path.open('x') as out:
        print(json.dumps(data, sort_keys=True, indent=2), file=out)


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def inputs(lab):
    pin = json.loads(PINS.read_text())
    keys = ('qemu', 'system_arm', 'kernel', 'kconfig', 'dtb', 'dtc')
    paths = {k: lab / pin['paths'][k] for k in keys}
    for key in keys:
        require(sha(paths[key]) == pin['sha256'][key], 'input drift ' + key)
    paths.update(cc=lab / CC, source=HERE / 'service.c', runner=Path(__file__),
                 qk_helper=QK / 'guest' / '__init__.py', qk_manifest=PINS)
    return paths


def identity(p, out):
    media = {k: out / k for k in ('fs/init', 'root.ext4', 'seeded.dtb')}
    return {k: sha(v) for k, v in {**p, **media}.items()}


def prepare(paths, out, waiting):
    # Reuse the entropy injection of the ARM926 fixture, without an SMB root.
    sys.path.insert(0, str(QK))
    from guest import seed_dtb
    out.mkdir(mode=0o700)
    seed_dtb(paths, out / 'seeded.dtb')
    fs = out / 'fs'
    for name in ('dev', 'proc'):
        (fs / name).mkdir(parents=True)
    env = dict(os.environ, TMPDIR=str(out))
    flags = FLAGS + (['-DWAIT_PROFILE'] if waiting else [])
    sp.run([paths['cc'], *flags, paths['source'], '-o', fs / 'init'],
           env=env, check=True, timeout=30)
    disk = out / 'root.ext4'
    with disk.open('xb') as f:
        f.truncate(8*1024*1024)
    sp.run(['mkfs.ext4', '-q', '-F', '-O', '^has_journal', '-d', fs, disk],
           env=env, check=True, timeout=10)
    sp.run(['e2fsck', '-fn', disk], env=env, check=True, timeout=10)
    write(out / 'plan.json', dict(plan=WAITS if waiting else PLAN, session=out.name, sha256=identity(paths, out),
                                  compiler=flags, machine=OPTIONS, append=APPEND))
    print(sha(out / 'plan.json'))


def run(paths, out, pin, freeze):
    require(sha(out / 'plan.json') == pin, 'plan mismatch')
    plan = json.loads((out / 'plan.json').read_text())
    require(plan['session'] == out.name and plan['plan'] in (PLAN, WAITS), 'plan drift')
    require(identity(paths, out) == plan['sha256'], 'source or medium drift')
    require(re.fullmatch('[a-f0-9]{64}', freeze or ''), 'freeze receipt required')
    write(out / 'start.json', dict(plan_sha256=pin, freeze_sha256=freeze,
                                    host_start_ns=time.time_ns()))
    argv = [paths['qemu'], *OPTIONS, '-kernel', paths['kernel'], '-dtb', out / 'seeded.dtb',
            '-drive', f'file={out}/root.ext4,if=scsi,format=raw,snapshot=on', '-append', APPEND]
    rc = None
    try:
        with (out / 'console.log').open('xb') as log:
            rc = sp.run(argv, stdin=sp.DEVNULL, stdout=log, stderr=sp.STDOUT, timeout=90,
                        env=dict(os.environ, TMPDIR=str(out))).returncode
    finally:
        end = dict(rc=rc, host_end_ns=time.time_ns(), sha256=identity(paths, out),
                   console_sha256=sha(out / 'console.log'))
        write(out / 'end.json', end)
    require(rc == 0 and end['sha256'] == plan['sha256'], 'guest failed or input changed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'run'))
    parser.add_argument('--lab', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--wait-profile', action='store_true', help='prepare the waiting experiment')
    parser.add_argument('--plan-sha256')
    parser.add_argument('--freeze-sha256')
    args = parser.parse_args()
    os.umask(0o077)
    out = args.out.resolve()
    require(',' not in str(out), 'invalid output name')
    paths = inputs(args.lab.resolve())
    if args.action == 'prepare':
        prepare(paths, out, args.wait_profile)
    else:
        require(not args.wait_profile, 'the pinned plan already selects the profile')
        run(paths, out, args.plan_sha256, args.freeze_sha256)


if __name__ == '__main__':
    main()
