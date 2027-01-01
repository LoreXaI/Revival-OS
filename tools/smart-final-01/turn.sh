#!/bin/sh
# ARM926 only. Called from migration.py.
# Real p2 journal, mock block identities, ATA transport, clock and admission sensors.
set -eu
export LC_ALL=C TZ=UTC
umask 077
grep -Eq '(^| )opt01[.]synthetic=1( |$)' /proc/cmdline
awk '$2=="/run" && $3=="tmpfs"{ok=1} END{exit !ok}' /proc/mounts
[ "$#" = 2 ]
source=/usr/sbin/revival-storage-maintenance
lib=/usr/lib/revival
revival-state start
revival-state require
export TURN=/run/smart-final-turn
mkdir -m 700 "$TURN"
cd "$TURN"
R=/run/revival-storage-maintenance
U=/var/lib/revival-state
J=$U/storage-maintenance-journal
S=$R/status.json
mkdir -p proc/sys/kernel/random dev sys/array/md
cat /proc/sys/kernel/random/boot_id >proc/sys/kernel/random/boot_id
echo "BOOT-ID $(cat proc/sys/kernel/random/boot_id)"
ln -s "$U/fixture-starts" starts
# Keep the real locks, settings, p2 mount tests, syncfs and boot_id.
fixture() {
# The running installation supplies the scheduler, settings parser, identity
# functions, health parser and journal logic. Exclude real storage transports.
sed -n '/^read_attribute() {/,/^}/p' "$lib/storage-topology.sh" >topology
sed -n '/^storage_smart_power() {/,/^storage_smart_read_failures() {/p' "$lib/storage-smart.sh" | sed '$d' >smart
sed -e 's@^sys=/sys$@sys=$TURN/sys@' -e 's@^dev=/dev$@dev=$TURN/dev@' -e 's@^proc=/proc$@proc=$TURN/proc@' \
    -e 's@^events=.*@events=$TURN/noevents@' -e 's@^observer=.*@observer=$TURN/noobserver@' \
    -e 's@^\. /usr/lib/revival/storage-topology.sh@. "$TURN/topology"@' \
    -e 's@^\. /usr/lib/revival/storage-smart.sh@. "$TURN/smart"@' \
    -e '/^if \[ -r \/usr\/lib\/revival\/storage-protection.sh/,/^fi$/d' \
    -e 's@/usr/sbin/revival-storage-health-c bbl "$md"@true@' \
    -e 's@^clock=$(date .*@clock=$(cat "$TURN/clock")@' \
    -e '/^current_boot "/i . "$TURN/mock"' "$source" >scheduler
grep -Fxq '. "$TURN/mock"' scheduler
if grep -Eq '^[[:space:]]*smartctl[[:space:]]|^sys=/sys|^dev=/dev|^proc=/proc' scheduler smart; then exit 2; fi

sed 's@/usr/sbin/revival-storage-maintenance@/run/smart-final-turn/scheduler@' /etc/init.d/S46revival-storage-maintenance >S46
chmod 700 scheduler
}
fixture
cat >mock <<'MOCK'
volume_identity() { array=$sys/array array_name=md_fixture array_mount_id=44 md=$sys/array/md; }
ata_member() { readlink -f "$md/rd$1/block"; }
disk_node_matches() { test -f "$dev/${1##*/}"; }
storage_guard() { protect_fresh=1 protect_shutdown=0 protect_maintenance=0 protect_token=fixture; }
quiet_load() { :; }
disk_sample() { :; }
storage_smart() {
    local disk name value
    for disk do :; done
    case "$disk" in "$dev/sdb"|"$dev/sdc") ;; *) return 2 ;; esac
    name=${disk##*/}
    echo "$*" >>"$TURN/probes"
    case "$1" in
        "$disk") echo 'Device is in ACTIVE or IDLE mode' ;;
        -t)
            [ "$2" = long ] && [ ! -e "$TURN/$name.started" ] || return 2
            echo "$name" >>"$TURN/starts"
            : >"$TURN/$name.started"
            echo 'Testing has begun.' ;;
        -b)
            echo 'SMART Self-test log structure revision number 1'
            if [ -e "$TURN/$name.complete" ]; then
                echo '# 1 Extended offline Completed without error 00% 42 -'
            else
                echo 'No self-tests have been logged.'
            fi ;;
        -H)
            echo 'SMART overall-health self-assessment test result: PASSED'
            echo 'Extended self-test routine'
            echo 'recommended polling time: ( 471) minutes.'
            if [ -e "$TURN/$name.started" ] && [ ! -e "$TURN/$name.complete" ]; then
                echo 'Self-test execution status: ( 247) Self-test routine in progress...'
                echo '194 Temperature_Celsius 0x0022 105 105 000 Old_age Always - 33'
            else
                echo 'Self-test execution status: (   0) fixture'
            fi ;;
        *) return 2 ;;
    esac
}
MOCK

tick() {
    echo "2027 $((1798772400 + $1))" >clock
    echo "$2.00 0.00" >proc/uptime
    sh -eu scheduler "${3:-tick}"
}
expect() {
    if ! grep -Fq "$1" "$S"; then echo "Missing $1"; cat "$S"; exit 1; fi
}
pair() {
    [ "$(cat starts)" = "$(printf 'sdb\nsdc\n')" ]
    expect '"members":["passed","passed"],"current_coverage":[true,true]'
    expect '"last":{"job":"smart-long","result":"passed"'
    [ ! -e "$J/active" ] && [ ! -e "$R/active" ] && [ ! -e "$J/pause-smart-long" ]
}
    echo 21 >sys/array/diskseq
    echo 00000001:00000002:00000003:00000004 >sys/array/md/uuid
    echo raid1 >sys/array/md/level
    echo 2 >sys/array/md/raid_disks
    echo 0 >sys/array/md/degraded
    echo idle >sys/array/md/sync_action
    for n in 0 1; do
        d=sdb; if [ "$n" = 1 ]; then d=sdc; fi
        : >"dev/$d"
        mkdir -p "sys/block/$d/device/power" "sys/array/md/rd$n"
        echo "naa.50014ee20123000$n" >"sys/block/$d/device/wwid"
        echo active >"sys/block/$d/device/power/runtime_status"
        echo "$((10+n))" >"sys/block/$d/diskseq"
        ln -s "$TURN/sys/block/$d" "sys/array/md/rd$n/block"
    done
if [ "$1" != start ]; then
    echo "$((30+$2))" >sys/array/diskseq
    echo "$((50+$2))" >sys/block/sdb/diskseq
    echo "$((70+$2))" >sys/block/sdc/diskseq
    touch sdb.started sdb.complete
fi
case "$1" in
    start)
        sed 's/^smart_long_enabled[[:space:]]false$/smart_long_enabled\ttrue/' "$lib/storage-defaults.tsv" >"$U/storage-maintenance"
        tick -600 300
        expect '"reason":"clock"'
        tick -300 600
        tick 0 900
        expect '"reason":"settling"'
        tick 300 1200
        expect '"members":["in_progress",null]'
        : >sdb.complete
        tick 600 1500
        expect '"members":["passed",null]'
        [ "$(cat starts)" = sdb ] && [ ! -e "$J/active" ]
        cp probes before
        # The stop is deliberately BEFORE the seal overlay. No autonomous jobs.
        sh S46 stop
        test -f "$R/stopping"
        (
            cd /run/smart-final-turn
            . /mnt/arm.sh
            cd "$TURN"
            cmp /mnt/item0 "$source"
            fixture
            [ "$(sh -eu scheduler certify-long)" = paused ]
            [ "$(sh -eu scheduler certify-long)" = paused ]
            test -f "$J/park-smart-long" && test -f "$J/pause-smart-long"
            echo "BIND $(cat "$R/members-smart-long")"
            cd "$D"
            kill -KILL "$owner"
            wait "$owner" || test "$?" -gt 128
            exec 7>&-
            await_line WITHDRAWN
            original
        )
        fixture
        test -f "$R/stopping"
        tick 900 1800
        tick 1200 2100
        sh S46 stop
        cmp probes before
        test "$(cat starts)" = sdb
        echo 'TURN H3 stop then seal then monitor killed, old cron inhibited PASS'
        ;;
    cut|protect|resume|lost)
        test "$(cat starts)" = sdb
        : >probes
        offset=$((1200+1200*$2))
        tick "$offset" 300
        sh S46 start
        tick "$((offset+300))" 600
        tick "$((offset+600))" 900
        test ! -s probes && test "$(cat starts)" = sdb
        if [ "$1" = lost ]; then
            test ! -e "$J/pause-smart-long"
            [ "$(sh -eu scheduler pause smart-long)" = paused ]
        else
            expect '"paused":true'
            expect '"members":["passed",null]'
        fi
        case "$1" in
            cut)
                sed '/save_line "\$journal\/members-\$selected"/a\        exit 88 \&\&
                ' scheduler >cut
                rc=0
                sh -eu cut resume smart-long || rc=$?
                test "$rc" = 88 && test -f "$J/pause-smart-long" || exit 88
                echo 'TURN interrupted between members and seal PASS'
                ;;
            protect)
                test -f "$J/pause-smart-long"
                echo 'TURN protected inverse idle PASS'
                ;;
            resume|lost)
                cp sys/block/sdb/device/wwid b
                cp sys/block/sdc/device/wwid c
                cp c sys/block/sdb/device/wwid
                cp b sys/block/sdc/device/wwid
                if sh -eu scheduler resume smart-long; then exit 4; fi
                test -f "$J/pause-smart-long"
                cp b sys/block/sdb/device/wwid
                cp c sys/block/sdc/device/wwid
                [ "$(sh -eu scheduler resume smart-long)" = resumed ]
                test ! -s probes
                echo "BIND $(cat "$R/members-smart-long")"
                echo 'TURN resume, role swap veto PASS'
                ;;
        esac
        if [ "$1" = lost ]; then
            tick "$((offset+900))" 1200
            expect '"reason":"settling"'
            tick "$((offset+1200))" 1500
            expect '"members":["passed","in_progress"]'
            expect '"recommended_minutes":471'
            [ "$(sh -eu scheduler pause smart-long)" = paused ]
            tick "$((offset+1500))" 1800
            expect '"remaining_percent":70,"temperature":33'
            touch sdc.complete
            tick "$((offset+1800))" 2100
            [ "$(sh -eu scheduler resume smart-long)" = resumed ]
            pair
            grep -q '^[-]b .*sdc$' probes
            echo 'TURN only rd1 terminal log 2/2 PASS'
        fi
        sh S46 stop
        ;;
    return)
        tick 9600 300
        sh S46 start
        tick 9900 600
        tick 10200 900
        pair
        test ! -s probes
        echo 'TURN H3 rollback 2/2 PASS'
        ;;
    *) exit 2 ;;
esac
test ! -e "$J/active"
if [ -s probes ]; then sed "s/^/TURN-PROBE /" probes; fi
sync
umount "$U"
echo "MIGRATION $1 PASS"
