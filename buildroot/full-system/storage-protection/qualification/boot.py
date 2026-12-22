# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a disposable ext4 tree with no external disks or network."""
from pathlib import Path
import hashlib
import json
import os
import runpy
import shutil
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ENV = os.environ
CC = ENV['ARMCC']
JAN = Path(ENV['ARMJSON'])
P1 = Path(ENV['P1'])
REF = Path(ENV['LEG'])
NEW = HERE.parent
KERNEL = "2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819"
TREE = "c206bc0262f5573d19b640473b989c6b72a35b3171c70ff33add562e951cd216"


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def build(out):
    root = out/'root'
    for name in ('dev', 'proc', 'run', 'bin', 'lib'):
        (root/name).mkdir(parents=True)
    (root/'qk-tx').touch()
    for name in ['bin/busybox', 'lib/ld-linux.so.3', 'lib/libresolv.so.2', 'lib/libc.so.6']:
        shutil.copy(P1/name, root/name)
    shutil.copy(HERE/'guest.sh', root/'init')
    (root/'init').chmod(0o755)
    flags = [CC, '-std=c11', '-O2', '-static', '-D_FILE_OFFSET_BITS=64', '-Wall', '-Wextra', '-Werror']
    subprocess.run(flags+[HERE/'meter.c', '-o', root/'meter'], check=True)
    for name, src in [('base', REF), ('tx', NEW)]:
        subprocess.run(flags+['-I'+str(JAN/'include'), src/'storage-protection.c',
                              JAN/'lib/libjansson.a', '-o', root/name], check=True)
    subprocess.run(flags+['-DSYS01_TEST', '-I'+str(JAN/'include'), NEW/'storage-protection.c',
                          JAN/'lib/libjansson.a', '-o', root/'cut'], check=True)
    guard = (NEW/'storage-protection.sh').read_text()
    if guard.count('/proc/uptime') != 1 or guard.count('/run/revival-storage-protection') != 1:
        raise ValueError('guard time source or path')
    # Preserve the real reader's rejection of a symlink as the guard root.
    guard = guard.replace('/run/revival-storage-protection', '/run/c/run/revival-storage-protection')
    (root/'guard').write_text(guard.replace('/proc/uptime', '/run/c/proc/uptime'))
    lab = runpy.run_path(str(NEW/'test-storage-protection.py'))['Fixture'](root/'fixture', [])
    lab.write('sys/class/block/md72/md/degraded', '0\n')
    lab.write('proc/uptime', '3210.50 0.00\n')
    lab.write('run/revival-storage-health/protection-input',
              '3205\n40 sdb standby - - passed good 1 -\n41 sdc standby - - passed good 2 -\n')
    subprocess.run(['mkfs.ext4', '-q', '-d', root, out/'trial.ext4', '48M'], check=True)
    subprocess.run(['e2fsck', '-fn', out/'trial.ext4'], check=True, stdout=subprocess.DEVNULL)
    return {f.name: digest(f) for f in (root/'base', root/'tx', root/'meter', root/'cut', root/'guard', root/'init', root/'bin/busybox')}


def boot(out, order):
    log = out/f'console-{order}'
    with log.open('xb') as f:
        subprocess.run([ENV['QSYS'], '-M', 'versatilepb', '-cpu', 'arm926', '-m', '256',
                        '-smp', '1', '-nic', 'none', '-display', 'none', '-monitor', 'none',
                        '-serial', 'stdio', '-snapshot', '-no-reboot', '-icount', 'shift=3,sleep=off',
                        '-rtc', 'clock=vm,base=2026-01-01T00:00:00', '-kernel', ENV['ZI'],
                        '-dtb', ENV['DTB'], '-drive', f'if=scsi,file={out}/trial.ext4,format=raw',
                        '-append', f'console=ttyAMA0 root=/dev/sda rootwait rw init=/init panic=-1 qk_tx=1 -- {order}'],
                       stdout=f, stderr=subprocess.STDOUT, check=True, timeout=180)
    lines = log.read_text().splitlines()
    rows = [list(map(int, x.split()[1:])) for x in lines if x.startswith('TX_ROW ')]
    expected = [(i, order ^ (i % 2) ^ j) for i in range(32) for j in (0, 1)]
    if ([(r[0],r[1]) for r in rows] != expected or lines.count('TX_DONE') != 1
            or any('Kernel panic' in x for x in lines)):
        raise ValueError(f'guest incomplete, inspect {log.name}')
    stages = [x.split()[1] for x in lines if x.startswith('TX_RECOVERED ')]
    if stages != ['staging', 'prepared', 'gate', 'history', 'proof', 'dequeue']:
        raise ValueError('recovery incomplete')
    return dict(recovered=stages, order=order, console_sha256=digest(log), rows=rows,
                history_bytes=[int(x.split()[1]) for x in lines if x.startswith('TX_HISTORY ')])


def summarize(boots):
    result = {}
    for key, name in enumerate(('base', 'tx')):
        rows = [r for boot in boots for r in boot['rows'] if r[1] == key]
        result[name] = dict(n=len(rows), cpu_us_mean=statistics.mean(r[2]+r[3] for r in rows),
                            wall_ns_median=statistics.median(r[4] for r in rows),
                            maxrss_kib=max(r[5] for r in rows),
                            minor_faults_median=statistics.median(r[6] for r in rows))
    return result


if __name__ == '__main__':
    dest = Path(sys.argv[1]).resolve()
    if digest(ENV['ZI']) != KERNEL or digest(ENV['DTB']) != TREE:
        raise ValueError('QK kernel or device tree')
    dest.mkdir()
    pins = build(dest)
    boots = [boot(dest, order) for order in (0, 1)]
    summary = summarize(boots)
    result = dict(sha256=pins, kernel=KERNEL, dtb=TREE, summary=summary, boots=boots,
                  fields=['pair', 'variant', 'user_us', 'system_us', 'elapsed_ns', 'maxrss_kib', 'minflt'])
    (dest/'guest.json').write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')
    print(summary)
