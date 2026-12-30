"""Split the control-process death test across two independent guest boots."""
from pathlib import Path
import os
import shutil
import sys
import tempfile

here = Path(__file__).resolve().parent
sys.path.insert(0,str(here/'md'))
import runpy
boot = runpy.run_path(str(here/'md'/'guest.py'))['boot']
os.umask(0o077)
lab, v, p1, output, seed, extra = (Path(s).resolve() for s in sys.argv[1:])
output.mkdir(mode=0o700)
script = (here/'job.sh').read_text()
first = script[:script.index('if test "$scenario" = kill ||')] + '''
test -f /run/killed
test -f "$state/storage-layout-integrity-pending"
test ! -d /sys/block/md0
umount "$state"
sync
echo COLD-HOLD
'''
second = script[:script.index('mdadm --assemble')].replace('mkfs.ext4 -qF /dev/sdd', '') + '''
cd /tmp
layout=/mnt/layout
test -f "$state/storage-layout-integrity-pending"
test -f "$state/storage-layout-hold"
read -r uuid fs boot rest <"$state/storage-layout-hold"
test "$boot" != "$(cat /proc/sys/kernel/random/boot_id)"
if /usr/sbin/revival-raid-startup resume; then exit 70; fi
test ! -d /sys/block/md0
$layout status >/run/status
grep -q '"phase":"partial"' /run/status
$layout bbl-reconcile >/run/verdict
grep -x ready /run/verdict
test ! -e "$state/storage-layout-integrity-pending"
test -e "$state/storage-layout-hold"
test ! -e /sys/block/md0
echo read-only >/run/revival-smb-read-only.active.off
echo read-only >/run/revival-nfs-read-only.active.off
"$bin/storage-layout-managed" bbl-mount "$uuid" "$fs"
test -f /run/revival-smb-read-only.active
test -f /run/revival-nfs-read-only.active
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
mdadm --stop /dev/md0
umount "$state"
echo COLD-RECOVERED
'''
with tempfile.TemporaryDirectory() as work:
    k = Path(work)/'tools'
    shutil.copytree(extra,k)
    (k/'scenario').write_text('kill\n')
    for i, contents in enumerate((first, second)):
        s = Path(work)/'case.sh'
        s.write_text(contents)
        root = output/str(i)
        boot(lab,v,p1,root,s,seed,k,persistent=True)
        seed = root
