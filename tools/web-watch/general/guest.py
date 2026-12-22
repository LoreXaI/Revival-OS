# SPDX-License-Identifier: GPL-3.0-or-later
"""One QK-01 boot. No production service or client traffic."""
import json
from pathlib import Path
import subprocess as sp
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from run import bench, boot, E

def measure(out):
    out.mkdir(mode=0o700)
    bench.build(out)
    root=out/'root'
    sp.run([E['ARMCC'],'-static','-std=c11','-O2','-Wall','-Wextra','-Werror','-s',
            HERE/'fanout.c','-o',root/'fan'],check=True)
    init=(root/'init').read_text()
    (root/'init').write_text(init[:init.index('child=$$')]+'''
for mode in 0 1 1 0; do /fan "$mode"; done
echo FAN_DONE
/bin/busybox reboot -f
''')
    (out/'trial.ext4').unlink()
    sp.run(['mkfs.ext4','-q','-d',root,out/'trial.ext4','48M'],check=True)
    text=boot(out)
    rows=[list(map(int,x.split()[1:])) for x in text.splitlines() if x.startswith('FAN ')]
    if not ('FAN_DONE' in text and 'Kernel panic' not in text and
            [r[0] for r in rows]==[0,1,1,0] and all(len(r)==6 and r[1]==64 for r in rows)):
        raise ValueError('incomplete fanout')
    return dict(rows=rows,fields=['hub','rounds','worker_cpu_us','elapsed_ns','voluntary','maxrss_KiB'],
                source=bench.sha(HERE/'fanout.c'),arm=bench.sha(root/'fan'),console=bench.sha(out/'console'),
                fit_allowed=False)

if __name__=='__main__':
    print(json.dumps(measure(Path(sys.argv[1]).resolve()),sort_keys=True,indent=2))
