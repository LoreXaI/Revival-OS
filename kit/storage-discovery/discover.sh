#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
export LC_ALL=C

labels=0
case "${1-}" in
    --include-drive-labels) labels=1; shift ;;
    -h|--help)
        printf '%s\n' 'Usage: sh discover.sh [--include-drive-labels]' \
            'Print a public-oriented Linux block inventory as JSON on stdout.'
        exit 0 ;;
esac
[ "$#" -eq 0 ] || { printf '%s\n' 'Unknown Discovery option' >&2; exit 2; }

# Alternate roots are for isolated test fixtures.
root=${RSQK_TEST_ROOT-}
sys=$root/sys
proc=$root/proc
[ -d "$sys/class/block" ] || { printf '%s\n' 'Linux block sysfs is unavailable' >&2; exit 1; }

value() {
    field=
    if [ -r "$1" ]; then
        IFS= read -r field < "$1" || :
    fi
}

label() {
    printf '%s\n' "$1" | awk '{
        sub(/^[[:space:]]+/, ""); sub(/[[:space:]]+$/, "")
        if (length($0) <= 64 && $0 ~ /^[A-Za-z0-9][A-Za-z0-9 ._+-]*$/) print
    }'
}

collect_identify() {
    # Attach a cached IDENTIFY only for the direct target on a single libata link.
    identify=$sys/class/ata_device/dev$number.0
    [ -r "$identify/id" ] || return 0
    [ "$(readlink -f "$identify")" = "$port/link$number/dev$number.0/ata_device/dev$number.0" ] || return 0
    awk -v device="$id" -v labels="$labels" '
        function hex(word,    i,result,digit) {
            if (length(word) != 4 || word !~ /^[0-9a-fA-F]+$/) return -1
            for (i=1; i<=4; i++) {
                digit=index("0123456789abcdef", tolower(substr(word,i,1)))-1
                result=result*16+digit
            }
            return result
        }
        function text(start,end,    i,n,s) {
            for (i=start; i<=end; i++) {
                n=hex(raw[i])
                if (n<0 || int(n/256)<32 || int(n/256)>126 || n%256<32 || n%256>126) return ""
                s=s sprintf("%c%c",int(n/256),n%256)
            }
            sub(/^ +/, "", s); sub(/ +$/, "", s)
            return s ~ /^[A-Za-z0-9][A-Za-z0-9 ._+-]*$/ ? s : ""
        }
        { for (i=1; i<=NF && total<=256; i++) raw[++total]=$i }
        END {
            if (total!=256 || hex(raw[1])<=0 || hex(raw[1])==65535) exit
            printf "ata\t%s", device
            count=split("77 83 84 85 86 88 170 207", words, " ")
            for (i=1; i<=count; i++) printf "\t%d", hex(raw[words[i]])
            printf "\n"
            if (labels) printf "labels\t%s\t%s\t%s\n",device,text(28,47),text(24,27)
        }
    ' "$identify/id" 2>/dev/null || :
}

collect() {
    value "$proc/sys/kernel/osrelease"
    printf 'kernel\t%s\n' "${field%%-*}"
    if [ -r "$root/etc/os-release" ]; then
        awk -F= '/^(ID|VERSION_ID)=/ {
            field=$2
            gsub(/^"|"$/, "", field)
            if (field ~ /^[a-zA-Z0-9._-]+$/ && length(field)<=32)
                printf "os\t%s\t%s\n", $1, field
        }' "$root/etc/os-release"
    fi
    for block in "$sys/class/block/"*; do
        value "$block/dev"
        id=$field
        [ -n "$id" ] || continue
        path=$(readlink -f "$block") || continue
        parent=
        link_speed=
        direct_ata=0
        transport=unknown
        if [ -r "$block/partition" ]; then
            kind=partition
            value "${path%/*}/dev"
            parent=$field
        elif [ -d "$block/md" ]; then
            kind=md
        elif [ -d "$block/dm" ]; then
            kind=dm
        else
            case "$path" in
                */devices/virtual/*) kind=virtual ;;
                *) if [ -e "$block/device" ]; then kind=disk; else kind=unknown; fi ;;
            esac
        fi
        if [ "$kind" = disk ] || [ "$kind" = virtual ]; then
            case "$path" in
                */usb[0-9]*/*) transport=usb ;;
                */nvme/*|*/nvme-subsystem/*) transport=nvme ;;
                */ata[0-9]*/host*/target*:*:0/*:*:0:0/block/*)
                    transport=ata
                    port=${path%/host*}
                    number=${port##*/ata}
                    direct_ata=1
                    for other in "$port/link$number".*; do
                        if [ -e "$other" ]; then direct_ata=0; break; fi
                    done
                    if [ "$direct_ata" -eq 1 ] &&
                       [ "$(readlink -f "$sys/class/ata_link/link$number" 2>/dev/null)" = "$port/link$number/ata_link/link$number" ]; then
                        value "$sys/class/ata_link/link$number/sata_spd"
                        case "$field" in
                            '1.5 Gbps') transport=sata; link_speed=1500000000 ;;
                            '3.0 Gbps') transport=sata; link_speed=3000000000 ;;
                            '6.0 Gbps') transport=sata; link_speed=6000000000 ;;
                        esac
                    fi ;;
                */ata[0-9]*/host*/*) transport=ata ;;

                */target*/*) transport=scsi ;;
                */virtio[0-9]*/*) transport=virtio ;;
                */mmc_host/*) transport=mmc ;;
            esac
        fi
        printf 'block\t%s\t%s\t%s\t%s' "$id" "$kind" "$transport" "$parent"
        for attr in size queue/logical_block_size queue/physical_block_size queue/rotational \
                    queue/scheduler queue/read_ahead_kb device/queue_depth queue/fua md/level md/degraded; do
            value "$block/$attr"
            printf '\t%s' "$field"
        done
        printf '\t%s\n' "$link_speed"
        for member in "$block/slaves/"*; do
            value "$member/dev"
            [ -z "$field" ] || printf 'member\t%s\t%s\n' "$id" "$field"
        done
        case "$transport" in
            sata|ata) [ "$direct_ata" -eq 0 ] || collect_identify ;;
            nvme|usb|scsi)
                if [ "$labels" -eq 1 ] && [ "$kind" = disk ]; then
                    value "$block/device/model"; model=$(label "$field")
                    if [ "$transport" = nvme ]; then
                        value "$block/device/firmware_rev"
                    else
                        value "$block/device/rev"
                    fi
                    printf 'labels\t%s\t%s\t%s\n' "$id" "$model" "$(label "$field")"
                fi ;;
        esac
    done
    if [ -r "$proc/self/mountinfo" ]; then
        awk '{for (i=7; i<NF; i++) if ($i=="-") {print "fs\t"$3"\t"$(i+1); break}}' \
            "$proc/self/mountinfo"
    fi
    printf 'complete\n'
}

collect | awk -F '\t' '
    function safe(text,re,limit) { return length(text)<=limit && text ~ re ? "\"" text "\"" : "null" }
    function number(text) {
        if (text !~ /^(0|[1-9][0-9]*)$/ || length(text)>16) return "null"
        return length(text)==16 && ("x" text)>"x9007199254740991" ? "null" : text
    }
    function boolean(text) { return text=="1" ? "true" : (text=="0" ? "false" : "null") }
    function bit(word,mask) { return int(word/mask)%2 }
    function cap(word,mask,valid) {
        return !valid || word<0 || word==65535 ? "\"unknown\"" : (bit(word,mask) ? "\"reported\"" : "\"not_reported\"")
    }
    function setting(word,mask,valid) {
        return !valid || word<0 || word==65535 ? "\"unknown\"" : (bit(word,mask) ? "\"enabled\"" : "\"disabled\"")
    }
    function alias(id) { return id in aliases ? "\"b" aliases[id] "\"" : "null" }
    $1=="kernel" { release=safe($2,"^[0-9]+[.][0-9]+[.][0-9]+$",32) }
    $1=="os" { os[$2]=safe($3,"^[A-Za-z0-9._-]+$",32) }
    $1=="block" && $2 ~ /^[0-9]+:[0-9]+$/ && !($2 in aliases) {
        id=$2
        aliases[id]=++count; order[count]=id
        kinds[id]=$3; buses[id]=$4; parents[id]=$5
        sectors[id]=$6; logical[id]=$7; physical[id]=$8; rotational[id]=$9
        if (match($10,/\[[A-Za-z0-9_-]+\]/))
            schedulers[id]=substr($10,RSTART+1,RLENGTH-2)
        readahead[id]=$11; depth[id]=$12; fua[id]=$13; levels[id]=$14; degraded[id]=$15; speed[id]=$16
    }
    $1=="member" && $2 ~ /^[0-9]+:[0-9]+$/ && $3 ~ /^[0-9]+:[0-9]+$/ && !seen_member[$2,$3]++ {
        members[$2,++member_count[$2]]=$3
    }
    $1=="fs" && $2 in aliases && $3 ~ /^[a-zA-Z0-9_.+-]+$/ && length($3)<=32 && !seen_fs[$2,$3]++ {
        filesystems[$2,++fs_count[$2]]=$3
    }
    $1=="labels" {
        models[$2]=$3; firmware[$2]=$4
    }
    $1=="ata" && NF==10 {
        id=$2
        sata=$3+0; support82=$4+0; support83=$5+0; support84=$6+0
        enabled85=$7+0; enabled87=$8+0; trim=$9+0; sct=$10+0
        base_valid=(support83>=16384 && support83<32768)
        extra_valid=(support84>=16384 && support84<32768)
        active_valid=(enabled87>=16384 && enabled87<32768)
        ata[id]="{\"ncq\":" cap(sata,256,sata>0 && sata!=65535) \
            ",\"apm\":" cap(support83,8,base_valid) ",\"aam\":" cap(support83,512,base_valid) \
            ",\"sct_erc\":" cap(sct,8,sct>=0 && sct!=65535) ",\"ata_fua\":" cap(support84,64,extra_valid) \
            ",\"trim\":" cap(trim,1,trim>=0 && trim!=65535) \
            ",\"read_lookahead\":" cap(support82,64,base_valid) ",\"write_cache\":" cap(support82,32,base_valid) \
            ",\"flush_cache\":" cap(support83,4096,base_valid) ",\"flush_cache_ext\":" cap(support83,8192,base_valid) \
            ",\"read_lookahead_enabled\":" setting(enabled85,64,active_valid) \
            ",\"write_cache_enabled\":" setting(enabled85,32,active_valid) "}"
    }
    $1=="complete" { complete=1 }
    END {
        if (!complete) exit 1
        printf "{\"schema_version\":1,\"kernel_version\":%s,\"distribution\":%s,\"distribution_version\":%s,\"devices\":[\n", \
            (release=="" ? "null" : release), ("ID" in os ? os["ID"] : "null"), \
            ("VERSION_ID" in os ? os["VERSION_ID"] : "null")
        for (i=1; i<=count; i++) {
            id=order[i]
            printf "%s{\"id\":%s,\"kind\":\"%s\",\"transport\":\"%s\",\"parent\":%s", \
                (i>1 ? ",\n" : ""),alias(id),kinds[id],buses[id],alias(parents[id])
            printf ",\"size_sectors_512\":%s,\"logical_sector_bytes\":%s,\"physical_sector_bytes\":%s,\"rotational\":%s", \
                number(sectors[id]),number(logical[id]),number(physical[id]),boolean(rotational[id])
            printf ",\"scheduler\":%s,\"read_ahead_kib\":%s,\"queue_depth\":%s,\"block_fua\":%s", \
                safe(schedulers[id],"^[A-Za-z0-9_-]+$",32),number(readahead[id]),number(depth[id]),boolean(fua[id])
            printf ",\"raid_level\":%s,\"raid_degraded\":%s,\"sata_link_bps\":%s", \
                safe(levels[id],"^raid[0-9]+$|^linear$|^multipath$",16),number(degraded[id]),number(speed[id])
            printf ",\"model\":%s,\"firmware\":%s,\"ata_identify\":%s", \
                safe(models[id],"^[A-Za-z0-9][A-Za-z0-9 ._+-]*$",64), \
                safe(firmware[id],"^[A-Za-z0-9][A-Za-z0-9 ._+-]*$",64),(id in ata ? ata[id] : "null")
            printf ",\"members\":["
            separator=""
            for (j=1; j<=member_count[id]; j++) {
                member=members[id,j]
                if (member in aliases) { printf "%s%s",separator,alias(member); separator="," }
            }
            printf "],\"filesystems\":["
            for (j=1; j<=fs_count[id]; j++) printf "%s\"%s\"", (j>1 ? "," : ""),filesystems[id,j]
            printf "]}"
        }
        print "\n]}"
    }
'
