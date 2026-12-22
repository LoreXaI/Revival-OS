# SPDX-License-Identifier: GPL-3.0-or-later
set -efu
[ -f /qk-web ] && grep -qw qk_web=1 /proc/cmdline || exit 1
export PATH=/bin LC_ALL=C
run=/run/revival-observer-service
tls=/usr/sbin/revival-web-tls
device=eth0
address=@ADDR@
label=qkidle
port=8443
alias=revival-000000000001.local
elapsed=-1
. /common
variant=$1
case "$variant" in
    base) set_policy base ;;
    mixed) set_policy c ;;
    *) set_policy base ;;
esac
lease=$(web_current_lan)
selection=$("$tls" observer-cycle "$device" "$address" "$label")
tls_digest=${selection##* }
effective=${selection% *}
[ "$effective" = '8443 auto' ] || exit 7
set -- $lease
network=$3
/meter listen "$address" &
child=$!
trap 'kill "$child" 2>/dev/null || :; wait "$child" 2>/dev/null || :' EXIT
sleep 1
kill -0 "$child"
set -- "$child" "$device" "$address" "$network" "$label" "$port" auto "$alias" "$tls_digest" 1002
snapshot
p0=$births
c0=$ticks
case "$variant" in
    full) /watch8 "$@" ;;
    long) /watch64 "$@" ;;
    events) /events8 "$@" ;;
    elong) /events64 "$@" ;;
    live-*)
        case "$variant" in live-poll) program=/watch ;; *) program=/events ;; esac
        "$program" "$@" &
        watcher=$!
        counters() {
            read -r pid comm state parent group sid tty fg flags min cmin maj cmaj u s rest <"/proc/$watcher/stat"
            wcput=$((u+s))
            while read -r key value rest; do
                case "$key" in
                    voluntary_ctxt_switches:) vol=$value ;;
                    nonvoluntary_ctxt_switches:) pre=$value ;;
                    VmRSS:) rss=$value ;;
                esac
            done <"/proc/$watcher/status"
        }
        sleep 5
        counters
        before=$wcput
        voluntary=$vol
        preempt=$pre
        read -r a _ </proc/uptime
        snapshot
        prior=$births
        sleep 64
        snapshot
        read -r b _ </proc/uptime
        counters
        set +f
        set -- /proc/"$watcher"/fd/*
        set -f
        echo "LIVE $variant $a $b $((births-prior-1)) $((wcput-before)) $rss $((vol-voluntary)) $((pre-preempt)) $#"
        : >"$run/stop"
        wait "$watcher"
        rm "$run/stop" ;;
    poll-*|event-*)
        case "$variant" in poll-*) program=/watch ;; *) program=/events ;; esac
        "$program" "$@" &
        watcher=$!
        sleep 3
        kill -0 "$watcher"
        cert=/var/lib/revival-state/observer/server.crt
        event=${variant#*-}
        if [ "$event" = rename ]; then echo alt > /var/lib/revival-state/observer/temp; fi
        if [ "$event" = flood ]; then
            n=0
            while [ "$n" -lt 100 ]; do echo tick >/run/noise; n=$((n+1)); done
        fi
        read -r start _ </proc/uptime
        expected=75
        case "$event" in
            stop|flood) : >"$run/stop"; expected=0 ;;
            trial) : >"$run/listener-trial" ;;
            swap) echo alt > "$cert" ;;
            rename) mv /var/lib/revival-state/observer/temp "$cert" ;;
            lost) kill -USR1 "$child" ;;
            listener) kill "$child"; wait "$child" || :; expected=3; trap - EXIT ;;
            addr) ip addr del "$address/24" dev eth0 ;;
            carrier) ip link set eth0 down ;;
        esac
        rc=0
        wait "$watcher" || rc=$?
        read -r end _ </proc/uptime
        echo "REACT $variant $start $end"
        [ "$rc" = "$expected" ] || { echo "UNEXPECTED $variant $rc"; exit 13; }
        case "$event" in
            stop|flood) rm "$run/stop" ;;
            trial) rm "$run/listener-trial" ;;
            rename|swap) cp /opaque "$cert" ;;
            addr) ip addr add "$address/24" dev eth0 ;;
            carrier) ip link set eth0 up; sleep 1 ;;
        esac ;;
    *) for i in 1 2 3 4 5 6 7 8; do cycle; done ;;
esac
snapshot
echo "CYCLE $variant $((births-p0)) $((ticks-c0))"
