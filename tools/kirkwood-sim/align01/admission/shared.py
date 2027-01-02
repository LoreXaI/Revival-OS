# SPDX-License-Identifier: GPL-3.0-or-later
"""One additional guest. A second fd populates a marker range or a distant control."""
from pathlib import Path
import sys
from unittest.mock import patch
from .guest import guest,HERE,sub

def boot(root,out):
    old=guest.sp.run
    def launch(*args,**kw):
        file=kw['cwd']/'services.sh'
        text=file.read_text()
        start=text.index('cat "$ctrl/filecache"')
        end=text.index('umount /tmp/nfs-read',start)
        file.write_text(text[:start]+'''for p in 6 7; do
    run_dose nfs "$p"
    grep 'READ:' /proc/self/mountstats
done
'''+text[end:])
        before='CHECK(i<160 && !seen[i]++);'
        code=sub((HERE/'ordered.c').read_text(),before,'''if (j==79) {
            unsigned off = (pattern == 6 ? 224 : 80)*K;
            int other = open("/tmp/data/big",O_RDONLY);
            CHECK(other >= 0 && !posix_fadvise(other,0,0,POSIX_FADV_RANDOM));
            CHECK(pread(other,buf,K,off)==K && !close(other));
            CHECK(!memcmp(buf,ref+off%sizeof(ref),K));
        }
        '''+before)
        (file.parent/'probe.c').write_text(code)
        return old(*args,**kw)
    do=guest.DOSES.split('for kind')[0].replace('    /mnt/probe "$@"','''    echo 1 > /proc/align_trace
    /mnt/probe "$@"
    cat /proc/align_trace''')
    do+='''for kind in local drain; do
    run_dose "$kind" 6
    run_dose "$kind" 7
done
'''
    with patch.object(guest,'DOSES',do),patch.object(guest.sp,'run',launch):
        guest.run(root,out,out/'shared',False)

if __name__=='__main__':
    boot(*map(Path,sys.argv[1:]))
