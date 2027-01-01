#!/bin/sh
# Synthetic ARM926 guest only. Not a launcher for a running NAS.
set -eu
test "$#" -eq 2
grep -Eq '(^| )opt01[.]synthetic=1( |$)' /proc/cmdline
awk '$2=="/run" && $3=="tmpfs"{ok=1} END{exit !ok}' /proc/mounts
umask 077
D=/run/opt-04
H=/usr/sbin/revival-storage-health-c
mkdir -m 700 "$D"
cd "$D"
cp "$1" keeper
chmod 700 keeper
cp "$2" health
chmod 755 health
mkdir -p /run/revival-storage-health
for file in /run/revival-storage-health/sample.lock /run/revival-raid-startup.lock; do
    if ! test -e "$file"; then (set -C; : >"$file"); fi
done
original() {
    test "$(sha256sum "$H" | cut -d' ' -f1)" = bf751109fa786de2a3cd0d9a63ae887ef85ac87bc130437e458d03cdc8fc7a2e
    ! grep -Fq " $H " /proc/self/mountinfo
}
await_line() {
    n=0
    until grep -qx "$1" log; do
        if [ "$n" -gt 100 ]; then echo "Missing $1"; cat log; exit 1; fi
        n=$((n+1))
        sleep 0.1
    done
}
mkfifo input
original
printf x >>health
rc=0
printf A | ./keeper 5 || rc=$?
test "$rc" = 2
original
cp "$2" health
chmod 755 health
echo 'keeper wrong bytes PASS'
# Only in an isolated guest with all consumers stopped.
for veto in /run/revival-storage-health/sample.lock /run/revival-raid-startup.lock /run/revival-storage-health/stopping; do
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
    cmp "$2" "$H"
    awk -v file="$H" '$5==file {n++; if ((","$6",") ~ /,ro,/ && (","$6",") ~ /,nodev,/ && (","$6",") ~ /,nosuid,/) ok=1} END{exit !(n==1 && ok)}' /proc/self/mountinfo
    case "$op" in
        owner)
            rc=0
            printf A | ./keeper 5 || rc=$?
            test "$rc" = 2
            printf Q >&7 ;;
        quit) printf Q >&7 ;;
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
    echo "keeper $op PASS"
done
rm input log keeper health
cd /mnt
rmdir "$D"
echo "OPT04 RAM keeper PASS"
