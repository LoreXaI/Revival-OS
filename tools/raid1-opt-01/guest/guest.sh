#!/bin/sh
# Called only by run.py inside its disposable ARM guest.
set -eu
test "$(uname -r)" = 6.12.119-opt01
test "$(cat /proc/cmdline | grep -c 'opt01.synthetic=1')" = 1
test ! -e /sys/block/md0
cd /mnt
trap 'rc=$?; echo "FINISH rc=$rc"; exit "$rc"' EXIT
tag=$1 mode=$2 level=$3 count=$4 metadata=$5
md=/sys/block/md0/md
dev=/dev/md0
data=/tmp/data
mkdir "$data" /tmp/mdadm
cd /mnt
sha256sum -c checks
if test "$level" = raid1; then
    test ! -d /sys/module/raid1
    # Deliberately swap a same-vermagic module at the admission boundary.
    if sha256sum -c wrong >/tmp/swap 2>&1; then exit 13; fi
    grep -q FAILED /tmp/swap
    echo NEGATIVE-SHA
    if insmod bad.ko; then exit 14; fi
    test ! -d /sys/module/raid1
    dmesg |grep 'version magic'|tail -1
    echo NEGATIVE-ABI
    sha256sum -c expected
    if test "$mode" = compat; then . /mnt/modprobe.sh; else insmod raid1.ko; fi
    cmp "/sys/module/raid1/notes/.note.gnu.build-id" note
    grep '^raid1 ' /proc/modules
    echo "IDENTITY $tag"
else
    for module in $(cat modules);do insmod "$module";done
fi
step=1
parts=
for letter in b c d e; do
    test "$step" -le "$count" || break
    test -b /dev/sd${letter}3
    parts="$parts /dev/sd${letter}3"
    step=$((step+1))
done
wait_done() {
    left=600
    while test "$(cat "$md/sync_action")" != idle; do
        left=$((left-1))
        test "$left" -gt 0
        sleep 0.1
    done
    test "$(cat "$md/degraded")" = 0
}
clean_check() {
    echo "$1" > "$md/sync_action"
    wait_done
    grep -qx "$1" "$md/last_sync_action"
    grep -qx 0 "$md/mismatch_cnt"
}
if test "$level" = single; then dev=/dev/sdb3
else
    opt=
    test "$level" != raid10 || opt=--layout=n2
    test "$level" != raid1 || opt=--bitmap=none
    case "$mode" in fault[01]) opt="$opt --assume-clean";; esac
    mdadm --create "$dev" --run --level="$level" --metadata="$metadata" --raid-devices="$count" $opt $parts
    grep -qx "$level" "$md/level"
    grep -qx "$metadata" "$md/metadata_version"
    if test "$level" != raid0;then wait_done;fi
    cat /proc/mdstat
fi
if test "$mode" = functional; then
    . /mnt/functional.sh
    echo FUNCTIONAL-PASS
fi
case "$mode" in fault[01]) . /mnt/fault.sh;; esac
mkfs.ext4 -q -E lazy_itable_init=0,lazy_journal_init=0 "$dev"
mount -o noatime "$dev" "$data"
cp payload "$data/payload"
if test "$mode" = services; then chmod 755 "$data"; chmod 644 "$data/payload"; fi
if test "$mode" = writer; then . /mnt/writer.sh; fi
sync
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
mount -o ro,noload "$dev" "$data"
(cd "$data" && sha256sum -c /mnt/payload.sha)
if test "$mode" = diag; then . /mnt/diag.sh; fi
if test "$mode" = services; then . /mnt/services.sh; fi
if test "$mode" = perf;then
    cat "$md"/sync_speed_min "$md"/sync_speed_max
    echo 200000 > "$md/sync_speed_max"
    ./measure check
    ./measure repair
    echo 16384 > "$md/sync_speed_max"
    ./measure check
    echo 200000 > "$md/sync_speed_max"
    ./measure mixed
    wait_done
elif test "$level" != raid0 && test "$level" != single;then
    clean_check check
    clean_check repair
fi
umount "$data"
if test "$mode" = functional; then . /mnt/recover.sh; fi
if test "$level" != single; then
    mdadm --stop "$dev"
    mdadm --assemble --readonly --run "$dev" $parts
fi
mount -o ro,noload "$dev" "$data"
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
e2fsck -fn "$dev"
if test "$level" != single;then mdadm --stop "$dev";fi
echo "VERIFIED $tag $mode $level $count $metadata"
