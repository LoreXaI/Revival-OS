# Shared verified topology for the managed data mount.
# The caller sets run, sys, proc and dev, and serializes array changes.

read_attribute() {
    local value
    if IFS= read -r value 2>/dev/null <"$1"; then
        printf '%s' "$value"
    fi
}

raid_identity() {
    local owner sequence device uuid mount unused extra candidate name path kernel_uuid
    array='' array_name='' md='' array_mountpoint=''
    path=${data_mountpoint:-/srv/revival/data}
    for owner in "$run/revival-raid-write.owner" "$run/revival-raid-startup.owner"; do
        [ -f "$owner" ] && [ ! -L "$owner" ] || continue
        if [ "$owner" = "$run/revival-raid-write.owner" ]; then
            read -r sequence device uuid unused mount extra <"$owner" || continue
        else
            read -r sequence device uuid mount extra <"$owner" || continue
        fi
        [ -z "$extra" ] && [ -n "$uuid" ] || continue
        case "$device" in *[!0-9:]*|:*|*:|*:*:*) continue ;; *:*) ;; *) continue ;; esac
        case "$sequence:$mount" in *[!0-9:]*|:*|*:) continue ;; esac
        candidate=$(readlink -f "$sys/dev/block/$device") || continue
        case "$candidate" in "$sys"/*) ;; *) continue ;; esac
        name=${candidate##*/}
        case "$name" in ''|*[!0-9A-Za-z_.-]*) continue ;; esac
        [ -d "$candidate/md" ] && [ "$sequence" = "$(read_attribute "$candidate/diskseq")" ] &&
            [ "$device" = "$(read_attribute "$candidate/dev")" ] || continue
        kernel_uuid=''
        if [ -e "$candidate/md/uuid" ]; then
            kernel_uuid=$(read_attribute "$candidate/md/uuid")
            [ -n "$kernel_uuid" ] || continue
        fi
        if awk -v id="$mount" -v device="$device" -v path="$path" -v uuid="$uuid" -v kernel_uuid="$kernel_uuid" '
            BEGIN {
                gsub(/[:-]/, "", uuid)
                gsub(/[:-]/, "", kernel_uuid)
                identity=(kernel_uuid=="" || (length(kernel_uuid)==32 && tolower(kernel_uuid)==tolower(uuid)))
            }
            $5==path {count++}
            $1==id && $3==device && $4=="/" && $5==path {
                for (i=7; i<NF; i++)
                    if ($i=="-" && $(i+1)=="ext4") found=1
            }
            END { exit !(identity && count==1 && found) }
        ' "$proc/self/mountinfo"; then
            array=$candidate array_name=$name md=$candidate/md array_mountpoint=$path array_mount_id=$mount
            return 0
        fi
    done
    return 1
}

raid_present() {
    local candidate
    for candidate in "$sys"/class/block/*/md; do
        if [ -d "$candidate" ]; then return 0; fi
    done
    return 1
}

additional_disk() {
    local disk=$1 controller=$1 driver vendor device
    case "$disk" in
        */usb[0-9]*/*) return 1 ;;
        "$sys"/devices/*/ata[0-9]*/*/block/sd*) ;;
        *) return 1 ;;
    esac
    [ -b "$dev/${disk##*/}" ] && [ ! -L "$dev/${disk##*/}" ] || return 1
    while [ "$controller" != "$sys/devices" ]; do
        if IFS= read -r vendor 2>/dev/null < "$controller/vendor" && [ "$vendor" = 0x11ab ] &&
            IFS= read -r device 2>/dev/null < "$controller/device" && [ "$device" = 0x7042 ]; then
            driver=$(readlink -f "$controller/driver") || return 1
            [ "$driver" = "$sys/bus/pci/drivers/sata_mv" ]
            return
        fi
        controller=${controller%/*}
    done
    return 1
}

# The primary QNAP data partitions are always number 3. Additional
# registered arrays may occupy another data partition on the SATA controller.
ata_partition_disk() {
    local part=$1 scope=$2 disk part_name partition
    case "$part" in
        */usb[0-9]*/*) return 1 ;;
        "$sys"/devices/*/ata[0-9]*/*/block/sd*/sd*) ;;
        *) return 1 ;;
    esac
    part_name=${part##*/}
    disk=${part%/*}
    printf '%s\n' "${disk##*/}" | grep -Eq '^sd[a-z]{1,3}$' || return 1
    partition=$(read_attribute "$part/partition")
    case "$partition" in ''|0*|*[!0-9]*) return 1 ;; esac
    case "$scope" in
        primary) [ "$partition" = 3 ] || return 1 ;;
        registered) additional_disk "$disk" || return 1 ;;
        *) return 1 ;;
    esac
    [ "$part_name" = "${disk##*/}$partition" ] &&
        [ "$(read_attribute "$disk/queue/rotational")" = 1 ] &&
        [ "$(readlink -f "$sys/block/${disk##*/}")" = "$disk" ] &&
        [ -b "$dev/${disk##*/}" ] && [ ! -L "$dev/${disk##*/}" ] || return 1
    printf '%s\n' "$disk"
}

ata_member() {
    local role=$1 part
    case "$role" in [0-3]) ;; *) return 1 ;; esac
    [ "$(read_attribute "$array/md/rd$role/state")" = in_sync ] || return 1
    part=$(readlink -f "$array/md/rd$role/block") || return 1
    ata_partition_disk "$part" "${2:-primary}"
}
