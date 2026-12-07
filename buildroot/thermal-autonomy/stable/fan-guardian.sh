#!/bin/sh
# Retain the service worker lock until the actuator has been returned to full.
set -eu
umask 077
run=$1
actuator=$2
profile=$3
shift 3

"$@" &
worker=$!

wait_for_actuator() {
    local remaining=8
    # BusyBox flock has no wait timeout. A PIC watch transaction can
    # outlive the killed worker for up to 7 s including its grace period.
    while ! flock -n 9; do
        [ "$remaining" -gt 0 ] || return 1
        sleep 1 7>&- 9>&-
        remaining=$((remaining - 1))
    done
}

restore() {
    local outcome=$?
    trap - EXIT HUP INT TERM
    # Invalidate the previous sample while both locks can still be held.
    if [ -d "$run/revival-thermal" ]; then
        touch "$run/revival-thermal/stop" 7>&- || :
    fi
    if [ -n "$worker" ]; then
        kill -TERM "$worker" 2>/dev/null || :
        wait "$worker" 2>/dev/null || :
    fi
    exec 9>"$run/revival-ts41x-thermal.lock"
    if ! wait_for_actuator || ! timeout -s TERM -k 1 3 "$actuator" --direct -c "$profile" fanspeed full 7>&-; then
        logger -t revival-thermal 'Automatic fan worker exited and full-speed fallback was not confirmed' || :
        outcome=1
    fi
    exit "$outcome"
}
trap restore EXIT
trap 'exit 1' HUP INT TERM
status=0
wait "$worker" || status=$?
worker=
exit "$status"
