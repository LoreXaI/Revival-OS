# SPDX-License-Identifier: GPL-3.0-or-later
# The QK init has just acquired a real guest health receipt under the synthetic pair.
run=/run sys=/sys dev=/dev production=1 md=/sys/class/block/md0/md
. /usr/libexec/revival/thermal/fan-policy.sh
. /usr/libexec/revival/thermal/fan-sensors.sh
read -r before <"$qk_h/thermal"
cached once
sleep 30
exec 6>/run/revival-raid-startup.lock
flock -n 6
rc=0
revival-storage-health thermal 6>&- || rc=$?
[ "$rc" = 75 ]
read -r stamp <"$qk_h/thermal"
[ "$stamp" = "$before" ]
fan_cached_pair "$((stamp+75))"
[ "$(fan_target low 33000 "$hdd0" "$hdd1" normal)" = medium ]
if fan_cached_pair "$((stamp+76))"; then exit 1; fi
[ "$(fan_target low 33000 '' '' normal)" = full ]
echo LOCK75_FRESH75_EXPIRED76_FULL >>/events
exec 6>&-
full thermal recovered
read -r after <"$qk_h/thermal"
[ "$after" -gt "$before" ]
fan_cached_pair "$after"
echo REFRESH_VERIFIED >>/events
sync
echo QK_IDLE_DONE
reboot -f
