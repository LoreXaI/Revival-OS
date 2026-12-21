# Append only to the QK-01 disposable /qk-init, before insmod.
[ "$$" = 1 ] && [ -f /qk.ko ] && grep -qw qk_idle=1 /proc/cmdline || exit 1
set -eux
p=/run/revival-storage-protection
h=/run/revival-storage-health
e=/usr/libexec/revival/storage-protection
mkdir -p -m 755 "$p"
expect() {
    wanted=$1
    shift
    got=0
    "$@" || got=$?
    [ "$got" = "$wanted" ]
}
exec 6>"$p/handoff.lock"
flock -n 6
expect 75 "$e" try-read-lock 7 7<"$p/handoff.lock" 6>&-
exec 6>&-
expect 0 "$e" try-read-lock 7 7<"$p/handoff.lock"
exec 6>"$p/evaluate.lock"
flock -n 6
expect 75 revival-storage-health thermal 6>&-
test -s "$p/pending"
test -s "$h/protection-input"
test ! -e "$p/history"
expect 75 revival-storage-health sample 6>&-
cat "$p/pending" > /events
exec 6>&-
revival-supervise check
sleep 1
test ! -e "$p/pending"
test -s "$p/gate"
cat "$p/history" >> /events
exec 6>/run/revival-raid-startup.lock
flock -n 6
expect 75 revival-storage-health sample 6>&-
expect 75 revival-storage-events sample 6>&-
grep -q ' raid 75$' "$p/last-skip-health-sample"
grep -q ' raid 75$' "$p/last-skip-events-sample"
exec 6>"$h/sample.lock"
flock -n 6
expect 75 revival-storage-health thermal 6>&-
grep -q ' sample 75$' "$p/last-skip-health-thermal"
test ! -e "$p/pending"
exec 6>&-
expect 0 revival-storage-health thermal
expect 0 "$e" drain
expect 0 revival-storage-events sample
test ! -e "$p/pending"
cat "$p/history" >> /events
# Separate synthetic clock and identity for the critical sequence.
d=/tmp/critical
mkdir -p "$d/proc" "$d/sys/class/block/sdb" "$d/var/lib/revival-state" "$d$h" "$d$p"
echo 40 >"$d/sys/class/block/sdb/diskseq"
echo 'v1 true 55 - - - -' >"$d/var/lib/revival-state/storage-protection"
chmod 600 "$d/var/lib/revival-state/storage-protection"
exec 6>"$d$p/evaluate.lock"
flock -n 6
for t in 100 160 161; do
    echo "$t.00 0.00" >"$d/proc/uptime"
    temp=60
    if [ "$t" = 161 ]; then temp=28; fi
    printf '%s\n40 sdb spinning %s %s passed good 1 -\n' "$t" "$t" "$temp" >"$d/input"
    expect 75 "$e" submit --fixture "$d" <"$d/input" 8>"$d$h/sample.lock" 6>&-
done
exec 6>&-
"$e" drain --fixture "$d"
test ! -e "$d$p/pending"
test ! -e "$d$p/shutdown-episode"
grep -q '"last_confirmed":{' "$d$p/history"
grep -q ' 0$' "$d$p/gate"
cat "$d$p/history" >> /events
# Authorization only under the synthetic root. Never call orderly-power.
for t in 240 300; do
    echo "$t.00 0.00" >"$d/proc/uptime"
    printf '%s\n40 sdb spinning %s 60 passed good 1 -\n' "$t" "$t" >"$d/input"
    expect 0 "$e" submit --fixture "$d" <"$d/input" 8>"$d$h/sample.lock"
done
read -r episode <"$d$p/shutdown-episode"
cp "$d$p/shutdown-episode" "$d$p/power-reservation"
exec 6>"$d/run/revival-raid-startup.lock"
flock -n 6
expect 75 "$e" authorize "$episode" --fixture "$d" 6>&-
test ! -e "$d$p/power-attempt"
exec 6>&-
expect 0 "$e" authorize "$episode" --fixture "$d"
test -s "$d$p/power-attempt"
cp "$d$p/shutdown-episode" "$d$p/power-reservation"
expect 1 "$e" authorize "$episode" --fixture "$d"
echo QK_CLAIM_VERIFIED
sync
echo QK_IDLE_DONE
reboot -f
