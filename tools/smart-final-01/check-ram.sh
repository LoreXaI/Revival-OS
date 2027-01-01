#!/bin/sh
# Isolation guard: never use this fixture as a live launcher.
set -eu
grep -Eq '(^| )opt01[.]synthetic=1( |$)' /proc/cmdline
awk '$2=="/run" && $3=="tmpfs"{ok=1} END{exit !ok}' /proc/mounts
umask 077
D=/run/smart-final
mkdir -m 700 "$D"
cd "$D"
cp /mnt/keeper keeper
chmod 700 keeper
while read -r item mode path ref; do
    cp "/mnt/$item" "$item"
    chmod "$mode" "$item"
done </mnt/slots
mkdir -p /run/revival-storage-health /run/revival-storage-maintenance
for file in /run/revival-storage-health/sample.lock /run/revival-raid-startup.lock /run/revival-storage-maintenance/lock; do
    if ! test -e "$file"; then (set -C; : >"$file"); fi
done
original() {
    while read -r item mode path ref; do
        test "$(sha256sum "$path" | cut -d' ' -f1)" = "$ref"
        if grep -Fq " $path " /proc/self/mountinfo; then exit 31; fi
    done </mnt/slots
}
await_line() {
    n=0
    until grep -qx "$1" log; do
        if [ "$n" -gt 100 ]; then echo "Missing $1"; cat log; exit 1; fi
        n=$((n+1))
        sleep 0.1
    done
}
consumers() (
    cd /tmp
    : >disk-fixture
    export MODEL='WDC WD20EARX-00PASB0' FW=51.0AB51 REPLY=0 TEMP=33 BAD=
    rc=0
    LD_PRELOAD=/mnt/reply.so /usr/sbin/smartctl -d sat,16 -n standby,90,91 -H -c "$PWD/disk-fixture" >txt 2>trace || rc=$?
    test "$rc" = 90
    test "$(grep -c ^85 trace)" = 1
    REPLY=255 LD_PRELOAD=/mnt/reply.so /usr/sbin/smartctl -d sat,16 -n standby,90,91 -H -c -A -b exit "$PWD/disk-fixture" >txt 2>trace
    grep -q Temperature_Celsius txt
    rc=0
    /usr/sbin/revival-storage-health-c bbl /run/absent-md >bbl || rc=$?
    test "$rc" = 4
    printf '%s\n' '{"job":null}' >/run/revival-storage-maintenance/status.json
    test "$(/usr/sbin/revival-storage-maintenance status)" = '{"job":null}'
    rm /run/revival-storage-maintenance/status.json
    echo "PASS consumers $1"
)
mkfifo input
original
printf x >>item0
rc=0
printf A | ./keeper 5 || rc=$?
test "$rc" = 2
original
cp /mnt/item0 item0
chmod 755 item0
echo 'keeper wrong bytes PASS'
for veto in /run/revival-storage-health/sample.lock /run/revival-raid-startup.lock /run/revival-storage-maintenance/lock /run/revival-storage-health/stopping; do
    case "$veto" in
        */stopping) (set -C; : >"$veto") ;;
        *) exec 8<"$veto"; flock -n 8 ;;
    esac
    : >log
    ./keeper 15 <input >log &
    owner=$!
    exec 7>input
    await_line READY
    printf A >&7
    rc=0
    wait "$owner" || rc=$?
    exec 7>&-
    case "$veto" in
        */stopping) rm "$veto" ;;
        *) exec 8<&- ;;
    esac
    test "$rc" = 1
    grep -qx RESTORED log
    if grep -qx ARMED log; then exit 1; fi
    original
    echo "keeper veto $veto PASS"
done
for op in owner quit eof expire crash; do
    echo "keeper $op start"
    ttl=15
    if [ "$op" = expire ]; then ttl=3; fi
    : >log
    ./keeper "$ttl" <input >log &
    owner=$!
    exec 7>input
    await_line READY
    printf A >&7
    await_line ARMED
    while read -r item mode path ref; do
        cmp "$item" "$path"
        grep -F " $path " /proc/self/mountinfo | grep -q " ro,nosuid,nodev"
    done </mnt/slots
    case "$op" in
        owner)
            rc=0
            printf A | ./keeper 5 || rc=$?
            test "$rc" = 2
            printf Q >&7 ;;
        quit) consumers mounted; printf Q >&7 ;;
        eof) exec 7>&- ;;
        expire) : ;;
        crash) kill -KILL "$owner" ;;
    esac
    rc=0
    wait "$owner" || rc=$?
    exec 7>&-
    case "$op" in
        crash) test "$rc" -gt 128; await_line WITHDRAWN ;;
        eof|expire) test "$rc" = 1; await_line RESTORED ;;
        *) test "$rc" = 0; await_line RESTORED ;;
    esac
    original
    consumers "restored-$op"
    echo "keeper $op PASS"
done
echo 'SMART-FINAL-01 RAM PASS'
