# Shared identity and member checks for managed Linux MD recovery.

state=/var/lib/revival-state
blocks=/sys/class/block
mountinfo=/proc/self/mountinfo
swaps=/proc/swaps

fail() { printf 'Revival RAID: %s\n' "$1" >&2; exit 1; }

exists() { [ -e "$1" ] || [ -L "$1" ]; }

decimal() { case "$1" in ''|*[!0-9]*) return 1 ;; esac; }

fingerprint_valid() { [ "${#1}" -eq 64 ] && printf '%s\n' "$1" | grep -Eq '^[0-9a-f]{64}$'; }

uuid_valid() { [ "${#1}" -eq 36 ] && printf '%s\n' "$1" | grep -Eq '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'; }

array_uuid_valid() { [ "${#1}" -eq 35 ] && printf '%s\n' "$1" | grep -Eq '^[0-9a-f]{8}(:[0-9a-f]{8}){3}$'; }

digest() { sha256sum | awk '{print $1}'; }

private() {
    [ -f "$1" ] && [ ! -L "$1" ] && ls -ldn -- "$1" |
        awk '$1=="-rw-------" && $2==1 && $3==0 && $4==0 {ok=1} END{exit !ok}'
}

array_uuid() {
    local value
    value=$(cat "$1/md/uuid") || return 1
    value=$(printf '%s' "$value" | tr -d ':-' | tr '[:upper:]' '[:lower:]')
    printf '%s\n' "$value" |
        sed -n 's/^\([0-9a-f]\{8\}\)\([0-9a-f]\{8\}\)\([0-9a-f]\{8\}\)\([0-9a-f]\{8\}\)$/\1:\2:\3:\4/p'
}

block_number() {
    [ -b "$1" ] && ls -Lldn -- "$1" | awk '
        $1 ~ /^b/ && $5 ~ /^[0-9]+,$/ && $6 ~ /^[0-9]+$/ {
            sub(/,$/, "", $5); print $5 ":" $6; good=1
        } END {exit !good}'
}

matching_node() {
    local expected actual
    [ -b "$1" ] && [ ! -L "$1" ] || return 1
    expected=$(cat "$2/dev") && actual=$(block_number "$1") && [ "$actual" = "$expected" ]
}

load_record() {
    local record mode name extra partition hardware seen=' ' action=${1:-}
    [ "$action" = replace ] || ! exists "$state/storage-raid-replacement-$volume" || return 1
    if [ "$volume" = primary ]; then
        record=$state/raid-startup
        private "$record" && [ "$(wc -l <"$record")" = 1 ] &&
            read -r mode registered fs first second extra <"$record" &&
            [ "$mode" = readonly ] && [ -z "$extra" ] &&
            printf '%s\n' "$first" "$second" | awk 'length==0 || length>64 || /[^A-Za-z0-9_.-]/ {bad=1} END {exit bad}' ||
            return 1
        [ "$first" != "$second" ] || return 1
        ! exists "$state/storage-layout-integrity-pending" || return 1
        [ "$action" = replace ] || ! exists "$state/storage-layout-hold" || return 1
        target=/srv/revival/data
        level=raid1 expected_count=2
    else
        record=$state/storage-volumes/$volume
        [ -d "$state/storage-volumes" ] && [ ! -L "$state/storage-volumes" ] &&
            ls -ldn -- "$state/storage-volumes" |
                awk '$1=="drwx------" && $3==0 && $4==0 {good=1} END{exit !good}' &&
            private "$record" && [ "$(wc -l <"$record")" = 1 ] &&
            read -r name level registered fs mode members <"$record" || return 1
        case "$mode" in mounted|offline|offline-media) ;; *) return 1 ;; esac
        if [ "$action" = boot ]; then [ "$mode" = mounted ] || return 1; fi
        target=/srv/revival/volumes/$volume
        set -f
        set -- $members
        set +f
        expected_count=$#
        case "$level:$expected_count" in
            raid0:[2-4]) [ "$action" = boot ] || return 1 ;;
            raid1:[2-4]|raid10:4|raid5:[34]|raid6:4) ;; *) return 1 ;; esac
        for member in "$@"; do
            partition=${member%:*}
            hardware=${member##*:}
            uuid_valid "$partition" && fingerprint_valid "$hardware" || return 1
            case "$seen" in *" $partition "*|*" $hardware "*) return 1 ;; esac
            seen="$seen$partition $hardware "
        done
    fi
    [ "$registered" = "$wanted" ] && uuid_valid "$fs" || return 1
    registry_fingerprint=$(digest <"$record") && fingerprint_valid "$registry_fingerprint"
}

read_serial() {
    local identity
    if /bin/busybox --list | grep -qx timeout; then
        identity=$(/bin/busybox timeout -k 1 4 smartctl -i "$1" 2>/dev/null) || return 1
    else
        identity=$(smartctl -i "$1" 2>/dev/null) || return 1
    fi
    printf '%s\n' "$identity" | awk -F : '
        tolower($1)=="serial number" {
            value=$0
            sub(/^[^:]*:[[:space:]]*/, "", value)
            sub(/[[:space:]]+$/, "", value)
            n++
        }
        END {if (n!=1 || !length(value)) exit 1; print value}
    '
}

scan_members() {
    local entry path disk part serial candidate identity wanted_identity inventory='' system diskseq node_number
    local expected=' ' part_size
    system=$(awk '$5=="/" {d=$3; n++} END {if(n!=1) exit 1; print d}' "$mountinfo") || return 1
    system_disk=$(readlink -f "/sys/dev/block/$system") || return 1
    [ -r "$system_disk/partition" ] || return 1
    system_disk=${system_disk%/*}
    for entry in "$blocks"/sd*; do
        [ -r "$entry/partition" ] || continue
        candidate=/dev/${entry##*/}
        printf '%s\n' "$candidate" | grep -Eq '^/dev/sd[a-z]+[0-9]+$' || continue
        path=$(readlink -f "$entry") && disk=${path%/*} || return 1
        case "$path" in /sys/devices/virtual/*|*/usb[0-9]*/*) continue ;; /sys/devices/*) ;; *) return 1 ;; esac
        [ "$disk" != "$system_disk" ] || continue
        part=$(cat "$entry/partition") || return 1
        decimal "$part" || return 1
        if [ "$volume" = primary ]; then
            [ "$part" = 3 ] || continue
            serial=$(read_serial "/dev/${disk##*/}") || continue
            case "$serial" in "$first"|"$second") identity=$serial ;; *) continue ;; esac
        else
            identity=$(/usr/libexec/revival/storage-layout partuuid "/dev/${disk##*/}" "$part") || continue
            case " $members " in *" $identity:"*) ;; *) continue ;; esac
            serial=$(read_serial "/dev/${disk##*/}") || return 1
            wanted_identity=$(printf '%s\n' "$serial" | digest) || return 1
            identity=$identity:$wanted_identity
            case " $members " in *" $identity "*) ;; *) return 1 ;; esac
        fi
        case "$expected" in *" $identity "*) return 1 ;; esac
        matching_node "$candidate" "$entry" && matching_node "/dev/${disk##*/}" "$disk" || return 1
        expected="$expected$identity "
        diskseq=$(cat "$disk/diskseq") && decimal "$diskseq" &&
            node_number=$(cat "$entry/dev") && part_size=$(cat "$entry/size") && decimal "$part_size" || return 1
        inventory="$inventory$candidate $node_number $diskseq $part_size $identity
"
    done
    available_count=$(printf '%s' "$inventory" | wc -l) || return 1
    case "$1" in
        all) [ "$available_count" -eq "$expected_count" ] || return 1 ;;
        available) [ "$available_count" -gt 0 ] && [ "$available_count" -lt "$expected_count" ] || return 1 ;;
        *) return 1 ;;
    esac
    registered_nodes=$(printf '%s' "$inventory" | sort)
}

# Only for the complete two-member RAID1. Never gate assembly for explicit
# read-only rescue or teardown of an incomplete recovery on this snapshot.
bbl_clear() {
    [ "$level:$expected_count" != raid1:2 ] ||
        /usr/sbin/revival-storage-health-c bbl "$md/md" >/dev/null
}

examine_member() {
    # The scanner requires known native MD members, including matching layout,
    # chunk and used-size information even on a previously detached candidate.
    awk -F ' : ' -v uuid="$wanted" -v version="$version" -v level="$level" -v count="$expected_count" -v cold="${1:-}" '
        NF>=2 {
            key=$1
            sub(/^[[:space:]]*/, "", key)
            if (key in f) bad=1
            f[key]=$2
        }
        function sectors(text, a) {
            split(text, a, " ")
            if (a[1] !~ /^[0-9]+$/ || a[2]!="sectors") exit 1
            return a[1]
        }
        END {
            if (bad || f["Version"]!=version || f["Array UUID"]!=uuid ||
                f["Raid Level"]!=level || f["Raid Devices"]!=count ||
                f["State"] !~ /^(clean|active)$/ ||
                f["Checksum"] !~ /^[0-9a-f]+ - correct$/ ||
                f["Events"] !~ /^[0-9]+$/ || length(f["Events"])>20 ||
                f["Device Role"] !~ /^Active device [0-3]$/ ||
                f["Device UUID"] !~ /^[0-9a-f:]+$/ || length(f["Device UUID"])!=35 ||
                "Reshape pos\047n" in f || "Cluster Name" in f || "New Offset" in f ||
                "Recovery Offset" in f || "PPL" in f ||
                split(f["Array State"], role_map, " ")<1 ||
                length(role_map[1])!=count || role_map[1] !~ /^[A.]+$/) exit 1
            if (cold=="cold" && (f["State"]!="clean" || f["Feature Map"] !~ /^0x[0189]$/)) exit 1
            suffix=""
            if (cold=="cold") suffix="|" role_map[1]
            # A reserved empty log and a legacy member with no log are both
            # compatible. Completion must reject a populated log after reboot,
            # even if the kernel reports in_sync without any additional flags.
            if (level=="raid1" && count==2 && (cold=="complete" || cold=="boot") &&
                (f["Feature Map"] !~ /^0x[01]$/ || f["Bad Block Log"] ~ /bad blocks present/)) exit 1
            if (cold=="boot") {
                if (role_map[1] !~ /^A+$/) exit 1
                if (level=="raid0") {
                    if (f["Feature Map"]!="0x1000" || f["Layout"]!="original") exit 1
                } else if (f["Feature Map"] !~ /^0x[01]$/) exit 1
                suffix="|" f["State"] "|" f["Feature Map"]
            }
            role=substr(f["Device Role"], 15)
            if (role>=count || substr(role_map[1],1+role,1)!="A") exit 1
            component=sectors(("Used Dev Size" in f) ? f["Used Dev Size"] : f["Avail Dev Size"])
            offset=("Data Offset" in f) ? sectors(f["Data Offset"]) : "0"
            if (length(component)>15 || length(offset)>15) exit 1
            printf "%s %s %s %s %s\n%s\n", role, f["Device UUID"], f["Events"], component, offset,
                f["Chunk Size"] "|" f["Layout"] suffix
        }
    '
}

unused_device() {
    local entry=$1 device path rest
    device=$(cat "$entry/dev") || return 1
    for holder in "$entry"/holders/*; do [ ! -e "$holder" ] || return 1; done
    awk -v device="$device" '$3==device {used=1} END {exit used}' "$mountinfo" || return 1
    while read -r path rest; do
        [ -b "$path" ] || continue
        [ "$(block_number "$path")" != "$device" ] || return 1
    done < "$swaps"
}

requested_uuid() {
    if array_uuid_valid "$1"; then
        printf '%s\n' "$1"
    elif uuid_valid "$1"; then
        printf '%s' "$1" | tr -d '-' | sed 's/^\(........\)\(........\)\(........\)\(........\)$/\1:\2:\3:\4/'
    else
        return 1
    fi
}

locate_array() {
    local entry path candidate found=''
    for entry in "$blocks"/md*; do
        [ -d "$entry/md" ] || continue
        [ "$(array_uuid "$entry" 2>/dev/null)" = "$wanted" ] || continue
        candidate=${entry##*/}
        printf '%s\n' "$candidate" | grep -Eq '^md[0-9A-Za-z_-]+$' || return 1
        [ -z "$found" ] || return 1
        found=$entry
    done
    [ -n "$found" ] || return 1
    md=$found
    array_device=/dev/${md##*/}
    if [ "$volume" = primary ]; then [ "${md##*/}" = md0 ] || return 1
    else [ "${md##*/}" != md0 ] || return 1
    fi
    path=$(readlink -f "$md") &&
        [ "$path" = "/sys/devices/virtual/block/${md##*/}" ] &&
        matching_node "$array_device" "$md"
}

load_array_state() {
    local checkpoint size_kib super ro access=${1:-writable}
    array_number=$(cat "$md/dev") && array_sequence=$(cat "$md/diskseq") &&
        decimal "$array_sequence" &&
        [ "$(cat "$md/md/level")" = "$level" ] &&
        [ "$(cat "$md/md/raid_disks")" = "$expected_count" ] &&
        [ "$(cat "$md/md/degraded")" = 1 ] &&
        [ "$(cat "$md/md/sync_action")" = idle ] &&
        [ "$(cat "$md/md/reshape_position")" = none ] && ro=$(cat "$md/ro") || return 1
    checkpoint=$(cat "$md/md/resync_start") || return 1
    case "$checkpoint" in none|18446744073709551615) ;; *) return 1 ;; esac
    case "$ro:$(cat "$md/md/array_state")" in
        0:clean|0:active|0:active-idle) ;;
        1:readonly) [ "$access" = allow-ro ] || return 1 ;;
        *) return 1 ;;
    esac
    version=$(cat "$md/md/metadata_version") || return 1
    case "$version" in 1.0|1.1|1.2) ;; *) return 1 ;; esac
    if [ "$volume" = primary ]; then [ "$version" = 1.0 ] || return 1; fi
    consistency=$(cat "$md/md/consistency_policy") || return 1
    case "$consistency" in resync|bitmap) ;; *) return 1 ;; esac
    # MD exports this size in KiB. Member metadata and disk size use 512-byte sectors.
    size_kib=$(cat "$md/md/component_size") || return 1
    decimal "$size_kib" && [ "${#size_kib}" -le 15 ] && [ "$size_kib" -gt 0 ] || return 1
    component_size=$((size_kib * 2))
    super=$(blkid "$array_device") || return 1
    case " $super " in *" UUID=\"$fs\" "*) ;; *) return 1 ;; esac
    case " $super " in *' TYPE="ext4" '*) ;; *' TYPE='*) return 1 ;; esac
    array_mount=$(awk -v dev="$array_number" -v target="$target" '
        $3==dev || $5==target || index($5,target "/")==1 {
            n++
            if ($3==dev && $4=="/" && $5==target)
                for (i=7; i<NF; i++) if ($i=="-" && $(i+1)=="ext4") id=$1 ":" $6
        }
        END {if (!n) print "offline"; else if (n==1 && id) print id; else exit 1}
    ' "$mountinfo") || return 1
    case "$array_mount" in
        offline)
            # Some BusyBox builds report the UUID alone. With no ext4 mount
            # to inspect, confirm the header independently without replay.
            case " $super " in
                *' TYPE="ext4" '*) ;;
                *) dumpe2fs -h "$array_device" 2>/dev/null | awk -F ': *' -v uuid="$fs" '
                        $1=="Filesystem UUID" {same=($2==uuid)}
                        $1=="Filesystem features" {ext4=($2~/(^| )extent( |$)/)}
                        END {exit !(same && ext4)}' || return 1 ;;
            esac
            ;;
        *:rw|*:rw,*) [ "$ro" = 0 ] && [ "$(cat "/sys/fs/ext4/${md##*/}/errors_count")" = 0 ] || return 1 ;;
        *) return 1 ;;
    esac
    for holder in "$md"/holders/*; do [ ! -e "$holder" ] || return 1; done
}

sysfs_mount() {
    awk '$5=="/sys" {
        seen++
        for (i=7; i<=NF && $i!="-"; i++) {}
        if ($4=="/" && $(i+1)=="sysfs" && $(i+3)~/^(ro|rw)$/) record=$1 " " $6 " " $(i+3)
        } END {if (seen!=1 || !record) exit 1; print record}' /proc/self/mountinfo
}

# Caller holds the RAID startup lock. The command must release all writable
# sysfs descriptors before it returns. Reserve 124 for admission failures
# and 125 for a restore that could not be verified after a second attempt.
with_writable_sysfs() (
    before=$(sysfs_mount) || exit 124
    read -r mount_id flags super <<RECORD
$before
RECORD
    case "${flags%%,*}:$super" in
        rw:rw) exec "$@" ;;
        ro:rw) remount=remount,bind ;;
        ro:ro|rw:ro) remount=remount ;;
        *) exit 124 ;;
    esac
    restore_sysfs() {
        current=$(sysfs_mount) || return 1
        [ "${current%% *}" = "$mount_id" ] || return 1
        if [ "$current" != "$before" ]; then
            if [ "${flags%%,*}:$super" = rw:ro ]; then
                mount -o "remount,ro${flags#rw}" /sys && mount -o "remount,bind,$flags" /sys || return 1
            else
                mount -o "$remount,$flags" /sys || return 1
            fi
            [ "$(sysfs_mount)" = "$before" ] || return 1
        fi
    }
    trap 'status=$?; trap - EXIT; trap "" HUP INT TERM
          restore_sysfs || restore_sysfs || exit 125
          exit "$status"' EXIT
    trap 'exit 1' HUP INT TERM
    writable=rw${flags#??}
    mount -o "$remount,$writable" /sys && [ "$(sysfs_mount)" = "$mount_id $writable rw" ] || exit 124
    "$@"
)

mdadm_writable() {
    with_writable_sysfs mdadm "$@"
}

target_unmounted() {
    awk -v target="$target" -v dev="${1:-}" '
        $5==target || index($5,target "/")==1 || (dev!="" && $3==dev) {used=1}
        END {exit used}' "$mountinfo"
}

snapshot_generation() {
    array_sequence=$(cat "$md/diskseq") && decimal "$array_sequence" &&
        array_number=$(cat "$md/dev") && matching_node "$array_device" "$md"
}

owns_unmounted_array() {
    local node number parent_sequence role offset member members=0
    [ -n "$array_sequence" ] && [ -n "$array_number" ] &&
        matching_node "$array_device" "$md" &&
        [ "$(cat "$md/diskseq")" = "$array_sequence" ] &&
        [ "$(cat "$md/dev")" = "$array_number" ] &&
        [ "$(array_uuid "$md")" = "$wanted" ] &&
        [ "$(cat "$md/md/level")" = "$level" ] &&
        [ "$(cat "$md/md/raid_disks")" = "$expected_count" ] &&
        [ "$(cat "$md/md/metadata_version")" = "$version" ] && target_unmounted "$array_number" || return 1
    for member in "$md/slaves/"*; do
        [ -e "$member" ] || return 1
        members=$((members + 1))
    done
    [ "$members" -eq "$available_count" ] || return 1
    while read -r node number parent_sequence role offset; do
        [ -n "$node" ] || continue
        member=${node##*/}
        [ -e "$md/slaves/$member" ] &&
            [ "$(cat "$blocks/$member/dev")" = "$number" ] &&
            [ "$(cat "$blocks/$member/../diskseq")" = "$parent_sequence" ] &&
            [ "$(cat "$md/md/dev-$member/slot")" = "$role" ] &&
            [ "$(cat "$md/md/dev-$member/offset")" = "$offset" ] || return 1
    done <<EOF
$expected_slots
EOF
    unused_device "$md"
}
