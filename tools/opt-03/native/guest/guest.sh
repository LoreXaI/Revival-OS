#!/bin/sh
set -eu
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
umask 077
cd /
mount -t proc proc /proc
mount -t sysfs -o ro sysfs /sys
mount -t tmpfs -o mode=0755 tmpfs /run
mount -t tmpfs -o mode=1777 tmpfs /tmp
echo MOUNTS
cat /proc/mounts
grep -q ' / ext4 ro,' /proc/mounts
grep -q ' /mnt ext4 ro,' /proc/mounts
test ! -d /sys/class/block/md0/md
sha256sum /mnt/sn /usr/sbin/revival-supervise /etc/init.d/S58revival-supervise /bin/busybox
D=/run/revival-supervision
W=/usr/sbin/revival-supervise
S=/etc/init.d/S58revival-supervise
SN=/mnt/sn
snap=$D/snapshot
check_rc() {
    want=$1
    shift
    got=0
    "$@" || got=$?
    echo RESULT "$@" "$got"
    test "$want" = "$got"
}
obs() {
    check_rc 3 "$SN" observe >/run/obs
    cat /run/obs
    grep -qx "SN_OBSERVE reason=$1 mask=0" /run/obs
}
busy() (exec 7<"$1"; ! flock -n 7)
free() (exec 7<"$1"; flock -n 7)
snapshot() {
    printf 'mode=%s\nraid=absent\n' "$1" | cmp -s - "$snap" || return 1
    echo SNAP "$1"
}
wait_for() {
    ticks=$1
    shift
    until "$@"; do
        ticks=$((ticks-1))
        if [ "$ticks" -le 0 ]; then echo WAIT_FAIL "$@"; return 1; fi
        usleep 100000
    done
}
check_rc 65 "$SN" observe
mkdir -m 0755 "$D"
check_rc 64 "$SN" check
obs lock
test ! -e "$D/check.lock"
: >"$D/check.lock"
obs array
test ! -e "$snap"
(
    exec 6>"$D/check.lock"
    flock -n 6
    obs busy
)
free "$D/check.lock"
: > "$D/shutdown"
check_rc 0 "$SN" run
free "$D/worker.lock"
test ! -e "$snap"
rm "$D/shutdown"
echo PRESTOP_OK
: >"$D/maintenance"
# BusyBox cmp in the fallback will wait for this read-only FIFO. The ordinary
# stop request must remain behind the same check lock until we release it.
mkfifo "$snap"
fdcheck() {
    who=$(cat /run/probe-child)
    test "$(readlink /proc/$who/exe)" = /mnt/sn
    target=$(readlink /proc/$who/fd/7)
    case "$target" in pipe:*) ;; *) exit 5 ;; esac
    for fd in /proc/[0-9]*/fd/7; do
        if [ "$(readlink "$fd" || :)" = "$target" ]; then
            test "$fd" = "/proc/$who/fd/7"
        fi
    done
    echo FD7_ONLY "$1"
}
/mnt/pipe >/run/log &
worker=$!
usleep 200000
wait_for 20 busy "$D/worker.lock"
wait_for 20 busy "$D/check.lock"
obs busy
check_rc 0 "$SN" run
kill -0 "$worker"
"$S" stop &
stop=$!
usleep 200000
kill -0 "$stop"
test ! -e "$D/shutdown"
busy "$D/check.lock"
fdcheck fallback
test ! -s /run/log
echo SERIAL_STOP_WAIT
printf 'stale\n' >"$snap"
wait "$stop"
test -f "$D/shutdown"
snapshot shutdown
obs control
free "$D/check.lock"
wait_for 20 test -s /run/log
usleep 100000
fdcheck delay
cat /run/log
wait "$worker"
free "$D/worker.lock"
echo FALLBACK_OK
rm "$D/shutdown"
"$S" start
wait_for 30 snapshot maintenance
busy "$D/worker.lock"
frozen=$(stat -c '%i %s %Y' "$snap")
obs control
check_rc 0 "$SN" run
test "$frozen" = "$(stat -c '%i %s %Y' "$snap")"
busy "$D/worker.lock"
"$S" stop
snapshot shutdown
wait_for 180 free "$D/worker.lock"
free "$D/check.lock"
test -z "$(ls "$D"/snapshot.* 2>/dev/null || :)"
echo S58_RESTORED
echo GUEST_OK
