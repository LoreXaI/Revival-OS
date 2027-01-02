# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the same read oracle over a file larger than guest memory."""
from pathlib import Path
import sys
from unittest.mock import patch
from .suite import guest, HERE, MODES, require, sub, DOSES

def run(root,build,dest):
    old=guest.sp.run
    def launch(*args,**kw):
        base=kw['cwd']
        file=base/'services.sh'
        text=file.read_text()
        start=text.index('cat "$ctrl/filecache"')
        end=text.index('umount /tmp/nfs-read',start)
        file.write_text(text[:start]+'''for size in 128 256; do
    dose exact "$size"
    grep 'READ:' /proc/self/mountstats
done
dose swap 128
grep 'READ:' /proc/self/mountstats
dose long 256
grep 'READ:' /proc/self/mountstats
'''+text[end:])
        (base/'probe.c').write_bytes((HERE/'long.c').read_bytes())
        runner=base/'guest.py'
        s=sub(runner.read_text(),"larger if suite == 'write'", "larger if suite == 'streambig'")
        s=s.replace('6148*b.M','516*b.M').replace('6144*2048','512*2048')
        runner.write_text(s)
        return old(*args,**kw)
    do=DOSES.split('for kind')[0]+'''
i=5
while test "$i" -lt 34; do cat /mnt/payload >> "$data/big"; i=$((i+1)); done
sync
dose disk 128
'''
    with patch.object(guest,'DOSES',do),patch.object(guest.sp,'run',launch):
        guest.run(root,build,dest,False)

if __name__=='__main__':
    r,d,m,trial=sys.argv[1:]
    require(m in MODES,'mode')
    run(Path(r),Path(d)/m,Path(d)/m/trial)
