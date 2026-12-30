status() {
    grep -qx "v3 tx=$1 mask=$2 owner=$3" /proc/revival_v3
}
status 0 0 0
for bad in "0 3 1" "0 5 1" "0 12 1" "512 4 1" "963 8 64" "0 4 2"; do
    if /mnt/collect $bad 5000 </dev/null >/dev/null; then exit 1; else test "$?" -eq 3; fi
    status 0 0 0
done
# Paired owner at zero probe cost. Stop and read the header after draining.
v3() {
    label=$1
    /mnt/collect "$2" "$3" "$4" 5000 <control >"$label.bin" 2>note &
    owner=$!
    exec 3>control
    count=0
    until grep -qx READY note; do
        count=$((count+1))
        test "$count" -lt 100
        sleep 0.01
    done
    status "$3" "$2" 1
    if /mnt/collect 0 8 1 500 </dev/null >/dev/null; then exit 1; else test "$?" -eq 3; fi
    /mnt/fixture burst 3>&-
    /mnt/fixture 3>&-
    status "$3" "$2" 1
    printf S >&3
    exec 3>&-
    wait "$owner"
    grep -q '^STOPPED [0-9][0-9]* 0 1$' note
    status 0 0 0
}
v3 ref3 0 8 1
v3 guard 0 4 1
v3 guardlog 451 4 65535
if /mnt/collect 0 4 1 500 </dev/null >/dev/null; then exit 1; else test "$?" -eq 5; fi
status 0 0 0
for kind in kill expire; do
    ms=5000
    test "$kind" = kill || ms=300
    /mnt/collect 0 4 1 "$ms" <control >/dev/null 2>note &
    owner=$!
    exec 3>control
    n=0
    until grep -qx READY note; do
        n=$((n+1))
        test "$n" -lt 100
        sleep 0.01
    done
    status 4 0 1
    if test "$kind" = kill; then
        kill -KILL "$owner"
        wait "$owner" || :
    else
        sleep 0.6
        status 0 0 1
        printf S >&3
        if wait "$owner"; then exit 1; else test "$?" -eq 9; fi
    fi
    exec 3>&-
    status 0 0 0
done
v3 ref3b 0 8 1
echo PASS-V3
