# Synthetic only. Machine and private fixtures are attested by contract.sh.
set -eu
cd /tmp/smart01
export MODEL="WDC WD20EARX-00PASB0" FW=51.0AB51 REPLY=255 TEMP=33 BAD=
choose() {
    case "$1" in
        ref) bin=/usr/sbin/smartctl ;;
        twin) bin=/mnt/twin ;;
        builtin|ignore) bin=/mnt/builtin ;;
    esac
}
query() {
    mode=$1
    shift
    choose "$mode"
    if [ "$mode" = ignore ]; then set -- -P ignore "$@"; fi
    LD_PRELOAD=/mnt/reply.so$witness "$bin" -d sat,16 -n standby,90,91 "$@" "$dev/sdb"
}
casecheck() {
    label=$1
    shift
    for v in ref twin builtin ignore; do
        rc=0
        query "$v" "$@" >resp 2>trace || rc=$?
        test "$rc" -lt 100
        sed '/^Local Time is:/d' resp >"$v.out"
        grep -v '^REGEX' trace >"$v.cdb"
        rx=$(grep '^REGEX' trace)
        echo "DB $label $v $rc $(grep -c ^85 trace) $(grep -c '^85......d0..................b0' trace) $rx"
        if [ "$v" = ref ]; then
            saved=$rc
        elif [ "$v" != ignore ]; then
            test "$rc" = "$saved"
            cmp ref.cdb "$v.cdb"
            cmp ref.out "$v.out" || { head -10 ref.out; head -10 "$v.out"; exit 51; }
        fi
    done
    if ! cmp -s ref.out ignore.out; then echo "DIFF ignore $label"; fi
}
witness=:/mnt/count.so
casecheck power
casecheck scheduler -H -c -A -b exit
casecheck full -H -A -c -b exit -l error -l selftest
grep '194 Temperature_Celsius' ref.out
casecheck identify -i
grep "$MODEL" ref.out
for REPLY in 0 1 64 65 128 129 130 131 2; do casecheck "guard$REPLY" -H -A -c; done
REPLY=255
for BAD in checksum status; do casecheck "$BAD" -H -A -c; done
for BAD in checksum io; do
    casecheck "strict-$BAD" -H -A -c -b exit -l error -l selftest
    test "$saved" -ne 0
    if grep -q "^194 " ref.out; then exit 55; fi
done
BAD=
MODEL='Maxtor 2B020H1'
casecheck maxtor -H -A -c
! cmp -s ref.out ignore.out || exit 52
MODEL='SAMSUNG SP2514N' FW='VF100-37' BAD=samsung
casecheck samsung -H -A -c
FW='ZZ999999'
casecheck other_fw -H -A -c
MODEL='UNKNOWN TEST' BAD=
casecheck unknown -H -A -c
MODEL='WDC WD20EARX-00PASB0' FW=51.0AB51
for v in ref twin builtin; do
    choose "$v"
    "$bin" -P showall >"$v.list"
    sed '/Entries read from file/d' "$v.list" >"$v.norm"
    if [ "$v" != ref ]; then cmp ref.norm "$v.norm"; fi
done
sha256sum ref.norm
echo 'PASS presets + outputs + CDB'
witness=
for order in 'ref twin builtin ignore' 'ignore builtin twin ref'; do
    for v in $order; do
        for flavor in power full; do
            set --
            if [ "$flavor" = full ]; then set -- -H -A -c -b exit -l error -l selftest; fi
            meter
            t=$ticks basefork=$forks w=$wall
            i=0
            while [ "$i" -lt 4 ]; do query "$v" "$@" >/dev/null 2>/dev/null; i=$((i+1)); done
            meter
            echo "CPU $v-$flavor 4 $((ticks-t)) $((forks-basefork)) $w $wall"
        done
    done
done
# Same guarded command and storage_smart_power parser as production.
for order in 'ref builtin' 'builtin ref'; do
    for v in $order; do
        choose "$v"
        for REPLY in 255 0; do
            meter
            t=$ticks basefork=$forks w=$wall
            i=0
            while [ "$i" -lt 4 ]; do
                st=0
                out=$(LD_PRELOAD=/mnt/reply.so timeout -k 1 4 "$bin" -d sat,16 -n standby,90,91 "$dev/sdb" 2>&1) || st=$?
                answer=$(storage_smart_power "$st" "$out")
                [ "$answer:$REPLY" = spinning:255 ] || [ "$answer:$REPLY" = standby:0 ]
                i=$((i+1))
            done
            meter
            echo "CPU $v-shell-$REPLY 4 $((ticks-t)) $((forks-basefork)) $w $wall"
        done
    done
done
# Time the exact configured parser and identity checks, independent of ATA.
for order in 'native passive d0 reuse' 'reuse d0 passive native'; do
    for cmd in $order; do
        meter
        t=$ticks basefork=$forks w=$wall
        i=0
        while [ "$i" -lt 6 ]; do trial "$cmd" >/dev/null 2>/dev/null; i=$((i+1)); done
        meter
        echo "CPU $cmd 6 $((ticks-t)) $((forks-basefork)) $w $wall"
    done
done
# The original classifiers remain the reference. No new ATA calls for PIC.
for part in power pic; do
    for how in ref fast fast ref; do
        . "/mnt/$part-$how"
        meter
        t=$ticks basefork=$forks w=$wall
        i=0
        while [ "$i" -lt 12 ]; do
            if [ "$part" = pic ]; then
                parse 'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=normal power=0' >/dev/null
            else
                answer=$(storage_smart_power 0 'header
Device is in ACTIVE or IDLE mode')
                [ "$answer" = spinning ]
            fi
            i=$((i+1))
        done
        meter
        echo "CPU parse-$part-$how 12 $((ticks-t)) $((forks-basefork)) $w $wall"
    done
done
sh /mnt/keeper-test /mnt/keeper /mnt/builtin
echo SMARTDB-PASS
