# Disposable guest only. Standard harness already verified the ROM and MD layout.
test "$parts" = " /dev/sdb3 /dev/sdc3"
test "$metadata" = 1.0
test "$(cat "$md/degraded")" = 0
ctl=/sys/module/md_mod/parameters
test -e "$ctl/gate08"
cp payload /tmp/ram
dd if=payload of=/dev/sdd3 bs=128K conv=fsync
idx=0
while read -r policy limit probe delay reader depth; do
    idx=$((idx+1))
    echo "$depth" > "$ctl/depth08"
    grep -qx "$depth" "$ctl/depth08"
    echo "$limit" > "$md/sync_speed_max"
    grep -q "^$limit " "$md/sync_speed_max"
    case "$policy" in
        carry) echo Y > "$ctl/gate08";;
        native|off) echo N > "$ctl/gate08";;
        *) exit 51;;
    esac
    echo "$probe" > "$ctl/probe08"
    grep -qx idle "$md/sync_action"
    echo "PHASE $idx $policy $limit $probe $delay $reader $depth"
    ./timeline "$policy" "$probe" "$delay" "$reader" > "/tmp/run$idx"
    if test "$probe" = 1 && test "$policy" != off; then
        cat /proc/opt08 >> "/tmp/run$idx"
    fi
    echo N > "$ctl/probe08"
    echo N > "$ctl/gate08"
    grep -qx 0 "$md/degraded"
done < phases
echo 4 > "$ctl/depth08"
echo system > "$md/sync_speed_max"
echo RECORD-BEGIN
cat /tmp/run[0-9] /tmp/run[0-9][0-9] 2>/dev/null | gzip -c | base64
echo RECORD-END
