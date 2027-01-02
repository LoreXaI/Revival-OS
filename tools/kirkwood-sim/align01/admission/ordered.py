# SPDX-License-Identifier: GPL-3.0-or-later
"""One application thread, controlled permutations, no mount on the host."""
from pathlib import Path
import sys
from unittest.mock import patch
from .guest import guest,HERE

def boot(root,out):
    old=guest.sp.run
    def launch(*args,**kw):
        file=kw['cwd']/'services.sh'
        text=file.read_text()
        start=text.index('cat "$ctrl/filecache"')
        end=text.index('umount /tmp/nfs-read',start)
        file.write_text(text[:start]+'''for p in 0 1 2 3 4 5; do
    run_dose nfs "$p"
    grep 'READ:' /proc/self/mountstats
done
'''+text[end:])
        (file.parent/'probe.c').write_bytes((HERE/'ordered.c').read_bytes())
        return old(*args,**kw)
    do=guest.DOSES.split('for kind')[0].replace('    /mnt/probe "$@"','''    echo 1 > /proc/align_trace
    /mnt/probe "$@"
    cat /proc/align_trace''')
    do+='''for kind in local drain; do
    run_dose "$kind" 1
done
'''
    with patch.object(guest,'DOSES',do),patch.object(guest.sp,'run',launch):
        guest.run(root,out,out/'ordered',False)

if __name__=='__main__':
    boot(*map(Path,sys.argv[1:]))
