#!/bin/sh
set -eu
[ "$$" = 1 ] && [ -r /proc/qk_idle ] || exit 1
exec >/dev/console
cat /proc/qk_idle >/events || { cat /run/markers; exit 1; }
cat /run/markers
for f in /run/revival-thermal/state /run/revival-thermal/chassis /run/revival-storage-health/thermal /run/revival-storage-maintenance/status.json /run/revival-supervision/snapshot /run/*.log; do
    if [ -f "$f" ]; then echo "FILE $f"; tail -c 360 "$f"; echo; fi
done
ls /run/revival-discovery/services || :
ps
sync
echo QK_IDLE_DONE
reboot -f
