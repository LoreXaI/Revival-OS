#!/bin/sh
# For guest.py on the isolated VersatilePB image only.
set -eu
test "$(cat /sys/block/sdb/size)" = 131072
test "$(cat /sys/block/sdc/size)" = 131072
test -e /proc/revival_hr
cd /run
/mnt/fixture fault
/mnt/fixture
mkfifo control
capture() {
    label=$1
    /mnt/collect "$2" "$3" "$4" 5000 <control >"$label.bin" 2>note &
    owner=$!
    exec 3>control
    count=0
    until grep -qx READY note; do
        count=$((count+1))
        test "$count" -lt 100
        sleep 0.01
    done
    /mnt/fixture burst 3>&-
    /mnt/fixture 3>&-
    sleep 0.10
    printf S >&3
    exec 3>&-
    wait "$owner"
    cat note
    grep -q '^STOPPED [0-9][0-9]* 0 1$' note
}
capture ref 192 0 65535
capture obs 963 1 65535
capture hrlog 963 2 65535
capture hr 0 2 1
# EOF and owner death must free exclusivity without a second command.
if /mnt/collect 0 2 1 5000 </dev/null >/dev/null; then exit 1; fi
/mnt/collect 0 2 1 5000 <control >/dev/null 2>death &
owner=$!
exec 3>control
n=0
until grep -qx READY death; do
    n=$((n+1))
    test "$n" -lt 100
    sleep 0.01
done
kill -KILL "$owner"
wait "$owner" || :
exec 3>&-
capture ref2 192 0 65535
/mnt/fixture
mkdir /run/save
mount /dev/sde /run/save
cp ref.bin obs.bin hrlog.bin hr.bin ref2.bin /run/save/
umount /run/save
echo PASS-HR
