#!/bin/busybox sh
# Disposable QK-01 ARM926 root only.
set -eu
[ "$$" = 1 ] && [ -f /qk-tx ] || exit 1
export PATH=/bin
/bin/busybox mount -t proc proc /proc
for app in mount grep cp cmp wc poweroff ln mv stat; do /bin/busybox ln -s busybox "/bin/$app"; done
mount -t tmpfs tmpfs /run
grep -qw qk_tx=1 /proc/cmdline
umask 077
cp -a /fixture /run/a
cp -a /fixture /run/b
/meter "$1"
for d in /run/a /run/b; do
    r=$d/run/revival-storage-protection
    [ ! -e "$r/pending" ] && [ ! -e "$r/overflow" ] || exit 1
    [ ! -e "$r/gate.next" ] && [ ! -e "$r/history.prepared" ] || exit 1
    echo "TX_HISTORY $(wc -c <"$r/history")"
done
cmp /run/a/run/revival-storage-protection/gate /run/b/run/revival-storage-protection/gate
. /guard
r=/run/c/run/revival-storage-protection
for phase in staging prepared gate history proof dequeue; do
    cp -a /fixture /run/c
    /tx evaluate --fixture /run/c
    storage_guard
    [ "$protect_fresh:$protect_p2p:$protect_maintenance" = 1:0:0 ]
    cp "$r/gate-proof" /run/first
    : >/run/c/proc/self/mountinfo
    rc=0
    SYS01_CRASH="$phase" /cut evaluate --fixture /run/c || rc=$?
    [ "$rc" = 86 ]
    storage_guard
    [ "$protect_p2p:$protect_maintenance" = 1:1 ]
    if [ "$phase" != staging ]; then cp /fixture/proc/self/mountinfo /run/c/proc/self/mountinfo; fi
    /tx drain --fixture /run/c
    cp "$r/history" /run/once
    cp "$r/gate-proof" /run/proof-once
    /tx drain --fixture /run/c
    cmp /run/once "$r/history"
    cmp /run/proof-once "$r/gate-proof"
    storage_guard
    [ "$protect_p2p:$protect_maintenance" = 1:1 ]
    [ ! -e "$r/pending" ] && [ ! -e "$r/history.prepared" ] || exit 1
    cp /fixture/proc/self/mountinfo /run/c/proc/self/mountinfo
    if [ "$phase" = prepared ]; then
        cmp /run/first "$r/gate-proof"
        [ "$protect_fresh" = 0 ] && [ -f "$r/overflow" ] || exit 1
        /tx submit --fixture /run/c 8>/run/c/run/revival-storage-health/sample.lock \
            </fixture/run/revival-storage-health/protection-input
    else
        [ "$protect_fresh" = 1 ]
        if cmp /run/first "$r/gate-proof" >/dev/null; then exit 1; fi
        /tx evaluate --fixture /run/c
    fi
    storage_guard
    [ "$protect_fresh:$protect_p2p:$protect_maintenance" = 1:1:0 ]
    echo "3240.50 0.00" >/run/c/proc/uptime
    /tx evaluate --fixture /run/c
    storage_guard
    [ "$protect_fresh:$protect_p2p:$protect_maintenance" = 1:0:0 ]
    mv /run/c "/run/done-$phase"
    echo "TX_RECOVERED $phase"
done
echo TX_DONE
/bin/busybox reboot -f
