# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the steady-state web checks on a private single-endpoint ARM926 VM."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess as sp
import sys

from inject import overlay
from web_census import SOURCES, pinned, require

HERE = Path(__file__).resolve().parent
ENV = os.environ
KERNEL = "2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819"
TREE = "c206bc0262f5573d19b640473b989c6b72a35b3171c70ff33add562e951cd216"
BUSYBOX = "2140553f24b1b34d1e29cba688e003dab85dca619bee1d67102a1e748979a897"
CASES = ('base', 'shell', 'stat', 'c')


def sha(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def build(out):
    require(sha(ENV['ZI']) == KERNEL and sha(ENV['DTB']) == TREE, 'QK inputs')
    src = {k: pinned(Path(ENV['SYS' if k == 'V' else 'W'])/file, pin).decode()
           for k, (file, pin) in SOURCES.items()}
    root = out/'root'
    for name in ('dev', 'proc', 'sys', 'run', 'bin', 'lib', 'etc/revival', 'var/lib/revival-state',
                 'usr/sbin', 'usr/lib/revival', 'usr/libexec/revival', 'usr/libexec/revival-observer'):
        (root/name).mkdir(parents=True)
    (root/'qk-web').touch()
    for name in ('bin/busybox', 'lib/ld-linux.so.3', 'lib/libresolv.so.2', 'lib/libc.so.6'):
        shutil.copy(Path(ENV['P1'])/name, root/name)
    require(sha(root/'bin/busybox') == BUSYBOX, 'BusyBox')
    for app in 'sh mount grep cat cp ls stat id ip awk hostname cmp cut sha256sum mkdir sleep mv chmod chown ln rm rmdir'.split():
        (root/'bin'/app).symlink_to('busybox')
    shutil.copy(HERE/'checks.sh', root/'checks.sh')
    (root/'opaque').write_bytes(b'QK-web-fixture\n'*40)
    net = root/'usr/libexec/revival/network-native'
    net.write_text(src['N'])
    net.chmod(0o755)
    common = root/'etc/revival/network-common'
    shutil.copy(Path(ENV['W'])/'recovery/firstboot-qualification/network-common', common)
    require(sha(common) == '673f50e31a4e7394eff84d77b6ee37519d07f6a9bfa16f8955c6b00ca8eee550', 'network')
    helper = root/'usr/libexec/revival-observer/store-read'
    sp.run([ENV['ARMCC'], '-std=c11', '-Os', '-Wall', '-Wextra', '-Werror', '-s',
            HERE/'store.c', '-o', helper], check=True)
    for name in CASES:
        policy = src['P' if name == 'base' else 'V']
        (root/f'policy-{name}').write_text(policy)
        tls = root/f'tls-{name}'
        tls.write_text(overlay(src['T'], policy, 'shell' if name == 'base' else name))
        tls.chmod(0o755)
        # Separate race fixture, never reached inside the timed interval.
        marker = '    digest=$(fingerprint "$path")'
        body = tls.read_text()
        require(body.count(marker) == 1, 'stamp injection')
        swap = root/f'race-{name}'
        swap.write_text(body.replace(marker, '    mv "$store/temp" "$store/auto-port"\n'+marker))
        swap.chmod(0o755)
    auto = src['A']
    loop = auto[auto.index('    while kill -0'):auto.index('    detach\n', auto.index('    while kill -0'))]
    require(loop.count('sleep 2 7>&-') == 1, 'loop guard')
    loop = loop.replace('sleep 2 7>&-', 'sleep 2 7>&- || exit 4\n        return 0') + '    exit 3'
    address = str(ipaddress.IPv4Address(0x0a000002))
    init = (HERE/'guest.sh').read_text().replace('@ADDR@', address).replace('@LOOP@', loop)
    order = [x for i in range(8) for x in CASES[::1 if i%2 == 0 else -1]]
    (root/'init').write_text(init.replace('@ORDER@', ' '.join(order)))
    (root/'init').chmod(0o755)
    sp.run(['mkfs.ext4', '-q', '-d', root, out/'trial.ext4', '48M'], check=True)
    return order, {str(f.relative_to(root)):sha(f) for f in sorted(root.rglob('*'))
                   if not f.is_symlink() and f.is_file()}


def boot(out):
    out.mkdir(mode=0o700)
    order, files = build(out)
    log = out/'console'
    with log.open('xb') as f:
        sp.run([ENV['QSYS'], '-M', 'versatilepb', '-cpu', 'arm926', '-m', '256',
                '-smp', '1', '-nic', 'none', '-netdev', 'hubport,id=internal,hubid=0',
                '-device', 'rtl8139,netdev=internal,romfile=', '-display', 'none', '-monitor', 'none',
                '-serial', 'stdio', '-snapshot', '-no-reboot', '-icount', 'shift=3,sleep=off',
                '-rtc', 'clock=vm,base=2026-01-01T00:00:00', '-kernel', ENV['ZI'],
                '-dtb', ENV['DTB'], '-drive', f'if=scsi,file={out}/trial.ext4,format=raw',
                '-append', 'console=ttyAMA0 root=/dev/sda rootwait rw init=/init panic=-1 qk_web=1'],
               stdout=f, stderr=sp.STDOUT, check=True, timeout=180)
    lines = log.read_text().splitlines()
    rows = [x.split()[1:] for x in lines if x.startswith('WEB_ROW ')]
    require([r[0] for r in rows] == order and lines.count('QK_WEB_DONE') == 1
            and not any('Kernel panic' in x for x in lines), 'guest incomplete')
    checks = 'auto direct-ip low high device small large null newline leading malformed mode owner hardlink symlink swapped native native-mode during'.split()
    require([r for r in lines if r.startswith('WEB_CHECK')] ==
            [f'WEB_CHECK {v} {c}' for v in CASES for c in checks], 'guest checks')
    require(lines.count('WEB_MISSING_HELPER_REJECTED') == 1, 'missing helper')
    report = {}
    for case in CASES:
        births, ticks = zip(*[(int(p), int(c)) for name, p, c in rows if name == case])
        require(min(ticks) > 0 and min(births) > 0, 'counter boundaries')
        require(set(births) == {dict(base=36, shell=30, stat=28, c=24)[case]}, 'unexpected task count')
        report[case] = dict(processes=births, cpu_ticks=ticks, mean_ticks=statistics.mean(ticks))
    return dict(schema='web-cycle-qk-v1', order=order, variants=report, checks_per_variant=checks, files=files,
                kernel=KERNEL, dtb=TREE, qemu=sha(ENV['QSYS']), console_sha256=sha(log))


if __name__ == '__main__':
    print(json.dumps(boot(Path(sys.argv[1]).resolve()), indent=2, sort_keys=True))
