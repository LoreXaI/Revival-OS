# SPDX-License-Identifier: GPL-3.0-or-later
# QK-01 fixture only. Enter after the original stop handler. No synchronous
# work on the PIC thread. Re-enter both admission checks at most once.
request=$action
offer=
claims=
if [ "$policy_arm" = central ]; then
    offer=$runtime/request.$action.$$
    printf '%s\n' "$$" >"$offer"
    trap 'rm -f "$offer"' EXIT
fi
round=1
while :; do
    if [ -e "$runtime/stopping" ]; then trace stopping; exit 0; fi
    if [ -n "$offer" ] && [ ! -f "$offer" ]; then trace delegated; exit 0; fi
    rc=0
    failed=sample
    /qk-lock 8 || rc=$?
    if [ "$rc" = 0 ]; then
        [ ! -e "$runtime/stopping" ] || { trace stopping; exit 0; }
        exec 9>"$run/revival-raid-startup.lock"
        failed=raid
        /qk-lock 9 || rc=$?
    fi
    [ "$rc" != 0 ] || break
    exec 9>&- 8>&-
    [ "$rc" = 75 ] || { trace lock_error "$failed"; exit 1; }
    trace busy "$failed" "$round"
    if [ "$round" = 2 ] || [ "$policy_arm" = base ]; then trace skipped; exit 0; fi
    round=2
    sleep 5
    exec 8>"$runtime/sample.lock"
done
if [ "$policy_arm" = central ]; then
    [ -f "$offer" ] || { trace delegated; exit 0; }
    for file in "$runtime"/request.*; do
        [ -f "$file" ] || continue
        pid=${file##*.}
        case "$pid" in ''|*[!0-9]*) exit 1;; esac
        [ -d "$proc/$pid" ] || continue
        case "$file" in
            "$runtime"/request.thermal.*) action=thermal ;;
            "$runtime"/request.sample.*) ;;
            *) exit 1 ;;
        esac
        claims="$claims $pid"
    done
    # Demand is acknowledged only by the generation record after publication.
    # An interrupted publication must not be interpreted as a complete merge.
    for pid in $claims; do trace claim "$pid"; done
fi
trace admitted "$action" "$round"
