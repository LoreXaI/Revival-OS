ctl=/sys/module/raid1/parameters
setpool() {
    echo "$1" > "$ctl/labpool"
    echo "$2" > "$ctl/inject_at"
    grep -qx "$1" "$ctl/labpool"
    grep -qx "$2" "$ctl/inject_at"
}
observe() {
    echo LEDGER "$1" "$(cat "$md/last_sync_action")" "$(cat "$md/mismatch_cnt")" "$(cat "$ctl/labpool")" "$(cat "$ctl/inject_at")" "$(cat "$ctl/poolcounts")" "$(cat "$ctl/audit")"
}
memory() {
    echo MEMORY "$1" "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)"
    if test -r /proc/buddyinfo;then
        awk -v t="$1" '{printf "BUDDY %s %s",t,$4; for(i=5;i<=NF;i++)printf " %s",$i;print ""}' /proc/buddyinfo
    fi
}
