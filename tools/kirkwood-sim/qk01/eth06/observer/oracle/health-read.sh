export LC_ALL=C
test -d ./mock || exit 1
mock_ready() { test "$1" = ready && grep -qx ready ./mock/run/thermal; }
mock_pidof() {
    case "$1" in smbd|revival-lab-smb) cat "./mock/run/$1";; *) return 1;; esac
}
set -eu
read -r id_stat <./mock/proc/407/stat
id_rest=${id_stat##*) }
set -- $id_rest
test "$#" -ge 20
printf 'a=%s,%s ' "407" "${20}"
eth06_verify_line() {
    eth06_value=
    eth06_extra=
    {
        IFS= read -r eth06_value || return 1
        test "$eth06_value" = "$2" || return 1
        if IFS= read -r eth06_extra || test -n "$eth06_extra"; then return 1; fi
    } < "$1" || return 1
    return 0
}
set -eu
while IFS= read -r seq; do
    case "$seq" in ''|*[!0-9]*) exit 2;; esac
    (
        stage=storage
        trap 'rc=$?; if test "$rc" -ne 0; then echo "$seq fail=$stage,$rc"; fi' 0
set -eu
. ./gate.sh
storage_guard
test "$protect_fresh:$protect_maintenance:$protect_shutdown" = 1:0:0
grep -q '^/dev/md0 /srv/revival/data ext4 rw,' ./mock/proc/mounts
m=./mock/sys/block/md0/md
eth06_verify_line "$m/sync_action" idle
eth06_verify_line "$m/level" raid1
eth06_verify_line "$m/raid_disks" 2
eth06_verify_line "$m/sync_min" 0
eth06_verify_line "$m/sync_max" max
eth06_verify_line "$m/sync_speed_min" '1000 (system)'
eth06_verify_line "$m/sync_speed_max" '200000 (system)'
test "$(cat $m/degraded $m/mismatch_cnt ./mock/sys/fs/ext4/md0/errors_count | tr -d '\n')" = 000
stage=thermal-maintenance
mock_ready ready >/dev/null
test ! -e ./mock/run/revival-storage-maintenance/active
test ! -e ./mock/var/lib/revival-state/storage-maintenance-journal/active
grep -q '"status":' ./mock/run/revival-storage-maintenance/status.json
if grep -Eq '"status"[[:space:]]*:[[:space:]]*"(running|error)"' ./mock/run/revival-storage-maintenance/status.json; then exit 1; fi
stage=listener

listener() {
    lp=$1
    case "$lp" in ''|*[!0-9]*) exit 1 ;; esac
    test "$(readlink ./mock/proc/$lp/exe)" = "$3"
    inode=$(awk -v addr="$2" '$2==addr && $4=="0A" {n++; print $10} END {exit n!=1}' ./mock/proc/net/tcp)
    case "$inode" in ''|*[!0-9]*) exit 1 ;; esac
    found=no
    for fd in ./mock/proc/$lp/fd/*; do
        if test "$(readlink "$fd" 2>/dev/null || :)" = "socket:[$inode]"; then found=yes; break; fi
    done
    test "$found" = yes
    ticks=$(awk '{print $22}' ./mock/proc/$lp/stat)
    case "$ticks" in ''|*[!0-9]*) exit 1 ;; esac
    echo "$lp:$ticks:$inode"
}
prod=$(cat ./mock/run/revival-smb/managed.pid)
prod_sig=$(listener "$prod" 12345678:01BD ./mock/usr/libexec/revival/samba-s1/smbd)
test "$prod_sig" = 2061:3716:2227
test "$(cat ./mock/proc/12345/comm)" = revival-lab-smb
test "$(awk '{print $5}' ./mock/proc/12345/stat)" = 12345
grep -Fq ./mock/usr/lib/revival/samba-cesa/libgnutls.so.30 ./mock/proc/12345/maps
isolated_sig=$(listener 12345 12345678:05A5 ./mock/run/revival-idle.XXXXXX/samba/revival-lab-smb)
master_seen=no
for child in $(mock_pidof revival-lab-smb); do
    if ! group=$(awk '{print $5}' ./mock/proc/$child/stat 2>/dev/null); then
        test "$child" != 12345 && test ! -e ./mock/proc/$child || exit 1
        continue
    fi
    test "$group" = 12345
    if test "$child" = 12345; then master_seen=yes; fi
done
test "$master_seen" = yes
for child in $(mock_pidof smbd); do
    if test -r ./mock/proc/$child/stat; then
        if ! group=$(awk '{print $5}' ./mock/proc/$child/stat 2>/dev/null); then
            test "$child" != "$prod" && test ! -e ./mock/proc/$child || exit 1
            continue
        fi
        test "$group" != 12345
    fi
done
test "$isolated_sig" = 12345:123456:123456
stage=clients
set -- ./mock/proc/net/tcp
if test -r ./mock/proc/net/tcp6; then set -- "$@" ./mock/proc/net/tcp6; fi
awk '$2 ~ /:01BD$/ && $4=="01" { found=1 } END { exit found }' "$@"

stage=kernel
test "$(sha256sum ./mock/sys/kernel/notes | cut -d' ' -f1)" = e80b71cd14d3cbd65f4173abcbfcf01a545dbca32a72d575108b553a648cc96f
stage=carrier
eth06_verify_line "./mock/sys/class/net/eth0/carrier" 1

stage=storage

        read -r up rest <./mock/proc/uptime
        health=$(awk -v now="$up" '
            BEGIN {
                now=int(now)
                for (i=0;i<2;i++) {
                    path="./mock/sys/block/md0/md/rd" i "/block/../diskseq"
                    if ((getline seq < path)==1 && seq ~ /^[0-9]+$/) source[seq]=i
                    close(path)
                }
            }
            NR==1 { next }
            $1 in source && NF==9 {
                fw=($6~/^(failed|passed)$/ ? $6 : "unknown")
                state=($7~/^(good|attention|degrading|critical)$/ ? $7 : "unknown")
                age=($4~/^[0-9]+$/ && $4<=now ? now-$4 : "-")
                out[source[$1]]=fw "," state "," age
            }
            END {
                for (i=0;i<2;i++) printf " %s",(out[i] ? out[i] : "unknown,unknown,-")
            }
        ' ./mock/run/revival-storage-health/protection-input 2>/dev/null || :)

        eth06_verify_line "./mock/sys/block/md0/md/rd0/state" in_sync
        eth06_verify_line "./mock/sys/block/md0/md/rd1/state" in_sync
        test ! -e ./mock/run/revival-supervision/shutdown
        test ! -e ./mock/run/revival-supervision/maintenance
        test ! -e ./mock/var/lib/revival-state/storage-layout-hold
        test ! -e ./mock/var/lib/revival-state/storage-layout-integrity-pending
        stage=identity
        current=$(
cat ./mock/proc/sys/kernel/random/boot_id ./mock/sys/block/md0/diskseq ./mock/sys/block/md0/md/uuid
for d in ./mock/sys/block/md0/slaves/*; do readlink -f "$d"; cat "$d/../diskseq"; done

        )
        digest=$(printf '%s' "$current" | sha256sum)
        stage=storage
        eth06_verify_line "./mock/sys/block/md0/md/sync_action" idle
stage=uptime
read -r uptime rest <./mock/proc/uptime
irq=-
stage=spurious
{
    read -r label count
    test "$label" = count
    read -r label unhandled
    test "$label" = unhandled
    read -r label last unit
    test "$label:$unit" = last_unhandled:ms
} <./mock/proc/irq/30/spurious
obs="$uptime,$irq,$count,$unhandled,$last"

        printf '%s %s%s obs=%s\n' "$seq" "${digest%% *}" "$health" "$obs"

    )
done
