# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate and run two offline ARM926 Virtio-SCSI cases, reusing DIAG-V3."""
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys

from diagv3.virtio.recipe import generate, sub
from read04.mdcheck.replay import digest, require

HERE = Path(__file__).parent
P1 = '67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa'


def run(root, images, dest, side):
    lab = root/'out'
    suite = lab/'worktrees/raid1-opt-02/tools/raid1-opt-02/guest'
    pins = json.loads((images/'build.json').read_text())
    for name in ('zImage','raid1.ko','note'):
        require(digest(images/name)==pins[name], name)
    require(side in (0,1), "side")
    dest.mkdir()
    gen = dest/'runner'
    generate(gen,side,'rw',side==0)
    script = gen/'retry.py'
    s = sub(script.read_text(), 'p=b.inputs(lab,work)', f"""
k = here/'baseline/build/linux-6.12.119/arch/arm/boot'
k.mkdir(parents=True)
(k/'zImage').write_bytes((lab/'lab-results/raid1-opt-02/c/kit/native').read_bytes())
p=b.inputs(lab,here/'baseline')
p['root_md']=lab/'lab-results/smart-final-01/a/rc2/release/candidate.ext4'
b.check(sha(p['root_md'])=='{P1}', 'root')
""")
    s = sub(s, 'c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e', pins['zImage'])
    s = sub(s, '1a71018cd335ea549ca9db9c871fda65013bfabafde20dbfba6631cf243237c5', pins['raid1.ko'])
    s = sub(s,"profile='rr-on'","profile='relative512'")
    s = sub(s,'options[\'rule\']=rule.read_text()', '''rule.write_text(rule.read_text().replace('132864','34816'))
        options['rule']=rule.read_text()''')
    s = sub(s, '    manifest={', '''    subprocess.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror",here/"pair.c","-o",kit/"pair"],check=True)
    manifest={''')
    shutil.copyfile(HERE/'pair.c',gen/'pair.c')
    script.write_text(s)
    shell = gen/'retry.sh'
    sh = shell.read_text().replace('read_region_kb','hdd_next_kib').replace('132864','34816')
    sh = sub(sh,'echo 4096 > "$sel"\ngrep -qx 4096 "$sel"','echo 512 > "$sel"\ngrep -qx 512 "$sel"')
    sh = sub(sh,"dmesg | grep 'RRPROBE' || :", "dmesg | grep 'R4 '")
    if side:
        sh = sub(sh,'readback() {','pair=1\nreadback() {')
        sh = sub(sh,'    /mnt/read "$block" > /tmp/got','''    if test "$pair" = 1; then
        pair=0
        /mnt/pair > /tmp/got
    else
        /mnt/read "$block" > /tmp/got
    fi''')
    sh = sub(sh,'echo READ-DONE;', "dmesg | grep 'R4 '; echo READ-DONE;")
    shell.write_text(sh)
    sp.run([sys.executable,'-B',script,lab,suite,images,dest/'run'],check=True)


if __name__ == '__main__':
    run(*(Path(p).resolve() for p in sys.argv[1:4]), int(sys.argv[4]))
