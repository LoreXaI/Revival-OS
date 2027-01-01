grep -q 'opt01.synthetic=1' /proc/cmdline
set -eu
umask 077
mkdir /tmp/profile
cd /tmp/profile
: >disk
export LC_ALL=C MODEL="WDC WD20EARX-00PASB0" FW=51.0AB51 REPLY=255 TEMP=33 BAD=
cache=/run/revival-drivedb
compare() {
    label=$1
    shift
    for v in builtin trial; do
        rc=0
        LD_PRELOAD=/mnt/reply.so:/mnt/count.so /mnt/$v -d sat,16 -n standby,90,91 "$@" "$PWD/disk" >text 2>trace || rc=$?
        test "$rc" -lt 100
        sed '/^Local Time is:/d' text >"$v.out"
        grep -v '^REGEX' trace >"$v.cdb"
        echo "PROFILE $label $v $rc $(grep -c ^85 trace) $(grep -c '^85......d0..................b0' trace) $(grep ^REGEX trace)"
        if [ "$v" = builtin ]; then saved=$rc
        else
            test "$rc" = "$saved"
            cmp builtin.cdb trial.cdb
            cmp builtin.out trial.out || { head trial.out; exit 51; }
        fi
    done
}
compare power
for f in "$cache"/profile-*; do test ! -e "$f"; done
set -- -i -H -A -c -b exit -l error -l selftest
compare cold "$@"
compare hit "$@"
meter() {
    while read -r field n rest; do [ "$field" != processes ] || { forks=$n; break; }; done </proc/stat
    read -r line </proc/$$/stat
    set -- ${line##*) }
    ticks=$(( ${12} + ${13} + ${14} + ${15} ))
    read -r wall _ </proc/uptime
}
if cmp -s /usr/sbin/smartctl /mnt/trial; then
    for order in 'builtin installed' 'installed builtin'; do
        for variant in $order; do
            bin=/mnt/builtin
            if [ "$variant" = installed ]; then bin=/usr/sbin/smartctl; fi
            meter
            t=$ticks basefork=$forks w=$wall
            i=0
            while [ "$i" -lt 8 ]; do
                LD_PRELOAD=/mnt/reply.so "$bin" -d sat,16 -n standby,90,91 "$@" "$PWD/disk" >/dev/null 2>/dev/null
                i=$((i+1))
            done
            meter
            echo "CPU $variant 8 $((ticks-t)) $((forks-basefork)) $w $wall"
        done
    done
fi
for f in "$cache"/profile-*; do cp "$f" wd; echo broken >>"$f"; done
compare corrupt "$@"
cmp "$f" wd
head -c 60 wd >"$f"
compare torn "$@"
cmp "$f" wd
for REPLY in 0 1 2; do compare "stop-$REPLY" "$@"; done
REPLY=255
for BAD in checksum io; do compare "$BAD" "$@"; done
BAD=
MODEL='Maxtor 2B020H1'
compare replace "$@"
compare maxtor "$@"
MODEL='SAMSUNG SP2514N' FW='ZZ999999' BAD=samsung
compare generic "$@"
FW=VF100-37
compare firmware "$@"
compare samsung "$@"
MODEL='UNKNOWN TEST' BAD=
compare unknown "$@"
MODEL='WDC WD20EARX-00PASB0' FW=51.0AB51
echo '{"LOCAL TEST","^WDC WD20EARX-00PASB0$","","Test warning","-v 194,unknown"},' >override
compare override -B +override "$@"
grep 'LOCAL TEST' trial.out
sed '/^  { "DEFAULT",/i\
  { "LAB NEW", "WDC WD20EARX-00PASB0", "", "Updated warning", "-v 194,unknown" },
' /mnt/table >fresh
sum=$(sha256sum fresh)
sum=$(echo "$sum" | cut -c1-64)
cp fresh "$cache/$sum.h"
chmod 600 "$cache/$sum.h"
/mnt/trial -B fresh -P showall REVIVAL_CHECK "$sum"
/mnt/trial -B fresh -P showall REVIVAL_REBUILD "$sum"
echo "$sum" >"$cache/active"
chmod 600 "$cache/active"
LD_PRELOAD=/mnt/reply.so:/mnt/count.so /mnt/trial -d sat,16 -n standby,90,91 "$@" "$PWD/disk" >text 2>trace
grep 'LAB NEW' text
grep '^REGEX' trace
sed 's/"DEFAULT"/"BROKEN"/' fresh >bad
if /mnt/trial -B bad -P showall REVIVAL_CHECK "$sum"; then exit 57; fi
if [ -e /mnt/update ]; then
    sum=$(sha256sum /mnt/update | cut -c1-64)
    cp /mnt/update "$cache/$sum.h"
    chmod 600 "$cache/$sum.h"
    /mnt/trial -B /mnt/update -P showall REVIVAL_CHECK "$sum"
    /mnt/trial -B /mnt/update -P showall REVIVAL_REBUILD "$sum"
    echo "$sum" >"$cache/active"
    LD_PRELOAD=/mnt/reply.so:/mnt/count.so /mnt/trial -d sat,16 -n standby,90,91 "$@" "$PWD/disk" >text 2>trace
    LD_PRELOAD=/mnt/reply.so /mnt/builtin -B /mnt/update -d sat,16 -n standby,90,91 "$@" "$PWD/disk" >gold 2>gold.cdb
    sed '/^Local Time is:/d' text >trial.out
    sed '/^Local Time is:/d' gold >builtin.out
    cmp builtin.out trial.out || { head text; head gold; exit 61; }
    grep -v '^REGEX' trace >trial.cdb
    cmp gold.cdb trial.cdb
    grep '^REGEX' trace
    echo "PASS generation 6398 + DEFAULT"
fi
echo 'PASS SMART-FINAL-01 ARM926 profiles and substitutions'
