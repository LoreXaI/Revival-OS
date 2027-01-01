# Synthetic only. 'cache' is private, regenerated for this exact builtin
# table, with no local additions. Deliberate invalidations below.
set -eu
cd /tmp/smart01
export MODEL="WDC WD20EARX-00PASB0" FW=51.0AB51 REPLY=255 TEMP=33 BAD=
dispatch() {
    variant=$1
    shift
    bin=/mnt/builtin
    case "$variant" in
        ref) bin=/usr/sbin/smartctl ;;
        learn|direct) bin=/mnt/adaptive ;;
        prefix) if test -s cache; then set -- -B +cache "$@"; fi ;;
        unsafe) set -- -B +broad "$@" ;;
        builtin) ;;
        *) exit 47 ;;
    esac
    set -- "$bin" -d sat,16 -n standby,90,91 "$@" "$dev/sdb"
    case "$variant" in
        learn) LAB_PROFILE=learn LD_PRELOAD=/mnt/reply.so$watch "$@" 3>cache ;;
        direct) LAB_PROFILE=direct LD_PRELOAD=/mnt/reply.so$watch "$@" 3<cache ;;
        *) LD_PRELOAD=/mnt/reply.so$watch "$@" ;;
    esac
}
compare() {
    label=$1 variants=$2
    shift 2
    for v in builtin $variants; do
        rc=0
        dispatch "$v" "$@" >text 2>trace || rc=$?
        test "$rc" -lt 100
        sed '/^Local Time is:/d' text >"$v.out"
        grep -v '^REGEX' trace >"$v.cdb"
        echo "PROFILE $label $v $rc $(grep -c ^85 trace) $(grep -c '^85......d0..................b0' trace) $(grep ^REGEX trace) $(wc -c <cache)"
        if [ "$v" = builtin ]; then
            saved=$rc
        else
            test "$rc" = "$saved"
            cmp builtin.cdb "$v.cdb"
            cmp builtin.out "$v.out" || { head "$v.out"; exit 51; }
        fi
    done
}
watch=:/mnt/count.so
: >cache
set -- -i -H -A -c -b exit -l error -l selftest
compare initial 'ref learn prefix direct' "$@"
test -s cache
cp cache wd
for REPLY in 0 1 2; do compare "stop-$REPLY" 'prefix direct' "$@"; done
REPLY=255
for BAD in checksum io; do compare "$BAD" 'prefix direct' "$@"; done
BAD=
sed 's/c0afeb70/aaaaaaaa/' wd >cache
compare stale-db direct "$@"
head -c 50 wd >cache
compare torn direct "$@"
cp wd cache
MODEL='Maxtor 2B020H1'
compare replace 'prefix direct learn' "$@"
compare maxtor 'prefix direct' "$@"
MODEL='SAMSUNG SP2514N' FW='ZZ999999' BAD=samsung
compare generic 'learn prefix direct' "$@"
cp cache generic
FW=VF100-37
compare firmware 'prefix direct learn' "$@"
compare samsung 'prefix direct' "$@"
# Deliberate counterexample: erase the firmware restriction of the generic record.
sed 's/"\^ZZ999999\$"/""/' generic >broad
dispatch unsafe "$@" >wrong 2>trace
grep 'May need -F samsung3' wrong
if grep -q 'May need -F samsung3' builtin.out; then exit 57; fi
echo 'PASS broad firmware would mask earlier rule'
MODEL='UNKNOWN TEST' BAD=
compare unknown 'prefix direct learn' "$@"
test ! -s cache
compare miss 'prefix direct' "$@"
MODEL='WDC WD20EARX-00PASB0' FW=51.0AB51
cp wd cache
echo '{"LOCAL TEST","^WDC WD20EARX-00PASB0$","","Test warning","-v 194,unknown"},' >override
compare override direct -B +override "$@"
grep 'LOCAL TEST' builtin.out
# B +cache would preempt a new override. Never send if database changed.
dispatch prefix -B +override "$@" >wrong 2>trace
if grep -q 'LOCAL TEST' wrong; then exit 58; fi
echo 'PASS stale prefix would mask new local rule'
compare energy 'prefix direct'
compare short 'prefix direct' -H -c -A -b exit
watch=
for order in 'ref builtin learn prefix direct' 'direct prefix learn builtin ref'; do
    for v in $order; do
        for flavor in power full; do
            if [ "$flavor" = power ] && [ "$v" = learn ]; then continue; fi
            set --
            if [ "$flavor" = full ]; then set -- -H -A -c -b exit -l error -l selftest; fi
            meter
            t=$ticks basefork=$forks w=$wall
            i=0
            while [ "$i" -lt 4 ]; do dispatch "$v" "$@" >/dev/null 2>/dev/null; i=$((i+1)); done
            meter
            echo "CPU $v-$flavor 4 $((ticks-t)) $((forks-basefork)) $w $wall"
        done
    done
done
# Synthetic full table update with the SAME version string and an earlier
# rule. The guest owns the immutable input, with no /etc overlay.
test ! -e /etc/smart_drivedb.h
sed '/^  { "DEFAULT",/i\
  { "LAB NEW", "WDC WD20EARX-00PASB0", "", "Updated warning", "-v 194,unknown" },
' /usr/share/smartmontools/drivedb.h >fresh
sum=$(sha256sum fresh)
sum=${sum%% *}
set -- -i -H -A -c -b exit -l error -l selftest
watch=:/mnt/count.so
dispatch builtin -B fresh "$@" >all 2>all.cdb
grep 'LAB NEW' all
grep '^REGEX' all.cdb
meter
t=$ticks basefork=$forks w=$wall
LAB_TABLE=$sum LD_PRELOAD=/mnt/reply.so:/mnt/count.so /mnt/adaptive -B fresh -P showall "$MODEL" "$FW" 3>rebuilt 2>offline
meter
test "$(grep -c ^85 offline)" = 0
grep -q "$sum" rebuilt
echo "REBUILD $((ticks-t)) $((forks-basefork)) $w $wall $(wc -c <rebuilt) $(grep ^REGEX offline) $sum"
mv rebuilt cache
dispatch prefix "$@" >single 2>single.cdb
sed '/^Local Time is:/d' all >old
sed '/^Local Time is:/d' single >new
cmp old new
grep ^85 all.cdb >old
grep ^85 single.cdb >new
cmp old new
echo "UPDATED $(grep ^REGEX all.cdb) $(grep ^REGEX single.cdb)"
# Reject a different DEFAULT. Never project changed defaults to the old table.
sed 's/Raw_Read_Error_Rate/Changed_Read_Error_Rate/' fresh >changed
sum=$(sha256sum changed)
rc=0
LAB_TABLE=${sum%% *} /mnt/adaptive -B changed -P showall "$MODEL" "$FW" 3>bad || rc=$?
test "$rc" = 112 && test ! -s bad || exit 59
echo 'PASS updated table, identical version, zero CDB rebuild, DEFAULT veto'
echo PROFILES-PASS
