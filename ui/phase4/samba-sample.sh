#!/bin/sh
# Read-only sampler for the isolated Samba services VM.
set -eu
export LC_ALL=C
phase=${1:?Usage: samba-sample.sh idle|one|two [samples]}
samples=${2:-60}
case "$phase" in idle|one|two) ;; *) exit 2 ;; esac
case "$samples" in ''|*[!0-9]*) exit 2 ;; esac
[ "$samples" -ge 2 ] && [ "$samples" -le 3600 ] || exit 2

printf '%s\n' 'phase,epoch_s,smbd_processes,smbd_measured,smbd_pss_kib,smbd_rss_kib,mem_available_kib,swapin_pages,swapout_pages,cpu_total_ticks,cpu_idle_ticks'
sample=0
while [ "$sample" -lt "$samples" ]; do
    processes=0 measured=0 pss=0 rss=0
    for proc in /proc/[0-9]*; do
        if ! { read -r name < "$proc/comm"; } 2>/dev/null || [ "$name" != smbd ]; then continue; fi
        processes=$((processes + 1))
        if [ -r "$proc/smaps_rollup" ]; then map=$proc/smaps_rollup; else map=$proc/smaps; fi
        totals=$(awk '/^Pss:/{p += $2; seen_p=1} /^Rss:/{r += $2; seen_r=1}
                     END {if (seen_p && seen_r) printf "%d %d",p,r}' "$map" 2>/dev/null) || continue
        [ -n "$totals" ] || continue
        pss=$((pss + ${totals% *}))
        rss=$((rss + ${totals#* }))
        measured=$((measured + 1))
    done
    [ "$measured" -eq "$processes" ] || { pss=NA; rss=NA; }
    memory=$(awk '/^MemAvailable:/{print $2; found=1; exit} END{if(!found)print "NA"}' /proc/meminfo)
    swap=$(awk '/^pswpin /{in_pages=$2} /^pswpout /{out_pages=$2}
                END {printf "%.0f,%.0f\n", in_pages, out_pages}' /proc/vmstat)
    cpu=$(awk '/^cpu /{for(i=2;i<=9;i++)total+=$i; printf "%.0f,%.0f\n",total,$5+$6; exit}' /proc/stat)
    printf '%s,%s,%s,%s,%s,%s,%s,%s,%s\n' "$phase" "$(date +%s)" \
        "$processes" "$measured" "$pss" "$rss" "$memory" "$swap" "$cpu"
    sample=$((sample + 1))
    [ "$sample" -ge "$samples" ] || sleep 1
done
