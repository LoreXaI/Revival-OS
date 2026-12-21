# SPDX-License-Identifier: GPL-3.0-or-later
# QK idle only. Call while holding both sampler and RAID locks, after uptime.
# A failure means run the whole original sampler, never publish cached times.
qk_absent() {
    local path
    for path in "$@"; do
        [ ! -e "$path" ] && [ ! -L "$path" ] || return 1
    done
}

qk_line() {
    local line extra
    [ -f "$1" ] && [ ! -L "$1" ] || return 1
    {
        IFS= read -r line && [ "$line" = "$2" ] || return 1
        extra=
        if IFS= read -r extra || [ -n "$extra" ]; then return 1; fi
    } <"$1" || return 1
    return 0
}

qk_nat() {
    case "$1" in ''|*[!0-9]*|0[0-9]*|??????????*) return 1;; esac
}

qk_pair() {
    local h a b extra
    [ -f "$1" ] && [ ! -L "$1" ] || return 1
    {
        IFS= read -r h && IFS= read -r a && IFS= read -r b || return 1
        extra=
        if IFS= read -r extra || [ -n "$extra" ]; then return 1; fi
    } <"$1" || return 1
    [ "$h" = "$qk_probe" ] && [ "$a" = "$2" ] && [ "$b" = "$3" ]
}

qk_member() {
    local i=$1 name=$2 id=$3 seq=$((20+$1)) path rd
    local old stats p t key probe quiet last attempt count deferred wakes cause probes tries extra
    path=$sys/devices/qk/ata$i/host/block/$name
    rd=$qk_md/md/rd$i
    [ -b "$dev/$name" ] && [ ! -L "$dev/$name" ] &&
        [ "$sys/block/$name" -ef "$path" ] && [ "$sys/class/block/$name" -ef "$path" ] &&
        [ "$rd/block" -ef "$path/${name}3" ] &&
        qk_line "$rd/state" in_sync && qk_line "$path/${name}3/partition" 3 &&
        qk_line "$path/diskseq" "$seq" && qk_line "$path/queue/rotational" 1 &&
        qk_line "$path/stat" "$qk_zero" && qk_line "$path/device/power/runtime_status" active &&
        qk_line "$path/device/wwid" "naa.112233445566778$i" &&
        qk_line "$path/device/iotmo_cnt" 0 && qk_line "$path/size" 2000000 || return 1
    [ -f "$runtime/power-$i" ] && [ ! -L "$runtime/power-$i" ] || return 1
    {
        read -r old stats p t key probe quiet last attempt count deferred wakes cause probes tries extra || return 1
        [ -z "$extra" ] || return 1
        if IFS= read -r extra || [ -n "$extra" ]; then return 1; fi
    } <"$runtime/power-$i" || return 1
    [ "$old:$stats:$p:$t:$key" = "$seq:0:0:0:0:0:standby:0:w$id" ] &&
        [ "$last:$attempt:$count:$wakes:$cause:$tries" = null:-:0:0:null:0 ] &&
        qk_nat "$probe" && qk_nat "$quiet" && qk_nat "$deferred" && qk_nat "$probes" &&
        [ "$probes" -gt 0 ] && [ "$quiet" -le "$probe" ] && [ "$probe" -gt 0 ] || return 1
    if [ "$i" = 0 ]; then qk_probe=$probe; fi
    [ "$qk_probe" = "$probe" ]
}

qk_standby_reuse() {
    local cmd gate flags stamp extra age now history
    local qk_zero='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0'
    local qk_md=$sys/class/block/md0 prot=$run/revival-storage-protection
    local id0=b0486539ee983306d7b26e8b8a4945d34fd2b35de4d895dc6b47ea5b43b03f13
    local id1=cf036d2a81fe2de8ab7675eb295fcbe6d22e819a8de6a8061898a140e92fefe9
    qk_probe=
    [ "$action" = thermal ] && { [ "$1" = 15 ] || [ "$1" = 35 ]; } || return 1
    [ -f /qk.ko ] && qk_line "$run/qk-standby-contract" qk-idle-v1 &&
        IFS= read -r cmd <"$proc/cmdline" || return 1
    case " $cmd " in *" qk_idle=1 "*) ;; *) return 1 ;; esac
    qk_nat "$uptime" || return 1
    set -- "$1" "$sys"/block/sd*
    [ "$#" = 3 ] && [ "$2" = "$sys/block/sdx" ] && [ "$3" = "$sys/block/sdy" ] || return 1
    qk_absent "$policy" "$runtime/stopping" "$run/revival-supervision/shutdown" \
        "$run/revival-supervision/maintenance" "$run/revival-storage-maintenance/active" \
        "$run"/revival-storage-maintenance/*/active "$state/storage-layout-hold" \
        "$state/storage-layout-integrity-pending" "$state/storage-events/smart-failed-identities" \
        "$runtime"/failed-* "$runtime"/drive-* "$runtime"/diagnostic-* \
        "$prot/pending" "$prot/overflow" "$prot/cooling" "$prot/shutdown-episode" || return 1
    [ "$sys/dev/block/9:0" -ef "$qk_md" ] &&
        qk_line "$run/revival-raid-write.owner" '17 9:0 12345678123456781234567812345678 rw 45' &&
        qk_line "$run/md.mount" '45 1 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw' &&
        qk_line "$qk_md/dev" 9:0 && qk_line "$qk_md/diskseq" 17 &&
        qk_line "$qk_md/stat" "$qk_zero" && qk_line "$qk_md/md/level" raid1 &&
        qk_line "$qk_md/md/raid_disks" 2 && qk_line "$qk_md/md/degraded" 0 &&
        qk_line "$qk_md/md/sync_action" idle && qk_line "$qk_md/md/mismatch_cnt" 0 &&
        qk_member 0 sdx "$id0" && qk_member 1 sdy "$id1" || return 1
    age=$((uptime-qk_probe))
    [ "$age" -ge 0 ] && [ "$age" -lt "$1" ] || return 1
    # Exact QK history prefix: no prior SMART attributes and no hot,
    # timeout, fan fault, paused episode or active mitigation in this fixture.
    [ -f "$prot/history" ] && [ ! -L "$prot/history" ] || return 1
    history=
    IFS= read -r history <"$prot/history" || [ -n "$history" ] || return 1
    case "$history" in
        '{"capacity_warning":90,"policy":'*) history='{'${history#*','} ;;
    esac
    case "$history" in
        '{"policy":"0:55 :0 :0 :0 :0","20":{"identity":"b0486539ee983306d7b26e8b8a4945d34fd2b35de4d895dc6b47ea5b43b03f13","device":"sdx","firmware":"unknown","health":"unknown","bay":0,"threshold":55,"at":-1,"hits":0,"hot":false,"count":0,"timeouts":false},"21":{"identity":"cf036d2a81fe2de8ab7675eb295fcbe6d22e819a8de6a8061898a140e92fefe9","device":"sdy","firmware":"unknown","health":"unknown","bay":0,"threshold":55,"at":-1,"hits":0,"hot":false,"count":0,"timeouts":false},"fan_fault":false,"p2p_paused":false,"p2p_clear_since":-1,"receipts":['*'"evaluated_id":'*'}') ;;
        *) return 1 ;;
    esac
    qk_line "$runtime/raid-io" '/sys/class/block/md0 17 0 0 null' || return 1
    qk_pair "$runtime/thermal" '0 sdx 20 standby null null -' '1 sdy 21 standby null null -' &&
        qk_pair "$runtime/protection-input" "20 sdx standby - - unknown unknown - $id0" \
            "21 sdy standby - - unknown unknown - $id1" || return 1
    [ -f "$prot/gate" ] && [ ! -L "$prot/gate" ] || return 1
    {
        read -r gate stamp flags || return 1
        extra=
        if IFS= read -r extra || [ -n "$extra" ]; then return 1; fi
    } <"$prot/gate" || return 1
    [ "$gate:$flags" = 'v1:0 0 0 0 0' ] && qk_nat "$stamp" &&
        [ "$stamp" -ge "$qk_probe" ] && [ "$stamp" -le "$uptime" ] || return 1
    # Match the most recent receipt and gate to this publication.
    local ack suffix
    ack=${history##*'"evaluated_id":'}
    ack=${ack%?}
    case "$ack" in ''|*[!0-9]*|0*) return 1;; esac
    suffix='{"id":'$ack',"input_uptime":'$qk_probe',"evaluated":'$stamp',"mode":"normal","reason":"-","current":true,"expired":false,"disks":2,"capacity_rc":0,"policy_match":true}],"evaluated_id":'$ack'}'
    case "$history" in *"$suffix") ;; *) return 1;; esac
    read -r now extra <"$proc/uptime" || return 1
    now=${now%%.*}
    qk_nat "$now" && [ "$now" -ge "$uptime" ] && [ "$((now-qk_probe))" -lt "$1" ] &&
        qk_absent "$prot/pending" "$prot/overflow" "$runtime/stopping" "$runtime/qk-used-$qk_probe" || return 1
    : >"$runtime/qk-used-$qk_probe"
}
