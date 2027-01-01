# In the disposable, offline ARM guest only. No mounts on live script paths.
set -eu
umask 077
export LC_ALL=C
for path in /usr/sbin/revival-storage-maintenance /usr/sbin/revival-storage-health /usr/libexec/revival/health-compat.sh; do
    cmp "/mnt/ref-${path##*/}" "$path"
    sh -n "/mnt/${path##*/}"
done
. /usr/lib/revival/storage-topology.sh
. /usr/lib/revival/storage-smart.sh
. /mnt/exchange
mkdir /tmp/smart01
cd /tmp/smart01
run=$PWD/run sys=$PWD/sys dev=$PWD/dev proc=$PWD/proc array=$sys/md7
boot=01234567-89ab-cdef-0123-456789abcdef job=smart-long slot=2027-01
array_mount_id=44 array_id=20 disk_id0=10 disk_id1=11 started=1700000000 started_uptime=2000
volume=primary level=raid1 member_count=2 phase=running
member0=$sys/block/sdb member1=$sys/block/sdc
expected=$(printf '%064d' 1)
maint=$run/revival-storage-maintenance sampler=$run/revival-storage-health
mkdir -p "$maint" "$sampler" "$array" "$proc/sys/kernel/random" "$dev"
echo "$boot" > "$proc/sys/kernel/random/boot_id"
echo 20 > "$array/diskseq"
echo ' 10 11' > "$maint/resources"
echo "$job" > "$maint/active"
echo "$expected" > "$maint/generation"
for disk in "$member0" "$member1"; do
    if [ "$disk" = "$member0" ]; then role=0; else role=1; fi
    mkdir -p "$disk/device/power"
    echo active > "$disk/device/power/runtime_status"
    echo "1$role" > "$disk/diskseq"
    echo "naa.50014ee20123000$role" > "$disk/device/wwid"
    touch "$dev/${disk##*/}"
done
# Same ATA options as the deployed helper. Restrict mock to the two empty files.
storage_smart() {
    local f
    for f do :; done
    case "$f" in "$dev/sdb"|"$dev/sdc") ;; *) exit 99 ;; esac
    test -f "$f" && ! test -L "$f" || exit 99
    TEMP=33 REPLY=255 LD_PRELOAD=/mnt/reply.so smartctl -d sat,16 -n standby,90,91 "$@" 2>calls
}
for role in 0 1; do
    runtime=$maint uptime=2300
    if [ "$role" = 0 ]; then disk=$member0; else disk=$member1; fi
    observation_key > "$maint/smart-before"
    test "$(smart_status "$disk" share)" = running
    test "$(grep -c '^85' calls)" = 5
    runtime=$sampler uptime=2320
    disk_identifiers=$(disk_identities "$member0" "$member1")
    identity_separator=$(printf '\t')
    identity=$(disk_identity "$disk")
    raid_state=healthy pm=active
    long_observation
    test "$job_temp:$job_at" = 33:2300
    output=$(storage_smart -H -A -c -b exit -l error -l selftest "$dev/${disk##*/}")
    test "$(grep -c '^85' calls)" = 7
    result=healthy firmware=passed health=good diagnostic_complete=yes smart_failure=no
    temperature=33 timeouts_increased=no kernel_timeouts=0 wakes=0
    observe_progress
    grep -q ' 2320 247 33 health 0:0$' "$maint/smart-thermal"
    stamp=2320 seq=1$role age=320 limit=172800
    echo 0x0 >"$disk/device/iotmo_cnt"
    echo '2320.00 0.00' >"$proc/uptime"
    echo "$seq stats 2320 healthy 33 0 0 0" >"$sampler/drive-$role"
    printf "%s passed good 2320 yes\n{}\n" "$seq" >"$sampler/diagnostic-$role"
    echo "$seq stats spinning 0 w$identity 2320 0 0 2320 1 0 0 none 1 1" >"$sampler/power-$role"
    runtime=$maint
    health_running "$disk"
    test "$(poll_running "$disk")" = running
    test "$(grep -c '^85' calls)" = 7
    runtime=$sampler
    long_observation
    uptime=2696
    if long_observation; then exit 90; fi
    uptime=2320
    array_mount_id=45
    if long_observation; then exit 91; fi
    array_mount_id=44
    echo "SMART01 role=$role A=33C CDB=5+7 running=247 stale=reject remount=reject"
done
runtime=$maint
. /mnt/measure.sh
echo SMART01-PASS
