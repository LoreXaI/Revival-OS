"""Interrupt the real detached layout worker on disposable ARM926 disks.

Same guest and stubs as cold.py, separate boots, no network. Cases are before
(the shell dispatch, before mdadm) and services (SMB returned, NFS not yet).
Use the same arguments as cold.py, followed by before, services or media.
For media, pass the saved before/0 directory as seed for one extra guest.
The worker death is abrupt. The subsequent unmount and reboot are clean.
"""
from pathlib import Path
import os
import runpy
import shutil
import sys
import tempfile

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here / 'md'))
boot = runpy.run_path(str(here / 'md' / 'guest.py'))['boot']
os.umask(0o077)
lab, v, p1, output, seed, extra = (Path(s).resolve() for s in sys.argv[1:7])
case, = sys.argv[7:]
if case not in ('before', 'services', 'media') or (seed / 'state.img').exists() != (case == 'media'):
    raise ValueError('expected fresh seed except media, which requires before/0')
if case != 'media':
    output.mkdir(mode=0o700)
script = (here / 'job.sh').read_text()
names = '''
layout=/mnt/layout
pending=$state/storage-layout-integrity-pending
hold=$state/storage-layout-hold
resume=$state/storage-layout-resume
latest=$state/storage-bbl-latest
job=$state/storage-layout-job.json
smb=/run/revival-smb-read-only.active
nfs=/run/revival-nfs-read-only.active
'''
inject = r'''
cat >/run/stop-worker <<'STUB'
#!/bin/sh
set -eu
grep -q 'opt01.synthetic=1' /proc/cmdline
job=/var/lib/revival-state/storage-layout-job.json
grep -q '"mode":"enable-bbl"' "$job"
grep -q "\"phase\":\"$1\"" "$job"
p=$(sed -n 's/.*"pid":\([0-9]*\).*/\1/p' "$job")
test "$p" -gt 1 && test "$(readlink /proc/$p/exe)" = /mnt/layout || exit 99
kill -9 "$p"
touch /run/killed
STUB
case "$scenario" in
 before)
    cat >>"$bin/storage-raid-common.sh" <<'STUB'

if [ "$0" = bbl ] && [ "$5" = --update=bbl ]; then
    /bin/sh /run/stop-worker updating
    exit 1
fi
STUB
    ;;
 services)
    touch /run/interrupt ;;
esac
'''
stub = r'''start) if test -f /run/interrupt && test "$file" = /run/revival-nfs-read-only.active; then
          test -f /run/revival-smb-read-only.active && /bin/sh /run/stop-worker assembling
          exit 1
        fi
        if test -e /run/refuse'''
first = script[:script.index('if test "$scenario" = kill ||')]
first = first.replace('start) if test -e /run/refuse', stub)
first = first.replace('if echo "{$req}"', inject + '\nif echo "{$req}"')
first += names + r'''
test -f /run/killed
archive=$state/storage-bbl-$id
cmp "$latest" "$archive/intent"
test ! -e "$archive/completed"
test -f "$nfs.off" && test ! -e "$nfs" || exit 77
if test "$scenario" = before; then
    test ! -e "$resume"
    test ! -e "$archive/verified"
    cmp "$hold" "$archive/services"
    cmp "$pending" "$latest"
    test ! -d /sys/block/md0
    test ! -e "$smb"
    test -f "$smb.off"
else
    test ! -e "$hold"
    test ! -e "$pending"
    cmp "$resume" "$archive/services"
    cmp "$latest" "$archive/verified"
    test -f "$smb"
    test ! -e "$smb.off"
    (cd "$data" && sha256sum -c /mnt/payload.sha)
    umount "$data"
    mdadm --stop /dev/md0
fi
umount "$state"
sync
echo "INTERRUPTED $scenario"
'''
second = script[:script.index('mdadm --assemble')].replace('mkfs.ext4 -qF /dev/sdd', '')
second = second.replace('test "$(cat /mnt/scenario)" = silent && exit 0',
                        'test -f /run/false-success && exit 0')
second += names + r'''
cd /tmp
id=$(sed -n 's/.*"id":"\([0-9a-f]*\)".*/\1/p' "$job")
test -n "$id"
archive=$state/storage-bbl-$id
cmp "$latest" "$archive/intent"
test ! -e "$archive/completed"
read -r uuid fs boot rest <"$archive/services"
test "$boot" != "$(cat /proc/sys/kernel/random/boot_id)"
$layout status >/run/status
grep -q '"phase":"partial"' /run/status
test ! -e "$smb"
test ! -e "$nfs"
echo read-only >"$smb.off"
echo read-only >"$nfs.off"
helper=$bin/storage-layout-managed
if test "$scenario" = before; then
    test ! -e "$resume"
    cmp "$hold" "$archive/services"
    cmp "$pending" "$latest"
    /usr/sbin/revival-raid-startup start
    if /usr/sbin/revival-raid-startup resume; then exit 70; fi
    if "$helper" mount "$uuid" "$fs"; then exit 71; fi
    test ! -e /sys/block/md0
    $layout bbl-reconcile >/run/verdict
    grep -x legacy /run/verdict
    test ! -e "$pending"
    cmp "$hold" "$archive/services"
    test -f "$archive/reconciled"
    test ! -e /sys/block/md0
    ordinary=mount
    verdict=legacy
else
    test ! -e "$hold"
    test ! -e "$pending"
    cmp "$resume" "$archive/services"
    cmp "$latest" "$archive/verified"
    /usr/sbin/revival-raid-startup start || { cat /run/stamps; exit 72; }
    # BusyBox timeout watchdogs may briefly retain the startup FD. Wait
    # for the original lock, never retry a mode transition.
    (exec 4>/run/revival-raid-startup.lock
     for i in $(seq 1 32); do
         if flock -n 4; then exit 0; fi
         sleep 0.25
     done
     exit 75)
    /usr/sbin/revival-raid-read-write enable
    touch /run/refuse
    if "$helper" bbl-mount "$uuid" "$fs"; then exit 73; fi
    test -f "$smb"
    test ! -e "$nfs"
    cmp "$resume" "$archive/services"
    rm /run/refuse
    ordinary=recover
    verdict=ready
fi
if $layout bbl-reconcile; then exit 74; fi
# A false success during ordinary post-boot recovery must retain resume.
touch /run/refuse /run/false-success
if "$helper" "$ordinary" "$uuid" "$fs"; then exit 76; fi
test -f "$smb"
test ! -f "$nfs"
cmp "$resume" "$archive/services"
rm /run/refuse /run/false-success
echo "REFUSED silent $ordinary"
# An owner (config-active) alone does not ensure a working export.
touch /run/nfs-status-error
for operation in bbl-mount bbl-recover "$ordinary"; do
    if "$helper" "$operation" "$uuid" "$fs"; then exit 78; fi
    test "$(/usr/sbin/revival-nfs-read-only config-active)" = read-only
    cmp "$resume" "$archive/services"
    echo "REFUSED export $operation"
done
rm /run/nfs-status-error
# Fail the final health sample only, leaving both services active.
mv /usr/sbin/revival-storage-health-c /usr/sbin/orig-health
cat >/usr/sbin/revival-storage-health-c <<'STUB'
#!/bin/sh
if test "$1" = bbl; then
    if test -f /run/health-first; then touch /run/health-refused; exit 1; fi
    touch /run/health-first
fi
exec /usr/sbin/orig-health "$@"
STUB
chmod 755 /usr/sbin/revival-storage-health-c
if "$helper" bbl-mount "$uuid" "$fs"; then exit 79; fi
test -f /run/health-refused
cmp "$resume" "$archive/services"
mv /usr/sbin/orig-health /usr/sbin/revival-storage-health-c
echo "REFUSED final-health"
"$helper" bbl-mount "$uuid" "$fs"
test ! -e "$resume"
test ! -e "$hold"
test ! -e "$pending"
test ! -e "$archive/completed"
test "$(cat "$smb")" = read-only
test "$(cat "$nfs")" = read-only
test ! -e /run/revival-amule.active
(cd "$data" && sha256sum -c /mnt/payload.sha)
"$bin/storage-bbl-meta" plan /dev/sdb3 /dev/sdc3 - | grep "^$verdict "
umount "$data"
mdadm --stop /dev/md0
umount "$state"
echo "RECOVERED $scenario $verdict"
'''
media = (second + '\n').replace('umount "$data"',r'''
# Additional standalone synthetic consumer state. Do not edit the BBL archive.
cat >/usr/sbin/revival-media <<'EOF'
#!/bin/sh
test "$1" = volume-root || exit 1
case "$(cat /run/media-case)" in
  invalid) exit 1 ;;
  failed-output) echo /srv/revival/volumes/11111111-2222-3333-4444-555555555555; exit 1 ;;
  empty) exit 0 ;;
  malformed) echo /srv/revival/volumes/not-uuid ;;
  same) echo /srv/revival/data ;;
  moved) echo /srv/revival/volumes/11111111-2222-3333-4444-555555555555 ;;
esac
EOF
chmod 755 /usr/sbin/revival-media
cp "$archive/services" "$resume"
echo media >>"$resume"
cp "$resume" /run/saved
for what in invalid failed-output empty malformed same moved; do
    echo "$what" >/run/media-case
    if "$helper" bbl-recover "$uuid" "$fs"; then exit 90; fi
    cmp /run/saved "$resume"
    echo "MEDIA-REFUSED strict $what"
    if test "$what" != moved; then
        if "$helper" recover "$uuid" "$fs"; then exit 91; fi
        cmp /run/saved "$resume"
        echo "MEDIA-REFUSED ordinary $what"
    fi
done
"$helper" recover "$uuid" "$fs"
test ! -e "$resume"
echo MEDIA-MOVED-ORDINARY
umount "$data"''')
with tempfile.TemporaryDirectory() as work:
    k = Path(work) / 'tools'
    shutil.copytree(extra, k)
    (k / 'scenario').write_text(('before' if case == 'media' else case) + '\n')
    if case == 'services':
        (k / 'write').touch()
    scripts = (media,) if case == 'media' else (first, second)
    for i, contents in enumerate(scripts):
        s = Path(work) / 'case.sh'
        s.write_text(contents)
        root = output if case == 'media' else output / str(i)
        boot(lab, v, p1, root, s, seed, k, persistent=True, partitioned=True)
        seed = root
