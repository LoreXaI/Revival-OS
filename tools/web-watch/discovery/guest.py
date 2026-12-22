# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated guest only. Real procfs and IPv4 LISTEN, simulated service executables."""
from pathlib import Path
import ipaddress
import json
import shutil
import sys
import subprocess as sp

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from run import bench, boot, E


def measure(out):
    out.mkdir(mode=0o700)
    bench.build(out)
    root = out/'root'
    for app in 'flock readlink mktemp start-stop-daemon'.split():
        (root/'bin'/app).symlink_to('busybox')
    (root/'etc/passwd').write_text('root:x:0:0::/:/bin/sh\nrevival-web:x:1002:1002::/:/bin/false\n')
    flags=[E['ARMCC'],'-std=c11','-Os','-Wall','-Wextra','-Werror','-s']
    sp.run(flags+['-static', HERE/'listener.c','-o',root/'web'],check=True)
    for service in ('avahi-daemon','smbd','wsdd2'):
        shutil.copy(root/'web',root/'usr/sbin'/service)
    lib=root/'usr/libexec/revival'
    lib.mkdir(parents=True,exist_ok=True)
    sp.run(flags+[HERE/'discovery-smb-listening.c','-o',lib/'discovery-smb-listening'],check=True)
    stock=HERE.parents[2]/'buildroot/full-system/discovery/revival-discovery'
    shutil.copyfile(stock,root/'stock')
    sp.run(['patch','--batch','--fuzz=0','-s','-o',root/'helper',root/'stock',HERE/'helper.patch'],check=True)
    for name in ('stock','helper'):
        (root/name).chmod(0o755)
    init=(root/'init').read_text()
    addr=ipaddress.IPv4Address(0x0a000002)
    script=(HERE/'check.sh').read_text().replace('@ADDR@',str(addr)).replace('@NET@',str(ipaddress.IPv4Network((addr,24),strict=False)))
    (root/'init').write_text(init[:init.index('child=$$')]+script)
    (out/'trial.ext4').unlink()
    sp.run(['mkfs.ext4','-q','-d',root,out/'trial.ext4','48M'],check=True)
    text=boot(out)
    rows=[line.split()[1:] for line in text.splitlines() if line.startswith('DISC ')]
    if not ('DISC_OK' in text and 'Kernel panic' not in text and
            [r[0] for r in rows]==['stock','helper','helper','stock']):
        raise ValueError('incomplete guest')
    return dict(cycles=8,results=[dict(name=n,tasks=int(t),cpu_ticks=int(c)) for n,t,c in rows],
                sha256={k:bench.sha(root/k) for k in ('stock','helper','usr/libexec/revival/discovery-smb-listening','web','init')},
                console=bench.sha(out/'console'),fit_allowed=False)


if __name__=='__main__':
    print(json.dumps(measure(Path(sys.argv[1]).resolve()),sort_keys=True,indent=2))
