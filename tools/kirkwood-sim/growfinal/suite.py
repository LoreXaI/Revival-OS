# SPDX-License-Identifier: GPL-3.0-or-later
"""One multi-contrast boot per variant, no real device or host mount."""
from pathlib import Path
import sys
from unittest.mock import patch
from pipeline01.arm import guest
from align01.admission.guest import sub, HERE as OLD
from .variants import MODES, require
HERE=Path(__file__).parent

def probe():
    base=sub((guest.HERE/'probe.c').read_text(),'int main(','static int regular(')
    perm=(OLD/'ordered.c').read_text()
    perm='#define K (M/8)\n'+perm[perm.index('int main('):]
    perm=sub(perm,'int main(','static int ordered(')
    # Same amount and order of useful data. A second fd populates a marker.
    point='CHECK(i<160 && !seen[i]++);'
    perm=sub(perm,point,'''if (j==79 && (pattern==6 || pattern==7)) {
            unsigned off = (pattern==6 ? 224 : 80)*K;
            int other = open("/tmp/data/big",O_RDONLY);
            CHECK(other >= 0 && !posix_fadvise(other,0,0,POSIX_FADV_RANDOM));
            CHECK(pread(other,buf,K,off)==K && !close(other));
            CHECK(!memcmp(buf,ref+off%sizeof(ref),K));
        }
        '''+point)
    return '\n'.join([base,perm,(guest.HERE/'cache.inc').read_text(),(HERE/'extra.inc').read_text()])

DOSES=r'''
echo 2097152 > /proc/sys/net/core/wmem_max
stats() {
    grep '^cpu ' /proc/stat
    for m in sdb sdc; do cat "/sys/block/$m/stat"; done
    grep -E '^(pgscan_kswapd|pgscan_direct|oom_kill|workingset_refault_file) ' /proc/vmstat
}
dose() {
    sync
    echo 3 >/proc/sys/vm/drop_caches
    grep -qx 128 "$ra"
    echo "GF $*"
    if test "$1" = cache; then /mnt/probe seed "$2"; fi
    if test "$1-$2" = edge-14; then echo v > /proc/align_trace
    else echo 1 > /proc/align_trace; fi
    stats
    if test "$1" = cache; then /mnt/probe drain 128
    else /mnt/probe "$@"; fi
    stats
    cat /proc/align_trace
    echo 1 >/proc/align_trace
    dmesg -c | grep -E 'PLX |BUG:|WARNING: CPU:|Oops:|Call trace:' || :
    echo "DONE $*"
}
for kind in local drain queue; do
    dose "$kind" 128
    dose "$kind" 256
done
for id in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do dose edge "$id"; done
for s in 0 32 128; do dose cache "$s"; done
'''
NET=r'''
for i in 0 1 2 3 4 5 6 7; do
    dose perm "$i"
    grep 'READ:' /proc/self/mountstats
done
for i in 128 256; do
    dose seq "$i"
    grep 'READ:' /proc/self/mountstats
done
'''

def run(root,build,dest):
    old=guest.sp.run
    def launch(*args,**kw):
        file=kw['cwd']/'services.sh'
        text=file.read_text()
        start=text.index('cat "$ctrl/filecache"')
        end=text.index('umount /tmp/nfs-read',start)
        file.write_text(text[:start]+NET+text[end:])
        (file.parent/'probe.c').write_text(probe())
        return old(*args,**kw)
    with patch.object(guest,'DOSES',DOSES),patch.object(guest.sp,'run',launch):
        guest.run(root,build,dest,False)

if __name__=='__main__':
    r,d,m,trial=sys.argv[1:]
    require(m in MODES,'mode')
    run(Path(r),Path(d)/m,Path(d)/m/trial)
