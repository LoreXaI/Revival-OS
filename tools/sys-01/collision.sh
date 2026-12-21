# SPDX-License-Identifier: GPL-3.0-or-later
# Sourced only by /qk-init in dedicated synthetic ARM926 guests. No real I/O.
[ "$$" = 1 ] && [ -f /qk.ko ] && [ -x /qk-lock ] || exit 1
runtime=/run/revival-storage-health
health=/usr/sbin/revival-storage-health
hold=/run/revival-raid-startup.lock
wait_blocked() {
    i=0
    while [ "$(grep -c ' busy raid 1$' /run/qks)" -lt "$1" ]; do
        i=$((i + 1))
        [ "$i" -lt 4 ] || { cat /run/qks; exit 1; }
        sleep 1
    done
}
begin() {
    : >/run/qks
    exec 6>"$hold"
    flock -n 6
}
finish() {
    echo "CASE $1" >>/events
    cat /run/qks >>/events
}
# Both callers observe a real busy RAID lock. Free it before the second
# admission. An early success needs to cover both requests explicitly.
begin
"$health" sample 6>&- & a=$!
wait_blocked 1
sleep 1
"$health" thermal 6>&- & b=$!
wait_blocked 2
exec 6>&-
wait "$a"
wait "$b"
finish shared
# Keep the owner active across the second attempt.
begin
"$health" thermal 6>&- & a=$!
wait_blocked 1
wait "$a"
exec 6>&-
finish held
# Stop takes precedence even after a producer dropped both its locks.
begin
"$health" thermal 6>&- & a=$!
wait_blocked 1
"$health" stop 6>&-
exec 6>&-
wait "$a"
finish stopping
rm -f "$runtime/stopping"
# No other producer is running. Observe the actual downstream status.
status=/run/revival-storage-protection/status.json
: >/run/qks
"$health" thermal
test -s "$status"
before=$(cat "$status")
exec 6>/run/revival-storage-protection/evaluate.lock
flock -n 6
sleep 2
: >/run/qks
"$health" thermal 6>&-
exec 6>&-
finish evaluator
if [ "$before" = "$(cat "$status")" ]; then echo SAME >>/events; else echo CHANGED >>/events; fi
: >/run/qks
"$health" thermal
finish release
if [ "$before" = "$(cat "$status")" ]; then echo SAME >>/events; else echo CHANGED >>/events; fi
# Failed publication is deliberately injected into the actual guest script.
# Check the signal to generation-aware readers, not just the process rc.
: >/run/qks
: >/run/qk-interrupt
if "$health" thermal; then exit 1; fi
[ ! -e "$runtime/generation" ] || exit 1
finish interrupted
sync
echo QK_IDLE_DONE
reboot -f
