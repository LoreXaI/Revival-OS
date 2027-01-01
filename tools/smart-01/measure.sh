# Included by contract.sh only, on a fresh isolated ARM926 guest.
for f in /mnt/power-*.sh /mnt/power-revival-storage-health; do sh -n "$f"; done
if /mnt/power 2 sdb 10; then exit 82; fi
/mnt/bench
for cmd in version original share light full protected shell native d0; do
    case "$cmd" in
        version) set -- --version ;;
        original) set -- -H -c ;;
        share) set -- -H -c -A -b exit ;;
        light) set -- -H -A -c ;;
        full) set -- -H -A -c -b exit -l error -l selftest ;;
        *) set -- ;;
    esac
    case "$cmd" in
        native) /mnt/bench active; echo "TRACE native 1 0"; continue ;;
        d0) TEMP=33 REPLY=255 LD_PRELOAD=/mnt/reply.so /mnt/bench d0 2>calls || { cat calls; exit 88; } ;;
        *) storage_smart "$@" "$dev/sdb" >last ;;
    esac
    echo "TRACE $cmd $(grep -c ^85 calls) $(grep -c '^85......d0..................b0' calls)"
    if [ "$cmd" = full ]; then cat calls; fi
done
for reply in 0 64; do
    rc=0
    TEMP=33 REPLY=$reply LD_PRELOAD=/mnt/reply.so /mnt/bench d0 2>calls || rc=$?
    [ "$rc:$reply" = 90:0 ] || [ "$rc:$reply" = 91:64 ]
    [ "$(grep -c ^85 calls)" = 1 ]
done
for bad in checksum resid status short; do
    rc=0
    TEMP=33 REPLY=255 BAD=$bad LD_PRELOAD=/mnt/reply.so /mnt/bench d0 2>calls || rc=$?
    [ "$rc" = 92 ] && [ "$(grep -c ^85 calls)" = 2 ] || exit 72
done
echo "PASS D0 veto standby/NV_DOWN, checksum, residual, ATA error and truncation"
meter() {
    while read -r field n rest; do [ "$field" != processes ] || { forks=$n; break; }; done </proc/stat
    read -r line </proc/$$/stat
    set -- ${line##*) }
    ticks=$(( ${12} + ${13} + ${14} + ${15} ))
    read -r wall _ </proc/uptime
}
trial() {
    case "$1" in
        version) smartctl --version ;;
        db) TEMP=33 REPLY=255 LD_PRELOAD=/mnt/reply.so smartctl -d sat,16 -n standby,90,91 "$dev/sdb" ;;
        default) TEMP=33 REPLY=255 LD_PRELOAD=/mnt/reply.so smartctl -B /mnt/default.h -d sat,16 -n standby,90,91 "$dev/sdb" ;;
        protected) TEMP=33 REPLY=255 LD_PRELOAD=/mnt/reply.so timeout -k 1 4 smartctl -d sat,16 -n standby,90,91 "$dev/sdb" ;;
        original) storage_smart -H -c "$dev/sdb" ;;
        share) storage_smart -H -c -A -b exit "$dev/sdb" ;;
        light) storage_smart -H -A -c "$dev/sdb" ;;
        full) storage_smart -H -A -c -b exit -l error -l selftest "$dev/sdb" ;;
        shell|sleep)
            REPLY=255
            [ "$1" = shell ] || REPLY=0
            export REPLY
            st=0
            out=$(TEMP=33 LD_PRELOAD=/mnt/reply.so timeout -k 1 4 smartctl -d sat,16 -n standby,90,91 "$dev/sdb" 2>&1) || st=$?
            answer=$(storage_smart_power "$st" "$out")
            [ "$answer:$1" = spinning:shell ] || [ "$answer:$1" = standby:sleep ] ;;
        native) /mnt/bench active ;;
        passive) rc=0; /mnt/bench standby || rc=$?; [ "$rc" = 90 ] ;;
        d0) TEMP=33 REPLY=255 LD_PRELOAD=/mnt/reply.so /mnt/bench d0 ;;
        reuse) health_running "$disk" ;;
    esac
}
for order in 'version default db protected shell sleep native passive original share light full d0 reuse' 'reuse d0 full light share original passive native sleep shell protected db default version'; do
    for cmd in $order; do
        meter
        t=$ticks basefork=$forks w=$wall
        i=0
        while [ "$i" -lt 6 ]; do trial "$cmd" >/dev/null 2>/dev/null; i=$((i+1)); done
        meter
        echo "CPU $cmd 6 $((ticks-t)) $((forks-basefork)) $w $wall"
    done
done
