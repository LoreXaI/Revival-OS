# SPDX-License-Identifier: GPL-3.0-or-later
[ "$$" = 1 ] && [ -f /qk.ko ] && grep -qw qk_idle=1 /proc/cmdline || exit 1
sys=/sys dev=/dev run=/run production=1
. /usr/libexec/revival/thermal/fan-sensors.sh
md=$md/md
h=/run/revival-storage-health
r=/run/revival-storage-protection
umask 077
echo 60 >/var/lib/revival-state/storage-standby
echo '100.00 0.00' >/run/clock
mount -o bind /run/clock /proc/uptime
: >/events
statline() {
    echo "$2 0 0 0 7 0 0 0 0 0 0 0 0 0 0 10 0" >"/sys/block/$1/stat"
}
step() {
    echo "$1.00 0.00" >/run/clock
    echo "$2" >/run/state-sdx
    echo "$3" >/run/state-sdy
    statline sdx "$4"
    statline sdy "$5"
    : >/run/calls
    echo "RUN $case_id $1"
    if ! revival-storage-health thermal; then echo sampler-failed; exit 1; fi
    [ ! -e "$r/pending" ] && [ ! -e "$r/overflow" ] || exit 1
    if fan_cached_pair "$1"; then pair="$hdd0 $hdd1"; else pair="fallback"; fi
    {
        echo "ENTRY $case_id $1 $pair"
        cat /run/calls
        for f in "$h/status.json" "$r/status.json" "$r/history" "$r/gate"; do
            printf 'ROW '
            cat "$f"
            echo
        done
        cat "$h/protection-input"
        cat "$h/thermal"
        for i in 0 1; do cat "$h/power-$i"; done
        echo END
    } >>/events
}
for case_id in match direct none early direct0 back young youngio age75 age76; do
    mkdir -p "$h"
    echo '20 242 applied 0 100' >"$h/timer-0"
    echo '21 242 applied 0 100' >"$h/timer-1"
    case "$case_id" in
      young|youngio|age75|age76)
        step 3270 spinning spinning 366 1153 ;;
      *)
        step 130 spinning spinning 365 1152
        step 165 spinning spinning 366 1153 ;;
    esac
    step 3335 standby standby 366 1153
    case "$case_id" in
      match) step 3368 spinning unknown 378 1153; step 3401 spinning spinning 378 1165 ;;
      direct) step 3368 spinning spinning 378 1165; step 3401 spinning spinning 378 1165 ;;
      none) step 3368 spinning unknown 378 1153; step 3401 spinning spinning 378 1153 ;;
      early) step 3368 spinning unknown 378 1165; step 3401 spinning spinning 378 1165 ;;
      direct0) step 3368 spinning spinning 378 1153; step 3401 spinning spinning 378 1153 ;;
      young) step 3368 spinning unknown 378 1153; step 3401 spinning spinning 378 1153 ;;
      youngio) step 3368 spinning unknown 378 1153; step 3401 spinning spinning 378 1165 ;;
      age75) step 3368 spinning unknown 378 1153; step 3410 spinning spinning 378 1153 ;;
      age76) step 3368 spinning unknown 378 1153; step 3411 spinning spinning 378 1153 ;;
      back) step 3368 spinning unknown 378 1153; step 3401 spinning standby 378 1153 ;;
    esac
    step 3434 standby standby 378 "$(awk '{print $1}' /sys/block/sdy/stat)"
    mv "$h" "/run/$case_id-health"
    mv "$r" "/run/$case_id-protection"
done
sync
echo QK_IDLE_DONE
reboot -f
