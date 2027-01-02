# SPDX-License-Identifier: GPL-3.0-or-later
"""Adapt the archived GROW512 fixture into a private, isolated experiment."""
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

from read04.mdcheck.replay import digest, require

HERE = Path(__file__).parent
DOSES = '''
echo 2097152 > /proc/sys/net/core/wmem_max
run_dose() {
    sync
    echo 3 >/proc/sys/vm/drop_caches
    grep -qx 128 "$ra"
    echo "BEGIN $*"
    /mnt/probe "$@"
    dmesg -c | grep -E 'PLX |BUG:|WARNING: CPU:|Oops:|Call trace:'
    echo "END $*"
}
for kind in local drain queue; do
    run_dose "$kind" 128
    run_dose "$kind" 256
done
'''


def run(root, build, dest, slow, shifted=0):
    orig = root/'out/lab-results/grow512-191/guest/trial02'
    require(digest(orig/'guest.py')=='d87e51a403bdd727a37ff774ba24a0921b42bbec50c72e4296865e0950a8c4e6', 'runner')
    require(digest(orig/'services.sh')=='943aa62475c2069d0f3a2cf44a467b58274f259c9a8eb37dc504efd3263281ee', 'services')
    require(digest(build/'native')==json.loads((build/'build.json').read_text())['native'], 'kernel')
    dest.mkdir(mode=0o700)
    shutil.copytree(orig/'d16',dest/'d16')
    shutil.copyfile(build/'native',dest/'d16/native')
    shutil.copyfile(HERE/'probe.c',dest/'probe.c')
    if shifted:
        c = (HERE/'probe.c').read_text()
        c = c.replace('ref[8*M]', 'ref[8*M+M/4]')
        c = c.replace('read(f,ref,sizeof(ref)) == sizeof(ref)', 'read(f,ref,8*M) == 8*M')
        c = c.replace('CHECK(fd >= 0);', """CHECK(fd >= 0 && lseek(fd,M/8,SEEK_SET)==M/8);
        memcpy(ref+8*M,ref,M/4);""")
        c = c.replace('pos/4096,pending', 'pos/4096+32,pending')
        for v in ['pos','consumed']:
            c = c.replace('ref+'+v+'%sizeof(ref)', 'ref+('+v+'+M/8)%(8*M)')
        (dest/'probe.c').write_text(c)
    runner = (orig/'guest.py').read_text()
    runner = runner.replace('test "$i" -lt 33','test "$i" -lt 5')
    runner = runner.replace("if suite == 'write' else l.exact", "if suite in ('write','streambig') else l.exact")
    if slow:
        runner = runner.replace('    return saved(binary,opts,**kwargs)', """    for i, opt in enumerate(opts):
        if opt.startswith(('id=md0,file=', 'id=md1,file=')):
            opts[i] += ',throttling.bps-read=16777216'
    return saved(binary,opts,**kwargs)""")
    (dest/'guest.py').write_text(runner)
    script = (orig/'services.sh').read_text()
    script = script[:script.index('/mnt/probe seed')] + DOSES + script[script.index('ifconfig lo '):]
    script = script.replace('run_dose nfs 0 128 270336 128', '''run_dose nfs 128
grep 'READ:' /proc/self/mountstats
run_dose nfs 256''')
    (dest/'services.sh').write_text(script)
    env = dict(os.environ, R=str(root), G=str(root/'out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest'))
    sp.run([sys.executable,'-B','guest.py','trial:d16:up:streambig'],cwd=dest,env=env,check=True)


if __name__ == '__main__':
    run(*(Path(p).resolve() for p in sys.argv[1:4]),int(sys.argv[4]),int(sys.argv[5]))
